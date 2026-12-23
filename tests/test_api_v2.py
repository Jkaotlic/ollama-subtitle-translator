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


class TestSeriesGroupingAndCatalog:
    def _seed_catalog(self, ctx: AppContext, tmp_path: Path):
        # 2 movies
        ctx.store.upsert_library_item({
            "resolved_path": str(tmp_path / "Films" / "MovieA.mkv"),
            "title": "Movie A",
            "kind": "movie",
            "year": 2024,
            "status": "needs_target",
        })
        ctx.store.upsert_library_item({
            "resolved_path": str(tmp_path / "Films" / "MovieB.mkv"),
            "title": "Movie B",
            "kind": "movie",
            "year": 2023,
            "status": "has_target",
        })

        # Series A: MobLand (S01E01 has_target, S02E01 needs_target, S02E02 needs_target, S02E03 done)
        sk_mobland = "g:/tv-sonarr/serials/mobland"
        for season, ep, ep_title, st in [
            (1, 1, "Pilot", "has_target"),
            (2, 1, "Opening Move", "needs_target"),
            (2, 2, "Second Act", "needs_target"),
            (2, 3, "Finale", "done"),
        ]:
            ctx.store.upsert_library_item({
                "resolved_path": str(tmp_path / f"MobLand_S{season:02d}E{ep:02d}.mkv"),
                "title": f"MobLand · S{season:02d}E{ep:02d}",
                "sort_title": "mobland",
                "year": 2025,
                "kind": "series",
                "series_key": sk_mobland,
                "season": season,
                "episode": ep,
                "episode_title": ep_title,
                "poster_source": "sonarr",
                "poster_id": 35,
                "selected_sub_index": 2,
                "status": st,
            })

        # Series B: Ted Lasso (S04E01 has_target, S04E02 no_source_subs)
        sk_ted = "g:/tv-sonarr/serials/ted lasso"
        for season, ep, ep_title, st in [
            (4, 1, "Back Again", "has_target"),
            (4, 2, "Missing Subs", "no_source_subs"),
        ]:
            ctx.store.upsert_library_item({
                "resolved_path": str(tmp_path / f"TedLasso_S{season:02d}E{ep:02d}.mkv"),
                "title": f"Ted Lasso · S{season:02d}E{ep:02d}",
                "sort_title": "ted lasso",
                "year": 2026,
                "kind": "series",
                "series_key": sk_ted,
                "season": season,
                "episode": ep,
                "episode_title": ep_title,
                "poster_source": "sonarr",
                "poster_id": 33,
                "status": st,
            })
        return sk_mobland, sk_ted

    def test_library_grouped_aggregates_series_and_keeps_movies(self, tmp_path):
        app, ctx = _build_test_app(tmp_path)
        sk_mobland, _ = self._seed_catalog(ctx, tmp_path)
        client = app.test_client()

        # Backwards compatible ungrouped endpoint
        r_flat = client.get("/api/v2/library")
        assert r_flat.status_code == 200
        assert len(r_flat.get_json()["items"]) == 8

        # Grouped catalog
        r_grp = client.get("/api/v2/library?grouped=1")
        assert r_grp.status_code == 200
        data = r_grp.get_json()
        assert data["grouped"] is True
        assert data["counts"] == {"all": 4, "needs": 2, "movies": 2, "series": 2, "done": 2}
        assert len(data["items"]) == 4

        mob = next(x for x in data["items"] if x.get("series_key") == sk_mobland)
        assert mob["entry_type"] == "series"
        assert mob["title"] == "MobLand"
        assert mob["seasons"] == [1, 2]
        assert mob["total_episodes"] == 4
        assert mob["done_count"] == 2
        assert mob["needs_count"] == 2
        assert mob["missing_count"] == 2
        assert mob["translatable_count"] == 2
        assert mob["status"] == "needs_target"
        assert mob["poster_source"] == "sonarr"
        assert mob["poster_id"] == 35
        assert "_search_blob" not in mob

        # Needs filter keeps full counts on MobLand
        r_needs = client.get("/api/v2/library?grouped=1&status=needs")
        assert r_needs.status_code == 200
        needs_items = r_needs.get_json()["items"]
        assert len(needs_items) == 2
        mob_needs = next(x for x in needs_items if x["entry_type"] == "series")
        assert mob_needs["total_episodes"] == 4
        assert mob_needs["done_count"] == 2
        assert mob_needs["missing_count"] == 2

        # Kind filters
        r_series = client.get("/api/v2/library?grouped=1&kind=series")
        assert len(r_series.get_json()["items"]) == 2
        r_movies = client.get("/api/v2/library?grouped=1&kind=movie")
        assert len(r_movies.get_json()["items"]) == 2

        # Done filter matches counts["done"]
        r_done = client.get("/api/v2/library?grouped=1&status=done")
        assert r_done.status_code == 200
        assert len(r_done.get_json()["items"]) == data["counts"]["done"]

        # Search by episode code or show title
        r_q1 = client.get("/api/v2/library?grouped=1&q=S02E01")
        assert [x["title"] for x in r_q1.get_json()["items"]] == ["MobLand"]
        r_q2 = client.get("/api/v2/library?grouped=1&q=mobland")
        assert [x["title"] for x in r_q2.get_json()["items"]] == ["MobLand"]
        ctx.store.close()

    def test_series_detail_endpoint_handles_windows_key_and_seasons(self, tmp_path):
        app, ctx = _build_test_app(tmp_path)
        sk_mobland, _ = self._seed_catalog(ctx, tmp_path)
        ctx.store.set_glossary(sk_mobland, {"Harrigan": "Харриган"}, source="user")
        client = app.test_client()

        assert client.get("/api/v2/series").status_code == 400
        assert client.get("/api/v2/series?key=nonexistent").status_code == 404

        r = client.get("/api/v2/series", query_string={"key": sk_mobland})
        assert r.status_code == 200
        payload = r.get_json()
        assert payload["series"]["title"] == "MobLand"
        assert payload["series"]["total_episodes"] == 4
        assert payload["glossary"] == {"Harrigan": "Харриган"}
        assert [s["season"] for s in payload["seasons"]] == [1, 2]

        s2 = payload["seasons"][1]
        assert s2["total"] == 3
        assert s2["done"] == 1
        assert s2["missing"] == 2
        assert s2["translatable"] == 2
        assert [e["episode"] for e in s2["episodes"]] == [1, 2, 3]
        assert len(payload["episodes"]) == 4
        ctx.store.close()

    def test_series_translate_missing_enqueues_in_order_and_respects_season(self, tmp_path):
        app, ctx = _build_test_app(tmp_path)
        sk_mobland, _ = self._seed_catalog(ctx, tmp_path)
        client = app.test_client()

        assert client.post("/api/v2/series/translate-missing", json={}).status_code == 400
        assert client.post("/api/v2/series/translate-missing", json={"series_key": "nope"}).status_code == 404
        assert client.post(
            "/api/v2/series/translate-missing",
            json={"series_key": sk_mobland, "season": "abc"},
        ).status_code == 400
        assert client.post(
            "/api/v2/series/translate-missing",
            json={"series_key": sk_mobland, "season": True},
        ).status_code == 400

        r1 = client.post(
            "/api/v2/series/translate-missing",
            json={"series_key": sk_mobland, "season": 2},
        )
        assert r1.status_code == 202
        body1 = r1.get_json()
        assert body1["enqueued"] == 2
        assert body1["skipped"] == 0
        assert len(body1["job_ids"]) == 2
        ctx.worker.wake.assert_called_once()

        # Verify order (S02E01 before S02E02)
        jobs = [ctx.store.get_job(jid) for jid in body1["job_ids"]]
        assert "S02E01" in jobs[0]["source_path"]
        assert "S02E02" in jobs[1]["source_path"]

        # Calling again while jobs are active skips both
        r2 = client.post(
            "/api/v2/series/translate-missing",
            json={"series_key": sk_mobland, "season": 2},
        )
        assert r2.status_code == 200
        body2 = r2.get_json()
        assert body2["enqueued"] == 0
        assert body2["skipped"] == 2
        ctx.store.close()

    def test_glossary_query_endpoint_with_windows_series_key(self, tmp_path):
        app, ctx = _build_test_app(tmp_path)
        sk_mobland, _ = self._seed_catalog(ctx, tmp_path)
        client = app.test_client()

        assert client.get("/api/v2/glossary").status_code == 400
        assert client.put("/api/v2/glossary", json={"terms": {"a": "b"}}).status_code == 400
        assert client.put("/api/v2/glossary", json={"series_key": sk_mobland, "terms": []}).status_code == 400

        r_put = client.put(
            "/api/v2/glossary",
            json={"series_key": sk_mobland, "terms": {"Harrigan": "Харриган"}},
        )
        assert r_put.status_code == 200
        assert r_put.get_json()["terms"] == {"Harrigan": "Харриган"}

        r_get = client.get("/api/v2/glossary", query_string={"key": sk_mobland})
        assert r_get.status_code == 200
        assert r_get.get_json()["terms"] == {"Harrigan": "Харриган"}
        ctx.store.close()
