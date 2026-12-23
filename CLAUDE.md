# CLAUDE.md — SubForge (Ollama Subtitle Translator v2)

## Overview
Automated `*arr` + manual subtitle translation service using local LLMs (Ollama native + OpenAI-compatible servers such as `llama-server` / LM Studio). Verified 12 GB VRAM pairing: Phase A `gemma4:12b` (context, glossary, translation) + Phase B `qwen3.5:9b` (sparse-diff `polish_batch`, cross-model QE judge, active back-translation retry, CPS). Native Ollama calls pass `"think": False` (with HTTP 400 retry fallback) to prevent thinking-token bloat on newer renderers (`qwen3.5`, `gemma4`).

## Module Layout
- `subforge/config.py` — `AppConfig` (includes `use_context_analysis`, `use_polish_pass`, `translation_style` in `natural|uncensored|neutral`), `validate_integration_url()` (SSRF guard allowing loopback/RFC1918), `validate_path_in_roots()` (Windows case/junction-safe), `mask_secrets()`, atomic `save_config()`.
- `subforge/db.py` — `StateStore` (SQLite `WAL`, `canonical_path` unique dedup, automatic migration, atomic `enqueue_job()`, per-root seeding, multi-hop `series_aliases`, case-insensitive `merge_auto_glossary()`).
- `subforge/hardware.py` — `detect_hardware()` (NVIDIA/Apple Silicon/AMD/Intel/CPU, RAM, disk), `evaluate_models()` (tier recommendations & fit badges), `validate_model_name()`.
- `subforge/providers.py` — `LLMProvider`, `OllamaProvider` (`think: False` + 400 fallback, selective `keep_alive: 0`, `pull()`/`delete()`), `OpenAICompatProvider`, `MODEL_PRESETS` (incl. `qwen3:4b` for 4–6 GB / CPU), `create_provider()`.
- `subforge/media_probe.py` — `normalize_lang()` (BCP-47), strict `scan_sidecars()`, `evaluate_media_file()`.
- `subforge/integrations.py` — `map_path()`, `RadarrClient` (`get_movie_metadata`), `SonarrClient` (`get_series_metadata`), `build_media_context()`, `EmbyClient`, `TelegramNotifier`.
- `subforge/library.py` — `LibraryScanner` (disk-first over typed `media_roots`, `*arr` enrichment, canonical series glossary keys, per-root initial seeding).
- `subforge/queue_worker.py` — `EventBus` (SSE ring buffer), `QueueWorker` (single thread, startup recovery, 2-phase VRAM-disciplined pipeline, honest re-scoring of retranslated weak segments, CPS, `normalize_subtitle_text`, QE gate `.draft` / `needs_review`, atomic `.tmp` → `os.replace()` + `.bak`).
- `subforge/api_v2.py` — Flask Blueprint: `POST /api/webhook/arr`, `/api/v2/library*`, `/api/v2/jobs*`, `/api/v2/events` (SSE), `/api/v2/poster/<source>/<id>`, `/api/v2/glossary/*`, `/api/v2/settings*`, optional `admin_token`.
- `translate_srt.py` — Core `Translator`, `GENRE_PROMPTS` (incl. `crime`), `STYLE_PROMPTS`, `normalize_subtitle_text()`, `polish_batch()`, `estimate_quality()`, `retranslate_weak()` (active back-translation retry + `use_aux_for_small`).
- `video_utils.py` — `probe_media()`, `extract_subtitle_track()`, bundled `<exe_dir>/bin` + `FFMPEG_DIR` lookup when frozen.
- `app.py` — Flask/Waitress entrypoint (`_resolve_runtime_paths()` supports PyInstaller frozen builds, `--serve`, `--open-browser`, `MAX_CONTENT_LENGTH = 500 MB`).
- `templates/index.html`, `static/styles.css`, `static/app.js` — Option A "Kinozal" SPA (zero build step, RU/EN i18n, XSS-escaped, `prefers-reduced-motion`).
- `installer/subforge.iss` — Inno Setup 6 Windows installer (per-user `{localappdata}\Programs\SubForge`, no admin UAC, RU/EN, optional Desktop icon & autostart).
- `.github/workflows/ci.yml` — Matrix pytest + `node --check` on Ubuntu & Windows.
- `.github/workflows/release.yml` — Tag/manual Release workflow building Windows Inno Setup `.exe` (with bundled FFmpeg + smoke test), Windows portable ZIP, Linux x64 & macOS ARM64 tarballs, and `SHA256SUMS.txt`.
- `scripts/benchmark_models.py` — CLI EN→RU benchmark tool.
- `scripts/deploy_windows_nssm.ps1` — Generic ASCII-only Windows NSSM service installer.

## Verification
```bash
python -m pytest -q
node --check static/app.js
```

## Public Repo Hygiene
Never commit real LAN IPs, private domains, chat IDs, personal paths, API keys, or internal planning directories.
