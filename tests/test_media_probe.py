"""Tests for video_utils.probe_media dispositions and subforge.media_probe decision matrix."""

from pathlib import Path
from unittest.mock import MagicMock, patch
import json
import pytest

import video_utils as vu
from subforge.media_probe import (
    SidecarSubtitle,
    evaluate_media_file,
    normalize_lang,
    scan_sidecars,
)


class TestNormalizeLang:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("en", "en"),
            ("eng", "en"),
            ("en-US", "en"),
            ("en_GB", "en"),
            ("English", "en"),
            ("ru", "ru"),
            ("rus", "ru"),
            ("ru-RU", "ru"),
            ("russian", "ru"),
            ("рус", "ru"),
            ("", ""),
        ],
    )
    def test_normalizes_bcp47_and_iso639(self, raw, expected):
        assert normalize_lang(raw) == expected


class TestSubtitleDecisionMatrix:
    def test_review_focus_ru_forced_and_en_sdh_only(self):
        # Review Focus #2:
        # Movie has RU forced (signs) + EN commentary + EN SDH subrip.
        # Must NOT skip as has_target, must NOT pick commentary, MUST select EN SDH!
        probe = vu.MediaProbeResult(
            video_path="/media/Films/Movie.mkv",
            audio_languages=["eng"],
            subtitle_tracks=[
                vu.SubtitleTrack(
                    index=1, sub_index=0, codec_name="subrip",
                    language="rus", title="Russian Forced",
                    is_text=True, is_image=False, is_forced=True,
                ),
                vu.SubtitleTrack(
                    index=2, sub_index=1, codec_name="subrip",
                    language="eng", title="Director Commentary",
                    is_text=True, is_image=False, is_commentary=True,
                ),
                vu.SubtitleTrack(
                    index=3, sub_index=2, codec_name="subrip",
                    language="en-US", title="English (SDH)",
                    is_text=True, is_image=False, is_hearing_impaired=True,
                ),
            ],
        )
        decision = evaluate_media_file(
            probe, sidecars=[], source_lang="en", target_lang="ru"
        )
        assert decision.status == "needs_target"
        assert decision.selected_source_kind == "embedded"
        assert decision.selected_sub_index == 2

    def test_sidecar_stem_collision_ignores_extended_and_part2(self, tmp_path):
        video = tmp_path / "Movie.2024.mkv"
        video.write_bytes(b"")
        (tmp_path / "Movie.2024.Extended.ru.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nExtended\n", encoding="utf-8")
        (tmp_path / "Movie.2024.Part2.en.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nPart2\n", encoding="utf-8")
        assert scan_sidecars(video) == []

    def test_bracketed_forced_and_cc_markers_and_designs_non_match(self):
        assert vu._title_has_regex("English (Forced)", vu._FORCED_RE) is True
        assert vu._title_has_regex("[CC]", vu._HI_RE) is True
        assert vu._title_has_regex("Grand Designs", vu._FORCED_RE) is False

    def test_sidecar_ru_forced_does_not_skip_but_full_ru_skips(self, tmp_path):
        video = tmp_path / "Dune.2024.mkv"
        video.write_bytes(b"")
        (tmp_path / "Dune.2024.ru.forced.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nЗнак\n", encoding="utf-8")
        (tmp_path / "Dune.2024.en.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nHello\n", encoding="utf-8")

        sidecars = scan_sidecars(video)
        probe = vu.MediaProbeResult(video_path=str(video), audio_languages=["eng"], subtitle_tracks=[])
        d1 = evaluate_media_file(probe, sidecars, source_lang="en", target_lang="ru")
        assert d1.status == "needs_target"
        assert d1.selected_source_kind == "sidecar"
        assert d1.selected_source_path.endswith("Dune.2024.en.srt")

        (tmp_path / "Dune.2024.ru.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nПривет\n", encoding="utf-8")
        sidecars2 = scan_sidecars(video)
        d2 = evaluate_media_file(probe, sidecars2, source_lang="en", target_lang="ru")
        assert d2.status == "has_target"

        # Upgrade webhook must re-translate even if .ru.srt already exists
        d3 = evaluate_media_file(probe, sidecars2, source_lang="en", target_lang="ru", is_upgrade=True)
        assert d3.status == "needs_target"
        assert d3.reason == "upgrade_retranslate"

    def test_ru_audio_policy_toggle(self):
        probe = vu.MediaProbeResult(
            video_path="/media/Films/Substance.mkv",
            audio_languages=["rus", "eng"],
            subtitle_tracks=[
                vu.SubtitleTrack(index=2, sub_index=0, codec_name="subrip", language="eng", title="", is_text=True, is_image=False)
            ],
        )
        d_default = evaluate_media_file(probe, [], source_lang="en", target_lang="ru", skip_if_target_audio=False)
        assert d_default.status == "needs_target"
        assert d_default.has_target_audio is True

        d_skip = evaluate_media_file(probe, [], source_lang="en", target_lang="ru", skip_if_target_audio=True)
        assert d_skip.status == "skipped_audio"

    def test_no_subs_and_image_only_subs(self):
        p_none = vu.MediaProbeResult(video_path="/a.mkv", audio_languages=["eng"], subtitle_tracks=[])
        assert evaluate_media_file(p_none, []).status == "no_source_subs"

        p_pgs = vu.MediaProbeResult(
            video_path="/b.mkv",
            audio_languages=["eng"],
            subtitle_tracks=[
                vu.SubtitleTrack(index=2, sub_index=0, codec_name="hdmv_pgs_subtitle", language="eng", title="", is_text=False, is_image=True)
            ],
        )
        assert evaluate_media_file(p_pgs, []).status == "unsupported_image_subs"

    def test_priority_prefers_standard_subrip_over_ass_and_sdh(self):
        probe = vu.MediaProbeResult(
            video_path="/c.mkv",
            audio_languages=["eng"],
            subtitle_tracks=[
                vu.SubtitleTrack(index=1, sub_index=0, codec_name="ass", language="eng", title="", is_text=True, is_image=False),
                vu.SubtitleTrack(index=2, sub_index=1, codec_name="subrip", language="eng", title="SDH", is_text=True, is_image=False, is_hearing_impaired=True),
                vu.SubtitleTrack(index=3, sub_index=2, codec_name="subrip", language="eng", title="Full", is_text=True, is_image=False),
            ],
        )
        d = evaluate_media_file(probe, [])
        assert d.status == "needs_target"
        assert d.selected_sub_index == 2

    def test_extract_subtitle_rejects_negative_sub_index(self, tmp_path):
        video = tmp_path / "x.mkv"
        video.write_bytes(b"")
        with pytest.raises(ValueError):
            vu.extract_subtitle_track(str(video), -1, str(tmp_path / "out.srt"))


class TestProbeMediaDispositions:
    def test_parses_audio_and_subtitle_dispositions(self, tmp_path):
        video = tmp_path / "movie.mkv"
        video.write_bytes(b"")
        fake_json = {
            "format": {"duration": "5400.5"},
            "streams": [
                {"index": 0, "codec_type": "video", "codec_name": "hevc"},
                {"index": 1, "codec_type": "audio", "codec_name": "eac3", "tags": {"language": "eng"}},
                {"index": 2, "codec_type": "audio", "codec_name": "ac3", "tags": {"language": "rus"}},
                {
                    "index": 3, "codec_type": "subtitle", "codec_name": "subrip",
                    "tags": {"language": "rus", "title": "Signs"},
                    "disposition": {"forced": 1, "default": 1, "hearing_impaired": 0, "comment": 0},
                },
                {
                    "index": 4, "codec_type": "subtitle", "codec_name": "subrip",
                    "tags": {"language": "eng", "title": "SDH"},
                    "disposition": {"forced": 0, "default": 0, "hearing_impaired": 1, "comment": 0},
                },
            ],
        }
        mock_run = MagicMock(returncode=0, stdout=json.dumps(fake_json), stderr="")
        with patch("video_utils.check_ffmpeg_available", return_value=True), \
             patch("video_utils.subprocess.run", return_value=mock_run):
            res = vu.probe_media(str(video))

        assert res.audio_languages == ["eng", "rus"]
        assert res.duration_seconds == 5400.5
        assert len(res.subtitle_tracks) == 2
        assert res.subtitle_tracks[0].is_forced is True
        assert res.subtitle_tracks[0].is_default is True
        assert res.subtitle_tracks[1].is_hearing_impaired is True
