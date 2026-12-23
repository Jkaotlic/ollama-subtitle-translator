"""Tests for subforge.queue_worker (single-worker queue, QE gate, atomic writes, recovery)."""

from pathlib import Path
from unittest.mock import MagicMock
import pytest

from subforge.config import AppConfig, MediaRoot
from subforge.db import StateStore
from subforge.queue_worker import EventBus, QueueWorker
import translate_srt as ts


def _make_srt(path: Path, lines: list[str]) -> None:
    blocks = []
    for i, text in enumerate(lines, 1):
        blocks.append(f"{i}\n00:00:{i:02d},000 --> 00:00:{i:02d},900\n{text}\n")
    path.write_text("\n".join(blocks), encoding="utf-8")


class _StubTranslator:
    """Deterministic fake translator recording flags and returning configured output."""

    def __init__(self, translations: list[str], report: ts.QualityReport, **kwargs):
        self.init_kwargs = kwargs
        self._translations = list(translations)
        self._report = report
        self._cache_hits = 3
        self.unloaded = False
        self.closed = False
        self.glossary = dict(kwargs.get("glossary") or {})

    def analyze_context(self, texts):
        return "Drama"

    def generate_glossary(self, texts):
        return {"Lumon": "ЛЮМОН_АВТО", "NewTerm": "НовыйТермин"}

    def translate_batch(self, texts, max_chars=2000, on_progress=None, on_phase=None, parallel_chunks=1):
        if on_progress:
            on_progress(len(texts), len(texts))
        return list(self._translations)

    def estimate_quality(self, originals, translations, use_llm_judge=True):
        return [5 if i == 0 else 4 for i in range(len(originals))]

    def retranslate_weak(self, originals, translations, scores, threshold=3, use_back_translation=False):
        return list(translations)

    def unload_own_models(self):
        self.unloaded = True

    def close(self):
        self.closed = True


class TestQueueWorker:
    def test_review_focus_upgrade_backs_up_existing_bypasses_tm_and_keeps_orphans(self, tmp_path):
        # Review Focus #3
        movies = tmp_path / "Films"
        movies.mkdir()
        video = movies / "Dune.2024.Remux.mkv"
        video.write_bytes(b"vid")
        en_srt = movies / "Dune.2024.Remux.en.srt"
        _make_srt(en_srt, ["Hello there.", "Follow me."])
        old_ru = movies / "Dune.2024.Remux.ru.srt"
        old_ru.write_text("OLD RU", encoding="utf-8")
        orphan = movies / "Dune.2024.WEB-DL.ru.srt"
        orphan.write_text("ORPHAN", encoding="utf-8")

        cfg = AppConfig(
            data_dir=str(tmp_path / "data"),
            media_roots=[MediaRoot(path=str(movies), kind="movies")],
            source_lang="en",
            target_lang="ru",
        )
        store = StateStore(tmp_path / "data" / "subforge.db")
        bus = EventBus()
        emby = MagicMock()
        emby.notify_media_updated.return_value = True
        tg = MagicMock()
        tg.send_job_event.return_value = True
        created = []

        def factory(**kwargs):
            t = _StubTranslator(
                ["Привет.", "Пошли за мной."],
                ts.QualityReport(2, 0, 0, 0.0, 4.5, False, [{"source": "Hello there.", "target": "Привет."}], []),
                **kwargs,
            )
            created.append(t)
            return t

        try:
            item_id = store.upsert_library_item(
                {
                    "resolved_path": str(video.resolve()),
                    "title": "Dune: Part Two",
                    "kind": "movie",
                    "status": "needs_target",
                    "selected_source_kind": "sidecar",
                    "selected_source_path": str(en_srt.resolve()),
                }
            )
            job_id = store.enqueue_job(item_id, str(video.resolve()), "webhook", force=True, skip_tm_read=True)
            worker = QueueWorker(cfg, store, bus, emby=emby, telegram=tg, translator_factory=factory)
            job = store.claim_next_job()
            result = worker.run_one_job(job)

            assert result["status"] == "done"
            assert created[0].init_kwargs["skip_tm_read"] is True
            assert (movies / "Dune.2024.Remux.ru.srt.bak").read_text(encoding="utf-8") == "OLD RU"
            assert "Привет." in old_ru.read_text(encoding="utf-8")
            assert orphan.read_text(encoding="utf-8") == "ORPHAN"  # orphan NEVER deleted!
            emby.notify_media_updated.assert_called_once()
            tg.send_job_event.assert_called_once()
            assert created[0].unloaded is True
        finally:
            store.close()

    def test_review_focus_qe_failure_writes_draft_and_skips_emby(self, tmp_path):
        # Review Focus #4b
        movies = tmp_path / "Films"
        movies.mkdir()
        video = movies / "Bad.mkv"
        video.write_bytes(b"vid")
        en_srt = movies / "Bad.en.srt"
        _make_srt(en_srt, ["One", "Two", "Three", "Four"])

        cfg = AppConfig(
            data_dir=str(tmp_path / "data"),
            media_roots=[MediaRoot(path=str(movies), kind="movies")],
            qe_max_untranslated_ratio=0.20,
        )
        store = StateStore(tmp_path / "data" / "subforge.db")
        bus = EventBus()
        emby = MagicMock()
        tg = MagicMock()

        def factory(**kwargs):
            return _StubTranslator(
                ["Один", "Two", "Three", "Four"],
                ts.QualityReport(4, 3, 3, 0.75, 2.0, False, [], ["high_untranslated_ratio"]),
                **kwargs,
            )

        try:
            item_id = store.upsert_library_item(
                {
                    "resolved_path": str(video.resolve()),
                    "title": "Bad",
                    "kind": "movie",
                    "status": "needs_target",
                    "selected_source_kind": "sidecar",
                    "selected_source_path": str(en_srt.resolve()),
                }
            )
            store.enqueue_job(item_id, str(video.resolve()), "manual")
            worker = QueueWorker(cfg, store, bus, emby=emby, telegram=tg, translator_factory=factory)
            job = store.claim_next_job()
            res = worker.run_one_job(job)

            assert res["status"] == "needs_review"
            assert not (movies / "Bad.ru.srt").exists()
            assert (movies / "Bad.ru.srt.draft").exists()
            emby.notify_media_updated.assert_not_called()
            tg.send_job_event.assert_called_once()
            assert tg.send_job_event.call_args[0][0] == "needs_review"

            # User accepts draft
            emby.notify_media_updated.return_value = True
            promoted = worker.accept_draft(item_id)
            assert promoted == movies / "Bad.ru.srt"
            assert promoted.exists()
            assert not (movies / "Bad.ru.srt.draft").exists()
            assert store.get_library_item(item_id)["status"] == "done"
            emby.notify_media_updated.assert_called_once()
        finally:
            store.close()

    def test_review_focus_startup_recovery_and_non_fatal_emby_telegram(self, tmp_path):
        # Review Focus #4a + #5
        movies = tmp_path / "Films"
        movies.mkdir()
        video = movies / "Good.mkv"
        video.write_bytes(b"vid")
        en_srt = movies / "Good.en.srt"
        _make_srt(en_srt, ["Hello."])

        cfg = AppConfig(
            data_dir=str(tmp_path / "data"),
            media_roots=[MediaRoot(path=str(movies), kind="movies")],
        )
        store = StateStore(tmp_path / "data" / "subforge.db")
        bus = EventBus()
        emby = MagicMock()
        emby.notify_media_updated.return_value = False
        tg = MagicMock()
        tg.send_job_event.return_value = False

        def factory(**kwargs):
            return _StubTranslator(
                ["Привет."],
                ts.QualityReport(1, 0, 0, 0.0, 5.0, False, [], []),
                **kwargs,
            )

        try:
            item_id = store.upsert_library_item(
                {
                    "resolved_path": str(video.resolve()),
                    "title": "Good",
                    "kind": "movie",
                    "status": "needs_target",
                    "selected_source_kind": "sidecar",
                    "selected_source_path": str(en_srt.resolve()),
                }
            )
            jid = store.enqueue_job(item_id, str(video.resolve()), "manual")
            store.update_job(jid, status="running")

            assert store.reset_interrupted_jobs() == 1
            assert store.get_job(jid)["status"] == "queued"

            worker = QueueWorker(cfg, store, bus, emby=emby, telegram=tg, translator_factory=factory)
            job = store.claim_next_job()
            res = worker.run_one_job(job)
            assert res["status"] == "done"
            assert res["emby_synced"] is False
            assert (movies / "Good.ru.srt").exists()
        finally:
            store.close()

    def test_cancel_during_verify_skips_write_and_emby(self, tmp_path):
        movies = tmp_path / "Films"
        movies.mkdir()
        video = movies / "CancelMe.mkv"
        video.write_bytes(b"vid")
        en_srt = movies / "CancelMe.en.srt"
        _make_srt(en_srt, ["Hello."])

        cfg = AppConfig(
            data_dir=str(tmp_path / "data"),
            media_roots=[MediaRoot(path=str(movies), kind="movies")],
        )
        store = StateStore(tmp_path / "data" / "subforge.db")
        bus = EventBus()
        emby = MagicMock()
        holder = {}

        class CancellingTranslator(_StubTranslator):
            def estimate_quality(self, originals, translations, use_llm_judge=True):
                holder["worker"].request_cancel(holder["job_id"])
                return [5]

        def factory(**kwargs):
            return CancellingTranslator(
                ["Привет."],
                ts.QualityReport(1, 0, 0, 0.0, 5.0, False, [], []),
                **kwargs,
            )

        try:
            item_id = store.upsert_library_item(
                {
                    "resolved_path": str(video.resolve()),
                    "title": "CancelMe",
                    "kind": "movie",
                    "status": "needs_target",
                    "selected_source_kind": "sidecar",
                    "selected_source_path": str(en_srt.resolve()),
                }
            )
            jid = store.enqueue_job(item_id, str(video.resolve()), "manual")
            worker = QueueWorker(cfg, store, bus, emby=emby, translator_factory=factory)
            holder["worker"] = worker
            holder["job_id"] = jid
            job = store.claim_next_job()
            res = worker.run_one_job(job)

            assert res["status"] == "cancelled"
            assert not (movies / "CancelMe.ru.srt").exists()
            emby.notify_media_updated.assert_not_called()
        finally:
            store.close()

    def test_phase_a_b_metadata_polish_normalize_and_real_qe_score(self, tmp_path):
        movies = tmp_path / "Serials" / "MobLand"
        movies.mkdir(parents=True)
        video = movies / "MobLand.S02E04.mkv"
        video.write_bytes(b"vid")
        en_srt = movies / "MobLand.S02E04.en.srt"
        _make_srt(en_srt, ["He wants a sit.", "Nothing-- if you wait."])

        cfg = AppConfig(
            data_dir=str(tmp_path / "data"),
            media_roots=[MediaRoot(path=str(tmp_path / "Serials"), kind="series")],
            use_context_analysis=True,
            use_polish_pass=True,
            use_llm_judge=True,
            use_back_translation=True,
            translation_style="uncensored",
        )
        cfg.main_llm.model = "gemma4:12b"
        cfg.aux_llm.model = "qwen3.5:9b"

        store = StateStore(tmp_path / "data" / "subforge.db")
        bus = EventBus()
        sonarr = MagicMock()
        sonarr.get_series_metadata.return_value = {
            "title": "MobLand",
            "year": 2025,
            "genres": ["Crime", "Drama"],
            "overview": "London crime families.",
            "episode_title": "Blank Curtain",
            "episode_overview": "A tense sit-down.",
        }
        order = []
        created = []

        class PhaseTranslator:
            def __init__(self, **kwargs):
                self.init_kwargs = kwargs
                self.glossary = {}
                self._cache_hits = 0

            def analyze_context(self, texts):
                order.append("analyze_context")
                return "crime drama"

            def generate_glossary(self, texts):
                order.append("generate_glossary")
                return {}

            def translate_batch(self, texts, max_chars=2000, on_progress=None, parallel_chunks=1):
                order.append("translate_batch")
                return ['<i class="subtitle">Он хочет сесть.</i>', "Ничего-- если ждать."]

            def _unload_model(self, model_name, provider=None):
                order.append(f"unload:{model_name}")

            def polish_batch(self, originals, translations):
                order.append("polish_batch")
                return ['<i class="subtitle">Он хочет сходку.</i>', "Ничего-- если ждать."]

            def estimate_quality(self, originals, translations, use_llm_judge=True):
                order.append(("estimate_quality", len(originals), use_llm_judge))
                # First pass scores 2 and 4; re-score of single weak seg returns 3 (avg must be 3.5, NOT 5.0!)
                if len(originals) == 2:
                    return [2, 4]
                return [3]

            def retranslate_weak(self, originals, translations, scores, threshold=3, use_back_translation=False, use_aux_for_small=False):
                order.append(("retranslate_weak", use_back_translation, use_aux_for_small))
                return ['<i class="subtitle">Он хочет встречу.</i>', translations[1]]

            def unload_own_models(self):
                order.append("unload_own_models")

            def close(self):
                order.append("close")

        def factory(**kwargs):
            t = PhaseTranslator(**kwargs)
            created.append(t)
            return t

        try:
            item_id = store.upsert_library_item(
                {
                    "resolved_path": str(video.resolve()),
                    "title": "MobLand · S02E04",
                    "kind": "series",
                    "source_app": "sonarr",
                    "media_id": 35,
                    "season": 2,
                    "episode": 4,
                    "status": "needs_target",
                    "selected_source_kind": "sidecar",
                    "selected_source_path": str(en_srt.resolve()),
                }
            )
            store.enqueue_job(item_id, str(video.resolve()), "manual")
            worker = QueueWorker(cfg, store, bus, sonarr=sonarr, translator_factory=factory)
            job = store.claim_next_job()
            res = worker.run_one_job(job)

            assert res["status"] == "done"
            assert created[0].init_kwargs["genre"] == "crime"
            assert created[0].init_kwargs["translation_style"] == "uncensored"
            assert "MobLand (2025)" in created[0].init_kwargs["context"]
            assert order.index("analyze_context") < order.index("translate_batch") < order.index("unload:gemma4:12b") < order.index("polish_batch")
            assert ("retranslate_weak", True, True) in order
            assert res["qe_score"] == 3.5  # NOT overwritten to 5.0!
            written = (movies / "MobLand.S02E04.ru.srt").read_text(encoding="utf-8")
            assert "<i>Он хочет встречу.</i>" in written
            assert "Ничего — если ждать." in written
        finally:
            store.close()
