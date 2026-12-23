"""Tests for hardware detection, model fit advisor, and in-app Ollama model manager."""

import json
import time
from pathlib import Path
from unittest.mock import MagicMock
import pytest

from flask import Flask
from subforge.api_v2 import AppContext, create_api_v2_blueprint
from subforge.config import AppConfig, ProviderConfig
from subforge.db import StateStore
from subforge.hardware import detect_hardware, evaluate_models, validate_model_name
from subforge.integrations import EmbyClient, RadarrClient, SonarrClient, TelegramNotifier
from subforge.library import LibraryScanner
from subforge.providers import MODEL_PRESETS, OllamaProvider
from subforge.queue_worker import EventBus, QueueWorker


class TestHardwareDetection:
    def test_nvidia_smi_12gb_tier(self, tmp_path):
        def fake_run(cmd, **kw):
            m = MagicMock()
            m.returncode = 0
            m.stdout = "NVIDIA GeForce RTX 3060, 12288, 10800\n"
            return m

        hw = detect_hardware(
            data_dir=tmp_path,
            runner=fake_run,
            which_fn=lambda n: "/usr/bin/nvidia-smi" if n == "nvidia-smi" else None,
            system_name="Linux",
            machine_name="x86_64",
            ram_gb_override=32.0,
        )
        assert hw["gpus"][0]["vendor"] == "nvidia"
        assert hw["gpus"][0]["name"] == "NVIDIA GeForce RTX 3060"
        assert hw["effective_vram_gb"] == pytest.approx(12.0, abs=0.1)
        assert hw["tier"] == "12gb"
        assert hw["disk_free_gb"] > 0

    def test_apple_silicon_unified_memory(self, tmp_path):
        hw = detect_hardware(
            data_dir=tmp_path,
            runner=lambda *a, **kw: MagicMock(returncode=1, stdout=""),
            which_fn=lambda n: None,
            system_name="Darwin",
            machine_name="arm64",
            ram_gb_override=32.0,
        )
        assert hw["gpus"][0]["vendor"] == "apple"
        assert hw["gpus"][0]["unified"] is True
        assert hw["effective_vram_gb"] == pytest.approx(22.4, abs=0.2)
        assert hw["tier"] == "24gb+"

    def test_cpu_only_fallback(self, tmp_path):
        hw = detect_hardware(
            data_dir=tmp_path,
            runner=lambda *a, **kw: MagicMock(returncode=1, stdout=""),
            which_fn=lambda n: None,
            system_name="Linux",
            machine_name="x86_64",
            ram_gb_override=16.0,
        )
        assert hw["gpus"] == []
        assert hw["effective_vram_gb"] == 0.0
        assert hw["tier"] == "cpu"


class TestEvaluateModels:
    @pytest.mark.parametrize(
        "vram,expected_main,expected_aux",
        [
            (24.0, "qwen3.5:27b", "qwen3.5:9b"),
            (12.0, "gemma4:12b", "qwen3.5:9b"),
            (8.0, "qwen3.5:9b", "gemma4:e4b"),
            (5.0, "gemma4:e4b", "qwen3:4b"),
            (0.0, "qwen3:4b", "qwen3:4b"),
        ],
    )
    def test_tier_recommendations(self, vram, expected_main, expected_aux):
        hw = {
            "effective_vram_gb": vram,
            "ram_gb": 32.0 if vram >= 12 else 16.0,
            "gpus": ([] if vram == 0 else [{"name": "TestGPU", "vram_gb": vram, "unified": False}]),
        }
        res = evaluate_models(hw, MODEL_PRESETS, installed_models=["qwen3:8b", "gemma4:12b:latest"], active_main="gemma4:12b", active_aux="qwen3.5:9b")
        assert res["recommended_pair"]["main"] == expected_main
        assert res["recommended_pair"]["aux"] == expected_aux
        assert "qwen3:8b" in res["extra_installed"]
        gemma = next(m for m in res["models"] if m["id"] == "gemma4:12b")
        assert gemma["installed"] is True
        assert gemma["active_main"] is True

    def test_12gb_fit_labels(self):
        hw = {"effective_vram_gb": 12.0, "ram_gb": 32.0, "gpus": [{"name": "RTX 3060", "vram_gb": 12.0, "unified": False}]}
        res = evaluate_models(hw, MODEL_PRESETS, installed_models=[])
        by_id = {m["id"]: m for m in res["models"]}
        assert by_id["gemma4:12b"]["fit"] == "optimal"
        assert by_id["qwen3.5:9b"]["fit"] in ("optimal", "fits")
        assert by_id["qwen3.5:27b"]["fit"] in ("tight", "too_big")

    def test_validate_model_name(self):
        assert validate_model_name("gemma4:12b") == "gemma4:12b"
        assert validate_model_name("hf.co/tencent/HY-MT1.5-7B-GGUF") == "hf.co/tencent/HY-MT1.5-7B-GGUF"
        for bad in ("", " bad", "rm -rf /", "../etc/passwd", "a;b"):
            with pytest.raises(ValueError):
                validate_model_name(bad)


class TestOllamaPullAndDelete:
    def test_pull_checks_status_and_delete_sends_delete(self):
        seen = []

        class _Resp:
            def __init__(self, status_code=200, lines=None, text=""):
                self.status_code = status_code
                self._lines = lines or []
                self.text = text

            def iter_lines(self, decode_unicode=True):
                yield from self._lines

        class _Sess:
            def post(self, url, json=None, stream=False, timeout=None, allow_redirects=False):
                seen.append(("POST", url, json, allow_redirects))
                return _Resp(500, text="boom") if json["name"] == "bad" else _Resp(200, [json_mod.dumps({"status": "success"})])

            def delete(self, url, json=None, timeout=None, allow_redirects=False):
                seen.append(("DELETE", url, json, allow_redirects))
                return _Resp(200)

        json_mod = json
        prov = OllamaProvider("http://127.0.0.1:11434", session=_Sess())
        with pytest.raises(RuntimeError):
            list(prov.pull("bad"))
        assert list(prov.pull("qwen3:4b")) == [{"status": "success"}]
        assert prov.delete("qwen3:4b") is True
        assert seen[-1] == ("DELETE", "http://127.0.0.1:11434/api/delete", {"name": "qwen3:4b"}, False)


class TestModelsApiV2:
    def _build_app(self, tmp_path, provider_kind="ollama"):
        cfg = AppConfig(
            data_dir=str(tmp_path / "data"),
            main_llm=ProviderConfig(kind=provider_kind, base_url="http://127.0.0.1:11434", model="gemma4:12b"),
            aux_llm=ProviderConfig(kind=provider_kind, base_url="http://127.0.0.1:11434", model="qwen3.5:9b"),
        )
        store = StateStore(tmp_path / "data" / "subforge.db")
        bus = EventBus()
        ctx = AppContext(
            cfg=cfg,
            config_path=tmp_path / "data" / "config.json",
            store=store,
            event_bus=bus,
            scanner=LibraryScanner(cfg, store),
            worker=QueueWorker(cfg, store, bus),
            radarr=RadarrClient(cfg.radarr),
            sonarr=SonarrClient(cfg.sonarr),
            emby=EmbyClient(cfg.emby),
            telegram=TelegramNotifier(cfg.telegram),
        )
        app = Flask(__name__)
        app.register_blueprint(create_api_v2_blueprint(ctx))
        return app, ctx

    def test_hardware_endpoint_and_select_and_delete_guard(self, tmp_path, monkeypatch):
        app, ctx = self._build_app(tmp_path)
        fake_prov = MagicMock()
        fake_prov.health.return_value = {"ok": True, "provider": "ollama", "models": ["gemma4:12b", "qwen3.5:9b", "qwen3:8b"]}
        fake_prov.delete.return_value = True
        monkeypatch.setattr("subforge.api_v2.create_provider", lambda cfg: fake_prov)
        monkeypatch.setattr(
            "subforge.api_v2.detect_hardware",
            lambda **kw: {"gpus": [{"name": "RTX 3060", "vendor": "nvidia", "vram_gb": 12.0, "unified": False}], "effective_vram_gb": 12.0, "ram_gb": 32.0, "tier": "12gb", "disk_free_gb": 100.0},
        )
        client = app.test_client()

        r = client.get("/api/v2/hardware")
        assert r.status_code == 200
        d = r.get_json()
        assert d["hardware"]["tier"] == "12gb"
        assert d["recommended_pair"] == {"main": "gemma4:12b", "aux": "qwen3.5:9b"}
        assert "qwen3:8b" in d["extra_installed"]

        # Cannot delete active model
        assert client.post("/api/v2/models/delete", json={"model": "gemma4:12b"}).status_code == 409
        # Can delete inactive extra model
        r_del = client.post("/api/v2/models/delete", json={"model": "qwen3:8b"})
        assert r_del.status_code == 200
        fake_prov.delete.assert_called_once_with("qwen3:8b")

        # Select model persists to config.json
        r_sel = client.post("/api/v2/models/select", json={"model": "qwen3.5:9b", "role": "main"})
        assert r_sel.status_code == 200
        assert ctx.cfg.main_llm.model == "qwen3.5:9b"
        assert client.post("/api/v2/models/select", json={"model": "bad;name", "role": "main"}).status_code == 400
        ctx.store.close()

    def test_pull_model_streams_progress_and_auto_selects(self, tmp_path, monkeypatch):
        app, ctx = self._build_app(tmp_path)
        fake_prov = MagicMock()
        fake_prov.pull.return_value = iter([
            {"status": "pulling manifest"},
            {"status": "downloading", "completed": 50, "total": 100},
            {"status": "success"},
        ])
        monkeypatch.setattr("subforge.api_v2.create_provider", lambda cfg: fake_prov)
        client = app.test_client()

        assert client.post("/api/v2/models/pull", json={"model": "bad model!"}).status_code == 400
        r = client.post("/api/v2/models/pull", json={"model": "gemma4:e4b", "auto_select": "aux"})
        assert r.status_code == 202

        # Wait briefly for background pull thread
        for _ in range(40):
            pulls = client.get("/api/v2/models/pulls").get_json()["pulls"]
            if pulls.get("gemma4:e4b", {}).get("status") == "done":
                break
            time.sleep(0.05)

        pulls = client.get("/api/v2/models/pulls").get_json()["pulls"]
        assert pulls["gemma4:e4b"]["status"] == "done"
        assert pulls["gemma4:e4b"]["progress"] == 100.0
        assert ctx.cfg.aux_llm.model == "gemma4:e4b"
        ctx.store.close()

    def test_pull_rejects_non_ollama_provider(self, tmp_path):
        app, ctx = self._build_app(tmp_path, provider_kind="openai_compat")
        client = app.test_client()
        assert client.post("/api/v2/models/pull", json={"model": "gemma4:e4b"}).status_code == 400
        ctx.store.close()
