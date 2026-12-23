# 🎬 SubForge (Ollama Subtitle Translator v2)

[![CI](https://github.com/Jkaotlic/ollama-subtitle-translator/actions/workflows/ci.yml/badge.svg)](https://github.com/Jkaotlic/ollama-subtitle-translator/actions/workflows/ci.yml)
[![Latest Release](https://img.shields.io/github/v/release/Jkaotlic/ollama-subtitle-translator?label=download)](https://github.com/Jkaotlic/ollama-subtitle-translator/releases/latest)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Tests](https://img.shields.io/badge/tests-265%20passed-34d399)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

**Русский** · [English](README.en.md)

Локальный автоматический переводчик субтитров для медиабиблиотеки (**Radarr / Sonarr / Emby**) и ручного перевода `.srt` и видео. Работает полностью офлайн, без облачных API-ключей — поддерживает нативный **Ollama** и любой **OpenAI-совместимый сервер** (`llama-server`, LM Studio).

---

## ⚡ Установка за 2 клика (Windows — для обычного пользователя)

Не нужно ставить Python, FFmpeg или возиться с консолью:

1. Скачайте **`SubForge-Setup-win64.exe`** (последняя версия — `v2.1.0`) со страницы [Releases](https://github.com/Jkaotlic/ollama-subtitle-translator/releases/latest).
2. Запустите установщик — ставится в `%LOCALAPPDATA%\Programs\SubForge`, **права администратора не требуются**, Python и FFmpeg/FFprobe уже внутри. По желанию можно включить ярлык на рабочем столе и автозапуск при входе в Windows.
3. Установите [Ollama](https://ollama.com/download) — модели скачивать в консоли не обязательно!
4. SubForge откроется сам на **`http://127.0.0.1:5055`**: откройте вкладку **Модели**, приложение само определит вашу видеокарту/VRAM/ОЗУ и предложит оптимальную связку `Main + Aux` с кнопкой **«Скачать и применить»**.

> Для **macOS (ARM64)**, **Linux (x64)** и портативной **Windows** на странице [Releases](https://github.com/Jkaotlic/ollama-subtitle-translator/releases/latest) есть готовые архивы с `SHA256SUMS.txt`.

---

## ✨ Возможности SubForge v2

- **Автоматика `*arr`:** вебхук `POST /api/webhook/arr` (`Download`, `Upgrade`, `isUpgrade: true`, `Test`) с защитой `X-Webhook-Token` + периодическое сканирование папок `media_roots`.
- **Безопасный первый запуск:** при первом скане каталог индексируется **без автоперевода** старого бэклога (`auto_translate_new_only: true`).
- **Умный подбор дорожек (`ffprobe` + sidecar):**
  - Игнорирует `forced`/надписи при проверке наличия полных целевых субтитров.
  - Исключает `forced`/`commentary` из исходников, предпочитает `subrip` → `ass`/`ssa` → `webvtt` → `mov_text` → `SDH`.
  - Пропускает файлы без текстовых субтитров (без ASR/Whisper и OCR).
- **Двухфазный локальный пайплайн качества (минимум перезагрузок VRAM):**
  - **Фаза A (`gemma4:12b`):** подтягивает название, год, жанр (`crime` и др.) и синопсис из Radarr/Sonarr → анализирует контекст и тон → пополняет общий глоссарий сериала → переводит с анти-кальковыми правилами и выбором стиля (**`natural` / `uncensored` / `neutral`**).
  - Выгружает только свои модели (`keep_alive: 0`), не мешая другим локальным сервисам на той же GPU.
  - **Фаза B (`qwen3.5:9b`):**
    1. Редакторский проход `polish_batch` (разреженный JSON-дифф: чинит кальки, сдвиги смысла, ты/вы и род).
    2. Честный кросс-модельный судья качества (QE) — без предвзятой самооценки.
    3. Повторный перевод слабых строк с активным retry при низком `back_translation`.
    4. Проверка скорости чтения (CPS) и нормализация тегов/типографики (`<i>`, тире, пробелы).
  - При высоком % непереведённых строк (>20%) или сдвиге выравнивания пишет `<stem>.ru.srt.draft` (`needs_review`) и не отправляет брак в Emby.
  - При `Upgrade` и ручном перепереводе делает бэкап `.bak` и обходит чтение Translation Memory.
- **Встроенный советчик железа и менеджер моделей (`Модели`):** автоматически определяет GPU/VRAM (NVIDIA, Apple Silicon unified memory, AMD/Intel, CPU-only), ОЗУ и свободный диск, помечает модели (`Идеально` / `Подойдёт` / `Впритык` / `Мало VRAM`), скачивает их прямо в браузере с живым прогресс-баром, переключает `Main` / `Aux` в 1 клик и безопасно удаляет неиспользуемые.
- **Новый интерфейс «Кинозал»:** тёмная кино-палитра, вкладки `Библиотека` / `Очередь` / `Модели` / `Вручную` / `Настройки`, прокси постеров через бэкенд, плавающая полоса активного перевода с живым SSE-логом, шторка деталей с редактируемым глоссарием и примерами `EN → RU`, переключатель `RU / EN`.
- **Уведомления:** автоматическое обновление Emby (`/Library/Media/Updated`) и опциональный Telegram Bot API.

---

## 📊 Бенчмарк и пример качества (RTX 3060 12 ГБ, `num_ctx=8192`)

### Скорость и точность (120 строк криминальной драмы, `think: false`)

| Модель | Время (с cold load) | Скорость | ETA 1000 строк | Неперев. | Теги | Комментарий |
|---|---:|---:|---:|---:|---:|---|
| `qwen3.5:9b` | `85.6s` | `1.40 lines/s` | `713s` | `0/120` | `90%` | Хороший редактор и судья, но хуже живой сленг в диалогах |
| **`gemma4:12b`** | **`77.5s`** | **`1.55 lines/s`** | **`646s`** | `1/120` | **`98%`** | Естественные диалоги, **`64–78 t/s`** на RTX 3060 |

### Сравнение **До → После** (710 строк серии, 2-фазный пайплайн ≈ 10 мин)

| Оригинал (EN) | v1 (одна модель) | v2 (`gemma4:12b` → `qwen3.5:9b`) |
|---|---|---|
| `<i>He wants a sit.</i>` | «Он хочет сесть.» | **«Он хочет встречу.»** |
| `<i>You know what I have to do now.</i>` | «Теперь я знаю, что делать.» | **«Ты знаешь, что мне теперь делать?»** |
| `out the corner of me eye...` | «я поглядывал боковым глазом...» | **«краем глаза...»** |
| `having a good old chin-wag.` | «и мы душевно болтали.» | **«поговорили по душам.»** |

---

## 🛠 Альтернативные способы запуска

### Из исходников (Python 3.11+)

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp config.example.json data/config.json
python app.py --serve
```

### Docker Compose

```bash
mkdir -p data && chown 1000:1000 data  # на Linux для non-root UID 1000
docker compose up -d --build
```

### Windows-служба (NSSM)

```powershell
.\scripts\deploy_windows_nssm.ps1 -InstallDir "C:\Tools\ollama-subtitle-translator" -Port 5055
```

### Подключение Radarr / Sonarr

В интерфейсе SubForge скопируйте **Webhook URL** со страницы **Настройки** (содержит `token`), затем в Radarr/Sonarr:
**Settings → Connect → + → Webhook** → включите `On Import` и `On Upgrade`, вставьте URL и нажмите **Test**.

### Бенчмарк своих моделей

```bash
python scripts/benchmark_models.py --srt sample.srt --models qwen3.5:9b gemma4:12b --url http://127.0.0.1:11434
```

### Тесты

```bash
pip install -r requirements-dev.txt
python -m pytest -q
node --check static/app.js
```

## Лицензия

[MIT](LICENSE)
