#!/usr/bin/env python3
"""
FFmpeg/ffprobe wrapper for extracting embedded subtitles from video files.
"""

import subprocess
import json
import re
import shutil
import os
import sys
import platform
import logging
import zipfile
import tarfile
import urllib.request
from pathlib import Path
from typing import List
from dataclasses import dataclass

logger = logging.getLogger("video-utils")

# Directory for auto-downloaded / bundled ffmpeg binaries
if getattr(sys, "frozen", False):
    FFMPEG_BIN_DIR = Path(sys.executable).resolve().parent / "bin"
else:
    FFMPEG_BIN_DIR = Path(__file__).parent / "ffmpeg_bin"

# Codecs that can be extracted as text-based SRT
TEXT_CODECS = {"subrip", "ass", "ssa", "mov_text", "webvtt", "text"}

# Image-based codecs that cannot be extracted as text SRT
IMAGE_CODECS = {"hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle", "pgssub"}

SUPPORTED_VIDEO_EXTENSIONS = {".mkv", ".mp4", ".avi", ".mov", ".webm", ".ts", ".m2ts"}

# Docker volume mount path (set via VIDEO_DIR env when running in container)
VIDEO_DIR = os.environ.get("VIDEO_DIR", "")


@dataclass
class SubtitleTrack:
    """One subtitle stream found in a video file."""
    index: int           # absolute stream index in the container
    sub_index: int       # relative subtitle stream index (0, 1, 2...)
    codec_name: str      # e.g. "subrip", "ass", "hdmv_pgs_subtitle"
    language: str        # ISO 639 tag, e.g. "eng", "rus", or ""
    title: str           # stream title metadata, or ""
    is_text: bool        # True if codec is text-extractable
    is_image: bool       # True if codec is image-based
    is_forced: bool = False
    is_default: bool = False
    is_hearing_impaired: bool = False
    is_commentary: bool = False


@dataclass
class MediaProbeResult:
    """Full media stream probe summary for automated subtitle decisions."""
    video_path: str
    audio_languages: List[str]
    subtitle_tracks: List[SubtitleTrack]
    duration_seconds: float = 0.0


def _download_ffmpeg() -> bool:
    """Download static ffmpeg+ffprobe binaries for the current platform."""
    system = platform.system()
    if system == "Windows":
        url = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
    elif system == "Linux":
        url = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linux64-gpl.tar.xz"
    elif system == "Darwin":
        url = "https://evermeet.cx/ffmpeg/getrelease/zip"
    else:
        logger.warning("Unsupported platform for auto-download: %s", system)
        return False

    FFMPEG_BIN_DIR.mkdir(exist_ok=True)
    archive_path = FFMPEG_BIN_DIR / ("ffmpeg_download.zip" if system != "Linux" else "ffmpeg_download.tar.xz")

    try:
        logger.info("Downloading ffmpeg from %s ...", url)
        urllib.request.urlretrieve(url, str(archive_path))

        if system == "Windows":
            with zipfile.ZipFile(archive_path, "r") as zf:
                for member in zf.namelist():
                    basename = Path(member).name.lower()
                    if basename in ("ffmpeg.exe", "ffprobe.exe"):
                        target = FFMPEG_BIN_DIR / basename
                        with zf.open(member) as src, open(target, "wb") as dst:
                            dst.write(src.read())
        elif system == "Linux":
            with tarfile.open(archive_path, "r:xz") as tf:
                for member in tf.getmembers():
                    basename = Path(member.name).name.lower()
                    if basename in ("ffmpeg", "ffprobe"):
                        member.name = basename
                        tf.extract(member, FFMPEG_BIN_DIR)
                        (FFMPEG_BIN_DIR / basename).chmod(0o755)
        elif system == "Darwin":
            # evermeet provides single-binary zips; need separate downloads
            with zipfile.ZipFile(archive_path, "r") as zf:
                zf.extractall(FFMPEG_BIN_DIR)
            # Also download ffprobe
            probe_url = "https://evermeet.cx/ffmpeg/getrelease/ffprobe/zip"
            probe_archive = FFMPEG_BIN_DIR / "ffprobe_download.zip"
            urllib.request.urlretrieve(probe_url, str(probe_archive))
            with zipfile.ZipFile(probe_archive, "r") as zf:
                zf.extractall(FFMPEG_BIN_DIR)
            probe_archive.unlink(missing_ok=True)

        archive_path.unlink(missing_ok=True)

        # Add to PATH
        bin_str = str(FFMPEG_BIN_DIR)
        if bin_str not in os.environ.get("PATH", ""):
            os.environ["PATH"] = bin_str + os.pathsep + os.environ.get("PATH", "")

        logger.info("ffmpeg downloaded to %s", FFMPEG_BIN_DIR)
        return True
    except Exception as e:
        logger.error("Failed to download ffmpeg: %s", e)
        archive_path.unlink(missing_ok=True)
        return False


def ensure_ffmpeg() -> bool:
    """Ensure ffmpeg/ffprobe are available. Auto-downloads if missing."""
    if check_ffmpeg_available():
        return True
    logger.info("ffmpeg not found on PATH, attempting auto-download...")
    if _download_ffmpeg():
        return check_ffmpeg_available()
    return False


def check_ffmpeg_available() -> bool:
    """Check if ffmpeg and ffprobe are on PATH (includes bundled/env bin dirs)."""
    for cand in (FFMPEG_BIN_DIR, Path(os.environ["FFMPEG_DIR"]) if os.environ.get("FFMPEG_DIR") else None):
        if cand is None or not cand.exists():
            continue
        bin_str = str(cand)
        if bin_str not in os.environ.get("PATH", ""):
            os.environ["PATH"] = bin_str + os.pathsep + os.environ.get("PATH", "")
    return shutil.which("ffprobe") is not None and shutil.which("ffmpeg") is not None


def resolve_video_path(user_path: str) -> str:
    """Resolve user-provided video path, defending against path traversal.

    If VIDEO_DIR is set, user_path is joined with VIDEO_DIR and the resulting
    path must stay within VIDEO_DIR. Absolute paths or traversal attempts
    (e.g. "../../etc/passwd") raise ValueError.
    If VIDEO_DIR is empty, user_path is used as-is (trusted CLI/local use).

    Works on Windows (os-native separators) and POSIX — Path().resolve()
    normalizes separators automatically.
    """
    if not VIDEO_DIR:
        return user_path
    base = Path(VIDEO_DIR).resolve()
    user_p = Path(user_path)
    # If the user passed an absolute path, refuse unless it's already inside base
    if user_p.is_absolute():
        resolved = user_p.resolve()
    else:
        resolved = (base / user_p).resolve()
    try:
        resolved.relative_to(base)
    except ValueError:
        raise ValueError(f"Path traversal detected: {user_path!r} escapes VIDEO_DIR")
    return str(resolved)


_FORCED_RE = re.compile(r"(?<![a-zа-яё])(?:forced|signs|надписи)(?![a-zа-яё])", re.IGNORECASE | re.UNICODE)
_HI_RE = re.compile(r"(?<![a-z])(?:sdh|cc|hearing impaired)(?![a-z])", re.IGNORECASE)
_COMMENT_RE = re.compile(r"(?<![a-zа-яё])(?:commentary|комментари\w*)(?![a-zа-яё])", re.IGNORECASE | re.UNICODE)


def _title_has_regex(title: str, pattern: re.Pattern) -> bool:
    return bool(pattern.search(title or ""))


def probe_media(video_path: str) -> MediaProbeResult:
    """Run ffprobe on video_path, returning audio languages, duration, and subtitle dispositions."""
    path = Path(video_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {video_path}")

    if path.suffix.lower() not in SUPPORTED_VIDEO_EXTENSIONS:
        raise ValueError(f"Unsupported file extension: {path.suffix}")

    if not check_ffmpeg_available():
        raise RuntimeError(
            "ffprobe not found. Install ffmpeg: "
            "brew install ffmpeg (macOS), apt install ffmpeg (Linux), "
            "or download from https://ffmpeg.org/download.html"
        )

    cmd = [
        "ffprobe", "-v", "error",
        "-of", "json",
        "-show_entries",
        "format=duration:stream=index,codec_name,codec_type:stream_tags=language,title:stream_disposition=default,forced,hearing_impaired,comment",
        str(path),
    ]

    logger.info("probe cmd: %s", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace")

    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {result.stderr.strip()}")

    data = json.loads(result.stdout or "{}")
    streams = data.get("streams", [])
    fmt = data.get("format") or {}
    try:
        duration_sec = float(fmt.get("duration") or 0.0)
    except (ValueError, TypeError):
        duration_sec = 0.0

    audio_langs: List[str] = []
    tracks: List[SubtitleTrack] = []
    sub_counter = 0

    for stream in streams:
        codec_type = stream.get("codec_type")
        tags = stream.get("tags") or {}
        disp = stream.get("disposition") or {}
        language = str(tags.get("language", "") or "")
        title = str(tags.get("title", "") or "")

        if codec_type == "audio":
            if language:
                audio_langs.append(language)
            continue
        if codec_type != "subtitle":
            continue

        codec = stream.get("codec_name", "unknown")
        is_forced = bool(disp.get("forced")) or _title_has_regex(title, _FORCED_RE)
        is_default = bool(disp.get("default"))
        is_hi = bool(disp.get("hearing_impaired")) or _title_has_regex(title, _HI_RE)
        is_comment = bool(disp.get("comment")) or _title_has_regex(title, _COMMENT_RE)

        tracks.append(SubtitleTrack(
            index=stream.get("index", 0),
            sub_index=sub_counter,
            codec_name=codec,
            language=language,
            title=title,
            is_text=codec in TEXT_CODECS,
            is_image=codec in IMAGE_CODECS,
            is_forced=is_forced,
            is_default=is_default,
            is_hearing_impaired=is_hi,
            is_commentary=is_comment,
        ))
        sub_counter += 1

    return MediaProbeResult(
        video_path=str(path),
        audio_languages=audio_langs,
        subtitle_tracks=tracks,
        duration_seconds=duration_sec,
    )


def probe_subtitle_tracks(video_path: str) -> List[SubtitleTrack]:
    """Run ffprobe on video_path, return list of SubtitleTrack."""
    return probe_media(video_path).subtitle_tracks


def extract_subtitle_track(video_path: str, sub_index: int, output_path: str,
                           timeout: int = 120) -> Path:
    """Extract subtitle track at sub_index as SRT file.

    Args:
        video_path: path to the video file
        sub_index: relative subtitle stream index (0-based)
        output_path: where to write the extracted .srt
        timeout: subprocess timeout in seconds

    Returns:
        Path to the output SRT file

    Raises:
        RuntimeError: if ffmpeg fails or is not installed
    """
    if isinstance(sub_index, bool) or not isinstance(sub_index, int) or sub_index < 0:
        raise ValueError(f"Invalid subtitle track index: {sub_index!r}")

    if not check_ffmpeg_available():
        raise RuntimeError("ffmpeg not found")

    src_path = Path(video_path)
    if not src_path.is_file():
        raise FileNotFoundError(f"File not found: {video_path}")

    cmd = [
        "ffmpeg", "-y",
        "-protocol_whitelist", "file",
        "-i", os.fspath(src_path.resolve()),
        "-map", f"0:s:{sub_index}",
        "-c:s", "srt",
        os.fspath(Path(output_path)),
    ]

    logger.info("extract cmd: %s", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")

    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg extraction failed: {result.stderr.strip()}")

    out = Path(output_path)
    if not out.exists() or out.stat().st_size == 0:
        raise RuntimeError("ffmpeg produced empty output file")

    return out


def format_track_label(track: SubtitleTrack) -> str:
    """Human-readable label for a subtitle track."""
    parts = []
    if track.language:
        parts.append(track.language.upper())
    if track.title:
        parts.append(track.title)
    parts.append(f"[{track.codec_name}]")
    if track.is_image:
        parts.append("(image-based, cannot extract)")
    return " - ".join(parts) if parts else f"Track {track.sub_index}"
