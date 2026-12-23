"""Tests for subforge.config (SSRF/path guards, masking, persistence) and subforge.db."""

from pathlib import Path
import pytest

from subforge.config import (
    AppConfig,
    IntegrationConfig,
    MediaRoot,
    ProviderConfig,
    TelegramConfig,
    load_config,
    mask_secrets,
    save_config,
    validate_integration_url,
    validate_path_in_roots,
)
from subforge.db import StateStore


class TestValidateIntegrationUrl:
    def test_allows_loopback_and_rfc1918(self):
        assert validate_integration_url("http://127.0.0.1:11434") == "http://127.0.0.1:11434"
        assert validate_integration_url("http://10.0.0.20:8096/") == "http://10.0.0.20:8096"
        assert validate_integration_url("https://localhost:8443/api") == "https://localhost:8443/api"
        assert validate_integration_url("http://10.0.0.5:7878") == "http://10.0.0.5:7878"

    @pytest.mark.parametrize(
        "bad_url",
        [
            "",
            "file:///etc/passwd",
            "ftp://127.0.0.1/file",
            "javascript:alert(1)",
            "http://169.254.169.254/latest/meta-data/",
            "http://169.254.0.10/status",
            "http://metadata.google.internal/computeMetadata/v1/",
            "http://METADATA.GOOGLE.INTERNAL/",
            "http://metadata.google.internal./",
            "http://[::ffff:169.254.169.254]/",
            "http://2852039166/",
            "http://0xA9FEA9FE/",
            f"http://{'.'.join(('100', '100', '100', '200'))}/latest/meta-data/",
            "http://[fd00:ec2::254]/",
        ],
    )
    def test_rejects_bad_schemes_and_metadata_ips(self, bad_url):
        with pytest.raises(ValueError):
            validate_integration_url(bad_url)


class TestValidatePathInRoots:
    def test_accepts_posix_path_inside_root(self, tmp_path):
        root = tmp_path / "Films"
        root.mkdir()
        movie = root / "Dune.mkv"
        movie.write_bytes(b"")
        resolved = validate_path_in_roots(str(movie), [str(root)])
        assert resolved == movie.resolve()

    def test_rejects_parent_traversal_and_outside_root(self, tmp_path):
        root = tmp_path / "Films"
        other = tmp_path / "Secrets"
        root.mkdir()
        other.mkdir()
        secret = other / "key.txt"
        secret.write_text("secret", encoding="utf-8")

        with pytest.raises(ValueError):
            validate_path_in_roots(str(root / ".." / "Secrets" / "key.txt"), [str(root)])
        with pytest.raises(ValueError):
            validate_path_in_roots(str(secret), [str(root)])

    def test_windows_drive_case_and_traversal(self):
        # Review Focus #1: Windows drive-letter/case/traversal handling even on POSIX CI
        roots = [r"D:\Media\Movies"]
        ok = validate_path_in_roots(r"d:\media\movies\Dune.2024\Dune.mkv", roots)
        assert "dune.mkv" in str(ok).lower()

        with pytest.raises(ValueError):
            validate_path_in_roots(r"D:\Media\Movies\..\..\Windows\win.ini", roots)

        with pytest.raises(ValueError):
            validate_path_in_roots(r"C:\Windows\System32\cmd.exe", roots)


class TestConfigPersistenceAndMasking:
    def test_round_trip_and_mask_secrets(self, tmp_path):
        cfg_path = tmp_path / "config.json"
        cfg = AppConfig(
            data_dir=str(tmp_path / "data"),
            media_roots=[
                MediaRoot(path=str(tmp_path / "movies"), kind="movies"),
                MediaRoot(path=str(tmp_path / "series"), kind="series"),
            ],
            allowed_roots=[str(tmp_path / "movies"), str(tmp_path / "series")],
            webhook_token="super-webhook-secret",
            admin_token="admin-secret-123",
            main_llm=ProviderConfig(
                kind="openai_compat",
                base_url="http://127.0.0.1:8080",
                model="seed-x-7b",
                api_key="llm-key-xyz",
                num_ctx=8192,
            ),
            aux_llm=ProviderConfig(
                kind="ollama",
                base_url="http://127.0.0.1:11434",
                model="qwen3.5:9b",
                num_ctx=8192,
            ),
            radarr=IntegrationConfig(enabled=True, url="http://127.0.0.1:7878", api_key="radarr-secret"),
            sonarr=IntegrationConfig(enabled=True, url="http://127.0.0.1:8989", api_key="sonarr-secret"),
            emby=IntegrationConfig(enabled=True, url="http://127.0.0.1:8096", api_key="emby-secret"),
            telegram=TelegramConfig(
                enabled=True,
                bot_token="123456:ABCDEF-secret",
                chat_id="99999",
                public_url="https://subforge.example.test",
            ),
        )
        save_config(cfg, cfg_path)
        loaded = load_config(cfg_path)

        assert loaded.main_llm.kind == "openai_compat"
        assert loaded.main_llm.api_key == "llm-key-xyz"
        assert loaded.radarr.api_key == "radarr-secret"
        assert loaded.telegram.bot_token == "123456:ABCDEF-secret"
        assert loaded.auto_translate_new_only is True
        assert loaded.skip_if_target_audio is False
        assert loaded.max_concurrent_jobs == 1
        assert loaded.unload_between_stages is True

        masked = mask_secrets(loaded)
        serialized = str(masked)
        assert "radarr-secret" not in serialized
        assert "sonarr-secret" not in serialized
        assert "emby-secret" not in serialized
        assert "123456:ABCDEF-secret" not in serialized
        assert "llm-key-xyz" not in serialized
        assert "admin-secret-123" not in serialized
        assert masked["radarr"]["api_key_configured"] is True
        assert masked["telegram"]["bot_token_configured"] is True
        assert masked["main_llm"]["api_key_configured"] is True
        assert masked["admin_token_configured"] is True

    def test_load_config_respects_subforge_data_dir_env(self, tmp_path, monkeypatch):
        custom_dir = tmp_path / "custom_data"
        monkeypatch.setenv("SUBFORGE_DATA_DIR", str(custom_dir))
        loaded = load_config(custom_dir / "missing_config.json")
        assert loaded.data_dir == str(custom_dir)

    def test_quality_settings_round_trip_and_invalid_style_defaults(self, tmp_path):
        import json

        cfg_path = tmp_path / "config.json"
        cfg = AppConfig(
            data_dir=str(tmp_path / "data"),
            use_context_analysis=False,
            use_polish_pass=False,
            translation_style="uncensored",
        )
        save_config(cfg, cfg_path)
        loaded = load_config(cfg_path)
        assert loaded.use_context_analysis is False
        assert loaded.use_polish_pass is False
        assert loaded.translation_style == "uncensored"

        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        raw["translation_style"] = "invalid-style"
        cfg_path.write_text(json.dumps(raw), encoding="utf-8")
        assert load_config(cfg_path).translation_style == "natural"


class TestStateStore:
    def test_glossary_merge_preserves_user_terms(self, tmp_path):
        store = StateStore(tmp_path / "subforge.db")
        try:
            key = "series/severance"
            store.set_glossary(key, {"Lumon": "Люмон", "MDR": "ОМО"}, source="user")
            added = store.merge_auto_glossary(
                key, {"Lumon": "ЛУМОН_АВТО", "Innie": "Интро", "Outie": "Экстра"}
            )
            assert added == 2
            g = store.get_glossary(key)
            assert g["Lumon"] == "Люмон"  # user value preserved
            assert g["MDR"] == "ОМО"
            assert g["Innie"] == "Интро"
            assert g["Outie"] == "Экстра"
            # Case-insensitive duplicate auto term must not be added
            assert store.merge_auto_glossary(key, {"lumon": "лумон_дубль"}) == 0
        finally:
            store.close()

    def test_series_alias_resolution(self, tmp_path):
        store = StateStore(tmp_path / "subforge.db")
        try:
            store.register_series_alias("sonarr:42", "series/severance")
            assert store.resolve_series_key("sonarr:42") == "series/severance"
            assert store.resolve_series_key("series/other") == "series/other"
        finally:
            store.close()

    def test_reset_interrupted_jobs_and_priority_claim(self, tmp_path):
        store = StateStore(tmp_path / "subforge.db")
        try:
            item_id = store.upsert_library_item(
                {
                    "resolved_path": "/media/Movies/Dune.mkv",
                    "title": "Dune",
                    "kind": "movie",
                    "status": "needs_target",
                    "size_bytes": 1000,
                    "mtime_ns": 12345,
                }
            )
            j_low = store.enqueue_job(item_id, "/media/Movies/Dune.mkv", "scan", priority=0)
            j_high = store.enqueue_job(item_id, "/media/Movies/Dune.mkv", "manual", priority=10)
            j_done = store.enqueue_job(item_id, "/media/Movies/Dune.mkv", "manual", priority=0)
            store.update_job(j_done, status="done")

            claimed = store.claim_next_job()
            assert claimed is not None and claimed["id"] == j_high
            assert claimed["status"] == "running"

            reset = store.reset_interrupted_jobs()
            assert reset == 1
            assert store.get_job(j_high)["status"] == "queued"
            assert store.get_job(j_low)["status"] == "queued"
            assert store.get_job(j_done)["status"] == "done"

            store.append_job_log(j_high, "extract", "Started extraction")
            logs = store.get_job_logs(j_high)
            assert len(logs) == 1
            assert logs[0]["stage"] == "extract"
            assert logs[0]["message"] == "Started extraction"
        finally:
            store.close()

    def test_cancel_job_only_cancels_active_or_queued(self, tmp_path):
        store = StateStore(tmp_path / "subforge.db")
        try:
            item_id = store.upsert_library_item(
                {
                    "resolved_path": "/media/Movies/A.mkv",
                    "title": "A",
                    "kind": "movie",
                    "status": "queued",
                    "size_bytes": 1,
                    "mtime_ns": 1,
                }
            )
            j1 = store.enqueue_job(item_id, "/media/Movies/A.mkv", "manual")
            assert store.cancel_job(j1) is True
            assert store.get_job(j1)["status"] == "cancelled"
            assert store.cancel_job(j1) is False
        finally:
            store.close()
