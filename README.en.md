# SubForge (Ollama Subtitle Translator v2)

Local automated subtitle translator for media libraries (`Radarr` / `Sonarr` / `Emby`) and manual `.srt`/video workflows. No cloud API keys required: supports native **Ollama** and any **OpenAI-compatible server** (`llama-server`, LM Studio).

## Highlights in v2

- **`*arr` Automation:** `POST /api/webhook/arr` (`Download`, `Upgrade`, `isUpgrade: true`, `Test`) secured with constant-time `X-Webhook-Token` plus periodic `media_roots` disk scanning.
- **Smart Track Matching (`ffprobe` + sidecars):**
  - Ignores `forced`/signs tracks when checking whether full target subtitles exist.
  - Excludes `forced`/`commentary` sources; prefers standard `subrip` → `ass`/`ssa` → `webvtt` → `mov_text` → `SDH`.
  - Skips videos with no text subtitles (no ASR/OCR).
  - Seeds existing library on first run without auto-burning the backlog (`auto_translate_new_only: true`).
- **Persistent Queue & QE Verification:**
  - SQLite (`WAL`) queue with strict `max_concurrent_jobs = 1` and crash recovery on restart.
  - Shared per-series glossary keyed by normalized show folder path (+ `sonarr:<id>` alias), SQLite Translation Memory.
  - 5-stage pipeline: `Extract → Glossary → Translate → Verify (QE/CPS) → Emby`.
  - Severe QE failure (>20% untranslated or alignment mismatch) writes `.srt.draft` with `needs_review` instead of pushing broken subtitles to Emby.
  - Forced re-translate and upgrades create `.bak` backups and bypass TM reads.
- **Provider-Agnostic LLM:** Ollama native + OpenAI-compatible servers with independent `main`/`aux` slots and selective idle VRAM unload (`keep_alive: 0` for SubForge's own models only).
- **Option A "Kinozal" Web UI:** zero Node build step, modular `templates/index.html` + `static/styles.css` + `static/app.js`, backend poster proxy, floating bottom live bar with SSE log, detail drawer with editable series glossary, RU/EN toggle, `prefers-reduced-motion`.
- **Notifications:** Emby (`/Library/Media/Updated`) and optional Telegram Bot API.

## Quick Start

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp config.example.json data/config.json
python app.py --serve
```

Open `http://localhost:5055`.

### Docker

```bash
mkdir -p data && chown 1000:1000 data  # Linux bind-mount for non-root UID 1000
docker compose up -d --build
```

### Model Benchmark

```bash
python scripts/benchmark_models.py --srt sample.srt --models qwen3.5:9b gemma4:12b --url http://127.0.0.1:11434
```

### Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -v
```
