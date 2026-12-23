"""Language normalization, sidecar subtitle scanning, and auto-translate decision matrix."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from video_utils import MediaProbeResult, SubtitleTrack

SIDEBAR_SUB_EXTENSIONS = {".srt", ".ass", ".ssa", ".vtt"}

_LANG_MAP = {
    "en": "en", "eng": "en", "english": "en", "англ": "en", "английский": "en",
    "ru": "ru", "rus": "ru", "russian": "ru", "рус": "ru", "русский": "ru",
    "de": "de", "deu": "de", "ger": "de", "german": "de",
    "fr": "fr", "fra": "fr", "fre": "fr", "french": "fr",
    "es": "es", "spa": "es", "spanish": "es",
    "it": "it", "ita": "it", "italian": "it",
    "pt": "pt", "por": "pt", "portuguese": "pt",
    "ja": "ja", "jpn": "ja", "japanese": "ja",
    "ko": "ko", "kor": "ko", "korean": "ko",
    "zh": "zh", "zho": "zh", "chi": "zh", "chinese": "zh",
    "uk": "uk", "ukr": "uk", "ukrainian": "uk",
    "pl": "pl", "pol": "pl", "polish": "pl",
    "nl": "nl", "nld": "nl", "dut": "nl", "dutch": "nl",
    "tr": "tr", "tur": "tr", "turkish": "tr",
    "ar": "ar", "ara": "ar", "arabic": "ar",
}

_TOKEN_SPLIT_RE = re.compile(r"[._\-\s()\[\]]+")
_CODEC_PRIORITY = {
    "subrip": 10,
    "text": 15,
    "ass": 20,
    "ssa": 20,
    "webvtt": 30,
    "mov_text": 40,
}


def normalize_lang(tag: str) -> str:
    """Normalize ISO 639-1/2/3, BCP-47 (en-US, ru_RU), or display name to 2-letter code."""
    if not tag:
        return ""
    raw = str(tag).strip().lower()
    if raw in _LANG_MAP:
        return _LANG_MAP[raw]
    primary = raw.replace("_", "-").split("-", 1)[0]
    if primary in _LANG_MAP:
        return _LANG_MAP[primary]
    return primary if len(primary) == 2 and primary.isalpha() else raw


@dataclass
class SidecarSubtitle:
    path: Path
    lang: str
    ext: str
    is_forced: bool = False
    is_sdh: bool = False
    is_commentary: bool = False


@dataclass
class SubtitleDecision:
    status: str  # needs_target | has_target | skipped_audio | unsupported_image_subs | no_source_subs
    reason: str
    selected_source_kind: str | None = None  # "embedded" | "sidecar" | None
    selected_source_path: str | None = None
    selected_sub_index: int | None = None
    has_target_audio: bool = False
    tracks_summary: dict[str, Any] = field(default_factory=dict)


_ALLOWED_QUALIFIERS = {
    "forced", "signs", "songs", "sdh", "hi", "cc", "default", "full",
    "sub", "subs", "utf8", "commentary", "надписи", "комментарий", "комментарии",
}
_REGION_SUBTAGS = {
    "us", "gb", "uk", "ca", "au", "ru", "mx", "es", "br", "pt", "de", "fr",
    "it", "jp", "kr", "cn", "tw", "hans", "hant", "latn", "cyrl",
}


def scan_sidecars(video_path: Path) -> list[SidecarSubtitle]:
    """Scan the video's parent directory for sibling subtitle files matching its stem.

    Rejects unrelated sibling editions (e.g. `Movie.2024.Extended.ru.srt` for `Movie.2024.mkv`)
    by requiring every token in `remainder` to be a valid language/region tag,
    known subtitle qualifier, or numeric index.
    """
    parent = video_path.parent
    if not parent.exists():
        return []
    stem = video_path.stem
    stem_low = stem.lower()
    found: list[SidecarSubtitle] = []
    for entry in parent.iterdir():
        if not entry.is_file():
            continue
        ext = entry.suffix.lower()
        if ext not in SIDEBAR_SUB_EXTENSIONS:
            continue
        name_no_ext = entry.stem
        if not name_no_ext.lower().startswith(stem_low):
            continue
        remainder = name_no_ext[len(stem):]
        if remainder and remainder[0] not in (".", "_", "-", " "):
            continue
        tokens = [t.lower() for t in _TOKEN_SPLIT_RE.split(remainder) if t]
        lang = ""
        valid = True
        for tok in tokens:
            if tok in _LANG_MAP:
                if not lang:
                    lang = _LANG_MAP[tok]
                continue
            if tok in _ALLOWED_QUALIFIERS or tok in _REGION_SUBTAGS or tok.isdigit():
                continue
            valid = False
            break
        if not valid:
            continue
        if not lang:
            for part in remainder.split("."):
                norm = normalize_lang(part)
                if norm in _LANG_MAP.values():
                    lang = norm
                    break
        tok_set = set(tokens)
        found.append(
            SidecarSubtitle(
                path=entry,
                lang=lang,
                ext=ext,
                is_forced=bool(tok_set & {"forced", "signs", "надписи"}),
                is_sdh=bool(tok_set & {"sdh", "hi", "cc"}),
                is_commentary=bool(tok_set & {"commentary", "комментарий", "комментарии"}),
            )
        )
    return found


def _summarize_tracks(
    probe: MediaProbeResult,
    sidecars: list[SidecarSubtitle],
) -> dict[str, Any]:
    return {
        "audio": list(probe.audio_languages),
        "embedded": [
            {
                "sub_index": t.sub_index,
                "codec": t.codec_name,
                "lang": normalize_lang(t.language) or t.language,
                "title": t.title,
                "is_text": t.is_text,
                "is_image": t.is_image,
                "is_forced": t.is_forced,
                "is_sdh": t.is_hearing_impaired,
                "is_commentary": t.is_commentary,
            }
            for t in probe.subtitle_tracks
        ],
        "sidecars": [
            {
                "name": s.path.name,
                "lang": s.lang,
                "ext": s.ext,
                "is_forced": s.is_forced,
                "is_sdh": s.is_sdh,
                "is_commentary": s.is_commentary,
            }
            for s in sidecars
        ],
    }


def _track_sort_key(t: SubtitleTrack) -> tuple[int, int, int]:
    return (
        1 if t.is_hearing_impaired else 0,
        _CODEC_PRIORITY.get(t.codec_name.lower(), 50),
        t.sub_index,
    )


def _sidecar_sort_key(s: SidecarSubtitle) -> tuple[int, int, str]:
    ext_rank = {".srt": 10, ".ass": 20, ".ssa": 20, ".vtt": 30}.get(s.ext.lower(), 50)
    return (1 if s.is_sdh else 0, ext_rank, s.path.name.lower())


def evaluate_media_file(
    probe: MediaProbeResult,
    sidecars: list[SidecarSubtitle],
    source_lang: str = "en",
    target_lang: str = "ru",
    skip_if_target_audio: bool = False,
    is_upgrade: bool = False,
) -> SubtitleDecision:
    """Apply the SubForge subtitle trigger matrix to a probed media file."""
    src = normalize_lang(source_lang) or "en"
    tgt = normalize_lang(target_lang) or "ru"
    summary = _summarize_tracks(probe, sidecars)

    audio_norm = {normalize_lang(a) for a in probe.audio_languages if a}
    has_target_audio = tgt in audio_norm

    # 1. Check full (non-forced) target subtitles unless this is an Upgrade webhook
    has_embedded_target = any(
        normalize_lang(t.language) == tgt and not t.is_forced and not t.is_commentary
        for t in probe.subtitle_tracks
    )
    has_sidecar_target = any(
        s.lang == tgt and not s.is_forced and not s.is_commentary
        for s in sidecars
    )
    if (has_embedded_target or has_sidecar_target) and not is_upgrade:
        return SubtitleDecision(
            status="has_target",
            reason="target_subs_exist",
            has_target_audio=has_target_audio,
            tracks_summary=summary,
        )

    # 2. Optional skip if target audio track exists
    if skip_if_target_audio and has_target_audio:
        return SubtitleDecision(
            status="skipped_audio",
            reason="target_audio_exists",
            has_target_audio=True,
            tracks_summary=summary,
        )

    # 3. Collect eligible source text tracks (exclude forced & commentary)
    embedded_src_text = [
        t for t in probe.subtitle_tracks
        if normalize_lang(t.language) == src
        and t.is_text
        and not t.is_forced
        and not t.is_commentary
    ]
    sidecar_src = [
        s for s in sidecars
        if s.lang == src and not s.is_forced and not s.is_commentary
    ]

    reason = "upgrade_retranslate" if is_upgrade else "missing_target_subs"

    if embedded_src_text:
        embedded_src_text.sort(key=_track_sort_key)
        chosen = embedded_src_text[0]
        return SubtitleDecision(
            status="needs_target",
            reason=reason,
            selected_source_kind="embedded",
            selected_source_path=probe.video_path,
            selected_sub_index=chosen.sub_index,
            has_target_audio=has_target_audio,
            tracks_summary=summary,
        )

    if sidecar_src:
        sidecar_src.sort(key=_sidecar_sort_key)
        chosen_sc = sidecar_src[0]
        return SubtitleDecision(
            status="needs_target",
            reason=reason,
            selected_source_kind="sidecar",
            selected_source_path=str(chosen_sc.path),
            selected_sub_index=None,
            has_target_audio=has_target_audio,
            tracks_summary=summary,
        )

    # 4. Distinguish image-only source subtitles (ignoring forced/commentary) vs none at all
    has_image_src = any(
        normalize_lang(t.language) == src
        and t.is_image
        and not t.is_forced
        and not t.is_commentary
        for t in probe.subtitle_tracks
    )
    if has_image_src:
        return SubtitleDecision(
            status="unsupported_image_subs",
            reason="image_only_source_subs",
            has_target_audio=has_target_audio,
            tracks_summary=summary,
        )

    return SubtitleDecision(
        status="no_source_subs",
        reason="no_source_text_subs",
        has_target_audio=has_target_audio,
        tracks_summary=summary,
    )
