"""Tests for subforge.api_v2 blueprint (webhooks, auth, SSE headers, poster proxy, settings)."""

from pathlib import Path
from unittest.mock import MagicMock
from flask import Flask
import pytest

from subforge.api_v2 import AppContext, create_api_v2_blueprint
from subforge.config import AppConfig, IntegrationConfig, MediaRoot, TelegramConfig
from subforge.db import StateStore
from subforge.queue_worker import EventBus


def _build_test_app(tmp_path: Path, admin_token: str = ""):
    movies = tmp_path / "Films"
    movies.mkdir(exist_ok=True)
    cfg = AppConfig(
        data_dir=str(tmp_path / "data"),
        media_roots=[MediaRoot(path=str(movies), kind="movies")],
        webhook_token="wh-secret-token",
        admin_token=admin_token,
        radarr=IntegrationConfig(enabled=True, url="http://127.0.0.1:7878", api_key="radarr-key"),
        telegram=TelegramConfig(enabled=True, bot_token="tg-secret", chat_id="12345"),
    )
    store = StateStore(tmp_path / "data" / "subforge.db")
    bus = EventBus()
    scanner = MagicMock()
    worker = MagicMock()
    worker.is_alive = True
    radarr = MagicMock()
    radarr.fetch_poster_bytes.return_value = (b"\xff\xd8\xff\xe0", "image/jpeg")
    ctx = AppContext(
        cfg=cfg,
        config_path=tmp_path / "config.json",
        store=store,
        event_bus=bus,
        scanner=scanner,
        worker=worker,
        radarr=radarr,
        sonarr=MagicMock(),
        emby=MagicMock(),
        telegram=MagicMock(),
    )
    app = Flask(__name__)
    app.register_blueprint(create_api_v2_blueprint(ctx))
    return app, ctx


class TestWebhooksAndAuth:
    def test_webhook_rejects_bad_token_and_accepts_test(self, tmp_path):
        app, ctx = _build_test_app(tmp_path)
        client = app.test_client()

        assert client.post("/api/webhook/arr", json={"eventType": "Test"}).status_code == 401
        r_bad = client.post(
            "/api/webhook/arr",
            headers={"X-Webhook-Token": "wrong"},
            json={"eventType": "Test"},
        )
        assert r_bad.status_code == 401

        r_ok = client.post(
            "/api/webhook/arr",
            headers={"X-Webhook-Token": "wh-secret-token"},
            json={"eventType": "Test"},
        )
        assert r_ok.status_code == 200
        ctx.store.close()

    def test_sonarr_upgrade_webhook_triggers_upgrade_scan(self, tmp_path):
        app, ctx = _build_test_app(tmp_path)
        ctx.scanner.scan_single_file.return_value = {
            "item_id": 7, "status": "queued", "decision": "needs_target", "enqueued": True, "job_id": 99
        }
        client = app.test_client()
        r = client.post(
            "/api/webhook/arr",
            headers={"X-Webhook-Token": "wh-secret-token"},
            json={
                "eventType": "Upgrade",
                "series": {"id": 42, "title": "Severance"},
                "episodeFile": {"path": "/media/Serials/Severance/S02E09.mkv"},
                "episodes": [{"seasonNumber": 2, "episodeNumber": 9, "title": "The After Hours"}],
            },
        )
        assert r.status_code == 202
        assert r.get_json()["job_id"] == 99
        call_kw = ctx.scanner.scan_single_file.call_args.kwargs
        assert call_kw["is_upgrade"] is True
        assert call_kw["trigger"] == "webhook"
        ctx.worker.wake.assert_called_once()
        ctx.store.close()

    def test_download_event_with_is_upgrade_true_triggers_upgrade(self, tmp_path):
        app, ctx = _build_test_app(tmp_path)
        ctx.scanner.scan_single_file.return_value = {
            "item_id": 8, "status": "queued", "decision": "needs_target", "enqueued": True, "job_id": 100
        }
        client = app.test_client()
        r = client.post(
            "/api/webhook/arr",
            headers={"X-Webhook-Token": "wh-secret-token"},
            json={
                "eventType": "Download",
                "isUpgrade": True,
                "movie": {"id": 12, "title": "Dune", "year": 2024},
                "movieFile": {"path": "/media/Films/Dune/Dune.mkv"},
            },
        )
        assert r.status_code == 202
        assert ctx.scanner.scan_single_file.call_args.kwargs["is_upgrade"] is True
        ctx.store.close()

    def test_admin_token_protects_api_but_keeps_health_open(self, tmp_path):
        app, ctx = _build_test_app(tmp_path, admin_token="adm-123")
        client = app.test_client()

        assert client.get("/api/v2/health").status_code == 200
        assert client.get("/api/v2/library").status_code == 401
        r_ok = client.get("/api/v2/library", headers={"Authorization": "Bearer adm-123"})
        assert r_ok.status_code == 200
        ctx.store.close()


class TestSettingsPosterAndSSE:
    def test_settings_never_leak_secrets_and_reject_metadata_url(self, tmp_path):
        app, ctx = _build_test_app(tmp_path)
        client = app.test_client()

        r = client.get("/api/v2/settings")
        assert r.status_code == 200
        body = r.get_data(as_text=True)
        assert "radarr-key" not in body
        assert "tg-secret" not in body
        assert "wh-secret-token" not in body

        r_bad = client.put(
            "/api/v2/settings",
            json={"radarr": {"enabled": True, "url": "http://169.254.169.254/latest/meta-data/"}},
        )
        assert r_bad.status_code == 400
        ctx.store.close()

    def test_poster_proxy_does_not_leak_api_key(self, tmp_path):
        app, ctx = _build_test_app(tmp_path)
        client = app.test_client()

        r = client.get("/api/v2/poster/radarr/1")
        assert r.status_code == 200
        assert r.data == b"\xff\xd8\xff\xe0"
        assert "X-Api-Key" not in r.headers
        assert "radarr-key" not in str(dict(r.headers))
        ctx.store.close()

    def test_sse_endpoint_sets_proxy_safe_headers(self, tmp_path):
        app, ctx = _build_test_app(tmp_path)
        client = app.test_client()

        r = client.get("/api/v2/events?once=1")
        assert r.status_code == 200
        assert "no-cache" in r.headers.get("Cache-Control", "")
        assert r.headers.get("X-Accel-Buffering") == "no"
        ctx.store.close()

    def test_invalid_query_and_settings_atomic_rollback(self, tmp_path):
        app, ctx = _build_test_app(tmp_path)
        client = app.test_client()

        assert client.get("/api/v2/jobs?limit=abc").status_code == 400
        ctx.store.upsert_library_item(
            {"resolved_path": str(tmp_path / "Films" / "Z.mkv"), "title": "Z", "kind": "movie", "status": "needs_target"}
        )
        item_id = ctx.store.list_library_items()[0]["id"]
        assert client.post(f"/api/v2/library/{item_id}/translate", json={"priority": "high"}).status_code == 400

        orig_lang = ctx.cfg.source_lang
        r_bad = client.put(
            "/api/v2/settings",
            json={"source_lang": "fr", "main_llm": {"num_ctx": "not-an-int"}},
        )
        assert r_bad.status_code == 400
        assert ctx.cfg.source_lang == orig_lang  # no partial mutation!

        ctx.radarr.fetch_poster_bytes.return_value = (b"<html>oops</html>", "text/html")
        assert client.get("/api/v2/poster/radarr/99").status_code == 502
        ctx.store.close()

    def test_settings_updates_quality_options_and_rejects_invalid_style(self, tmp_path):
        app, ctx = _build_test_app(tmp_path)
        client = app.test_client()

        r_ok = client.put(
            "/api/v2/settings",
            json={
                "use_context_analysis": False,
                "use_polish_pass": True,
                "translation_style": "uncensored",
            },
        )
        assert r_ok.status_code == 200
        s = r_ok.get_json()["settings"]
        assert s["use_context_analysis"] is False
        assert s["use_polish_pass"] is True
        assert s["translation_style"] == "uncensored"

        r_bad = client.put("/api/v2/settings", json={"translation_style": "pirate"})
        assert r_bad.status_code == 400
        assert ctx.cfg.translation_style == "uncensored"
        ctx.store.close()
