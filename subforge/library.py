"""Disk-first media library scanner with Radarr/Sonarr enrichment and canonical series keys."""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from typing import Any

from subforge.config import AppConfig, MediaRoot, validate_path_in_roots
from subforge.db import StateStore
from subforge.integrations import RadarrClient, SonarrClient, map_path
from subforge.media_probe import evaluate_media_file, scan_sidecars
from video_utils import SUPPORTED_VIDEO_EXTENSIONS, probe_media

logger = logging.getLogger("subforge.library")

_EPISODE_RE = re.compile(r"[Ss](\d{1,2})[Ee](\d{1,3})")
_YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
_SEASON_DIR_RE = re.compile(r"^(?:season\s*\d+|s\d{1,2}|specials)$", re.IGNORECASE)


def compute_series_key(video_path: Path, media_root: Path) -> str:
    """Return canonical series key = normalized series root folder path."""
    vp = video_path.resolve()
    mr = media_root.resolve()
    try:
        rel = vp.relative_to(mr)
        if len(rel.parts) >= 2:
            series_dir = mr / rel.parts[0]
        else:
            series_dir = vp.parent
    except ValueError:
        series_dir = vp.parent
    return os.path.normcase(str(series_dir)).replace("\\", "/").rstrip("/")


def _guess_title_year(path: Path) -> tuple[str, int | None]:
    stem = path.stem.replace(".", " ").replace("_", " ")
    year: int | None = None
    m = _YEAR_RE.search(stem)
    if m:
        year = int(m.group(1))
        stem = stem[:m.start()]
    title = re.sub(r"\s+", " ", stem).strip(" -([")
    return title or path.stem, year


def _guess_season_episode(path: Path) -> tuple[int | None, int | None]:
    m = _EPISODE_RE.search(path.stem)
    if m:
        return int(m.group(1)), int(m.group(2))
    return None, None


class LibraryScanner:
    """Scans typed media roots on disk and enriches entries via Radarr/Sonarr."""

    def __init__(
        self,
        cfg: AppConfig,
        store: StateStore,
        radarr: RadarrClient | None = None,
        sonarr: SonarrClient | None = None,
    ) -> None:
        self.cfg = cfg
        self.store = store
        self.radarr = radarr
        self.sonarr = sonarr

    def _find_media_root(self, resolved: Path) -> MediaRoot | None:
        for mr in self.cfg.media_roots:
            root_path = Path(mr.path).resolve()
            try:
                resolved.relative_to(root_path)
                return mr
            except ValueError:
                continue
        return None

    def _build_arr_indexes(self) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
        movies_by_path: dict[str, dict[str, Any]] = {}
        series_by_path: dict[str, dict[str, Any]] = {}

        if self.radarr is not None and self.cfg.radarr.enabled:
            for m in self.radarr.list_movies():
                mf = m.get("movieFile") or {}
                raw_path = mf.get("path") or m.get("path") or ""
                if not raw_path:
                    continue
                local_p = map_path(raw_path, self.cfg.radarr.remote_root, self.cfg.radarr.local_root)
                norm = os.path.normcase(local_p).replace("\\", "/").rstrip("/")
                movies_by_path[norm] = m

        if self.sonarr is not None and self.cfg.sonarr.enabled:
            for s in self.sonarr.list_series():
                raw_path = s.get("path") or ""
                if not raw_path:
                    continue
                local_p = map_path(raw_path, self.cfg.sonarr.remote_root, self.cfg.sonarr.local_root)
                norm = os.path.normcase(local_p).replace("\\", "/").rstrip("/")
                series_by_path[norm] = s

        return movies_by_path, series_by_path

    def scan_all(self, is_initial_override: bool | None = None) -> dict[str, int]:
        """Scan every configured `media_root` and persist statuses in SQLite.

        Tracks initial seeding per media root so an offline USB/NAS root does NOT
        burn its entire backlog once it comes back online.
        """
        movies_idx, series_idx = self._build_arr_indexes()

        stats = {"scanned": 0, "new": 0, "enqueued": 0, "skipped": 0, "errors": 0}
        for mr in self.cfg.media_roots:
            root_path = Path(mr.path).resolve()
            if not root_path.exists():
                logger.warning("Media root does not exist, skipping: %s", root_path)
                continue
            root_is_initial = (
                (not self.store.has_catalog_seed(str(root_path)))
                if is_initial_override is None
                else is_initial_override
            )
            for entry in sorted(root_path.rglob("*")):
                if not entry.is_file() or entry.name.startswith("."):
                    continue
                if entry.suffix.lower() not in SUPPORTED_VIDEO_EXTENSIONS:
                    continue
                stats["scanned"] += 1
                try:
                    resolved = entry.resolve()
                    existed = self.store.get_library_item_by_path(str(resolved)) is not None
                    if not existed:
                        stats["new"] += 1

                    norm_file = os.path.normcase(str(resolved)).replace("\\", "/").rstrip("/")
                    meta: dict[str, Any] = {}
                    if mr.kind == "movies":
                        m = movies_idx.get(norm_file)
                        if m is None:
                            parent_norm = os.path.normcase(str(resolved.parent)).replace("\\", "/").rstrip("/")
                            m = movies_idx.get(parent_norm)
                        if m is not None:
                            meta = {
                                "source_app": "radarr",
                                "media_id": m.get("id"),
                                "poster_source": "radarr",
                                "poster_id": m.get("id"),
                                "title": m.get("title"),
                                "year": m.get("year"),
                            }
                    else:
                        skey = compute_series_key(resolved, root_path)
                        s = series_idx.get(skey)
                        if s is not None:
                            meta = {
                                "source_app": "sonarr",
                                "series_id": s.get("id"),
                                "poster_source": "sonarr",
                                "poster_id": s.get("id"),
                                "title": s.get("title"),
                                "year": s.get("year"),
                            }

                    allow_auto = (not root_is_initial) or (not self.cfg.auto_translate_new_only)
                    result = self.scan_single_file(
                        str(resolved),
                        trigger="scan",
                        is_upgrade=False,
                        metadata=meta,
                        allow_enqueue=allow_auto and (not existed or not self.cfg.auto_translate_new_only),
                        media_root=mr,
                    )
                    if result.get("enqueued"):
                        stats["enqueued"] += 1
                    else:
                        stats["skipped"] += 1
                except Exception as exc:
                    stats["errors"] += 1
                    logger.warning("Failed scanning %s: %s", entry, exc)

            if root_is_initial:
                self.store.mark_catalog_seeded(str(root_path))
        return stats

    def scan_single_file(
        self,
        video_path: str,
        trigger: str = "webhook",
        is_upgrade: bool = False,
        metadata: dict[str, Any] | None = None,
        allow_enqueue: bool = True,
        media_root: MediaRoot | None = None,
    ) -> dict[str, Any]:
        """Probe a single file inside allowed roots, persist item, and optionally enqueue."""
        roots = self.cfg.effective_allowed_roots()
        resolved = validate_path_in_roots(video_path, roots)
        if not resolved.exists():
            raise FileNotFoundError(f"Video file not found: {resolved}")

        st = resolved.stat()
        mr = media_root or self._find_media_root(resolved)
        kind = "series" if (mr and mr.kind == "series") else "movie"
        if metadata and metadata.get("source_app") == "sonarr":
            kind = "series"

        meta = metadata or {}
        title_guess, year_guess = _guess_title_year(resolved)
        season, episode = _guess_season_episode(resolved)
        if meta.get("season") is not None:
            season = int(meta["season"])
        if meta.get("episode") is not None:
            episode = int(meta["episode"])

        series_key = ""
        if kind == "series":
            if mr is not None:
                series_key = compute_series_key(resolved, Path(mr.path).resolve())
            else:
                show_dir = resolved.parent.parent if _SEASON_DIR_RE.match(resolved.parent.name) else resolved.parent
                series_key = os.path.normcase(str(show_dir)).replace("\\", "/").rstrip("/")
            if meta.get("series_id") is not None:
                self.store.register_series_alias(f"sonarr:{meta['series_id']}", series_key)

        probe = probe_media(str(resolved))
        sidecars = scan_sidecars(resolved)
        decision = evaluate_media_file(
            probe=probe,
            sidecars=sidecars,
            source_lang=self.cfg.source_lang,
            target_lang=self.cfg.target_lang,
            skip_if_target_audio=self.cfg.skip_if_target_audio,
            is_upgrade=is_upgrade,
        )

        title = str(meta.get("title") or title_guess)
        if kind == "series" and season is not None and episode is not None and f"S{season:02d}E{episode:02d}" not in title:
            display_title = f"{title} · S{season:02d}E{episode:02d}"
        else:
            display_title = title

        existing = self.store.get_library_item_by_path(str(resolved))
        preserve_status = (
            existing is not None
            and existing["status"] in ("running", "queued", "needs_review")
            and not is_upgrade
        )

        item_payload: dict[str, Any] = {
            "resolved_path": str(resolved),
            "title": display_title,
            "sort_title": title.lower(),
            "year": meta.get("year") if meta.get("year") is not None else year_guess,
            "kind": kind,
            "series_key": series_key,
            "season": season,
            "episode": episode,
            "episode_title": str(meta.get("episode_title", "")),
            "source_app": str(meta.get("source_app", existing["source_app"] if existing else "disk")),
            "media_id": meta.get("media_id") or meta.get("series_id") or (existing["media_id"] if existing else None),
            "poster_source": str(meta.get("poster_source") or (existing["poster_source"] if existing else "")),
            "poster_id": meta.get("poster_id") or meta.get("series_id") or (existing["poster_id"] if existing else None),
            "status": existing["status"] if preserve_status else decision.status,
            "reason": decision.reason,
            "selected_source_kind": decision.selected_source_kind,
            "selected_source_path": decision.selected_source_path,
            "selected_sub_index": decision.selected_sub_index,
            "has_target_audio": decision.has_target_audio,
            "tracks": decision.tracks_summary,
            "size_bytes": st.st_size,
            "mtime_ns": st.st_mtime_ns,
        }
        item_id = self.store.upsert_library_item(item_payload)

        job_id: int | None = None
        enqueued = False
        if (
            allow_enqueue
            and decision.status == "needs_target"
            and (not preserve_status or is_upgrade)
        ):
            prior_active = self.store.has_active_job_for_item(item_id)
            if is_upgrade or not prior_active:
                job_id = self.store.enqueue_job(
                    item_id=item_id,
                    source_path=str(resolved),
                    trigger=trigger,
                    priority=5 if is_upgrade else 0,
                    force=bool(is_upgrade),
                    skip_tm_read=bool(is_upgrade),
                    sub_index=decision.selected_sub_index,
                    allow_if_active=bool(is_upgrade),
                )
                enqueued = True

        return {
            "item_id": item_id,
            "status": "queued" if enqueued else item_payload["status"],
            "decision": decision.status,
            "reason": decision.reason,
            "enqueued": enqueued,
            "job_id": job_id,
        }
