"""Application configuration, SSRF/path sandboxing, and secret masking."""

from __future__ import annotations

import ipaddress
import json
import os
import posixpath
import re
import secrets
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

_WINDOWS_ABS_RE = re.compile(r"^[A-Za-z]:[\\/]")
_METADATA_HOSTS = {"metadata.google.internal", "metadata.goog"}
_BLOCKED_EXACT_IPS = {
    ipaddress.IPv4Address(bytes((100, 100, 100, 200))),  # cloud metadata endpoint
    ipaddress.ip_address("fd00:ec2::254"),               # AWS IPv6 metadata
}


def _is_windows_style_path(value: str) -> bool:
    return bool(_WINDOWS_ABS_RE.match(value.strip()))


def _canonical_path_str(value: str) -> str:
    """Return a canonical lowercase forward-slash path string for dedup/comparison."""
    raw = str(value).strip().replace("\\", "/")
    if _is_windows_style_path(raw):
        drive = raw[:2].lower()
        rest = raw[2:]
        if not rest.startswith("/"):
            rest = "/" + rest
        norm_rest = posixpath.normpath(rest)
        if norm_rest.startswith("//"):
            norm_rest = "/" + norm_rest.lstrip("/")
        return f"{drive}{norm_rest}".lower().rstrip("/")
    return os.path.normcase(posixpath.normpath(raw)).rstrip("/")


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if ip in _BLOCKED_EXACT_IPS:
        return True
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None and _is_blocked_ip(ip.ipv4_mapped):
            return True
        if ip.sixtofour is not None and _is_blocked_ip(ip.sixtofour):
            return True
        # NAT64 well-known prefix 64:ff9b::/96
        if ip in ipaddress.ip_network("64:ff9b::/96"):
            embedded = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
            if _is_blocked_ip(embedded):
                return True
        # Deprecated IPv4-compatible IPv6 ::a.b.c.d
        if (int(ip) >> 32) == 0 and int(ip) > 1:
            embedded = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
            if _is_blocked_ip(embedded):
                return True
    return bool(ip.is_link_local or ip.is_unspecified)


def _looks_like_nonstandard_ipv4(host: str) -> bool:
    """Detect decimal integer, hex, or octal IPv4 literals (e.g. 2852039166, 0xA9FEA9FE, 0251.0376.0251.0376)."""
    if re.fullmatch(r"\d+", host) or re.fullmatch(r"0x[0-9a-f]+", host):
        return True
    parts = host.split(".")
    if 1 <= len(parts) <= 4 and all(re.fullmatch(r"(?:0x[0-9a-f]+|\d+)", p) for p in parts):
        # Standard dotted decimal has 4 parts with no leading zeroes
        if len(parts) != 4:
            return True
        if any(p.startswith("0x") or (len(p) > 1 and p.startswith("0")) for p in parts):
            return True
    return False


def validate_integration_url(url: str) -> str:
    """Validate an admin-configured service URL.

    Allows http/https including loopback and RFC1918 LAN addresses (required for
    local Ollama, llama-server, Radarr, Sonarr, and Emby). Rejects non-http(s)
    schemes and link-local / cloud metadata endpoints.
    """
    if not isinstance(url, str) or not url.strip():
        raise ValueError("URL must be a non-empty string")
    cleaned = url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme!r}")
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise ValueError("URL must include a hostname")
    if host in _METADATA_HOSTS or host.endswith(".metadata.google.internal"):
        raise ValueError(f"Forbidden metadata host: {host!r}")
    if _looks_like_nonstandard_ipv4(host):
        raise ValueError(f"Non-standard IP literal rejected: {host!r}")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and _is_blocked_ip(ip):
        raise ValueError(f"Forbidden IP address: {host!r}")
    return cleaned


def validate_path_in_roots(path_str: str, roots: list[str]) -> Path:
    """Ensure `path_str` resolves inside at least one directory in `roots`.

    Preserves original filesystem casing in the returned `Path` while performing
    case-insensitive comparison for Windows drive-letter paths.
    """
    if not path_str or not str(path_str).strip():
        raise ValueError("Path must be non-empty")
    raw = str(path_str).strip()
    if "\x00" in raw:
        raise ValueError("Path contains null byte")
    if not roots:
        raise ValueError("No allowed roots configured")

    if _is_windows_style_path(raw):
        # On native Windows, resolve() defeats symlinks & directory junctions.
        if os.name == "nt":
            resolved_target = Path(raw).resolve()
            norm_target = _canonical_path_str(str(resolved_target))
        else:
            resolved_target = Path(raw)
            norm_target = _canonical_path_str(raw)
        for root in roots:
            r_str = str(root).strip()
            if not _is_windows_style_path(r_str):
                continue
            norm_root = _canonical_path_str(str(Path(r_str).resolve()) if os.name == "nt" else r_str)
            if norm_target == norm_root or norm_target.startswith(norm_root + "/"):
                return resolved_target
        raise ValueError(f"Path escapes allowed roots: {path_str!r}")

    target_resolved = Path(raw).expanduser().resolve()
    for root in roots:
        r_str = str(root).strip()
        if not r_str or _is_windows_style_path(r_str):
            continue
        root_resolved = Path(r_str).expanduser().resolve()
        try:
            target_resolved.relative_to(root_resolved)
            return target_resolved
        except ValueError:
            continue
    raise ValueError(f"Path escapes allowed roots: {path_str!r}")


@dataclass
class MediaRoot:
    path: str
    kind: Literal["movies", "series"] = "movies"


@dataclass
class ProviderConfig:
    kind: Literal["ollama", "openai_compat"] = "ollama"
    base_url: str = "http://127.0.0.1:11434"
    model: str = "qwen3.5:9b"
    api_key: str = ""
    num_ctx: int = 8192


@dataclass
class IntegrationConfig:
    enabled: bool = False
    url: str = ""
    api_key: str = ""
    local_root: str = ""
    remote_root: str = ""


@dataclass
class TelegramConfig:
    enabled: bool = False
    bot_token: str = ""
    chat_id: str = ""
    public_url: str = ""
    on_complete: bool = True
    on_needs_review: bool = True
    on_error: bool = True


@dataclass
class AppConfig:
    data_dir: str = "data"
    media_roots: list[MediaRoot] = field(default_factory=list)
    allowed_roots: list[str] = field(default_factory=list)
    source_lang: str = "en"
    target_lang: str = "ru"
    auto_translate_new_only: bool = True
    skip_if_target_audio: bool = False
    scan_interval_minutes: int = 30
    unload_between_stages: bool = True
    max_concurrent_jobs: int = 1
    webhook_token: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    admin_token: str = ""
    ui_lang: str = "ru"
    main_llm: ProviderConfig = field(default_factory=ProviderConfig)
    aux_llm: ProviderConfig = field(
        default_factory=lambda: ProviderConfig(
            kind="ollama",
            base_url="http://127.0.0.1:11434",
            model="qwen3.5:9b",
            num_ctx=8192,
        )
    )
    radarr: IntegrationConfig = field(default_factory=IntegrationConfig)
    sonarr: IntegrationConfig = field(default_factory=IntegrationConfig)
    emby: IntegrationConfig = field(default_factory=IntegrationConfig)
    telegram: TelegramConfig = field(default_factory=TelegramConfig)
    tm_max_entries: int = 100000
    use_tm: bool = True
    use_auto_glossary: bool = True
    use_context_analysis: bool = True
    use_polish_pass: bool = True
    translation_style: Literal["natural", "uncensored", "neutral"] = "natural"
    use_llm_judge: bool = True
    use_back_translation: bool = False
    max_cps: float = 25.0
    qe_max_untranslated_ratio: float = 0.20

    def effective_allowed_roots(self) -> list[str]:
        seen: list[str] = []
        for p in [r.path for r in self.media_roots] + list(self.allowed_roots):
            s = str(p).strip()
            if s and s not in seen:
                seen.append(s)
        return seen


def _parse_provider(raw: dict[str, Any] | None, default: ProviderConfig) -> ProviderConfig:
    if not isinstance(raw, dict):
        return default
    kind = raw.get("kind", default.kind)
    if kind not in ("ollama", "openai_compat"):
        raise ValueError(f"Unsupported provider kind: {kind!r}")
    return ProviderConfig(
        kind=kind,
        base_url=str(raw.get("base_url", default.base_url)).strip().rstrip("/"),
        model=str(raw.get("model", default.model)).strip(),
        api_key=str(raw.get("api_key", default.api_key)),
        num_ctx=max(512, int(raw.get("num_ctx", default.num_ctx))),
    )


def _parse_integration(raw: dict[str, Any] | None) -> IntegrationConfig:
    if not isinstance(raw, dict):
        return IntegrationConfig()
    return IntegrationConfig(
        enabled=bool(raw.get("enabled", False)),
        url=str(raw.get("url", "")).strip().rstrip("/"),
        api_key=str(raw.get("api_key", "")),
        local_root=str(raw.get("local_root", "")).strip(),
        remote_root=str(raw.get("remote_root", "")).strip(),
    )


def _parse_telegram(raw: dict[str, Any] | None) -> TelegramConfig:
    if not isinstance(raw, dict):
        return TelegramConfig()
    return TelegramConfig(
        enabled=bool(raw.get("enabled", False)),
        bot_token=str(raw.get("bot_token", "")),
        chat_id=str(raw.get("chat_id", "")).strip(),
        public_url=str(raw.get("public_url", "")).strip().rstrip("/"),
        on_complete=bool(raw.get("on_complete", True)),
        on_needs_review=bool(raw.get("on_needs_review", True)),
        on_error=bool(raw.get("on_error", True)),
    )


def load_config(path: Path) -> AppConfig:
    """Load `AppConfig` from JSON file; returns defaults if file does not exist."""
    cfg = AppConfig()
    env_data_dir = os.environ.get("SUBFORGE_DATA_DIR", "").strip()
    if env_data_dir:
        cfg.data_dir = env_data_dir
    ollama_env = os.environ.get("OLLAMA_URL", "").strip()
    if ollama_env:
        cfg.main_llm.base_url = ollama_env.rstrip("/")
        cfg.aux_llm.base_url = ollama_env.rstrip("/")
    env_webhook = os.environ.get("SUBFORGE_WEBHOOK_TOKEN", "").strip()
    if env_webhook:
        cfg.webhook_token = env_webhook
    env_admin = os.environ.get("SUBFORGE_ADMIN_TOKEN", "").strip()
    if env_admin:
        cfg.admin_token = env_admin

    if not path.exists():
        return cfg

    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Config file must contain a JSON object")

    roots: list[MediaRoot] = []
    for item in raw.get("media_roots", []):
        if isinstance(item, dict) and item.get("path"):
            kind = item.get("kind", "movies")
            if kind not in ("movies", "series"):
                kind = "movies"
            roots.append(MediaRoot(path=str(item["path"]).strip(), kind=kind))

    return AppConfig(
        data_dir=str(raw.get("data_dir", cfg.data_dir)).strip() or "data",
        media_roots=roots,
        allowed_roots=[str(p).strip() for p in raw.get("allowed_roots", []) if str(p).strip()],
        source_lang=str(raw.get("source_lang", cfg.source_lang)).strip().lower() or "en",
        target_lang=str(raw.get("target_lang", cfg.target_lang)).strip().lower() or "ru",
        auto_translate_new_only=bool(raw.get("auto_translate_new_only", True)),
        skip_if_target_audio=bool(raw.get("skip_if_target_audio", False)),
        scan_interval_minutes=max(1, int(raw.get("scan_interval_minutes", 30))),
        unload_between_stages=bool(raw.get("unload_between_stages", True)),
        max_concurrent_jobs=1,  # Strict safety floor for single GPU
        webhook_token=str(raw.get("webhook_token", cfg.webhook_token)),
        admin_token=str(raw.get("admin_token", cfg.admin_token)),
        ui_lang="en" if str(raw.get("ui_lang", "ru")).lower() == "en" else "ru",
        main_llm=_parse_provider(raw.get("main_llm"), cfg.main_llm),
        aux_llm=_parse_provider(raw.get("aux_llm"), cfg.aux_llm),
        radarr=_parse_integration(raw.get("radarr")),
        sonarr=_parse_integration(raw.get("sonarr")),
        emby=_parse_integration(raw.get("emby")),
        telegram=_parse_telegram(raw.get("telegram")),
        tm_max_entries=max(1000, int(raw.get("tm_max_entries", 100000))),
        use_tm=bool(raw.get("use_tm", True)),
        use_auto_glossary=bool(raw.get("use_auto_glossary", True)),
        use_context_analysis=bool(raw.get("use_context_analysis", True)),
        use_polish_pass=bool(raw.get("use_polish_pass", True)),
        translation_style=(
            str(raw.get("translation_style", "natural")).strip().lower()
            if str(raw.get("translation_style", "natural")).strip().lower() in ("natural", "uncensored", "neutral")
            else "natural"
        ),
        use_llm_judge=bool(raw.get("use_llm_judge", True)),
        use_back_translation=bool(raw.get("use_back_translation", False)),
        max_cps=max(10.0, float(raw.get("max_cps", 25.0))),
        qe_max_untranslated_ratio=min(1.0, max(0.0, float(raw.get("qe_max_untranslated_ratio", 0.20)))),
    )


def save_config(cfg: AppConfig, path: Path) -> None:
    """Atomically write `AppConfig` JSON to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = asdict(cfg)
    fd, tmp_name = tempfile.mkstemp(prefix=".cfg_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def mask_secrets(cfg: AppConfig) -> dict[str, Any]:
    """Return a JSON-serializable view of `AppConfig` with all secret values masked."""
    data = asdict(cfg)
    data["webhook_token_configured"] = bool(cfg.webhook_token)
    data.pop("webhook_token", None)
    data["admin_token_configured"] = bool(cfg.admin_token)
    data.pop("admin_token", None)

    for key in ("main_llm", "aux_llm"):
        section = data[key]
        section["api_key_configured"] = bool(section.pop("api_key", ""))

    for key in ("radarr", "sonarr", "emby"):
        section = data[key]
        section["api_key_configured"] = bool(section.pop("api_key", ""))

    tg = data["telegram"]
    tg["bot_token_configured"] = bool(tg.pop("bot_token", ""))
    return data
