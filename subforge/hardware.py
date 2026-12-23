"""Cross-platform hardware detection and local LLM fit evaluation."""

from __future__ import annotations

import ctypes
import logging
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger("subforge.hardware")

_MODEL_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,119}$")


def validate_model_name(name: str) -> str:
    """Validate an Ollama/LLM model tag (rejects whitespace, shell chars, path traversal)."""
    if not isinstance(name, str) or not name or name != name.strip() or ".." in name or not _MODEL_NAME_RE.match(name):
        raise ValueError(f"Invalid model name: {name!r}")
    return name


def _norm_tag(name: str) -> str:
    raw = str(name or "").strip().lower()
    return raw[:-7] if raw.endswith(":latest") else raw


def _detect_ram_gb(system_name: str, runner: Callable[..., Any]) -> float:
    try:
        if system_name == "Windows":
            class _MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            stat = _MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(stat)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):  # type: ignore[attr-defined]
                return round(stat.ullTotalPhys / (1024 ** 3), 1)
        elif system_name == "Linux":
            meminfo = Path("/proc/meminfo")
            if meminfo.exists():
                for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if line.startswith("MemTotal:"):
                        kb = int(line.split()[1])
                        return round(kb / (1024 ** 2), 1)
        elif system_name == "Darwin":
            res = runner(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=3)
            if res.returncode == 0 and res.stdout.strip().isdigit():
                return round(int(res.stdout.strip()) / (1024 ** 3), 1)
    except Exception as exc:
        logger.debug("RAM detection failed: %s", exc)
    return 0.0


def _detect_gpus(
    system_name: str,
    machine_name: str,
    ram_gb: float,
    runner: Callable[..., Any],
    which_fn: Callable[[str], str | None],
) -> list[dict[str, Any]]:
    gpus: list[dict[str, Any]] = []
    nvidia_smi = which_fn("nvidia-smi")
    if nvidia_smi:
        try:
            res = runner(
                [nvidia_smi, "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            if res.returncode == 0:
                for line in (res.stdout or "").splitlines():
                    parts = [p.strip() for p in line.split(",")]
                    if len(parts) >= 3:
                        total_mb = float(parts[1])
                        free_mb = float(parts[2])
                        gpus.append({
                            "name": parts[0],
                            "vendor": "nvidia",
                            "vram_gb": round(total_mb / 1024.0, 1),
                            "vram_free_gb": round(free_mb / 1024.0, 1),
                            "unified": False,
                        })
        except Exception as exc:
            logger.debug("nvidia-smi probe failed: %s", exc)

    if not gpus and system_name == "Darwin" and machine_name.lower() in ("arm64", "aarch64"):
        chip = "Apple Silicon"
        try:
            res = runner(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True, timeout=3)
            if res.returncode == 0 and res.stdout.strip():
                chip = res.stdout.strip()
        except Exception:
            pass
        # macOS typically allows ~70% of unified RAM to Metal GPU workloads
        eff_gb = round(ram_gb * 0.7, 1) if ram_gb > 0 else 8.0
        gpus.append({
            "name": chip,
            "vendor": "apple",
            "vram_gb": eff_gb,
            "vram_free_gb": eff_gb,
            "unified": True,
        })

    if not gpus and system_name == "Windows":
        # Non-NVIDIA discrete GPU fallback (AMD/Intel) via PowerShell VideoController
        try:
            res = runner(
                [
                    "powershell", "-NoProfile", "-Command",
                    "Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM | ConvertTo-Json -Compress",
                ],
                capture_output=True,
                text=True,
                timeout=3,
            )
            if res.returncode == 0 and res.stdout.strip():
                import json
                raw = json.loads(res.stdout.strip())
                items = raw if isinstance(raw, list) else [raw]
                for item in items:
                    name = str(item.get("Name") or "").strip()
                    adapter_ram = float(item.get("AdapterRAM") or 0)
                    if not name or adapter_ram <= 0:
                        continue
                    vram_gb = round(adapter_ram / (1024 ** 3), 1)
                    if vram_gb >= 1.0:
                        vendor = "amd" if "amd" in name.lower() or "radeon" in name.lower() else (
                            "intel" if "intel" in name.lower() else "other"
                        )
                        gpus.append({
                            "name": name,
                            "vendor": vendor,
                            "vram_gb": vram_gb,
                            "vram_free_gb": vram_gb,
                            "unified": False,
                        })
        except Exception:
            pass

    return gpus


def _compute_tier(effective_vram_gb: float) -> str:
    if effective_vram_gb >= 20.0:
        return "24gb+"
    if effective_vram_gb >= 10.0:
        return "12gb"
    if effective_vram_gb >= 6.0:
        return "8gb"
    if effective_vram_gb >= 4.0:
        return "6gb"
    return "cpu"


def detect_hardware(
    data_dir: str | Path | None = None,
    runner: Callable[..., Any] = subprocess.run,
    which_fn: Callable[[str], str | None] = shutil.which,
    system_name: str | None = None,
    machine_name: str | None = None,
    ram_gb_override: float | None = None,
) -> dict[str, Any]:
    """Detect GPU VRAM, system RAM, CPU threads, free disk, and capability tier."""
    sys_name = system_name or platform.system()
    mach_name = machine_name or platform.machine()
    ram_gb = float(ram_gb_override) if ram_gb_override is not None else _detect_ram_gb(sys_name, runner)
    gpus = _detect_gpus(sys_name, mach_name, ram_gb, runner, which_fn)
    effective_vram_gb = max((float(g.get("vram_gb") or 0.0) for g in gpus), default=0.0)

    disk_free_gb = 0.0
    try:
        target = Path(data_dir) if data_dir else Path.cwd()
        while not target.exists() and target.parent != target:
            target = target.parent
        usage = shutil.disk_usage(str(target))
        disk_free_gb = round(usage.free / (1024 ** 3), 1)
    except Exception:
        pass

    return {
        "os": sys_name,
        "arch": mach_name,
        "cpu_count": os.cpu_count() or 1,
        "ram_gb": ram_gb,
        "gpus": gpus,
        "effective_vram_gb": effective_vram_gb,
        "disk_free_gb": disk_free_gb,
        "tier": _compute_tier(effective_vram_gb),
    }


def _recommended_pair_for_vram(vram_gb: float) -> dict[str, str]:
    if vram_gb >= 20.0:
        return {"main": "qwen3.5:27b", "aux": "qwen3.5:9b"}
    if vram_gb >= 10.0:
        return {"main": "gemma4:12b", "aux": "qwen3.5:9b"}
    if vram_gb >= 6.0:
        return {"main": "qwen3.5:9b", "aux": "gemma4:e4b"}
    if vram_gb >= 4.0:
        return {"main": "gemma4:e4b", "aux": "qwen3:4b"}
    return {"main": "qwen3:4b", "aux": "qwen3:4b"}


def _evaluate_fit(vram_needed: float, effective_vram: float, ram_gb: float) -> tuple[str, str]:
    if effective_vram <= 0.0:
        if vram_needed <= 3.5 and ram_gb >= 8.0:
            return "fits", "CPU mode (slow, works in RAM)"
        if vram_needed <= 6.5 and ram_gb >= 16.0:
            return "tight", "CPU mode (very slow, uses RAM)"
        return "too_big", "Needs a dedicated GPU"
    if vram_needed <= effective_vram * 0.78:
        return "optimal", "100% GPU with headroom"
    if vram_needed <= effective_vram * 0.96:
        return "fits", "Fits on GPU (tight context)"
    if vram_needed <= effective_vram + max(4.0, ram_gb * 0.25):
        return "tight", "Partial RAM offload (slower)"
    return "too_big", "Exceeds available VRAM"


def evaluate_models(
    hw: dict[str, Any],
    presets: list[dict[str, Any]],
    installed_models: list[str] | None = None,
    active_main: str = "",
    active_aux: str = "",
    pulls: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate every preset against detected hardware and installed/active state."""
    installed = list(installed_models or [])
    installed_norm = {_norm_tag(m): m for m in installed}
    effective_vram = float(hw.get("effective_vram_gb") or 0.0)
    ram_gb = float(hw.get("ram_gb") or 0.0)
    rec = _recommended_pair_for_vram(effective_vram)
    pull_map = pulls or {}

    main_norm = _norm_tag(active_main)
    aux_norm = _norm_tag(active_aux)
    preset_norms: set[str] = set()
    evaluated: list[dict[str, Any]] = []

    for preset in presets:
        pid = str(preset.get("id") or "")
        pnorm = _norm_tag(pid)
        preset_norms.add(pnorm)
        vram_needed = float(preset.get("vram_gb") or 6.0)
        fit, fit_reason = _evaluate_fit(vram_needed, effective_vram, ram_gb)
        is_rec_main = (pnorm == _norm_tag(rec["main"]))
        is_rec_aux = (pnorm == _norm_tag(rec["aux"]))
        if is_rec_main and effective_vram >= 10.0 and fit == "fits":
            fit = "optimal"
            fit_reason = "Recommended for your GPU"

        entry = dict(preset)
        entry.update({
            "installed": pnorm in installed_norm,
            "active_main": pnorm == main_norm and bool(main_norm),
            "active_aux": pnorm == aux_norm and bool(aux_norm),
            "fit": fit,
            "fit_reason": fit_reason,
            "recommended_main": is_rec_main,
            "recommended_aux": is_rec_aux,
            "pull": pull_map.get(pid) or pull_map.get(pnorm),
        })
        evaluated.append(entry)

    # Sort: recommended main/aux first, then fit quality, then quality_score desc
    fit_rank = {"optimal": 0, "fits": 1, "tight": 2, "too_big": 3}
    evaluated.sort(
        key=lambda m: (
            0 if m["recommended_main"] else (1 if m["recommended_aux"] else 2),
            fit_rank.get(m["fit"], 4),
            -float(m.get("quality_score") or 0),
        )
    )

    extra_installed = [m for m in installed if _norm_tag(m) not in preset_norms]
    return {
        "recommended_pair": rec,
        "models": evaluated,
        "extra_installed": extra_installed,
    }
