"""Tests for subforge.integrations (*arr, Emby, Telegram, path mapping)."""

import json
import pytest
import requests

from subforge.config import IntegrationConfig, TelegramConfig
from subforge.integrations import (
    EmbyClient,
    RadarrClient,
    SonarrClient,
    TelegramNotifier,
    map_path,
)


class _Resp:
    def __init__(self, payload=None, status_code=200, content=b"", headers=None):
        self._payload = payload
        self.status_code = status_code
        self.content = content
        self.text = json.dumps(payload) if payload is not None else ""
        self.headers = headers or {"Content-Type": "application/json"}

    def json(self):
        return self._payload


class _Sess:
    def __init__(self, handler):
        self._handler = handler
        self.calls = []

    def get(self, url, headers=None, params=None, timeout=None, allow_redirects=False):
        self.calls.append(("GET", url, None, headers, params))
        return self._handler("GET", url, None, headers, params)

    def post(self, url, json=None, headers=None, params=None, timeout=None, allow_redirects=False):
        self.calls.append(("POST", url, json, headers, params))
        return self._handler("POST", url, json, headers, params)


class TestMapPath:
    def test_posix_to_windows_and_case_insensitive_reverse(self):
        assert map_path("/videos/Films/Dune.mkv", "/videos", r"D:\Media\Movies") == r"D:\Media\Movies\Films\Dune.mkv"
        assert map_path(r"d:\media\movies\Films\Dune.mkv", r"D:\Media\Movies", "/videos") == "/videos/Films/Dune.mkv"
        assert map_path("/other/path.mkv", "/videos", r"D:\Media\Movies") == "/other/path.mkv"
        assert map_path("/same/path.mkv", "", "") == "/same/path.mkv"


class TestArrClients:
    def test_radarr_poster_uses_api_key_header_and_rejects_metadata_url(self):
        with pytest.raises(ValueError):
            RadarrClient(IntegrationConfig(enabled=True, url="http://169.254.169.254", api_key="k"))

        def handler(method, url, body, headers, params):
            assert headers["X-Api-Key"] == "r-key"
            assert url == "http://127.0.0.1:7878/api/v3/mediacover/7/poster-500.jpg"
            return _Resp(content=b"\xff\xd8\xff", headers={"Content-Type": "image/jpeg"})

        client = RadarrClient(
            IntegrationConfig(enabled=True, url="http://127.0.0.1:7878", api_key="r-key"),
            session=_Sess(handler),
        )
        res = client.fetch_poster_bytes(7)
        assert res == (b"\xff\xd8\xff", "image/jpeg")

    def test_sonarr_lists_series_and_poster(self):
        def handler(method, url, body, headers, params):
            assert headers["X-Api-Key"] == "s-key"
            if url.endswith("/api/v3/series"):
                return _Resp([{"id": 42, "title": "Severance", "path": r"D:\Media\Series\Severance"}])
            return _Resp(content=b"PNG", headers={"Content-Type": "image/png"})

        client = SonarrClient(
            IntegrationConfig(enabled=True, url="http://127.0.0.1:8989", api_key="s-key"),
            session=_Sess(handler),
        )
        series = client.list_series()
        assert len(series) == 1 and series[0]["id"] == 42
        assert client.fetch_poster_bytes(42) == (b"PNG", "image/png")

    def test_movie_and_series_metadata_and_context_builder(self):
        from subforge.integrations import build_media_context

        def radarr_handler(method, url, body, headers, params):
            if url.endswith("/api/v3/movie/7"):
                return _Resp({
                    "id": 7,
                    "title": "Heat",
                    "year": 1995,
                    "genres": ["Crime", "Drama", "Thriller"],
                    "overview": "A master thief and a detective face off in Los Angeles. " * 20,
                })
            return _Resp({}, status_code=500)

        rc = RadarrClient(IntegrationConfig(enabled=True, url="http://127.0.0.1:7878", api_key="k"), session=_Sess(radarr_handler))
        rm = rc.get_movie_metadata(7)
        assert rm["title"] == "Heat"
        assert rm["year"] == 1995
        assert rm["genres"] == ["Crime", "Drama", "Thriller"]
        assert len(rm["overview"]) <= 600
        assert rc.get_movie_metadata(999) == {}

        def sonarr_handler(method, url, body, headers, params):
            if url.endswith("/api/v3/series/35"):
                return _Resp({
                    "id": 35,
                    "title": "MobLand",
                    "year": 2025,
                    "genres": ["Crime", "Drama"],
                    "overview": "Two warring London crime families.",
                })
            if url.endswith("/api/v3/episode"):
                assert params == {"seriesId": 35}
                return _Resp([
                    {"seasonNumber": 2, "episodeNumber": 4, "title": "Blank Curtain", "overview": "A tense sit-down turns violent."}
                ])
            return _Resp({}, status_code=404)

        sc = SonarrClient(IntegrationConfig(enabled=True, url="http://127.0.0.1:8989", api_key="k"), session=_Sess(sonarr_handler))
        sm = sc.get_series_metadata(35, season=2, episode=4)
        assert sm["episode_title"] == "Blank Curtain"
        assert "sit-down" in sm["episode_overview"]

        ctx_text, genre = build_media_context(sm)
        assert genre == "crime"
        assert "MobLand (2025)" in ctx_text
        assert "Blank Curtain" in ctx_text
        assert "sit-down" in ctx_text

        disabled = RadarrClient(IntegrationConfig(enabled=False, url="http://127.0.0.1:7878"))
        assert disabled.get_movie_metadata(7) == {}
        assert build_media_context({}) == ("", "")


class TestEmbyClient:
    def test_notify_media_updated_payload_and_non_fatal_error(self):
        seen = {}

        def handler(method, url, body, headers, params):
            seen["url"] = url
            seen["headers"] = headers
            seen["body"] = body
            return _Resp(status_code=204)

        client = EmbyClient(
            IntegrationConfig(
                enabled=True,
                url="http://127.0.0.1:8096",
                api_key="e-key",
                local_root=r"D:\Media\Movies",
                remote_root="/media",
            ),
            session=_Sess(handler),
        )
        ok = client.notify_media_updated(r"D:\Media\Movies\Films\Dune.mkv")
        assert ok is True
        assert seen["url"] == "http://127.0.0.1:8096/Library/Media/Updated"
        assert seen["headers"]["X-Emby-Token"] == "e-key"
        assert seen["body"] == {"Updates": [{"Path": "/media/Films/Dune.mkv", "UpdateType": "Modified"}]}

        def failing_handler(*a):
            raise requests.ConnectionError("Emby offline")

        offline = EmbyClient(
            IntegrationConfig(enabled=True, url="http://127.0.0.1:8096", api_key="e-key"),
            session=_Sess(failing_handler),
        )
        assert offline.notify_media_updated("/media/Dune.mkv") is False


class TestTelegramNotifier:
    def test_sends_enabled_event_with_public_url_and_handles_failures(self):
        sent = []

        def handler(method, url, body, headers, params):
            sent.append((url, body))
            return _Resp({"ok": True})

        notifier = TelegramNotifier(
            TelegramConfig(
                enabled=True,
                bot_token="111:AAA",
                chat_id="222",
                public_url="https://sub.example.test",
                on_complete=True,
                on_needs_review=False,
                on_error=True,
            ),
            session=_Sess(handler),
        )
        assert notifier.send_job_event("needs_review", {"id": 1}, {"title": "X"}) is False
        assert len(sent) == 0

        ok = notifier.send_job_event(
            "complete",
            {"id": 5, "duration_seconds": 145, "qe_score": 4.6, "emby_synced": True},
            {"title": "Dune: Part Two"},
        )
        assert ok is True
        assert sent[0][0] == "https://api.telegram.org/bot111:AAA/sendMessage"
        assert sent[0][1]["chat_id"] == "222"
        assert "Dune: Part Two" in sent[0][1]["text"]
        assert "https://sub.example.test" in sent[0][1]["text"]

        def err_handler(*a):
            return _Resp({"ok": False}, status_code=500)

        broken = TelegramNotifier(
            TelegramConfig(enabled=True, bot_token="111:AAA", chat_id="222"),
            session=_Sess(err_handler),
        )
        assert broken.send_job_event("complete", {"id": 1}, {"title": "X"}) is False
