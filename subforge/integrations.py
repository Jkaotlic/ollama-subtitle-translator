"""External integration clients: Radarr, Sonarr, Emby, Telegram, and path mapping."""

from __future__ import annotations

import logging
import posixpath
import re
from typing import Any

import requests

from subforge.config import IntegrationConfig, TelegramConfig, validate_integration_url

logger = logging.getLogger("subforge.integrations")

_WINDOWS_PREFIX_RE = re.compile(r"^[A-Za-z]:[\\/]")


def map_path(path: str, from_root: str, to_root: str) -> str:
    """Remap a path prefix between host and remote container/service coordinates.

    Handles POSIX/Windows separator differences and case-insensitive Windows roots.
    """
    if not path or not from_root or not to_root:
        return path
    src_norm = path.replace("\\", "/")
    from_norm = from_root.replace("\\", "/").rstrip("/")
    to_is_win = bool(_WINDOWS_PREFIX_RE.match(to_root.strip()))
    to_norm = to_root.replace("\\", "/").rstrip("/")

    src_cmp = src_norm.lower()
    from_cmp = from_norm.lower()
    if src_cmp == from_cmp:
        return to_root
    if not src_cmp.startswith(from_cmp + "/"):
        return path

    rel = posixpath.normpath(src_norm[len(from_norm) + 1:])
    if rel == ".." or rel.startswith("../"):
        raise ValueError(f"Path mapping traversal rejected: {path!r}")
    joined = f"{to_norm}/{rel}"
    return joined.replace("/", "\\") if to_is_win else joined


class _ArrBaseClient:
    """Shared helper for Radarr/Sonarr API v3."""

    def __init__(self, cfg: IntegrationConfig, session: requests.Session | None = None) -> None:
        self.cfg = cfg
        self.base_url = validate_integration_url(cfg.url) if cfg.url else ""
        self._session = session or requests.Session()

    def _headers(self) -> dict[str, str]:
        return {"X-Api-Key": self.cfg.api_key} if self.cfg.api_key else {}

    def _require_url(self) -> str:
        if not self.base_url:
            raise ValueError("Integration URL is not configured")
        return self.base_url

    def test_connection(self) -> dict[str, Any]:
        try:
            url = f"{self._require_url()}/api/v3/system/status"
            resp = self._session.get(url, headers=self._headers(), timeout=10, allow_redirects=False)
            if resp.status_code == 200:
                data = resp.json()
                return {"ok": True, "version": data.get("version", ""), "app": data.get("appName", "")}
            return {"ok": False, "error": f"HTTP {resp.status_code}"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def fetch_poster_bytes(self, media_id: int) -> tuple[bytes, str] | None:
        if not self.cfg.enabled or not self.base_url:
            return None
        try:
            url = f"{self.base_url}/api/v3/mediacover/{int(media_id)}/poster-500.jpg"
            resp = self._session.get(url, headers=self._headers(), timeout=10, allow_redirects=False)
            if resp.status_code != 200 or not resp.content:
                return None
            ctype = resp.headers.get("Content-Type", "image/jpeg")
            return resp.content, ctype
        except Exception as exc:
            logger.debug("Poster fetch failed for media_id=%s: %s", media_id, exc)
            return None


class RadarrClient(_ArrBaseClient):
    """Minimal Radarr API v3 client."""

    def list_movies(self) -> list[dict[str, Any]]:
        if not self.cfg.enabled or not self.base_url:
            return []
        try:
            resp = self._session.get(
                f"{self.base_url}/api/v3/movie",
                headers=self._headers(),
                timeout=15,
                allow_redirects=False,
            )
            if resp.status_code != 200:
                logger.warning("Radarr /movie returned HTTP %s", resp.status_code)
                return []
            data = resp.json()
            return data if isinstance(data, list) else []
        except Exception as exc:
            logger.warning("Radarr list_movies failed: %s", exc)
            return []

    def get_movie_metadata(self, media_id: int) -> dict[str, Any]:
        if not self.cfg.enabled or not self.base_url or not media_id:
            return {}
        try:
            resp = self._session.get(
                f"{self.base_url}/api/v3/movie/{int(media_id)}",
                headers=self._headers(),
                timeout=10,
                allow_redirects=False,
            )
            if resp.status_code != 200:
                return {}
            data = resp.json()
            if not isinstance(data, dict):
                return {}
            return {
                "title": str(data.get("title") or "").strip(),
                "year": data.get("year"),
                "genres": [str(g).strip() for g in (data.get("genres") or []) if g],
                "overview": str(data.get("overview") or "").strip()[:600],
            }
        except Exception as exc:
            logger.debug("Radarr get_movie_metadata(%s) failed: %s", media_id, exc)
            return {}


class SonarrClient(_ArrBaseClient):
    """Minimal Sonarr API v3 client."""

    def list_series(self) -> list[dict[str, Any]]:
        if not self.cfg.enabled or not self.base_url:
            return []
        try:
            resp = self._session.get(
                f"{self.base_url}/api/v3/series",
                headers=self._headers(),
                timeout=15,
                allow_redirects=False,
            )
            if resp.status_code != 200:
                logger.warning("Sonarr /series returned HTTP %s", resp.status_code)
                return []
            data = resp.json()
            return data if isinstance(data, list) else []
        except Exception as exc:
            logger.warning("Sonarr list_series failed: %s", exc)
            return []

    def list_episodes(self, series_id: int) -> list[dict[str, Any]]:
        if not self.cfg.enabled or not self.base_url:
            return []
        try:
            resp = self._session.get(
                f"{self.base_url}/api/v3/episode",
                params={"seriesId": int(series_id)},
                headers=self._headers(),
                timeout=15,
                allow_redirects=False,
            )
            if resp.status_code != 200:
                return []
            data = resp.json()
            return data if isinstance(data, list) else []
        except Exception as exc:
            logger.warning("Sonarr list_episodes(%s) failed: %s", series_id, exc)
            return []

    def get_series_metadata(
        self,
        series_id: int,
        season: int | None = None,
        episode: int | None = None,
    ) -> dict[str, Any]:
        if not self.cfg.enabled or not self.base_url or not series_id:
            return {}
        try:
            resp = self._session.get(
                f"{self.base_url}/api/v3/series/{int(series_id)}",
                headers=self._headers(),
                timeout=10,
                allow_redirects=False,
            )
            if resp.status_code != 200:
                return {}
            data = resp.json()
            if not isinstance(data, dict):
                return {}
            meta: dict[str, Any] = {
                "title": str(data.get("title") or "").strip(),
                "year": data.get("year"),
                "genres": [str(g).strip() for g in (data.get("genres") or []) if g],
                "overview": str(data.get("overview") or "").strip()[:600],
                "episode_title": "",
                "episode_overview": "",
            }
            if season is not None and episode is not None:
                for ep in self.list_episodes(int(series_id)):
                    if ep.get("seasonNumber") == int(season) and ep.get("episodeNumber") == int(episode):
                        meta["episode_title"] = str(ep.get("title") or "").strip()
                        meta["episode_overview"] = str(ep.get("overview") or "").strip()[:600]
                        break
            return meta
        except Exception as exc:
            logger.debug("Sonarr get_series_metadata(%s) failed: %s", series_id, exc)
            return {}


_GENRE_MAP = {
    "crime": "crime",
    "gangster": "crime",
    "mafia": "crime",
    "noir": "crime",
    "comedy": "comedy",
    "drama": "drama",
    "anime": "anime",
    "animation": "anime",
    "documentary": "documentary",
    "action": "action",
    "thriller": "action",
    "horror": "horror",
}


def build_media_context(meta: dict[str, Any]) -> tuple[str, str]:
    """Build compact prompt context text and mapped genre key from *arr metadata."""
    if not meta or not isinstance(meta, dict):
        return "", ""
    parts: list[str] = []
    title = str(meta.get("title") or "").strip()
    year = meta.get("year")
    if title:
        parts.append(f"Title: {title} ({year})" if year else f"Title: {title}")
    genres = [str(g).strip() for g in (meta.get("genres") or []) if g]
    if genres:
        parts.append(f"Genres: {', '.join(genres)}")
    overview = str(meta.get("overview") or "").strip()
    if overview:
        parts.append(f"Synopsis: {overview[:600]}")
    ep_title = str(meta.get("episode_title") or "").strip()
    ep_overview = str(meta.get("episode_overview") or "").strip()
    if ep_title:
        parts.append(f"Episode: {ep_title}")
    if ep_overview:
        parts.append(f"Episode synopsis: {ep_overview[:600]}")

    mapped_genre = ""
    for g in genres:
        key = _GENRE_MAP.get(g.lower())
        if key:
            mapped_genre = key
            break
    return "\n".join(parts), mapped_genre


class EmbyClient:
    """Minimal Emby notification client using /Library/Media/Updated."""

    def __init__(self, cfg: IntegrationConfig, session: requests.Session | None = None) -> None:
        self.cfg = cfg
        self.base_url = validate_integration_url(cfg.url) if cfg.url else ""
        self._session = session or requests.Session()

    def _headers(self) -> dict[str, str]:
        return {"X-Emby-Token": self.cfg.api_key} if self.cfg.api_key else {}

    def test_connection(self) -> dict[str, Any]:
        if not self.base_url:
            return {"ok": False, "error": "Emby URL is not configured"}
        try:
            resp = self._session.get(
                f"{self.base_url}/System/Info",
                headers=self._headers(),
                timeout=10,
            )
            if resp.status_code == 200:
                data = resp.json()
                return {"ok": True, "server_name": data.get("ServerName", ""), "version": data.get("Version", "")}
            return {"ok": False, "error": f"HTTP {resp.status_code}"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def notify_media_updated(self, video_path: str) -> bool:
        """Notify Emby that a sidecar subtitle was added/updated; never raises."""
        if not self.cfg.enabled or not self.base_url:
            return False
        mapped = map_path(video_path, self.cfg.local_root, self.cfg.remote_root)
        payload = {"Updates": [{"Path": mapped, "UpdateType": "Modified"}]}
        try:
            resp = self._session.post(
                f"{self.base_url}/Library/Media/Updated",
                json=payload,
                headers=self._headers(),
                timeout=15,
                allow_redirects=False,
            )
            if resp.status_code in (200, 204):
                logger.info("Notified Emby media updated: %s", mapped)
                return True
            logger.warning("Emby notify returned HTTP %s for %s", resp.status_code, mapped)
            return False
        except Exception as exc:
            logger.warning("Emby notify failed (non-fatal): %s", exc)
            return False


class TelegramNotifier:
    """Optional Telegram Bot API notifier for translation events."""

    API_BASE = "https://api.telegram.org"

    def __init__(self, cfg: TelegramConfig, session: requests.Session | None = None) -> None:
        self.cfg = cfg
        self._session = session or requests.Session()

    def send_message(self, text: str) -> bool:
        if not self.cfg.enabled or not self.cfg.bot_token or not self.cfg.chat_id:
            return False
        url = f"{self.API_BASE}/bot{self.cfg.bot_token}/sendMessage"
        payload = {
            "chat_id": self.cfg.chat_id,
            "text": text,
            "disable_web_page_preview": True,
        }
        try:
            resp = self._session.post(url, json=payload, timeout=15)
            if resp.status_code == 200:
                return True
            logger.warning("Telegram sendMessage returned HTTP %s", resp.status_code)
            return False
        except Exception as exc:
            logger.warning("Telegram notification failed (non-fatal): %s", exc)
            return False

    def send_job_event(self, event: str, job: dict[str, Any], item: dict[str, Any]) -> bool:
        if not self.cfg.enabled:
            return False
        if event == "complete" and not self.cfg.on_complete:
            return False
        if event == "needs_review" and not self.cfg.on_needs_review:
            return False
        if event == "error" and not self.cfg.on_error:
            return False

        title = item.get("title") or job.get("source_path") or "Subtitle job"
        lines: list[str] = []
        if event == "complete":
            lines.append(f"✅ SubForge: {title}")
            qe = job.get("qe_score")
            dur = job.get("duration_seconds")
            parts = []
            if qe is not None:
                parts.append(f"QE {qe:.1f}/5")
            if dur is not None:
                parts.append(f"{int(dur)}s")
            if job.get("emby_synced"):
                parts.append("Emby ✓")
            if parts:
                lines.append(" · ".join(parts))
        elif event == "needs_review":
            lines.append(f"⚠️ SubForge (needs review): {title}")
            if job.get("warnings"):
                lines.append(", ".join(str(w) for w in job["warnings"][:3]))
        else:
            lines.append(f"❌ SubForge (error): {title}")
            if job.get("error"):
                lines.append(str(job["error"])[:240])

        if self.cfg.public_url:
            lines.append(self.cfg.public_url)
        return self.send_message("\n".join(lines))

    def send_test(self) -> dict[str, Any]:
        if not self.cfg.bot_token or not self.cfg.chat_id:
            return {"ok": False, "error": "bot_token and chat_id are required"}
        url = f"{self.API_BASE}/bot{self.cfg.bot_token}/sendMessage"
        try:
            resp = self._session.post(
                url,
                json={"chat_id": self.cfg.chat_id, "text": "SubForge test notification OK"},
                timeout=15,
            )
            if resp.status_code == 200:
                return {"ok": True}
            return {"ok": False, "error": f"HTTP {resp.status_code}"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
