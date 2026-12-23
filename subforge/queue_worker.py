"""Single-worker persistent queue, 5-stage translation pipeline, QE gate, and SSE EventBus."""

from __future__ import annotations

import inspect
import logging
import os
import queue
import shutil
import tempfile
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable

from subforge.config import AppConfig, validate_path_in_roots
from subforge.db import StateStore
from subforge.integrations import EmbyClient, RadarrClient, SonarrClient, TelegramNotifier, build_media_context
from subforge.media_probe import normalize_lang
from subforge.providers import create_provider
import translate_srt as ts
from video_utils import extract_subtitle_track

logger = logging.getLogger("subforge.worker")

_CODE_TO_NAME = {v: k for k, v in ts.SUPPORTED_LANGUAGES.items()}


def _lang_display(code: str) -> str:
    norm = normalize_lang(code)
    return _CODE_TO_NAME.get(norm, code or "Russian")


def atomic_write_text(target: Path, content: str, backup_existing: bool = False) -> Path:
    """Write UTF-8 text atomically via temp file + os.replace(); optionally create .bak."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if backup_existing and target.exists():
        bak_path = target.with_name(target.name + ".bak")
        shutil.copy2(str(target), str(bak_path))

    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.stem}_", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return target


class EventBus:
    """Thread-safe in-memory pub/sub ring buffer feeding SSE clients."""

    def __init__(self, max_recent: int = 100) -> None:
        self._lock = threading.Lock()
        self._subscribers: list[queue.Queue] = []
        self._recent: deque[dict[str, Any]] = deque(maxlen=max_recent)

    def publish(self, event: dict[str, Any]) -> None:
        enriched = dict(event)
        enriched.setdefault("ts", time.time())
        with self._lock:
            self._recent.append(enriched)
            dead: list[queue.Queue] = []
            for q in self._subscribers:
                try:
                    q.put_nowait(enriched)
                except queue.Full:
                    dead.append(q)
            for q in dead:
                if q in self._subscribers:
                    self._subscribers.remove(q)

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=256)
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def recent(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._recent)
            return items[-limit:]


class QueueWorker:
    """Background worker executing strictly ONE translation job at a time."""

    def __init__(
        self,
        cfg: AppConfig,
        store: StateStore,
        event_bus: EventBus,
        emby: EmbyClient | None = None,
        telegram: TelegramNotifier | None = None,
        radarr: RadarrClient | None = None,
        sonarr: SonarrClient | None = None,
        translator_factory: Callable[..., Any] | None = None,
    ) -> None:
        self.cfg = cfg
        self.store = store
        self.event_bus = event_bus
        self.emby = emby
        self.telegram = telegram
        self.radarr = radarr
        self.sonarr = sonarr
        self._translator_factory = translator_factory or ts.Translator
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._current_job_id: int | None = None
        self._cancel_ids: set[int] = set()
        self._cancel_lock = threading.Lock()

    @property
    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def current_job_id(self) -> int | None:
        return self._current_job_id

    def start(self) -> None:
        if self.is_alive:
            return
        recovered = self.store.reset_interrupted_jobs()
        if recovered:
            logger.info("Recovered %d interrupted job(s) back to queued", recovered)
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="subforge-worker", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 10.0) -> None:
        self._stop_event.set()
        self._wake_event.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)

    def wake(self) -> None:
        self._wake_event.set()

    def request_cancel(self, job_id: int) -> None:
        with self._cancel_lock:
            self._cancel_ids.add(job_id)

    def _is_cancelled(self, job_id: int) -> bool:
        with self._cancel_lock:
            if job_id in self._cancel_ids:
                return True
        job = self.store.get_job(job_id)
        return bool(job and job["status"] == "cancelled")

    def _emit(self, job_id: int, item_id: int, stage: str, progress: float, message: str = "") -> None:
        self.store.update_job(job_id, stage=stage, progress=round(float(progress), 1))
        if message:
            self.store.append_job_log(job_id, stage, message)
        self.event_bus.publish(
            {
                "type": "job_progress",
                "job_id": job_id,
                "item_id": item_id,
                "stage": stage,
                "progress": round(float(progress), 1),
                "message": message,
            }
        )

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            job = self.store.claim_next_job()
            if job is None:
                self._wake_event.wait(timeout=3.0)
                self._wake_event.clear()
                continue
            self._current_job_id = int(job["id"])
            try:
                self.run_one_job(job)
            except Exception as exc:
                logger.exception("Unhandled worker error for job %s: %s", job["id"], exc)
            finally:
                self._current_job_id = None

    def _format_srt_content(self, blocks: list[ts.SrtBlock], translations: list[str]) -> str:
        out_blocks: list[str] = []
        for idx, (blk, text) in enumerate(zip(blocks, translations), 1):
            body = (text or "").strip()
            out_blocks.append(f"{idx}\n{blk.timecode}\n{body}\n")
        return "\n".join(out_blocks)

    def _target_paths(self, video_path: Path) -> tuple[Path, Path]:
        tgt_code = normalize_lang(self.cfg.target_lang) or "ru"
        final_path = video_path.parent / f"{video_path.stem}.{tgt_code}.srt"
        draft_path = video_path.parent / f"{video_path.stem}.{tgt_code}.srt.draft"
        return final_path, draft_path

    def run_one_job(self, job: dict[str, Any]) -> dict[str, Any]:
        """Execute the 5-stage translation & verification pipeline for one claimed job."""
        job_id = int(job["id"])
        item_id = int(job["item_id"])
        t0 = time.time()
        item = self.store.get_library_item(item_id) or {"id": item_id, "resolved_path": job["source_path"], "title": Path(job["source_path"]).stem}
        video_path = Path(job["source_path"])
        final_path, draft_path = self._target_paths(video_path)
        warnings: list[str] = []
        translator = None
        temp_dir: str | None = None

        try:
            # Guard path inside allowed roots
            roots = self.cfg.effective_allowed_roots()
            if roots:
                validate_path_in_roots(str(video_path), roots)

            # Stage 1: Extract
            self._emit(job_id, item_id, "extract", 5, f"Preparing subtitles for {item.get('title', video_path.name)}")
            src_kind = item.get("selected_source_kind") or "embedded"
            src_path_str = item.get("selected_source_path") or str(video_path)
            sub_index = job.get("sub_index") if job.get("sub_index") is not None else item.get("selected_sub_index")

            if src_kind == "sidecar" and src_path_str and Path(src_path_str).exists():
                if roots:
                    validate_path_in_roots(src_path_str, roots)
                srt_path = Path(src_path_str)
                self._emit(job_id, item_id, "extract", 15, f"Using sidecar subtitle {srt_path.name}")
            else:
                if sub_index is None:
                    raise ValueError("No subtitle stream index selected for embedded extraction")
                temp_dir = tempfile.mkdtemp(prefix="subforge_ext_")
                srt_path = Path(temp_dir) / "extracted.srt"
                extract_subtitle_track(str(video_path), int(sub_index), str(srt_path))
                self._emit(job_id, item_id, "extract", 15, f"Extracted embedded track #{sub_index}")

            raw_text, _enc = ts.read_srt_file(srt_path)
            blocks = ts.parse_srt(raw_text)
            if not blocks:
                raise ValueError("Subtitle file contains 0 valid segments")
            originals = [b.text() for b in blocks]

            if self._is_cancelled(job_id):
                return self._finish_cancelled(job_id, item_id)

            # Stage 2: Metadata, Glossary & Context (Phase A — main_llm stays warm)
            self._emit(job_id, item_id, "glossary", 22, "Loading metadata, series glossary, and LLM providers")
            series_key = item.get("series_key") or ""
            glossary = self.store.get_glossary(series_key) if series_key else {}

            meta: dict[str, Any] = {}
            try:
                src_app = item.get("source_app") or ""
                media_id = item.get("media_id")
                if src_app == "radarr" and self.radarr is not None and media_id:
                    meta = self.radarr.get_movie_metadata(int(media_id))
                elif src_app == "sonarr" and self.sonarr is not None and media_id:
                    meta = self.sonarr.get_series_metadata(
                        int(media_id),
                        season=item.get("season"),
                        episode=item.get("episode"),
                    )
            except Exception as exc:
                logger.debug("Metadata fetch skipped for item %s: %s", item_id, exc)
            media_context, mapped_genre = build_media_context(meta)

            main_provider = create_provider(self.cfg.main_llm)
            same_provider = (
                self.cfg.aux_llm.kind == self.cfg.main_llm.kind
                and self.cfg.aux_llm.base_url == self.cfg.main_llm.base_url
                and self.cfg.aux_llm.api_key == self.cfg.main_llm.api_key
            )
            aux_provider = main_provider if same_provider else create_provider(self.cfg.aux_llm)
            tm_path = Path(self.cfg.data_dir) / "translation_memory.db" if self.cfg.use_tm else None
            if tm_path is not None:
                tm_path.parent.mkdir(parents=True, exist_ok=True)

            t_kwargs: dict[str, Any] = {
                "model": self.cfg.main_llm.model,
                "aux_model": self.cfg.aux_llm.model,
                "source_lang": _lang_display(self.cfg.source_lang),
                "target_lang": _lang_display(self.cfg.target_lang),
                "glossary": glossary,
                "tm_path": tm_path,
                "main_provider": main_provider,
                "aux_provider": aux_provider,
                "skip_tm_read": bool(job.get("skip_tm_read") or job.get("force")),
                "unload_between_stages": self.cfg.unload_between_stages,
                "num_ctx": self.cfg.main_llm.num_ctx,
                "context": media_context,
                "genre": mapped_genre,
                "translation_style": self.cfg.translation_style,
            }
            translator = self._translator_factory(**t_kwargs)

            if self.cfg.use_context_analysis and hasattr(translator, "analyze_context"):
                try:
                    self._emit(job_id, item_id, "glossary", 24, "Analyzing dialogue context and tone")
                    translator.analyze_context(originals)
                except Exception as exc:
                    warnings.append(f"context_analysis_failed: {exc}")

            if self.cfg.use_auto_glossary and series_key:
                try:
                    auto_terms = translator.generate_glossary(originals)
                    if auto_terms:
                        added = self.store.merge_auto_glossary(series_key, auto_terms)
                        if added:
                            self._emit(job_id, item_id, "glossary", 28, f"Merged {added} new glossary term(s)")
                        translator.glossary = self.store.get_glossary(series_key)
                except Exception as exc:
                    warnings.append(f"auto_glossary_failed: {exc}")

            if self._is_cancelled(job_id):
                return self._finish_cancelled(job_id, item_id)

            # Stage 3: Translate (Phase A — main_llm)
            self._emit(job_id, item_id, "translate", 32, f"Translating {len(originals)} segment(s) with {self.cfg.main_llm.model}")

            def _on_prog(done: int, total: int) -> None:
                pct = 32.0 + (45.0 * done / max(1, total))
                self._emit(job_id, item_id, "translate", pct)

            translations = translator.translate_batch(
                originals,
                max_chars=2000,
                on_progress=_on_prog,
                parallel_chunks=1,
            )

            if self._is_cancelled(job_id):
                return self._finish_cancelled(job_id, item_id)

            # Transition Phase A -> Phase B: unload main_llm once before loading aux_llm
            dual_models = bool(self.cfg.aux_llm.model and self.cfg.aux_llm.model != self.cfg.main_llm.model)
            if dual_models and self.cfg.unload_between_stages and hasattr(translator, "_unload_model"):
                translator._unload_model(self.cfg.main_llm.model, provider=main_provider)

            # Stage 4: Polish + Cross-Model Verify + CPS + Normalize (Phase B — aux_llm)
            if self.cfg.use_polish_pass and hasattr(translator, "polish_batch"):
                try:
                    self._emit(job_id, item_id, "verify", 80, f"Polishing subtitles with {self.cfg.aux_llm.model}")
                    translations = translator.polish_batch(originals, translations)
                except Exception as exc:
                    warnings.append(f"polish_pass_failed: {exc}")

            if self._is_cancelled(job_id):
                return self._finish_cancelled(job_id, item_id)

            self._emit(job_id, item_id, "verify", 86, "Running cross-model quality verification (QE)")
            scores = translator.estimate_quality(
                originals,
                translations,
                use_llm_judge=self.cfg.use_llm_judge,
            )
            weak_indices = [i for i, s in enumerate(scores) if s < 3]
            if weak_indices:
                self._emit(job_id, item_id, "verify", 90, f"Retranslating {len(weak_indices)} weak segment(s)")
                rt_kwargs: dict[str, Any] = {
                    "threshold": 3,
                    "use_back_translation": self.cfg.use_back_translation,
                }
                if dual_models:
                    try:
                        sig = inspect.signature(translator.retranslate_weak)
                        if "use_aux_for_small" in sig.parameters or any(
                            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
                        ):
                            rt_kwargs["use_aux_for_small"] = True
                    except (TypeError, ValueError):
                        pass
                translations = translator.retranslate_weak(originals, translations, scores, **rt_kwargs)
                # Re-score ONLY the retranslated segments so avg_score stays honest (never fake 5.0!)
                re_origs = [originals[i] for i in weak_indices]
                re_trans = [translations[i] for i in weak_indices]
                re_scores = translator.estimate_quality(re_origs, re_trans, use_llm_judge=self.cfg.use_llm_judge)
                for idx, new_sc in zip(weak_indices, re_scores):
                    scores[idx] = new_sc

            if self.cfg.max_cps > 0 and hasattr(translator, "_shorten"):
                try:
                    translations = ts.validate_reading_speed(
                        blocks, translations, translator, max_cps=self.cfg.max_cps
                    )
                except Exception as exc:
                    warnings.append(f"cps_validation_skipped: {exc}")

            target_display = _lang_display(self.cfg.target_lang)
            translations = [ts.normalize_subtitle_text(tr, target_display) for tr in translations]

            report = (
                getattr(translator, "_report", None)
                if hasattr(translator, "_report")
                else ts.build_quality_report(
                    originals=originals,
                    translations=translations,
                    scores=scores,
                    target_lang=_lang_display(self.cfg.target_lang),
                    alignment_failed=(len(originals) != len(translations)),
                )
            )
            warnings.extend(report.warnings)

            srt_output = self._format_srt_content(blocks, translations)
            severe_qe_fail = (
                report.alignment_failed
                or report.untranslated_ratio > self.cfg.qe_max_untranslated_ratio
            )
            duration = round(time.time() - t0, 2)
            tm_hits = int(getattr(translator, "_cache_hits", 0))

            if self._is_cancelled(job_id):
                return self._finish_cancelled(job_id, item_id)

            if severe_qe_fail:
                atomic_write_text(draft_path, srt_output, backup_existing=False)
                warn_msg = (
                    f"QE gate held back output (untranslated={report.untranslated_ratio:.0%}, "
                    f"alignment_failed={report.alignment_failed}); saved draft: {draft_path.name}"
                )
                warnings.append(warn_msg)
                self._emit(job_id, item_id, "needs_review", 100, warn_msg)
                self.store.update_job(
                    job_id,
                    status="needs_review",
                    stage="needs_review",
                    progress=100.0,
                    duration_seconds=duration,
                    tm_hits=tm_hits,
                    qe_score=report.avg_score,
                    emby_synced=False,
                    warnings=warnings,
                    finished_at=time.time(),
                )
                self.store.update_item_status(
                    item_id,
                    "needs_review",
                    draft_path=str(draft_path),
                    qe_score=report.avg_score,
                    qe_warnings=warnings,
                    sample_pairs=report.sample_pairs,
                    emby_synced=False,
                )
                job_after = self.store.get_job(job_id) or {}
                if self.telegram is not None:
                    self.telegram.send_job_event("needs_review", job_after, item)
                return job_after

            # Passing QE -> atomic replace (backup old file on forced/upgrade re-translate)
            atomic_write_text(final_path, srt_output, backup_existing=bool(job.get("force")))
            if draft_path.exists():
                try:
                    draft_path.unlink()
                except OSError:
                    pass

            # Stage 5: Emby notify (non-fatal)
            self._emit(job_id, item_id, "notify", 96, f"Saved {final_path.name}; notifying Emby")
            emby_ok = False
            if self.emby is not None:
                emby_ok = bool(self.emby.notify_media_updated(str(video_path)))
                if not emby_ok and self.cfg.emby.enabled:
                    warnings.append("emby_notify_failed")

            self.store.update_job(
                job_id,
                status="done",
                stage="done",
                progress=100.0,
                duration_seconds=duration,
                tm_hits=tm_hits,
                qe_score=report.avg_score,
                emby_synced=emby_ok,
                warnings=warnings,
                finished_at=time.time(),
            )
            self.store.update_item_status(
                item_id,
                "done",
                output_path=str(final_path),
                draft_path="",
                qe_score=report.avg_score,
                qe_warnings=warnings,
                sample_pairs=report.sample_pairs,
                emby_synced=emby_ok,
            )
            self._emit(job_id, item_id, "done", 100, f"Completed ({duration:.1f}s, QE {report.avg_score:.1f}/5)")

            job_after = self.store.get_job(job_id) or {}
            if self.telegram is not None:
                self.telegram.send_job_event("complete", job_after, item)
            return job_after

        except Exception as exc:
            duration = round(time.time() - t0, 2)
            err_text = str(exc)
            logger.error("Job %s failed: %s", job_id, err_text)
            self.store.update_job(
                job_id,
                status="failed",
                stage="failed",
                error=err_text,
                warnings=warnings,
                duration_seconds=duration,
                finished_at=time.time(),
            )
            self.store.update_item_status(item_id, "failed", reason=err_text)
            self.store.append_job_log(job_id, "failed", err_text)
            self.event_bus.publish(
                {"type": "job_error", "job_id": job_id, "item_id": item_id, "stage": "failed", "message": err_text}
            )
            job_after = self.store.get_job(job_id) or {}
            if self.telegram is not None:
                self.telegram.send_job_event("error", job_after, item)
            return job_after

        finally:
            if translator is not None:
                # Release ONLY SubForge's own main/aux models when queue is idle
                if not self.store.list_jobs(status="queued", limit=1):
                    try:
                        translator.unload_own_models()
                    except Exception:
                        pass
                try:
                    translator.close()
                except Exception:
                    pass
            if temp_dir:
                shutil.rmtree(temp_dir, ignore_errors=True)
            with self._cancel_lock:
                self._cancel_ids.discard(job_id)

    def _finish_cancelled(self, job_id: int, item_id: int) -> dict[str, Any]:
        self.store.update_job(job_id, status="cancelled", stage="cancelled", finished_at=time.time())
        self.store.update_item_status(item_id, "needs_target", reason="cancelled")
        self.event_bus.publish({"type": "job_cancelled", "job_id": job_id, "item_id": item_id})
        return self.store.get_job(job_id) or {}

    def accept_draft(self, item_id: int) -> Path:
        """Promote a held-back .draft subtitle to the live target .srt and notify Emby."""
        item = self.store.get_library_item(item_id)
        if not item:
            raise FileNotFoundError(f"Library item {item_id} not found")
        video_path = Path(item["resolved_path"])
        roots = self.cfg.effective_allowed_roots()
        if roots:
            validate_path_in_roots(str(video_path), roots)
        final_path, default_draft = self._target_paths(video_path)
        draft_path = Path(item["draft_path"]) if item.get("draft_path") else default_draft
        if roots:
            validate_path_in_roots(str(draft_path), roots)
        if not draft_path.exists():
            raise FileNotFoundError(f"Draft file not found: {draft_path}")

        content = draft_path.read_text(encoding="utf-8")
        atomic_write_text(final_path, content, backup_existing=final_path.exists())
        draft_path.unlink()

        emby_ok = bool(self.emby.notify_media_updated(str(video_path))) if self.emby is not None else False
        self.store.update_item_status(
            item_id,
            "done",
            output_path=str(final_path),
            draft_path="",
            emby_synced=emby_ok,
        )
        self.event_bus.publish({"type": "draft_accepted", "item_id": item_id, "output_path": str(final_path)})
        return final_path
