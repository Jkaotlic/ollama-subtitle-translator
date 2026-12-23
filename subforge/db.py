"""Thread-safe SQLite WAL state store for library items, jobs, logs, and glossaries."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from subforge.config import _canonical_path_str


def _now() -> float:
    return time.time()


class StateStore:
    """Persistent SQLite storage using WAL mode and an RLock for thread safety."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA busy_timeout=10000")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS library_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                canonical_path TEXT NOT NULL UNIQUE,
                resolved_path TEXT NOT NULL,
                title TEXT NOT NULL,
                sort_title TEXT NOT NULL DEFAULT '',
                year INTEGER,
                kind TEXT NOT NULL DEFAULT 'movie',
                series_key TEXT NOT NULL DEFAULT '',
                season INTEGER,
                episode INTEGER,
                episode_title TEXT NOT NULL DEFAULT '',
                source_app TEXT NOT NULL DEFAULT 'disk',
                media_id INTEGER,
                poster_source TEXT NOT NULL DEFAULT '',
                poster_id INTEGER,
                status TEXT NOT NULL DEFAULT 'no_source_subs',
                reason TEXT NOT NULL DEFAULT '',
                selected_source_kind TEXT,
                selected_source_path TEXT,
                selected_sub_index INTEGER,
                has_target_audio INTEGER NOT NULL DEFAULT 0,
                tracks_json TEXT NOT NULL DEFAULT '{}',
                output_path TEXT NOT NULL DEFAULT '',
                draft_path TEXT NOT NULL DEFAULT '',
                qe_score REAL,
                qe_warnings_json TEXT NOT NULL DEFAULT '[]',
                sample_pairs_json TEXT NOT NULL DEFAULT '[]',
                emby_synced INTEGER NOT NULL DEFAULT 0,
                size_bytes INTEGER NOT NULL DEFAULT 0,
                mtime_ns INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_library_status ON library_items(status);
            CREATE INDEX IF NOT EXISTS idx_library_series ON library_items(series_key);

            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL,
                source_path TEXT NOT NULL,
                trigger TEXT NOT NULL DEFAULT 'manual',
                status TEXT NOT NULL DEFAULT 'queued',
                stage TEXT NOT NULL DEFAULT 'queued',
                progress REAL NOT NULL DEFAULT 0.0,
                priority INTEGER NOT NULL DEFAULT 0,
                force INTEGER NOT NULL DEFAULT 0,
                skip_tm_read INTEGER NOT NULL DEFAULT 0,
                sub_index INTEGER,
                error TEXT NOT NULL DEFAULT '',
                warnings_json TEXT NOT NULL DEFAULT '[]',
                duration_seconds REAL,
                tm_hits INTEGER NOT NULL DEFAULT 0,
                qe_score REAL,
                emby_synced INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL,
                started_at REAL,
                finished_at REAL,
                FOREIGN KEY(item_id) REFERENCES library_items(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_jobs_pick ON jobs(status, priority DESC, created_at ASC);

            CREATE TABLE IF NOT EXISTS job_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL,
                stage TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at REAL NOT NULL,
                FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_job_logs_job ON job_logs(job_id, id DESC);

            CREATE TABLE IF NOT EXISTS series_glossaries (
                series_key TEXT NOT NULL,
                src_term TEXT NOT NULL,
                tgt_term TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'user',
                updated_at REAL NOT NULL,
                PRIMARY KEY(series_key, src_term)
            );

            CREATE TABLE IF NOT EXISTS series_aliases (
                alias_key TEXT PRIMARY KEY,
                canonical_key TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        # Migrate older databases created before canonical_path was introduced
        cols = {str(r[1]) for r in self._conn.execute("PRAGMA table_info(library_items)").fetchall()}
        if "canonical_path" not in cols:
            self._conn.execute("ALTER TABLE library_items ADD COLUMN canonical_path TEXT")
            rows = self._conn.execute("SELECT id, resolved_path FROM library_items").fetchall()
            for r in rows:
                self._conn.execute(
                    "UPDATE library_items SET canonical_path = ? WHERE id = ?",
                    (_canonical_path_str(str(r["resolved_path"])), int(r["id"])),
                )
        self._conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_library_canonical ON library_items(canonical_path)"
        )
        self._conn.commit()

    def _row_to_item(self, row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        d = dict(row)
        d["has_target_audio"] = bool(d.get("has_target_audio"))
        d["emby_synced"] = bool(d.get("emby_synced"))
        d["tracks"] = json.loads(d.pop("tracks_json", "{}") or "{}")
        d["qe_warnings"] = json.loads(d.pop("qe_warnings_json", "[]") or "[]")
        d["sample_pairs"] = json.loads(d.pop("sample_pairs_json", "[]") or "[]")
        return d

    def _row_to_job(self, row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        d = dict(row)
        d["force"] = bool(d.get("force"))
        d["skip_tm_read"] = bool(d.get("skip_tm_read"))
        d["emby_synced"] = bool(d.get("emby_synced"))
        d["warnings"] = json.loads(d.pop("warnings_json", "[]") or "[]")
        return d

    def mark_catalog_seeded(self, root: str | None = None) -> None:
        key = f"catalog_seeded:{_canonical_path_str(root)}" if root else "catalog_seeded"
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)",
                (key, str(_now())),
            )
            self._conn.commit()

    def has_catalog_seed(self, root: str | None = None) -> bool:
        key = f"catalog_seeded:{_canonical_path_str(root)}" if root else "catalog_seeded"
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM meta WHERE key=?", (key,)
            ).fetchone()
            return row is not None

    def upsert_library_item(self, item: dict[str, Any]) -> int:
        now = _now()
        resolved_path = str(item["resolved_path"])
        canon_path = _canonical_path_str(resolved_path)
        tracks_json = json.dumps(item.get("tracks", {}), ensure_ascii=False)
        qe_warnings_json = json.dumps(item.get("qe_warnings", []), ensure_ascii=False)
        sample_pairs_json = json.dumps(item.get("sample_pairs", []), ensure_ascii=False)
        with self._lock:
            existing = self._conn.execute(
                "SELECT id FROM library_items WHERE canonical_path = ?",
                (canon_path,),
            ).fetchone()
            if existing is None:
                cur = self._conn.execute(
                    """
                    INSERT INTO library_items (
                        canonical_path, resolved_path, title, sort_title, year, kind, series_key,
                        season, episode, episode_title, source_app, media_id,
                        poster_source, poster_id, status, reason,
                        selected_source_kind, selected_source_path, selected_sub_index,
                        has_target_audio, tracks_json, output_path, draft_path,
                        qe_score, qe_warnings_json, sample_pairs_json,
                        emby_synced, size_bytes, mtime_ns, created_at, updated_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        canon_path,
                        resolved_path,
                        str(item.get("title", Path(resolved_path).stem)),
                        str(item.get("sort_title", "")),
                        item.get("year"),
                        str(item.get("kind", "movie")),
                        str(item.get("series_key", "")),
                        item.get("season"),
                        item.get("episode"),
                        str(item.get("episode_title", "")),
                        str(item.get("source_app", "disk")),
                        item.get("media_id"),
                        str(item.get("poster_source", "")),
                        item.get("poster_id"),
                        str(item.get("status", "no_source_subs")),
                        str(item.get("reason", "")),
                        item.get("selected_source_kind"),
                        item.get("selected_source_path"),
                        item.get("selected_sub_index"),
                        1 if item.get("has_target_audio") else 0,
                        tracks_json,
                        str(item.get("output_path", "")),
                        str(item.get("draft_path", "")),
                        item.get("qe_score"),
                        qe_warnings_json,
                        sample_pairs_json,
                        1 if item.get("emby_synced") else 0,
                        int(item.get("size_bytes", 0)),
                        int(item.get("mtime_ns", 0)),
                        now,
                        now,
                    ),
                )
                self._conn.commit()
                return int(cur.lastrowid)

            item_id = int(existing["id"])
            allowed_updates = {
                "title", "sort_title", "year", "kind", "series_key", "season",
                "episode", "episode_title", "source_app", "media_id",
                "poster_source", "poster_id", "status", "reason",
                "selected_source_kind", "selected_source_path", "selected_sub_index",
                "has_target_audio", "output_path", "draft_path", "qe_score",
                "emby_synced", "size_bytes", "mtime_ns",
            }
            sets: list[str] = ["updated_at = ?"]
            vals: list[Any] = [now]
            for k, v in item.items():
                if k == "tracks":
                    sets.append("tracks_json = ?")
                    vals.append(json.dumps(v, ensure_ascii=False))
                elif k == "qe_warnings":
                    sets.append("qe_warnings_json = ?")
                    vals.append(json.dumps(v, ensure_ascii=False))
                elif k == "sample_pairs":
                    sets.append("sample_pairs_json = ?")
                    vals.append(json.dumps(v, ensure_ascii=False))
                elif k in allowed_updates:
                    sets.append(f"{k} = ?")
                    if k in ("has_target_audio", "emby_synced"):
                        vals.append(1 if v else 0)
                    else:
                        vals.append(v)
            vals.append(item_id)
            self._conn.execute(
                f"UPDATE library_items SET {', '.join(sets)} WHERE id = ?",
                vals,
            )
            self._conn.commit()
            return item_id

    def get_library_item(self, item_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM library_items WHERE id = ?", (item_id,)
            ).fetchone()
            return self._row_to_item(row)

    def get_library_item_by_path(self, path: str) -> dict[str, Any] | None:
        canon = _canonical_path_str(path)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM library_items WHERE canonical_path = ?", (canon,)
            ).fetchone()
            return self._row_to_item(row)

    def list_library_items(
        self,
        status: str | None = None,
        kind: str | None = None,
        search: str = "",
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            if status == "needs":
                clauses.append("status IN ('needs_target', 'queued', 'running', 'needs_review', 'failed')")
            else:
                clauses.append("status = ?")
                params.append(status)
        if kind:
            clauses.append("kind = ?")
            params.append(kind)
        if search.strip():
            like = f"%{search.strip().lower()}%"
            clauses.append("(LOWER(title) LIKE ? OR LOWER(resolved_path) LIKE ? OR LOWER(episode_title) LIKE ?)")
            params.extend([like, like, like])

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM library_items {where} ORDER BY updated_at DESC, id DESC"
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [self._row_to_item(r) for r in rows if r is not None]

    def list_series_episodes(self, series_key: str) -> list[dict[str, Any]]:
        sql = (
            "SELECT * FROM library_items "
            "WHERE kind = 'series' AND series_key = ? "
            "ORDER BY COALESCE(season, 9999), COALESCE(episode, 9999), id ASC"
        )
        with self._lock:
            rows = self._conn.execute(sql, (series_key,)).fetchall()
            return [self._row_to_item(r) for r in rows if r is not None]

    def update_item_status(self, item_id: int, status: str, **fields: Any) -> None:
        sets = ["status = ?", "updated_at = ?"]
        vals: list[Any] = [status, _now()]
        allowed = {
            "reason", "output_path", "draft_path", "qe_score", "emby_synced",
            "selected_source_kind", "selected_source_path", "selected_sub_index",
        }
        for k, v in fields.items():
            if k == "qe_warnings":
                sets.append("qe_warnings_json = ?")
                vals.append(json.dumps(v, ensure_ascii=False))
            elif k == "sample_pairs":
                sets.append("sample_pairs_json = ?")
                vals.append(json.dumps(v, ensure_ascii=False))
            elif k == "tracks":
                sets.append("tracks_json = ?")
                vals.append(json.dumps(v, ensure_ascii=False))
            elif k in allowed:
                sets.append(f"{k} = ?")
                vals.append((1 if v else 0) if k == "emby_synced" else v)
        vals.append(item_id)
        with self._lock:
            self._conn.execute(
                f"UPDATE library_items SET {', '.join(sets)} WHERE id = ?",
                vals,
            )
            self._conn.commit()

    def enqueue_job(
        self,
        item_id: int,
        source_path: str,
        trigger: str,
        priority: int = 0,
        force: bool = False,
        skip_tm_read: bool = False,
        sub_index: int | None = None,
        allow_if_active: bool = True,
    ) -> int:
        now = _now()
        with self._lock:
            if not allow_if_active:
                active = self._conn.execute(
                    "SELECT id FROM jobs WHERE item_id = ? AND status IN ('queued', 'running') LIMIT 1",
                    (item_id,),
                ).fetchone()
                if active is not None:
                    return int(active["id"])
            cur = self._conn.execute(
                """
                INSERT INTO jobs (
                    item_id, source_path, trigger, status, stage, progress,
                    priority, force, skip_tm_read, sub_index, created_at
                ) VALUES (?,?,?,'queued','queued',0.0,?,?,?,?,?)
                """,
                (
                    item_id,
                    source_path,
                    trigger,
                    int(priority),
                    1 if force else 0,
                    1 if skip_tm_read else 0,
                    sub_index,
                    now,
                ),
            )
            self._conn.execute(
                "UPDATE library_items SET status = 'queued', updated_at = ? WHERE id = ?",
                (now, item_id),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def has_active_job_for_item(self, item_id: int) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM jobs WHERE item_id = ? AND status IN ('queued', 'running') LIMIT 1",
                (item_id,),
            ).fetchone()
            return row is not None

    def claim_next_job(self) -> dict[str, Any] | None:
        now = _now()
        with self._lock:
            row = self._conn.execute(
                """
                SELECT * FROM jobs
                WHERE status = 'queued'
                ORDER BY priority DESC, created_at ASC, id ASC
                LIMIT 1
                """
            ).fetchone()
            if row is None:
                return None
            job_id = int(row["id"])
            self._conn.execute(
                "UPDATE jobs SET status = 'running', started_at = ?, stage = 'extract' WHERE id = ?",
                (now, job_id),
            )
            self._conn.execute(
                "UPDATE library_items SET status = 'running', updated_at = ? WHERE id = ?",
                (now, int(row["item_id"])),
            )
            self._conn.commit()
            updated = self._conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return self._row_to_job(updated)

    def update_job(self, job_id: int, **fields: Any) -> None:
        allowed = {
            "status", "stage", "progress", "error", "duration_seconds",
            "tm_hits", "qe_score", "emby_synced", "finished_at", "started_at",
        }
        sets: list[str] = []
        vals: list[Any] = []
        for k, v in fields.items():
            if k == "warnings":
                sets.append("warnings_json = ?")
                vals.append(json.dumps(v, ensure_ascii=False))
            elif k in allowed:
                sets.append(f"{k} = ?")
                vals.append((1 if v else 0) if k == "emby_synced" else v)
        if not sets:
            return
        vals.append(job_id)
        with self._lock:
            self._conn.execute(
                f"UPDATE jobs SET {', '.join(sets)} WHERE id = ?",
                vals,
            )
            self._conn.commit()

    def get_job(self, job_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return self._row_to_job(row)

    def list_jobs(self, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            if status:
                rows = self._conn.execute(
                    """
                    SELECT j.*, l.title AS item_title, l.kind AS item_kind
                    FROM jobs j
                    LEFT JOIN library_items l ON l.id = j.item_id
                    WHERE j.status = ?
                    ORDER BY j.created_at DESC, j.id DESC
                    LIMIT ?
                    """,
                    (status, int(limit)),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT j.*, l.title AS item_title, l.kind AS item_kind
                    FROM jobs j
                    LEFT JOIN library_items l ON l.id = j.item_id
                    ORDER BY j.created_at DESC, j.id DESC
                    LIMIT ?
                    """,
                    (int(limit),),
                ).fetchall()
            return [self._row_to_job(r) for r in rows if r is not None]

    def cancel_job(self, job_id: int) -> bool:
        now = _now()
        with self._lock:
            row = self._conn.execute("SELECT status, item_id FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None or row["status"] not in ("queued", "running"):
                return False
            self._conn.execute(
                "UPDATE jobs SET status = 'cancelled', stage = 'cancelled', finished_at = ? WHERE id = ?",
                (now, job_id),
            )
            if row["status"] == "queued":
                self._conn.execute(
                    "UPDATE library_items SET status = 'needs_target', updated_at = ? WHERE id = ? AND status = 'queued'",
                    (now, int(row["item_id"])),
                )
            self._conn.commit()
            return True

    def reset_interrupted_jobs(self) -> int:
        now = _now()
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, item_id FROM jobs WHERE status = 'running'"
            ).fetchall()
            if not rows:
                return 0
            self._conn.execute(
                "UPDATE jobs SET status = 'queued', stage = 'queued', progress = 0.0, started_at = NULL WHERE status = 'running'"
            )
            for r in rows:
                self._conn.execute(
                    "UPDATE library_items SET status = 'queued', updated_at = ? WHERE id = ?",
                    (now, int(r["item_id"])),
                )
            self._conn.commit()
            return len(rows)

    def append_job_log(self, job_id: int, stage: str, message: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO job_logs(job_id, stage, message, created_at) VALUES (?,?,?,?)",
                (job_id, stage, message, _now()),
            )
            self._conn.commit()

    def get_job_logs(self, job_id: int, limit: int = 200) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, job_id, stage, message, created_at FROM job_logs WHERE job_id = ? ORDER BY id DESC LIMIT ?",
                (job_id, int(limit)),
            ).fetchall()
            return [dict(r) for r in reversed(rows)]

    def register_series_alias(self, alias_key: str, canonical_key: str) -> None:
        if not alias_key or not canonical_key:
            return
        with self._lock:
            prev = self._conn.execute(
                "SELECT canonical_key FROM series_aliases WHERE alias_key = ?",
                (alias_key,),
            ).fetchone()
            if prev is not None and str(prev["canonical_key"]) != canonical_key:
                old_canon = str(prev["canonical_key"])
                self._conn.execute(
                    "INSERT OR REPLACE INTO series_aliases(alias_key, canonical_key) VALUES (?, ?)",
                    (old_canon, canonical_key),
                )
                # Preserve existing glossary entries under the new canonical folder key
                self._conn.execute(
                    "INSERT OR IGNORE INTO series_glossaries(series_key, src_term, tgt_term, source, updated_at) "
                    "SELECT ?, src_term, tgt_term, source, updated_at FROM series_glossaries WHERE series_key = ?",
                    (canonical_key, old_canon),
                )
            self._conn.execute(
                "INSERT OR REPLACE INTO series_aliases(alias_key, canonical_key) VALUES (?, ?)",
                (alias_key, canonical_key),
            )
            self._conn.commit()

    def resolve_series_key(self, key: str) -> str:
        if not key:
            return key
        current = key
        with self._lock:
            for _ in range(5):
                row = self._conn.execute(
                    "SELECT canonical_key FROM series_aliases WHERE alias_key = ?",
                    (current,),
                ).fetchone()
                if row is None or str(row["canonical_key"]) == current:
                    break
                current = str(row["canonical_key"])
        return current

    def get_glossary(self, series_key: str) -> dict[str, str]:
        canon = self.resolve_series_key(series_key)
        with self._lock:
            rows = self._conn.execute(
                "SELECT src_term, tgt_term FROM series_glossaries WHERE series_key = ? ORDER BY src_term ASC",
                (canon,),
            ).fetchall()
            return {str(r["src_term"]): str(r["tgt_term"]) for r in rows}

    def set_glossary(self, series_key: str, terms: dict[str, str], source: str = "user") -> None:
        canon = self.resolve_series_key(series_key)
        now = _now()
        with self._lock:
            self._conn.execute("DELETE FROM series_glossaries WHERE series_key = ?", (canon,))
            for src, tgt in terms.items():
                s = str(src).strip()
                t = str(tgt).strip()
                if s and t:
                    self._conn.execute(
                        "INSERT INTO series_glossaries(series_key, src_term, tgt_term, source, updated_at) VALUES (?,?,?,?,?)",
                        (canon, s, t, source, now),
                    )
            self._conn.commit()

    def merge_auto_glossary(self, series_key: str, terms: dict[str, str]) -> int:
        """Insert auto-discovered terms only when no case-insensitive match exists."""
        canon = self.resolve_series_key(series_key)
        now = _now()
        added = 0
        with self._lock:
            existing_low = {
                str(r["src_term"]).strip().lower()
                for r in self._conn.execute(
                    "SELECT src_term FROM series_glossaries WHERE series_key = ?", (canon,)
                ).fetchall()
            }
            for src, tgt in terms.items():
                s = str(src).strip()
                t = str(tgt).strip()
                if not s or not t or s.lower() in existing_low:
                    continue
                cur = self._conn.execute(
                    "INSERT OR IGNORE INTO series_glossaries(series_key, src_term, tgt_term, source, updated_at) VALUES (?,?,?,'auto',?)",
                    (canon, s, t, now),
                )
                if cur.rowcount > 0:
                    existing_low.add(s.lower())
                    added += cur.rowcount
            self._conn.commit()
        return added

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except sqlite3.Error:
                pass
