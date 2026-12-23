"""Tests for SubForge v2 quality pipeline: normalization, style/crime prompts, polish_batch, back-translation."""

import json

import translate_srt as ts


class _StubProvider:
    def __init__(self, handler):
        self._handler = handler
        self.calls = []

    def chat(self, system, user, model, temperature=0.0, num_ctx=8192, timeout=120):
        self.calls.append({"system": system, "user": user, "model": model})
        return self._handler(system, user, model, len(self.calls))

    def list_models(self):
        return []

    def unload(self, model):
        pass

    def health(self):
        return {"ok": True}


class TestNormalizeSubtitleText:
    def test_strips_tag_attrs_fixes_dashes_and_spaces_preserving_lines(self):
        raw = '<i class="subtitle">Привет ,   мир!</i>\nЕсли ничего не делать-- если так\nделать— если\n— Понял?'
        out = ts.normalize_subtitle_text(raw, "Russian")
        assert '<i class=' not in out
        assert "<i>Привет, мир!</i>" in out
        assert "делать — если" in out
        assert "— Понял?" in out
        assert out.count("\n") == 3

    def test_preserves_font_tag_and_ellipsis(self):
        raw = '<font color="#fff">Подожди ...</font>'
        out = ts.normalize_subtitle_text(raw, "Russian")
        assert '<font color="#fff">' in out
        assert "Подожди..." in out


class TestPromptsAndStyles:
    def test_crime_genre_and_style_rules_in_system_prompt(self):
        t = ts.Translator(
            model="gemma4:12b",
            aux_model="qwen3.5:9b",
            target_lang="Russian",
            genre="crime",
            translation_style="uncensored",
            context="Title: MobLand (2025). Two London crime families.",
            main_provider=_StubProvider(lambda *a: ""),
        )
        prompt = t._build_system_prompt()
        assert "sit-down" in prompt.lower() or "criminal" in prompt.lower()
        assert "profanity" in prompt.lower() or "uncensored" in prompt.lower()
        assert "MobLand" in prompt
        assert "кальк" in prompt.lower() or "calque" in prompt.lower()
        t.close()


class TestPolishBatch:
    def test_applies_sparse_diff_preserves_tags_and_rejects_bad_edits(self):
        def handler(system, user, model, idx):
            assert model == "qwen3.5:9b"
            return json.dumps({
                "1": "Он хочет сходку.",
                "2": "очень " * 40,  # absurdly long -> must be rejected
                "3": "Привет, мир!",  # must restore <i> tag from original/prev
            }, ensure_ascii=False)

        prov = _StubProvider(handler)
        t = ts.Translator(
            model="gemma4:12b",
            aux_model="qwen3.5:9b",
            target_lang="Russian",
            main_provider=prov,
            aux_provider=prov,
        )
        originals = ["<i>He wants a sit.</i>", "No way.", "<i>Hello, world!</i>", "Good line."]
        translations = ['<i class="sub">Он хочет сесть.</i>', "Ни за что.", "<i>Привэт мир!</i>", "Хорошая строка."]
        out = t.polish_batch(originals, translations, chunk_size=30)
        assert out[0] == "<i>Он хочет сходку.</i>"
        assert out[1] == "Ни за что."  # rejected oversized edit
        assert out[2] == "<i>Привет, мир!</i>"
        assert out[3] == "Хорошая строка."  # untouched by sparse diff
        t.close()

    def test_graceful_fallback_on_malformed_json(self):
        prov = _StubProvider(lambda *a: "NOT JSON AT ALL")
        t = ts.Translator(
            model="gemma4:12b",
            aux_model="qwen3.5:9b",
            target_lang="Russian",
            main_provider=prov,
            aux_provider=prov,
        )
        originals = ["Hello."]
        translations = ["Привет."]
        assert t.polish_batch(originals, translations) == ["Привет."]
        t.close()


class TestRetranslateWeakBackTranslation:
    def test_uses_aux_model_and_retries_stricter_when_bt_similarity_low(self):
        calls = []

        def handler(system, user, model, idx):
            calls.append((model, system, user))
            if "Translate the following from Russian to English" in user:
                # First back-translation is terrible, second matches original well
                if "плохой" in user:
                    return "Completely unrelated sentence."
                return "You know what I have to do now."
            if "subject" in user.lower() or "exact meaning" in user.lower():
                return "Ты знаешь, что мне теперь делать."
            return "Это плохой перевод."

        prov = _StubProvider(handler)
        t = ts.Translator(
            model="gemma4:12b",
            aux_model="qwen3.5:9b",
            source_lang="English",
            target_lang="Russian",
            main_provider=prov,
            aux_provider=prov,
        )
        out = t.retranslate_weak(
            ["You know what I have to do now."],
            ["Теперь я знаю, что делать."],
            [2],
            threshold=3,
            use_back_translation=True,
            use_aux_for_small=True,
        )
        assert out[0] == "Ты знаешь, что мне теперь делать."
        assert all(m == "qwen3.5:9b" for m, _, _ in calls)
        t.close()
