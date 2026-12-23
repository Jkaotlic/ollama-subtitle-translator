# 🎬 SubForge (Ollama Subtitle Translator v2)

[![CI](https://github.com/Jkaotlic/ollama-subtitle-translator/actions/workflows/ci.yml/badge.svg)](https://github.com/Jkaotlic/ollama-subtitle-translator/actions/workflows/ci.yml)
[![Latest Release](https://img.shields.io/github/v/release/Jkaotlic/ollama-subtitle-translator?label=download)](https://github.com/Jkaotlic/ollama-subtitle-translator/releases/latest)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Tests](https://img.shields.io/badge/tests-265%20passed-34d399)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

[Русский](README.md) · **English**

Local automated subtitle translator for media libraries (**Radarr / Sonarr / Emby**) and manual `.srt`/video workflows. Runs 100% offline with zero cloud API keys — supports native **Ollama** and any **OpenAI-compatible server** (`llama-server`, LM Studio).

---

## ⚡ 2-Click Install (Windows Desktop)

No Python, FFmpeg, or command-line setup needed:

1. Download **`SubForge-Setup-win64.exe`** (latest: `v2.1.0`) from [Releases](https://github.com/Jkaotlic/ollama-subtitle-translator/releases/latest).
2. Run the installer — installs into `%LOCALAPPDATA%\Programs\SubForge` with **no admin rights required**. Python and FFmpeg/FFprobe are bundled. Optionally enable Desktop shortcut and Start on login.
3. Install [Ollama](https://ollama.com/download) — no CLI commands needed to download models!
4. SubForge opens automatically at **`http://127.0.0.1:5055`**: open the **Models** tab to auto-detect your GPU/VRAM/RAM and click **Download & apply** for the recommended `Main + Aux` pair.

> Portable archives for **macOS (ARM64)**, **Linux (x64)**, and **Windows** (with `SHA256SUMS.txt`) are also attached to every [Release](https://github.com/Jkaotlic/ollama-subtitle-translator/releases/latest).

---

## ✨ Key Features in v2

- **`*arr` Automation:** `POST /api/webhook/arr` (`Download`, `Upgrade`, `isUpgrade: true`, `Test`) protected with constant-time `X-Webhook-Token`, plus periodic `media_roots` disk scanning.
- **Safe First Boot:** initial scan indexes existing videos **without** auto-translating your backlog (`auto_translate_new_only: true`).
- **Smart Track Selection (`ffprobe` + sidecars):**
  - Ignores `forced`/signs tracks when checking for full target subtitles.
  - Excludes `forced`/`commentary` sources; prefers `subrip` → `ass`/`ssa` → `webvtt` → `mov_text` → `SDH`.
  - Silently skips videos without text subtitles (no Whisper/ASR or OCR).
- **2-Phase Local Quality Pipeline (minimized VRAM reloads):**
  - **Phase A (`gemma4:12b`):** pulls title, year, genres (`crime`, etc.), and synopsis from Radarr/Sonarr → runs context analysis → updates the shared per-series glossary → translates with anti-calque rules and selectable style (**`natural` / `uncensored` / `neutral`**).
  - Unloads only SubForge's own models (`keep_alive: 0`) so other resident GPU services stay untouched.
  - **Phase B (`qwen3.5:9b`):**
    1. Sparse-diff editor pass (`polish_batch`) fixing calques, pronoun/subject flips, and consistency.
    2. Honest cross-model QE judge (eliminates self-grading bias).
    3. Weak-segment retranslation with active retry on low back-translation similarity.
    4. Reading-speed (CPS) shortening and deterministic tag/typography cleanup.
  - Severe QE failure (>20% untranslated or alignment mismatch) writes `<stem>.ru.srt.draft` (`needs_review`) and holds back Emby sync.
  - Forced re-translate and upgrades keep a `.bak` backup and bypass Translation Memory reads.
- **Built-in Hardware Advisor & Model Manager (`Models` tab):** detects GPU/VRAM (NVIDIA, Apple Silicon unified memory, AMD/Intel, CPU-only), RAM, and disk free space; scores each model (`Optimal` / `Fits` / `Tight` / `Too big`); pulls models in-app with live SSE progress; switches `Main` / `Aux` in 1 click; safely deletes unused models.
- **Option A "Kinozal" Web UI:** zero Node build step, modular `templates/index.html` + `static/styles.css` + `static/app.js`, tabs `Library` / `Queue` / `Models` / `Manual` / `Settings`, backend poster proxy, floating bottom live SSE bar, series glossary drawer, RU/EN toggle.
- **Notifications:** Emby (`/Library/Media/Updated`) and optional Telegram Bot API alerts.

---

## 📊 RTX 3060 (12 GB) Benchmark & Real A/B Result (`num_ctx=8192`)

| Model | Time (incl. cold load) | Speed | ETA 1000 lines | Untrans. | Tags | Notes |
|---|---:|---:|---:|---:|---:|---|
| `qwen3.5:9b` | `85.6s` | `1.40 lines/s` | `713s` | `0/120` | `90%` | Strong editor & QE judge; stiffer slang |
| **`gemma4:12b`** | **`77.5s`** | **`1.55 lines/s`** | **`646s`** | `1/120` | **`98%`** | Natural dialogue, **`64–78 t/s`** on GPU |

On a 710-line episode (`MobLand`-style crime drama, ~10 min total):
- `<i>He wants a sit.</i>` → *«Он хочет сесть.»* (v1) → **«Он хочет встречу.»** (v2)
- `<i>You know what I have to do now.</i>` → *«Теперь я знаю, что делать.»* (v1) → **«Ты знаешь, что мне теперь делать?»** (v2)
- `out the corner of me eye...` → *«боковым глазом...»* (v1) → **«краем глаза...»** (v2)

---

## 🛠 Other Deployment Options

### From Source (Python 3.11+)

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp config.example.json data/config.json
python app.py --serve
```

### Docker Compose

```bash
mkdir -p data && chown 1000:1000 data  # Linux bind-mount for non-root UID 1000
docker compose up -d --build
```

### Windows Service (NSSM)

```powershell
.\scripts\deploy_windows_nssm.ps1 -InstallDir "C:\Tools\ollama-subtitle-translator" -Port 5055
```

### Benchmark & Tests

```bash
python scripts/benchmark_models.py --srt sample.srt --models qwen3.5:9b gemma4:12b --url http://127.0.0.1:11434
pip install -r requirements-dev.txt
python -m pytest -q
node --check static/app.js
```

## License

[MIT](LICENSE)
