# CLAUDE.md — SubForge (Ollama Subtitle Translator v2)

## Overview
Automated `*arr` + manual subtitle translation service using local LLMs (Ollama native + OpenAI-compatible servers such as `llama-server` / LM Studio). Default model preset: `qwen3.5:9b` (verified late-2026 presets also include `gemma4:12b`, `gemma4:e4b`, `translategemma:12b`, plus HF GGUF slots for `HY-MT1.5-7B` and `Seed-X-PPO-7B`).

## Module Layout
- `subforge/config.py` — `AppConfig`, `MediaRoot`, `ProviderConfig`, `IntegrationConfig`, `TelegramConfig`, `validate_integration_url()` (SSRF guard allowing loopback/RFC1918, blocking metadata IPs & non-`http(s)`), `validate_path_in_roots()` (Windows case/junction-safe), `mask_secrets()`, atomic `save_config()`.
- `subforge/db.py` — `StateStore` (SQLite `WAL`, `canonical_path` unique dedup, automatic column migration, atomic `enqueue_job()`, per-root seeding, multi-hop `series_aliases`, case-insensitive `merge_auto_glossary()`).
- `subforge/providers.py` — `LLMProvider`, `OllamaProvider` (`keep_alive: 0` only for named model, `allow_redirects=False`), `OpenAICompatProvider`, `MODEL_PRESETS`, `create_provider()`.
- `subforge/media_probe.py` — `normalize_lang()` (BCP-47), strict `scan_sidecars()` (rejects unrelated release editions like `.Extended.`), `evaluate_media_file()` (ignores forced targets, excludes forced/commentary sources, handles `is_upgrade`).
- `subforge/integrations.py` — `map_path()`, `RadarrClient`, `SonarrClient`, `EmbyClient` (`POST /Library/Media/Updated`), `TelegramNotifier`.
- `subforge/library.py` — `LibraryScanner` (disk-first over typed `media_roots`, `*arr` enrichment, canonical series glossary keys, per-root initial seeding, preserves `needs_review`).
- `subforge/queue_worker.py` — `EventBus` (SSE ring buffer), `QueueWorker` (single thread, startup recovery, 5-stage pipeline, CPS validation, QE gate `.draft` / `needs_review`, atomic `.tmp` → `os.replace()` + `.bak`, selective idle unload of own models).
- `subforge/api_v2.py` — Flask Blueprint: `POST /api/webhook/arr` (`X-Webhook-Token` constant-time, `Test`/`Download`/`Upgrade`/`isUpgrade`), `/api/v2/library*`, `/api/v2/jobs*`, `/api/v2/events` (SSE with `Cache-Control: no-cache`, `X-Accel-Buffering: no`), `/api/v2/poster/<source>/<id>`, `/api/v2/glossary/*`, `/api/v2/settings*`, optional `admin_token`.
- `translate_srt.py` — Core `Translator` wired to `main_provider`/`aux_provider`, `use_aux` explicit routing, `skip_tm_read`, `unload_between_stages`, `unload_own_models()`, `QualityReport` / `build_quality_report()`, JSON-escaped `_glossary_block()`, Unicode-aware `_enforce_glossary()`.
- `video_utils.py` — `probe_media()` with dispositions (`forced`/`default`/`hearing_impaired`/`comment`), regex marker matching, `extract_subtitle_track()` with UTF-8 decoding, `SEC-06` index guard, `-protocol_whitelist file`.
- `app.py` — Flask entrypoint (`MAX_CONTENT_LENGTH = 500 MB`, Waitress `--serve` on port `5055`) registering `api_v2` alongside legacy manual endpoints.
- `templates/index.html`, `static/styles.css`, `static/app.js` — Option A "Kinozal" SPA (zero build step, RU/EN i18n, XSS-escaped, `prefers-reduced-motion`).
- `scripts/benchmark_models.py` — CLI EN→RU benchmark tool.
- `scripts/deploy_windows_nssm.ps1` — Generic ASCII-only Windows NSSM service installer.

## Verification
```bash
python -m pytest -v
node --check static/app.js
```

## Public Repo Hygiene
Never commit real LAN IPs, private domains, chat IDs, personal paths, API keys, or internal planning directories.
