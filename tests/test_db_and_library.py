"""Tests for subforge.library (disk-first scan, *arr enrichment, canonical series keys)."""

from pathlib import Path
from unittest.mock import patch
import pytest

from subforge.config import AppConfig, MediaRoot
from subforge.db import StateStore
from subforge.library import LibraryScanner, compute_series_key
import video_utils as vu


def _fake_probe_map(mapping: dict[str, vu.MediaProbeResult]):
    def _probe(path: str):
        return mapping[str(Path(path).resolve())]
    return _probe


class TestComputeSeriesKey:
    def test_season_subdir_and_flat_show_share_same_key(self, tmp_path):
        root = tmp_path / "Serials"
        ep_s2 = root / "Severance" / "Season 02" / "Severance.S02E01.mkv"
        ep_flat = root / "Severance" / "Severance.S01E01.mkv"
        assert compute_series_key(ep_s2, root) == compute_series_key(ep_flat, root)


class TestLibraryScanner:
    def test_initial_scan_seeds_without_burning_backlog_then_new_file_enqueues(self, tmp_path):
        movies_dir = tmp_path / "Films"
        series_dir = tmp_path / "Serials"
        (movies_dir / "Dune").mkdir(parents=True)
        (series_dir / "Severance" / "Season 02").mkdir(parents=True)
        m1 = movies_dir / "Dune" / "Dune.2024.mkv"
        m2 = movies_dir / "NoSubs.2024.mkv"
        e1 = series_dir / "Severance" / "Season 02" / "Severance.S02E01.mkv"
        for f in (m1, m2, e1):
            f.write_bytes(b"video")

        en_track = vu.SubtitleTrack(index=1, sub_index=0, codec_name="subrip", language="eng", title="", is_text=True, is_image=False)
        probes = {
            str(m1.resolve()): vu.MediaProbeResult(str(m1.resolve()), ["eng"], [en_track]),
            str(m2.resolve()): vu.MediaProbeResult(str(m2.resolve()), ["eng"], []),
            str(e1.resolve()): vu.MediaProbeResult(str(e1.resolve()), ["eng"], [en_track]),
        }

        cfg = AppConfig(
            data_dir=str(tmp_path / "data"),
            media_roots=[
                MediaRoot(path=str(movies_dir), kind="movies"),
                MediaRoot(path=str(series_dir), kind="series"),
            ],
            auto_translate_new_only=True,
        )
        store = StateStore(tmp_path / "data" / "subforge.db")
        try:
            scanner = LibraryScanner(cfg, store)
            with patch("subforge.library.probe_media", side_effect=_fake_probe_map(probes)):
                res1 = scanner.scan_all()

            assert res1["scanned"] == 3
            assert res1["enqueued"] == 0  # Backlog NOT auto-burned on initial seed!
            assert store.get_library_item_by_path(str(m1.resolve()))["status"] == "needs_target"
            assert store.get_library_item_by_path(str(m2.resolve()))["status"] == "no_source_subs"

            # Now a new episode arrives after initial seed
            e2 = series_dir / "Severance" / "Season 02" / "Severance.S02E02.mkv"
            e2.write_bytes(b"video2")
            probes[str(e2.resolve())] = vu.MediaProbeResult(str(e2.resolve()), ["eng"], [en_track])

            with patch("subforge.library.probe_media", side_effect=_fake_probe_map(probes)):
                res2 = scanner.scan_all()

            assert res2["new"] == 1
            assert res2["enqueued"] == 1
            item2 = store.get_library_item_by_path(str(e2.resolve()))
            assert item2["status"] == "queued"
        finally:
            store.close()

    def test_webhook_and_disk_scan_share_canonical_series_glossary(self, tmp_path):
        series_dir = tmp_path / "Serials"
        ep1 = series_dir / "Severance" / "Season 01" / "Severance.S01E01.mkv"
        ep2 = series_dir / "Severance" / "Season 02" / "Severance.S02E02.mkv"
        ep1.parent.mkdir(parents=True)
        ep2.parent.mkdir(parents=True)
        ep1.write_bytes(b"v1")
        ep2.write_bytes(b"v2")

        en_track = vu.SubtitleTrack(index=1, sub_index=0, codec_name="subrip", language="eng", title="", is_text=True, is_image=False)
        probes = {
            str(ep1.resolve()): vu.MediaProbeResult(str(ep1.resolve()), ["eng"], [en_track]),
            str(ep2.resolve()): vu.MediaProbeResult(str(ep2.resolve()), ["eng"], [en_track]),
        }

        cfg = AppConfig(
            data_dir=str(tmp_path / "data"),
            media_roots=[MediaRoot(path=str(series_dir), kind="series")],
            auto_translate_new_only=True,
        )
        store = StateStore(tmp_path / "data" / "subforge.db")
        try:
            scanner = LibraryScanner(cfg, store)
            with patch("subforge.library.probe_media", side_effect=_fake_probe_map(probes)):
                scanner.scan_all()
                scanner.scan_single_file(
                    str(ep2),
                    trigger="webhook",
                    metadata={"source_app": "sonarr", "series_id": 42, "title": "Severance", "season": 2, "episode": 2},
                )

            i1 = store.get_library_item_by_path(str(ep1.resolve()))
            i2 = store.get_library_item_by_path(str(ep2.resolve()))
            assert i1["series_key"] == i2["series_key"]
            assert store.resolve_series_key("sonarr:42") == i1["series_key"]
        finally:
            store.close()
