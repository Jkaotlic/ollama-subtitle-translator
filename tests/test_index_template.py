"""Tests for Option A 'Kinozal' web UI shell, static assets, and open-ui landmarks."""

from pathlib import Path
import pytest
import app as app_module

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def client():
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as c:
        yield c


class TestIndexTemplate:
    def test_renders_kinozal_shell_and_static_assets(self, client):
        resp = client.get("/")
        assert resp.status_code == 200
        html = resp.data.decode("utf-8")
        assert "/static/styles.css" in html
        assert "/static/app.js" in html
        assert 'id="appRoot"' in html
        assert 'id="liveBar"' in html
        assert 'role="dialog"' in html
        assert 'aria-modal="true"' in html
        assert 'id="detailDrawer"' in html
        assert 'data-tab="library"' in html
        assert 'data-tab="queue"' in html
        assert 'data-tab="manual"' in html
        assert 'data-tab="settings"' in html

    def test_styles_match_obsidian_amber_palette_and_reduced_motion(self):
        css = (ROOT / "static" / "styles.css").read_text(encoding="utf-8").lower()
        assert "#0d0f12" in css
        assert "#15181e" in css
        assert "#f5b841" in css
        assert "#34d399" in css
        assert "#7dd3fc" in css
        assert "prefers-reduced-motion: reduce" in css
        assert "focus-visible" in css

    def test_js_has_sse_escape_i18n_and_no_leaked_secrets(self):
        js = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
        assert "EventSource" in js
        assert "Escape" in js
        assert "escapeHtml" in js
        assert "ru:" in js and "en:" in js
        assert "/api/v2/events" in js
        assert "/api/v2/library" in js
        assert "/api/v2/poster/" in js
        assert "/translate" in js
        assert "192.168.31." not in js
        assert "anexaev" not in js
        assert "crazedns" not in js
