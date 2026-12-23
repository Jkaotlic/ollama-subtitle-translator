"""Flask Blueprint for SubForge API v2: webhooks, library, jobs, SSE, poster proxy, settings."""

from __future__ import annotations

import copy
import hmac
import json
import logging
import queue
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from flask import Blueprint, Response, jsonify, request, stream_with_context

from subforge.config import (
    AppConfig,
    IntegrationConfig,
    MediaRoot,
    ProviderConfig,
    TelegramConfig,
    mask_secrets,
    save_config,
    validate_integration_url,
)
from subforge.db import StateStore
from subforge.integrations import EmbyClient, RadarrClient, SonarrClient, TelegramNotifier, map_path
from subforge.library import LibraryScanner
from subforge.providers import MODEL_PRESETS, create_provider
from subforge.queue_worker import EventBus, QueueWorker

logger = logging.getLogger("subforge.api_v2")


@dataclass
class AppContext:
    cfg: AppConfig
    config_path: Path
    store: StateStore
    event_bus: EventBus
    scanner: LibraryScanner
    worker: QueueWorker
    radarr: RadarrClient
    sonarr: SonarrClient
    emby: EmbyClient
    telegram: TelegramNotifier
    _poster_cache: dict[str, tuple[bytes, str, float]] | None = None
    _lock: threading.RLock | None = None

    def __post_init__(self) -> None:
        if self._poster_cache is None:
            self._poster_cache = {}
        if self._lock is None:
            self._lock = threading.RLock()

    def reload_clients(self) -> None:
        self.radarr = RadarrClient(self.cfg.radarr)
        self.sonarr = SonarrClient(self.cfg.sonarr)
        self.emby = EmbyClient(self.cfg.emby)
        self.telegram = TelegramNotifier(self.cfg.telegram)
        self.scanner.cfg = self.cfg
        self.scanner.radarr = self.radarr
        self.scanner.sonarr = self.sonarr
        self.worker.cfg = self.cfg
        self.worker.emby = self.emby
        self.worker.telegram = self.telegram
        self.worker.radarr = self.radarr
        self.worker.sonarr = self.sonarr


def _check_webhook_token(ctx: AppContext) -> bool:
    expected = ctx.cfg.webhook_token or ""
    if not expected:
        return False
    provided = request.headers.get("X-Webhook-Token") or request.args.get("token") or ""
    return hmac.compare_digest(str(provided), str(expected))


def _check_admin_token(ctx: AppContext) -> bool:
    expected = ctx.cfg.admin_token or ""
    if not expected:
        return True
    auth = request.headers.get("Authorization", "")
    provided = ""
    if auth.lower().startswith("bearer "):
        provided = auth[7:].strip()
    if not provided:
        provided = request.headers.get("X-Admin-Token") or request.args.get("token") or ""
    return hmac.compare_digest(str(provided), str(expected))


def create_api_v2_blueprint(ctx: AppContext) -> Blueprint:
    bp = Blueprint("api_v2", __name__)

    @bp.before_request
    def _auth_guard():
        # Health and webhook manage their own auth rules
        if request.endpoint in ("api_v2.health", "api_v2.webhook_arr"):
            return None
        if not _check_admin_token(ctx):
            return jsonify({"error": "unauthorized"}), 401
        return None

    @bp.route("/api/v2/health", methods=["GET"])
    def health():
        queued = len(ctx.store.list_jobs(status="queued", limit=100))
        running = len(ctx.store.list_jobs(status="running", limit=10))
        return jsonify({
            "ok": True,
            "worker_alive": bool(ctx.worker.is_alive),
            "queued_jobs": queued,
            "running_jobs": running,
            "main_model": ctx.cfg.main_llm.model,
            "main_provider": ctx.cfg.main_llm.kind,
        })

    @bp.route("/api/webhook/arr", methods=["POST"])
    def webhook_arr():
        if not _check_webhook_token(ctx):
            return jsonify({"error": "invalid webhook token"}), 401
        payload = request.get_json(silent=True) or {}
        event_type = str(payload.get("eventType", "")).strip()
        if event_type == "Test":
            return jsonify({"ok": True, "event": "Test"})
        if event_type not in ("Download", "Upgrade"):
            return jsonify({"ok": True, "ignored": event_type})

        is_upgrade = (event_type == "Upgrade") or bool(payload.get("isUpgrade"))
        file_path = ""
        meta: dict[str, Any] = {}

        try:
            if "movieFile" in payload and isinstance(payload["movieFile"], dict):
                movie = payload.get("movie") or {}
                raw_path = payload["movieFile"].get("path", "")
                file_path = map_path(raw_path, ctx.cfg.radarr.remote_root, ctx.cfg.radarr.local_root)
                meta = {
                    "source_app": "radarr",
                    "media_id": movie.get("id"),
                    "poster_source": "radarr",
                    "poster_id": movie.get("id"),
                    "title": movie.get("title"),
                    "year": movie.get("year"),
                }
            elif "episodeFile" in payload and isinstance(payload["episodeFile"], dict):
                series = payload.get("series") or {}
                episodes = payload.get("episodes") or []
                ep0 = episodes[0] if episodes and isinstance(episodes[0], dict) else {}
                raw_path = payload["episodeFile"].get("path", "")
                file_path = map_path(raw_path, ctx.cfg.sonarr.remote_root, ctx.cfg.sonarr.local_root)
                meta = {
                    "source_app": "sonarr",
                    "series_id": series.get("id"),
                    "poster_source": "sonarr",
                    "poster_id": series.get("id"),
                    "title": series.get("title"),
                    "year": series.get("year"),
                    "season": ep0.get("seasonNumber"),
                    "episode": ep0.get("episodeNumber"),
                    "episode_title": ep0.get("title", ""),
                }

            if not file_path:
                return jsonify({"ok": False, "error": "missing file path in webhook payload"}), 400

            res = ctx.scanner.scan_single_file(
                file_path,
                trigger="webhook",
                is_upgrade=is_upgrade,
                metadata=meta,
                allow_enqueue=True,
            )
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        except FileNotFoundError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 404
        except Exception as exc:
            logger.exception("Webhook handling failed: %s", exc)
            return jsonify({"ok": False, "error": str(exc)}), 500

        if res.get("enqueued"):
            ctx.worker.wake()
            return jsonify({"ok": True, **res}), 202
        return jsonify({"ok": True, **res}), 200

    @bp.route("/api/v2/library", methods=["GET"])
    def list_library():
        status = request.args.get("status") or None
        kind = request.args.get("kind") or None
        q = request.args.get("q") or ""
        items = ctx.store.list_library_items(status=status, kind=kind, search=q)
        counts = {
            "all": len(ctx.store.list_library_items()),
            "needs": len(ctx.store.list_library_items(status="needs")),
            "done": len(ctx.store.list_library_items(status="done")),
        }
        return jsonify({"items": items, "counts": counts})

    @bp.route("/api/v2/library/<int:item_id>", methods=["GET"])
    def get_library_item(item_id: int):
        item = ctx.store.get_library_item(item_id)
        if item is None:
            return jsonify({"error": "not found"}), 404
        glossary = ctx.store.get_glossary(item["series_key"]) if item.get("series_key") else {}
        episodes = []
        if item.get("series_key"):
            all_series = [
                x for x in ctx.store.list_library_items(kind="series")
                if x.get("series_key") == item["series_key"]
            ]
            episodes = sorted(all_series, key=lambda x: (x.get("season") or 0, x.get("episode") or 0))
        return jsonify({"item": item, "glossary": glossary, "episodes": episodes})

    @bp.route("/api/v2/library/scan", methods=["POST"])
    def trigger_scan():
        try:
            stats = ctx.scanner.scan_all()
            if stats.get("enqueued", 0) > 0:
                ctx.worker.wake()
            return jsonify({"ok": True, **stats})
        except Exception as exc:
            logger.exception("Library scan failed: %s", exc)
            return jsonify({"ok": False, "error": str(exc)}), 500

    @bp.route("/api/v2/library/<int:item_id>/translate", methods=["POST"])
    def translate_item(item_id: int):
        item = ctx.store.get_library_item(item_id)
        if item is None:
            return jsonify({"error": "not found"}), 404
        body = request.get_json(silent=True) or {}
        force = bool(body.get("force", item["status"] in ("done", "needs_review", "failed")))
        try:
            priority = int(body.get("priority", 10))
        except (ValueError, TypeError):
            return jsonify({"error": "invalid priority"}), 400
        sub_index = body.get("sub_index")
        if sub_index is not None:
            if isinstance(sub_index, bool) or not isinstance(sub_index, int) or sub_index < 0:
                return jsonify({"error": "invalid sub_index"}), 400

        job_id = ctx.store.enqueue_job(
            item_id=item_id,
            source_path=item["resolved_path"],
            trigger="manual",
            priority=priority,
            force=force,
            skip_tm_read=force,
            sub_index=sub_index,
        )
        ctx.worker.wake()
        return jsonify({"ok": True, "job_id": job_id, "item_id": item_id}), 202

    @bp.route("/api/v2/library/<int:item_id>/accept-draft", methods=["POST"])
    def accept_draft(item_id: int):
        try:
            out_path = ctx.worker.accept_draft(item_id)
            return jsonify({"ok": True, "output_path": str(out_path)})
        except FileNotFoundError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 404
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500

    @bp.route("/api/v2/glossary/<path:series_key>", methods=["GET", "PUT"])
    def series_glossary(series_key: str):
        if request.method == "GET":
            return jsonify({"series_key": series_key, "terms": ctx.store.get_glossary(series_key)})
        body = request.get_json(silent=True) or {}
        terms = body.get("terms")
        if not isinstance(terms, dict):
            return jsonify({"error": "terms must be an object"}), 400
        ctx.store.set_glossary(series_key, terms, source="user")
        return jsonify({"ok": True, "terms": ctx.store.get_glossary(series_key)})

    @bp.route("/api/v2/jobs", methods=["GET"])
    def list_jobs():
        status = request.args.get("status") or None
        try:
            limit = min(200, max(1, int(request.args.get("limit", 50))))
        except (ValueError, TypeError):
            return jsonify({"error": "invalid limit"}), 400
        return jsonify({"jobs": ctx.store.list_jobs(status=status, limit=limit)})

    @bp.route("/api/v2/jobs/<int:job_id>", methods=["GET"])
    def get_job(job_id: int):
        job = ctx.store.get_job(job_id)
        if job is None:
            return jsonify({"error": "not found"}), 404
        return jsonify({"job": job, "logs": ctx.store.get_job_logs(job_id)})

    @bp.route("/api/v2/jobs/<int:job_id>/cancel", methods=["POST"])
    def cancel_job(job_id: int):
        ok = ctx.store.cancel_job(job_id)
        if ok:
            ctx.worker.request_cancel(job_id)
            return jsonify({"ok": True})
        return jsonify({"ok": False, "error": "job not cancellable"}), 409

    @bp.route("/api/v2/jobs/<int:job_id>/retry", methods=["POST"])
    def retry_job(job_id: int):
        old = ctx.store.get_job(job_id)
        if old is None:
            return jsonify({"error": "not found"}), 404
        new_id = ctx.store.enqueue_job(
            item_id=int(old["item_id"]),
            source_path=old["source_path"],
            trigger="manual",
            priority=10,
            force=bool(old.get("force")),
            skip_tm_read=True,
            sub_index=old.get("sub_index"),
        )
        ctx.worker.wake()
        return jsonify({"ok": True, "job_id": new_id}), 202

    @bp.route("/api/v2/events", methods=["GET"])
    def stream_events():
        once = request.args.get("once") == "1"

        def _gen():
            recent = ctx.event_bus.recent(limit=10)
            yield f"data: {json.dumps({'type': 'snapshot', 'recent': recent}, ensure_ascii=False)}\n\n"
            if once:
                return
            sub = ctx.event_bus.subscribe()
            try:
                while True:
                    try:
                        ev = sub.get(timeout=15)
                        yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
                    except queue.Empty:
                        yield ": keepalive\n\n"
            finally:
                ctx.event_bus.unsubscribe(sub)

        return Response(
            stream_with_context(_gen()),
            mimetype="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )

    @bp.route("/api/v2/poster/<source>/<int:media_id>", methods=["GET"])
    def proxy_poster(source: str, media_id: int):
        if source not in ("radarr", "sonarr"):
            return jsonify({"error": "unsupported poster source"}), 400
        cache_key = f"{source}:{media_id}"
        now = time.time()
        with ctx._lock:
            cached = ctx._poster_cache.get(cache_key)
            if cached and (now - cached[2]) < 3600:
                return Response(cached[0], mimetype=cached[1], headers={"Cache-Control": "public, max-age=3600"})
        client = ctx.radarr if source == "radarr" else ctx.sonarr
        res = client.fetch_poster_bytes(media_id)
        if res is None:
            return ("", 404)
        data, ctype = res
        if not str(ctype or "").lower().startswith("image/"):
            return jsonify({"error": "upstream poster is not an image"}), 502
        with ctx._lock:
            if len(ctx._poster_cache) > 512:
                ctx._poster_cache.clear()
            ctx._poster_cache[cache_key] = (data, ctype, now)
        return Response(
            data,
            mimetype=ctype,
            headers={"Cache-Control": "public, max-age=3600", "X-Content-Type-Options": "nosniff"},
        )

    @bp.route("/api/v2/models", methods=["GET"])
    def list_models():
        installed_main: list[str] = []
        health: dict[str, Any] = {"ok": False}
        try:
            prov = create_provider(ctx.cfg.main_llm)
            health = prov.health()
            installed_main = health.get("models", []) if health.get("ok") else []
        except Exception as exc:
            health = {"ok": False, "error": str(exc)}
        return jsonify({
            "presets": MODEL_PRESETS,
            "installed": installed_main,
            "health": health,
            "main_model": ctx.cfg.main_llm.model,
            "aux_model": ctx.cfg.aux_llm.model,
        })

    @bp.route("/api/v2/settings", methods=["GET", "PUT"])
    def settings():
        if request.method == "GET":
            return jsonify({"settings": mask_secrets(ctx.cfg)})

        body = request.get_json(silent=True) or {}
        if not isinstance(body, dict):
            return jsonify({"error": "invalid payload"}), 400
        try:
            # Mutate a deep copy so partial validation failures never corrupt live ctx.cfg
            new_cfg = copy.deepcopy(ctx.cfg)

            # Validate URLs first
            for key in ("main_llm", "aux_llm"):
                if key in body and isinstance(body[key], dict):
                    url = body[key].get("base_url")
                    if url:
                        validate_integration_url(url)
            for key in ("radarr", "sonarr", "emby"):
                if key in body and isinstance(body[key], dict):
                    url = body[key].get("url")
                    if url:
                        validate_integration_url(url)

            # Merge & coerce simple fields
            for field_name in ("source_lang", "target_lang"):
                if field_name in body:
                    setattr(new_cfg, field_name, str(body[field_name]).strip().lower())
            for field_name in (
                "auto_translate_new_only", "skip_if_target_audio", "unload_between_stages",
                "use_tm", "use_auto_glossary", "use_context_analysis", "use_polish_pass",
                "use_llm_judge", "use_back_translation",
            ):
                if field_name in body:
                    setattr(new_cfg, field_name, bool(body[field_name]))
            if "translation_style" in body:
                style = str(body["translation_style"]).strip().lower()
                if style not in ("natural", "uncensored", "neutral"):
                    raise ValueError(f"Unsupported translation_style: {style!r}")
                new_cfg.translation_style = style
            if "scan_interval_minutes" in body:
                new_cfg.scan_interval_minutes = max(1, int(body["scan_interval_minutes"]))
            if "max_cps" in body:
                new_cfg.max_cps = max(10.0, float(body["max_cps"]))
            if "ui_lang" in body:
                new_cfg.ui_lang = "en" if str(body["ui_lang"]).lower() == "en" else "ru"

            if isinstance(body.get("media_roots"), list):
                new_cfg.media_roots = [
                    MediaRoot(path=str(r["path"]).strip(), kind=("series" if r.get("kind") == "series" else "movies"))
                    for r in body["media_roots"]
                    if isinstance(r, dict) and r.get("path")
                ]

            if body.get("webhook_token"):
                new_cfg.webhook_token = str(body["webhook_token"]).strip()
            if body.get("admin_token"):
                new_cfg.admin_token = str(body["admin_token"]).strip()

            for key in ("main_llm", "aux_llm"):
                sec = body.get(key)
                if isinstance(sec, dict):
                    cur: ProviderConfig = getattr(new_cfg, key)
                    if sec.get("kind") in ("ollama", "openai_compat"):
                        cur.kind = sec["kind"]
                    if sec.get("base_url"):
                        cur.base_url = validate_integration_url(sec["base_url"])
                    if sec.get("model"):
                        cur.model = str(sec["model"]).strip()
                    if sec.get("api_key"):
                        cur.api_key = str(sec["api_key"])
                    if "num_ctx" in sec and sec["num_ctx"] not in (None, ""):
                        cur.num_ctx = max(512, int(sec["num_ctx"]))

            for key in ("radarr", "sonarr", "emby"):
                sec = body.get(key)
                if isinstance(sec, dict):
                    cur_i: IntegrationConfig = getattr(new_cfg, key)
                    if "enabled" in sec:
                        cur_i.enabled = bool(sec["enabled"])
                    if "url" in sec:
                        cur_i.url = validate_integration_url(sec["url"]) if sec["url"] else ""
                    if sec.get("api_key"):
                        cur_i.api_key = str(sec["api_key"])
                    if "local_root" in sec:
                        cur_i.local_root = str(sec["local_root"]).strip()
                    if "remote_root" in sec:
                        cur_i.remote_root = str(sec["remote_root"]).strip()

            if isinstance(body.get("telegram"), dict):
                t = body["telegram"]
                cur_t: TelegramConfig = new_cfg.telegram
                for f in ("enabled", "on_complete", "on_needs_review", "on_error"):
                    if f in t:
                        setattr(cur_t, f, bool(t[f]))
                if t.get("bot_token"):
                    cur_t.bot_token = str(t["bot_token"]).strip()
                if "chat_id" in t:
                    cur_t.chat_id = str(t["chat_id"]).strip()
                if "public_url" in t:
                    cur_t.public_url = str(t["public_url"]).strip().rstrip("/")

            save_config(new_cfg, ctx.config_path)
            ctx.cfg = new_cfg
            ctx.reload_clients()
            return jsonify({"ok": True, "settings": mask_secrets(ctx.cfg)})
        except (ValueError, TypeError) as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

    @bp.route("/api/v2/settings/test/<target>", methods=["POST"])
    def test_integration(target: str):
        if target == "ollama" or target == "main_llm":
            return jsonify(create_provider(ctx.cfg.main_llm).health())
        if target == "aux_llm":
            return jsonify(create_provider(ctx.cfg.aux_llm).health())
        if target == "radarr":
            return jsonify(ctx.radarr.test_connection())
        if target == "sonarr":
            return jsonify(ctx.sonarr.test_connection())
        if target == "emby":
            return jsonify(ctx.emby.test_connection())
        if target == "telegram":
            return jsonify(ctx.telegram.send_test())
        return jsonify({"ok": False, "error": f"unknown target: {target}"}), 400

    return bp
