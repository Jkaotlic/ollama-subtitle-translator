"""Tests for frozen / PyInstaller runtime path resolution and bundled FFmpeg discovery."""

from pathlib import Path
import shutil

import app as subforge_app
import video_utils


class TestResolveRuntimePaths:
    def test_source_mode_uses_app_dir_and_data_subdir(self, tmp_path):
        src_dir = tmp_path / "repo"
        res_dir, data_dir, bin_dir = subforge_app._resolve_runtime_paths(
            frozen=False,
            meipass=None,
            exe_path=src_dir / "app.py",
            env={},
            is_windows=False,
        )
        assert res_dir == src_dir
        assert data_dir == src_dir / "data"
        assert bin_dir is None

    def test_frozen_windows_uses_meipass_and_localappdata(self, tmp_path):
        meipass = str(tmp_path / "_internal")
        exe_path = tmp_path / "SubForge" / "SubForge.exe"
        local_app = tmp_path / "LocalAppData"
        res_dir, data_dir, bin_dir = subforge_app._resolve_runtime_paths(
            frozen=True,
            meipass=meipass,
            exe_path=exe_path,
            env={"LOCALAPPDATA": str(local_app)},
            is_windows=True,
        )
        assert res_dir == Path(meipass)
        assert data_dir == local_app / "SubForge" / "data"
        assert bin_dir == exe_path.parent / "bin"

    def test_frozen_posix_uses_xdg_share_and_respects_override(self, tmp_path):
        meipass = str(tmp_path / "_internal")
        exe_path = tmp_path / "SubForge" / "SubForge"
        custom_data = tmp_path / "custom_data"
        res_dir, data_dir, bin_dir = subforge_app._resolve_runtime_paths(
            frozen=True,
            meipass=meipass,
            exe_path=exe_path,
            env={"SUBFORGE_DATA_DIR": str(custom_data)},
            is_windows=False,
        )
        assert res_dir == Path(meipass)
        assert data_dir == custom_data
        assert bin_dir == exe_path.parent / "bin"


class TestBundledFfmpegDiscovery:
    def test_check_ffmpeg_available_includes_ffmpeg_dir_env(self, tmp_path, monkeypatch):
        bin_dir = tmp_path / "bundled_bin"
        bin_dir.mkdir()
        monkeypatch.setenv("FFMPEG_DIR", str(bin_dir))
        monkeypatch.setenv("PATH", "")
        monkeypatch.setattr(video_utils, "FFMPEG_BIN_DIR", tmp_path / "missing_dir")

        seen = []

        def fake_which(name):
            seen.append((name, video_utils.os.environ.get("PATH", "")))
            return str(bin_dir / name) if str(bin_dir) in video_utils.os.environ.get("PATH", "") else None

        monkeypatch.setattr(shutil, "which", fake_which)
        assert video_utils.check_ffmpeg_available() is True
        assert seen
