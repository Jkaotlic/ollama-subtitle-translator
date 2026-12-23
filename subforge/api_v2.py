"""Flask Blueprint for SubForge API v2: webhooks, library, jobs, SSE, poster proxy, settings."""

from __future__ import annotations

import copy
import hmac
import json
import logging
import queue
import re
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
from subforge.hardware import detect_hardware, evaluate_models, validate_model_name
from subforge.integrations import EmbyClient, RadarrClient, SonarrClient, TelegramNotifier, map_path
from subforge.library import LibraryScanner
from subforge.providers import MODEL_PRESETS, create_provider
from subforge.queue_worker import EventBus, QueueWorker

logger = logging.getLogger("subforge.api_v2")


class ModelPullManager:
    """Thread-safe background downloader for Ollama models with SSE progress."""

    def __init__(self, event_bus: EventBus) -> None:
        self._bus = event_bus
        self._lock = threading.Lock()
        self._pulls: dict[str, dict[str, Any]] = {}

    def snapshot(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            return {k: dict(v) for k, v in self._pulls.items()}

    def _set_state(self, model: str, state: dict[str, Any], emit: bool = True) -> None:
        state["updated_at"] = time.time()
        with self._lock:
            self._pulls[model] = dict(state)
        if emit:
            self._bus.publish({"type": "model_pull", "model": model, **state})

    def start_sequence(
        self,
        models: list[str],
        provider_factory: Any,
        on_done: Any = None,
        per_model_select: dict[str, str] | None = None,
    ) -> list[str]:
        unique: list[str] = []
        for m in models:
            if m and m not in unique:
                unique.append(m)
        with self._lock:
            to_start = [
                m for m in unique
                if self._pulls.get(m, {}).get("status") not in ("queued", "pulling")
            ]
            for m in to_start:
                self._pulls[m] = {
                    "model": m,
                    "status": "queued",
                    "progress": 0.0,
                    "completed_bytes": 0,
                    "total_bytes": 0,
                    "detail": "Queued",
                    "error": "",
                    "updated_at": time.time(),
                }
        if not to_start:
            return []

        def _worker() -> None:
            all_ok = True
            for m in to_start:
                last_emit = 0.0
                self._set_state(m, {
                    "model": m,
                    "status": "pulling",
                    "progress": 0.0,
                    "completed_bytes": 0,
                    "total_bytes": 0,
                    "detail": "Starting download",
                    "error": "",
                })
                try:
                    prov = provider_factory()
                    for ev in prov.pull(m):
                        if not isinstance(ev, dict):
                            continue
                        if ev.get("error"):
                            raise RuntimeError(str(ev["error"]))
                        status_txt = str(ev.get("status") or "")
                        comp = int(ev.get("completed") or 0)
                        tot = int(ev.get("total") or 0)
                        pct = round((comp * 100.0 / tot), 1) if tot > 0 else (100.0 if status_txt == "success" else 0.0)
                        now = time.time()
                        should_emit = status_txt == "success" or (now - last_emit >= 0.4)
                        self._set_state(m, {
                            "model": m,
                            "status": "pulling",
                            "progress": pct,
                            "completed_bytes": comp,
                            "total_bytes": tot,
                            "detail": status_txt,
                            "error": "",
                        }, emit=should_emit)
                        if should_emit:
                            last_emit = now
                    role = (per_model_select or {}).get(m, "")
                    if role and on_done:
                        on_done([m], role)
                    self._set_state(m, {
                        "model": m,
                        "status": "done",
                        "progress": 100.0,
                        "completed_bytes": 0,
                        "total_bytes": 0,
                        "detail": "Ready",
                        "error": "",
                    })
                except Exception as exc:
                    all_ok = False
                    logger.warning("Model pull failed for %s: %s", m, exc)
                    self._set_state(m, {
                        "model": m,
                        "status": "error",
                        "progress": 0.0,
                        "completed_bytes": 0,
                        "total_bytes": 0,
                        "detail": "Error",
                        "error": str(exc)[:300],
                    })
            if all_ok and on_done and not per_model_select:
                try:
                    on_done(to_start, "pair")
                except Exception as exc:
                    logger.warning("Post-pull callback failed: %s", exc)

        t = threading.Thread(target=_worker, name="subforge-model-pull", daemon=True)
        t.start()
        return to_start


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
    _hw_cache: tuple[dict[str, Any], float] | None = None
    _pull_mgr: ModelPullManager | None = None

    def __post_init__(self) -> None:
        if self._poster_cache is None:
            self._poster_cache = {}
        if self._lock is None:
            self._lock = threading.RLock()
        if self._pull_mgr is None:
            self._pull_mgr = ModelPullManager(self.event_bus)

    def get_hardware(self, refresh: bool = False) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            if not refresh and self._hw_cache is not None and (now - self._hw_cache[1]) < 30.0:
                return self._hw_cache[0]
        hw = detect_hardware(data_dir=self.cfg.data_dir)
        with self._lock:
            self._hw_cache = (hw, time.time())
        return hw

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


_SERIES_TITLE_SUFFIX_RE = re.compile(r"\s*·\s*S\d{1,2}E\d{1,3}.*$")
_NEEDS_STATUSES = {"needs_target", "queued", "running", "needs_review", "failed"}
_DONE_STATUSES = {"done", "has_target"}
_STATUS_PRIORITY = {
    "running": 0,
    "queued": 1,
    "needs_review": 2,
    "needs_target": 3,
    "failed": 4,
    "done": 5,
    "has_target": 6,
    "skipped_audio": 7,
    "no_source_subs": 8,
    "unsupported_image_subs": 9,
}


def _clean_series_title(episodes: list[dict[str, Any]], series_key: str) -> str:
    for ep in episodes:
        raw = str(ep.get("title") or "").strip()
        if raw:
            cleaned = _SERIES_TITLE_SUFFIX_RE.sub("", raw).strip()
            if cleaned:
                return cleaned
    return series_key.rstrip("/").rsplit("/", 1)[-1] or series_key


def _aggregate_series_status(episodes: list[dict[str, Any]]) -> str:
    statuses = {str(e.get("status") or "") for e in episodes}
    for candidate in (
        "running",
        "queued",
        "needs_review",
        "needs_target",
        "failed",
        "done",
        "has_target",
        "skipped_audio",
    ):
        if candidate in statuses:
            return candidate
    return str(episodes[0].get("status") or "no_source_subs") if episodes else "no_source_subs"


def _summarize_series(series_key: str, episodes: list[dict[str, Any]]) -> dict[str, Any]:
    needs_count = sum(1 for e in episodes if e.get("status") == "needs_target")
    active_count = sum(1 for e in episodes if e.get("status") in ("running", "queued"))
    review_count = sum(1 for e in episodes if e.get("status") == "needs_review")
    failed_count = sum(1 for e in episodes if e.get("status") == "failed")
    done_count = sum(1 for e in episodes if e.get("status") in _DONE_STATUSES)
    no_subs_count = sum(1 for e in episodes if e.get("status") in ("no_source_subs", "unsupported_image_subs"))
    skipped_count = sum(1 for e in episodes if e.get("status") == "skipped_audio")
    missing_count = needs_count + active_count + review_count + failed_count
    untranslated_count = sum(
        1 for e in episodes if e.get("status") not in ("done", "has_target", "skipped_audio")
    )
    translatable_count = needs_count + failed_count

    seasons = sorted({int(e["season"]) for e in episodes if e.get("season") is not None})
    active_item_ids = [e["id"] for e in episodes if e.get("status") in ("running", "queued")]
    year = next((e.get("year") for e in episodes if e.get("year") is not None), None)
    poster_ep = next((e for e in episodes if e.get("poster_source") and e.get("poster_id")), None)
    rep_ep = next((e for e in episodes if e.get("status") in _NEEDS_STATUSES), episodes[0])
    updated_at = max((e.get("updated_at") or 0) for e in episodes)

    return {
        "entry_type": "series",
        "kind": "series",
        "series_key": series_key,
        "id": rep_ep["id"],
        "representative_id": rep_ep["id"],
        "title": _clean_series_title(episodes, series_key),
        "year": year,
        "poster_source": str(poster_ep.get("poster_source") or "") if poster_ep else "",
        "poster_id": poster_ep.get("poster_id") if poster_ep else None,
        "status": _aggregate_series_status(episodes),
        "total_episodes": len(episodes),
        "needs_count": needs_count,
        "active_count": active_count,
        "review_count": review_count,
        "failed_count": failed_count,
        "done_count": done_count,
        "no_subs_count": no_subs_count,
        "skipped_count": skipped_count,
        "missing_count": missing_count,
        "untranslated_count": untranslated_count,
        "translatable_count": translatable_count,
        "seasons": seasons,
        "active_item_ids": active_item_ids,
        "updated_at": updated_at,
    }


def _build_season_groups(episodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: dict[int | None, list[dict[str, Any]]] = {}
    for ep in episodes:
        s = ep.get("season")
        key = int(s) if s is not None else None
        buckets.setdefault(key, []).append(ep)

    ordered_keys = sorted((k for k in buckets if k is not None))
    if None in buckets:
        ordered_keys.append(None)

    groups: list[dict[str, Any]] = []
    for sk in ordered_keys:
        eps = sorted(
            buckets[sk],
            key=lambda e: (e.get("episode") if e.get("episode") is not None else 9999, e.get("id") or 0),
        )
        needs = sum(1 for e in eps if e.get("status") == "needs_target")
        active = sum(1 for e in eps if e.get("status") in ("running", "queued"))
        review = sum(1 for e in eps if e.get("status") == "needs_review")
        failed = sum(1 for e in eps if e.get("status") == "failed")
        done = sum(1 for e in eps if e.get("status") in _DONE_STATUSES)
        untranslated = sum(
            1 for e in eps if e.get("status") not in ("done", "has_target", "skipped_audio")
        )
        groups.append({
            "season": sk,
            "total": len(eps),
            "done": done,
            "missing": needs + active + review + failed,
            "untranslated": untranslated,
            "translatable": needs + failed,
            "episodes": eps,
        })
    return groups


def _build_grouped_catalog(all_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    series_buckets: dict[str, list[dict[str, Any]]] = {}

    for row in all_items:
        if row.get("kind") == "series":
            sk = str(row.get("series_key") or "").strip() or f"item:{row['id']}"
            series_buckets.setdefault(sk, []).append(row)
        else:
            movie = dict(row)
            movie["entry_type"] = "movie"
            movie["_search_blob"] = " ".join([
                str(movie.get("title") or ""),
                str(movie.get("resolved_path") or ""),
            ]).lower()
            entries.append(movie)

    for sk, eps in series_buckets.items():
        eps_sorted = sorted(
            eps,
            key=lambda e: (
                e.get("season") if e.get("season") is not None else 9999,
                e.get("episode") if e.get("episode") is not None else 9999,
                e.get("id") or 0,
            ),
        )
        summary = _summarize_series(sk, eps_sorted)
        parts = [summary["title"], sk]
        for ep in eps_sorted:
            parts.append(str(ep.get("title") or ""))
            parts.append(str(ep.get("episode_title") or ""))
            parts.append(str(ep.get("resolved_path") or ""))
        summary["_search_blob"] = " ".join(parts).lower()
        entries.append(summary)

    entries.sort(
        key=lambda e: (
            _STATUS_PRIORITY.get(str(e.get("status") or ""), 99),
            -(e.get("updated_at") or 0),
            str(e.get("title") or "").lower(),
        )
    )
    return entries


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
        grouped = str(request.args.get("grouped") or "").lower() in ("1", "true", "yes")
        if grouped:
            all_items = ctx.store.list_library_items()
            entries = _build_grouped_catalog(all_items)
            counts = {
                "all": len(entries),
                "needs": sum(
                    1
                    for e in entries
                    if (e["entry_type"] == "series" and e["missing_count"] > 0)
                    or (e["entry_type"] == "movie" and e.get("status") in _NEEDS_STATUSES)
                ),
                "movies": sum(1 for e in entries if e["entry_type"] == "movie"),
                "series": sum(1 for e in entries if e["entry_type"] == "series"),
                "done": sum(
                    1
                    for e in entries
                    if (e["entry_type"] == "series" and e["missing_count"] == 0 and e["done_count"] > 0)
                    or (e["entry_type"] == "movie" and e.get("status") in _DONE_STATUSES)
                ),
            }
            q_low = q.strip().lower()
            filtered: list[dict[str, Any]] = []
            for e in entries:
                if kind and e.get("kind") != kind:
                    continue
                if status:
                    if status == "needs":
                        is_need = (
                            (e["entry_type"] == "series" and e["missing_count"] > 0)
                            or (e["entry_type"] == "movie" and e.get("status") in _NEEDS_STATUSES)
                        )
                        if not is_need:
                            continue
                    elif status == "done":
                        is_done = (
                            (e["entry_type"] == "series" and e["missing_count"] == 0 and e["done_count"] > 0)
                            or (e["entry_type"] == "movie" and e.get("status") in _DONE_STATUSES)
                        )
                        if not is_done:
                            continue
                    elif e.get("status") != status:
                        continue
                if q_low and q_low not in e.get("_search_blob", ""):
                    continue
                cleaned = {k: v for k, v in e.items() if k != "_search_blob"}
                filtered.append(cleaned)
            return jsonify({"items": filtered, "counts": counts, "grouped": True})

        items = ctx.store.list_library_items(status=status, kind=kind, search=q)
        counts = {
            "all": len(ctx.store.list_library_items()),
            "needs": len(ctx.store.list_library_items(status="needs")),
            "done": len(ctx.store.list_library_items(status="done")),
        }
        return jsonify({"items": items, "counts": counts})

    @bp.route("/api/v2/series", methods=["GET"])
    def get_series_detail():
        series_key = (request.args.get("key") or "").strip()
        if not series_key:
            return jsonify({"error": "missing series key"}), 400
        episodes = ctx.store.list_series_episodes(series_key)
        if not episodes:
            return jsonify({"error": "series not found"}), 404
        summary = _summarize_series(series_key, episodes)
        seasons = _build_season_groups(episodes)
        glossary = ctx.store.get_glossary(series_key)
        return jsonify({
            "series": summary,
            "seasons": seasons,
            "episodes": episodes,
            "glossary": glossary,
        })

    @bp.route("/api/v2/series/translate-missing", methods=["POST"])
    def translate_series_missing():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            body = {}
        series_key = str(body.get("series_key") or "").strip()
        if not series_key:
            return jsonify({"error": "missing series_key"}), 400

        season_filter: int | None = None
        if body.get("season") is not None:
            raw_season = body.get("season")
            if isinstance(raw_season, bool) or not isinstance(raw_season, int):
                return jsonify({"error": "invalid season"}), 400
            season_filter = raw_season

        include_failed = bool(body.get("include_failed", True))
        episodes = ctx.store.list_series_episodes(series_key)
        if not episodes:
            return jsonify({"error": "series not found"}), 404

        eligible_statuses = {"needs_target", "failed"} if include_failed else {"needs_target"}
        job_ids: list[int] = []
        skipped = 0
        for ep in episodes:
            if season_filter is not None and ep.get("season") != season_filter:
                continue
            ep_status = ep.get("status")
            if ep_status in ("queued", "running"):
                skipped += 1
                continue
            if ep_status not in eligible_statuses:
                continue
            if ctx.store.has_active_job_for_item(ep["id"]):
                skipped += 1
                continue
            is_retry = ep_status == "failed"
            job_id = ctx.store.enqueue_job(
                item_id=ep["id"],
                source_path=ep["resolved_path"],
                trigger="manual",
                priority=10,
                force=is_retry,
                skip_tm_read=is_retry,
                sub_index=ep.get("selected_sub_index"),
                allow_if_active=False,
            )
            job_ids.append(job_id)

        if job_ids:
            ctx.worker.wake()
        return jsonify({
            "ok": True,
            "series_key": series_key,
            "enqueued": len(job_ids),
            "job_ids": job_ids,
            "skipped": skipped,
        }), (202 if job_ids else 200)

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

    @bp.route("/api/v2/glossary", methods=["GET", "PUT"])
    def series_glossary_query():
        if request.method == "GET":
            key = (request.args.get("key") or "").strip()
            if not key:
                return jsonify({"error": "missing series key"}), 400
            return jsonify({"series_key": key, "terms": ctx.store.get_glossary(key)})
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            body = {}
        key = str(body.get("series_key") or "").strip()
        terms = body.get("terms")
        if not key:
            return jsonify({"error": "missing series_key"}), 400
        if not isinstance(terms, dict):
            return jsonify({"error": "terms must be an object"}), 400
        ctx.store.set_glossary(key, terms, source="user")
        return jsonify({"ok": True, "series_key": key, "terms": ctx.store.get_glossary(key)})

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
            "provider_kind": ctx.cfg.main_llm.kind,
            "pulls": ctx._pull_mgr.snapshot(),
        })

    def _apply_model_selection(main_model: str | None = None, aux_model: str | None = None) -> None:
        with ctx._lock:
            new_cfg = copy.deepcopy(ctx.cfg)
            if main_model:
                new_cfg.main_llm.model = validate_model_name(main_model)
            if aux_model:
                new_cfg.aux_llm.model = validate_model_name(aux_model)
            save_config(new_cfg, ctx.config_path)
            ctx.cfg = new_cfg
            ctx.reload_clients()

    @bp.route("/api/v2/hardware", methods=["GET"])
    def hardware_advisor():
        refresh = request.args.get("refresh", "0").lower() in ("1", "true", "yes")
        hw = ctx.get_hardware(refresh=refresh)
        installed: list[str] = []
        health: dict[str, Any] = {"ok": False}
        try:
            prov = create_provider(ctx.cfg.main_llm)
            health = prov.health()
            installed = health.get("models", []) if health.get("ok") else []
        except Exception as exc:
            health = {"ok": False, "error": str(exc)}
        evaluated = evaluate_models(
            hw=hw,
            presets=MODEL_PRESETS,
            installed_models=installed,
            active_main=ctx.cfg.main_llm.model,
            active_aux=ctx.cfg.aux_llm.model,
            pulls=ctx._pull_mgr.snapshot(),
        )
        return jsonify({
            "hardware": hw,
            "health": health,
            "main_model": ctx.cfg.main_llm.model,
            "aux_model": ctx.cfg.aux_llm.model,
            "provider_kind": ctx.cfg.main_llm.kind,
            **evaluated,
        })

    @bp.route("/api/v2/models/pulls", methods=["GET"])
    def list_model_pulls():
        return jsonify({"pulls": ctx._pull_mgr.snapshot()})

    @bp.route("/api/v2/models/pull", methods=["POST"])
    def pull_model():
        if ctx.cfg.main_llm.kind != "ollama":
            return jsonify({"ok": False, "error": "In-app download is supported only for Ollama provider"}), 400
        body = request.get_json(silent=True) or {}
        if not isinstance(body, dict):
            return jsonify({"ok": False, "error": "invalid payload"}), 400
        try:
            if isinstance(body.get("models"), list) and body["models"]:
                models = [validate_model_name(m) for m in body["models"]]
                apply_pair = bool(body.get("apply_pair"))

                def _on_pair(done_list: list[str], _role: str) -> None:
                    if apply_pair and len(models) >= 2:
                        _apply_model_selection(main_model=models[0], aux_model=models[1])
                    elif apply_pair and len(models) == 1:
                        _apply_model_selection(main_model=models[0], aux_model=models[0])

                started = ctx._pull_mgr.start_sequence(
                    models,
                    provider_factory=lambda: create_provider(ctx.cfg.main_llm),
                    on_done=(_on_pair if apply_pair else None),
                )
                return jsonify({"ok": True, "started": started, "pulls": ctx._pull_mgr.snapshot()}), 202

            model = validate_model_name(body.get("model", ""))
            auto_select = str(body.get("auto_select") or "").strip().lower()
            if auto_select not in ("", "main", "aux", "both"):
                return jsonify({"ok": False, "error": "invalid auto_select"}), 400

            def _on_single(_done: list[str], role: str) -> None:
                if role == "main":
                    _apply_model_selection(main_model=model)
                elif role == "aux":
                    _apply_model_selection(aux_model=model)
                elif role == "both":
                    _apply_model_selection(main_model=model, aux_model=model)

            started = ctx._pull_mgr.start_sequence(
                [model],
                provider_factory=lambda: create_provider(ctx.cfg.main_llm),
                on_done=(_on_single if auto_select else None),
                per_model_select=({model: auto_select} if auto_select else None),
            )
            return jsonify({"ok": True, "started": started, "model": model, "pulls": ctx._pull_mgr.snapshot()}), 202
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

    @bp.route("/api/v2/models/select", methods=["POST"])
    def select_model():
        body = request.get_json(silent=True) or {}
        if not isinstance(body, dict):
            return jsonify({"ok": False, "error": "invalid payload"}), 400
        try:
            main_m = body.get("main_model")
            aux_m = body.get("aux_model")
            if not main_m and not aux_m:
                model = validate_model_name(body.get("model", ""))
                role = str(body.get("role") or "main").strip().lower()
                if role == "main":
                    main_m = model
                elif role == "aux":
                    aux_m = model
                elif role == "both":
                    main_m, aux_m = model, model
                else:
                    return jsonify({"ok": False, "error": "invalid role"}), 400
            _apply_model_selection(main_model=main_m, aux_model=aux_m)
            return jsonify({
                "ok": True,
                "main_model": ctx.cfg.main_llm.model,
                "aux_model": ctx.cfg.aux_llm.model,
            })
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

    @bp.route("/api/v2/models/delete", methods=["POST"])
    def delete_model():
        if ctx.cfg.main_llm.kind != "ollama":
            return jsonify({"ok": False, "error": "Delete is supported only for Ollama provider"}), 400
        body = request.get_json(silent=True) or {}
        try:
            model = validate_model_name(body.get("model", "") if isinstance(body, dict) else "")
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

        norm = model.lower().removesuffix(":latest")
        if norm in (
            ctx.cfg.main_llm.model.lower().removesuffix(":latest"),
            ctx.cfg.aux_llm.model.lower().removesuffix(":latest"),
        ):
            return jsonify({"ok": False, "error": "Cannot delete an actively selected model"}), 409
        try:
            prov = create_provider(ctx.cfg.main_llm)
            prov.delete(model)
            return jsonify({"ok": True, "deleted": model})
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 502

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
