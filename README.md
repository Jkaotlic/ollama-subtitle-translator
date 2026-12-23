# SubForge (Ollama Subtitle Translator v2)

Автоматизированный локальный переводчик субтитров для медиабиблиотеки (`Radarr` / `Sonarr` / `Emby`) и ручного перевода `.srt`/видео. Работает без облачных ключей: поддерживает нативный **Ollama** и любой **OpenAI-совместимый сервер** (`llama-server`, LM Studio).

## Что нового в v2

- **Автоматика `*arr`:** вебхук `POST /api/webhook/arr` (`Download`, `Upgrade`, `isUpgrade: true`, `Test`) с защитой `X-Webhook-Token` + периодическое сканирование папок `media_roots`.
- **Умные правила дорожек (`ffprobe` + sidecar):**
  - Игнорирует `forced`/надписи при проверке наличия целевых субтитров.
  - Исключает `forced`/`commentary` из исходников, предпочитает обычный `subrip` → `ass`/`ssa` → `webvtt` → `mov_text` → `SDH`.
  - Пропускает файлы без текстовых субтитров (без Whisper/ASR и OCR).
  - При первом запуске каталог заполняется без автоперевода старого бэклога (`auto_translate_new_only: true`).
- **Надёжная очередь и сверка качества (QE):**
  - SQLite (`WAL`) очередь с одним воркером (`max_concurrent_jobs = 1`) и восстановлением после рестарта.
  - Общий глоссарий на сериал (по папке сериала + алиас `sonarr:<id>`), Translation Memory (SQLite).
  - 5 этапов: `Извлечение → Глоссарий → Перевод → Сверка (QE/CPS) → Emby`.
  - При высоком проценте непереведённых строк (>20%) или сдвиге выравнивания сохраняет `<stem>.ru.srt.draft` со статусом `needs_review` и не отправляет брак в Emby.
  - Принудительный переперевод и `Upgrade` делают резервную копию `.bak` и обходят чтение TM.
- **Гибкий LLM-слой:** нативный Ollama + OpenAI-совместимые серверы (`main`/`aux` модели раздельно, выгрузка только своих моделей `keep_alive: 0`).
- **Новый интерфейс «Кинозал»:** тёмная кино-палитра, вкладки `Библиотека` / `Очередь` / `Вручную` / `Настройки`, прокси постеров через бэкенд, плавающая полоса активного перевода с живым SSE-логом, шторка деталей с глоссарием и примерами `EN → RU`, переключатель `RU / EN`.
- **Уведомления:** Emby (`/Library/Media/Updated`) и опциональный Telegram Bot API.

## Быстрый старт

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp config.example.json data/config.json
python app.py --serve
```

Открой `http://localhost:5055`.

### Docker

```bash
mkdir -p data && chown 1000:1000 data  # на Linux для non-root UID 1000
docker compose up -d --build
```

### Windows-служба (NSSM)

```powershell
.\scripts\deploy_windows_nssm.ps1 -InstallDir "C:\Tools\ollama-subtitle-translator" -Port 5055
```

### Бенчмарк моделей под 12 ГБ VRAM

```bash
python scripts/benchmark_models.py --srt sample.srt --models qwen3.5:9b gemma4:12b --url http://127.0.0.1:11434
```

### Тесты

```bash
pip install -r requirements-dev.txt
python -m pytest -v
```
