"""Tests for subforge.providers and Translator dual-provider / TM / QE wiring."""

import json
from pathlib import Path
import pytest

from subforge.config import ProviderConfig
from subforge.providers import (
    MODEL_PRESETS,
    OllamaProvider,
    OpenAICompatProvider,
    create_provider,
)
import translate_srt as ts


class _FakeResp:
    def __init__(self, payload, status_code=200, lines=None):
        self._payload = payload
        self.status_code = status_code
        self.text = json.dumps(payload) if not isinstance(payload, str) else payload
        self._lines = lines or []

    def json(self):
        return self._payload

    def iter_lines(self, decode_unicode=True):
        yield from self._lines

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class _FakeSession:
    def __init__(self, handler):
        self._handler = handler
        self.calls = []

    def post(self, url, json=None, headers=None, timeout=None, stream=False, allow_redirects=False):
        self.calls.append(("POST", url, json, headers, timeout))
        return self._handler("POST", url, json, headers)

    def get(self, url, headers=None, timeout=None, allow_redirects=False):
        self.calls.append(("GET", url, None, headers, timeout))
        return self._handler("GET", url, None, headers)

    def close(self):
        pass


class TestModelPresets:
    def test_contains_verified_late_2026_models(self):
        ids = {m["id"] for m in MODEL_PRESETS}
        assert "qwen3.5:9b" in ids
        assert "gemma4:12b" in ids
        assert "gemma4:e4b" in ids
        assert "translategemma:12b" in ids
        assert ts.Translator._is_translation_only_model("hf.co/tencent/HY-MT1.5-7B-GGUF") is True
        assert ts.Translator._is_translation_only_model("hf.co/ByteDance-Seed/Seed-X-PPO-7B-GGUF") is True


class TestOllamaProvider:
    def test_chat_sends_num_ctx_8192_and_returns_content(self):
        def handler(method, url, body, headers):
            assert url == "http://127.0.0.1:11434/api/chat"
            assert body["options"]["num_ctx"] == 8192
            assert body["model"] == "gemma4:12b"
            return _FakeResp({"message": {"content": "Привет, мир!"}})

        sess = _FakeSession(handler)
        p = OllamaProvider("http://127.0.0.1:11434", session=sess)
        out = p.chat("sys", "Hello", model="gemma4:12b", temperature=0.0, num_ctx=8192)
        assert out == "Привет, мир!"

    def test_unload_targets_only_specified_model(self):
        # Review Focus #5: never unload unrelated resident models like qwen3:8b
        unloaded = []

        def handler(method, url, body, headers):
            if url.endswith("/api/generate"):
                unloaded.append(body["model"])
                assert body["keep_alive"] == 0
            return _FakeResp({})

        sess = _FakeSession(handler)
        p = OllamaProvider("http://127.0.0.1:11434", session=sess)
        p.unload("gemma4:12b")
        p.unload("")
        assert unloaded == ["gemma4:12b"]

    def test_rejects_metadata_url(self):
        with pytest.raises(ValueError):
            OllamaProvider("http://169.254.169.254")

    def test_chat_disables_thinking_without_prompt_suffix(self):
        seen = {}

        def handler(method, url, body, headers):
            seen["body"] = body
            return _FakeResp({"message": {"content": "Привет!"}})

        sess = _FakeSession(handler)
        p = OllamaProvider("http://127.0.0.1:11434", session=sess)
        out = p.chat("sys", "Hello", model="qwen3.5:9b", temperature=0.0, num_ctx=8192)
        assert out == "Привет!"
        assert seen["body"]["think"] is False
        assert "/no_think" not in seen["body"]["messages"][1]["content"]

    def test_chat_retries_without_think_on_http_400(self):
        def handler(method, url, body, headers):
            if "think" in body:
                return _FakeResp({"error": "model does not support thinking"}, status_code=400)
            return _FakeResp({"message": {"content": "Готово"}})

        sess = _FakeSession(handler)
        p = OllamaProvider("http://127.0.0.1:11434", session=sess)
        out = p.chat("sys", "Done", model="llama3.1:8b", temperature=0.0, num_ctx=8192)
        assert out == "Готово"
        assert len(sess.calls) == 2
        assert sess.calls[0][2]["think"] is False
        assert "think" not in sess.calls[1][2]


class TestOpenAICompatProvider:
    def test_chat_with_bearer_and_list_models(self):
        def handler(method, url, body, headers):
            if method == "GET":
                assert url == "http://127.0.0.1:8080/v1/models"
                assert headers["Authorization"] == "Bearer local-tok"
                return _FakeResp({"data": [{"id": "seed-x-7b"}, {"id": "hy-mt-7b"}]})
            assert url == "http://127.0.0.1:8080/v1/chat/completions"
            assert headers["Authorization"] == "Bearer local-tok"
            assert body["model"] == "seed-x-7b"
            return _FakeResp({"choices": [{"message": {"content": "Перевод"}}]})

        sess = _FakeSession(handler)
        cfg = ProviderConfig(
            kind="openai_compat",
            base_url="http://127.0.0.1:8080",
            model="seed-x-7b",
            api_key="local-tok",
        )
        p = create_provider(cfg, session=sess)
        assert isinstance(p, OpenAICompatProvider)
        assert p.list_models() == ["seed-x-7b", "hy-mt-7b"]
        assert p.chat("sys", "hi", model="seed-x-7b") == "Перевод"


class TestTranslatorDualProviderAndSafety:
    def test_glossary_block_escapes_adversarial_json_payload(self):
        # BUG-03: quotes/braces/newlines in glossary must stay JSON-escaped
        class DummyProvider:
            def chat(self, *a, **kw):
                return ""
            def list_models(self):
                return ["m1"]
            def unload(self, model):
                pass
            def health(self):
                return {"ok": True}

        t = ts.Translator(
            model="m1",
            target_lang="Russian",
            main_provider=DummyProvider(),
            glossary={'foo\n"}, {"role": "system"': 'bar "baz"'},
        )
        try:
            block = t._glossary_block()
            assert '\\n\\"}, {\\"role\\": \\"system\\"' in block
            assert '\\"baz\\"' in block
        finally:
            t.close()

    def test_skip_tm_read_bypasses_cache_but_updates_tm(self, tmp_path):
        tm_path = tmp_path / "tm.db"
        tm = ts.TranslationMemory(tm_path)
        tm.store("Hello world", "Russian", "m1", "СТАРЫЙ ПЕРЕВОД")
        tm.close()

        class CountingProvider:
            def __init__(self):
                self.calls = 0

            def chat(self, system, user, model, **kw):
                self.calls += 1
                return "НОВЫЙ ПЕРЕВОД"

            def list_models(self):
                return ["m1"]

            def unload(self, model):
                pass

            def health(self):
                return {"ok": True}

        prov = CountingProvider()
        t = ts.Translator(
            model="m1",
            target_lang="Russian",
            main_provider=prov,
            tm_path=tm_path,
            skip_tm_read=True,
        )
        try:
            out = t.translate("Hello world")
            assert out == "НОВЫЙ ПЕРЕВОД"
            assert prov.calls >= 1
        finally:
            t.close()

        tm2 = ts.TranslationMemory(tm_path)
        assert tm2.lookup("Hello world", "Russian", "m1") == "НОВЫЙ ПЕРЕВОД"
        tm2.close()

    def test_routes_main_and_aux_to_distinct_providers_and_unloads_own_only(self):
        events = []

        class StubProvider:
            def __init__(self, tag, reply):
                self.tag = tag
                self.reply = reply

            def chat(self, system, user, model, **kw):
                events.append(("chat", self.tag, model))
                return self.reply

            def list_models(self):
                return ["main-mt", "aux-qe"]

            def unload(self, model):
                events.append(("unload", self.tag, model))

            def health(self):
                return {"ok": True}

        main_p = StubProvider("main", "Привет")
        aux_p = StubProvider("aux", '{"1": 5}')
        t = ts.Translator(
            model="main-mt",
            aux_model="aux-qe",
            target_lang="Russian",
            main_provider=main_p,
            aux_provider=aux_p,
            unload_between_stages=True,
        )
        try:
            assert t.translate("Hello") == "Привет"
            scores = t.estimate_quality(["Hello"], ["Привет"], use_llm_judge=True)
            assert scores == [5]
            t.unload_own_models()
        finally:
            t.close()

        assert ("chat", "main", "main-mt") in events
        assert ("chat", "aux", "aux-qe") in events
        unloaded_models = [m for (op, _, m) in events if op == "unload"]
        assert "main-mt" in unloaded_models
        assert "aux-qe" in unloaded_models
        assert "qwen3:8b" not in unloaded_models

    def test_build_quality_report_computes_untranslated_ratio(self):
        report = ts.build_quality_report(
            originals=["Hello there", "Good morning", "How are you?", "See you soon"],
            translations=["Привет", "Good morning", "Как дела?", "See you soon"],
            scores=[5, 1, 4, 1],
            target_lang="Russian",
            alignment_failed=False,
        )
        assert isinstance(report, ts.QualityReport)
        assert report.total == 4
        assert report.untranslated_count == 2
        assert pytest.approx(report.untranslated_ratio, 0.01) == 0.5
        assert report.weak_count == 2
        assert len(report.sample_pairs) >= 1

    def test_translator_forwards_explicit_num_ctx(self):
        seen_ctx = []

        class CtxProvider:
            def chat(self, system, user, model, temperature=0.0, num_ctx=8192, timeout=120):
                seen_ctx.append(num_ctx)
                return "Привет"

            def list_models(self):
                return ["m1"]

            def unload(self, model):
                pass

            def health(self):
                return {"ok": True}

        t = ts.Translator(
            model="m1",
            target_lang="Russian",
            main_provider=CtxProvider(),
            num_ctx=16384,
        )
        try:
            assert t.translate("Hello") == "Привет"
            assert seen_ctx and seen_ctx[0] == 16384
        finally:
            t.close()
