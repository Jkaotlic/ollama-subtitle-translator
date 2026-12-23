/* SubForge Option A ("Kinozal") SPA — vanilla JS, zero build step, full XSS escaping. */
(function () {
  "use strict";

  const I18N = {
    ru: {
      tab_library: "Библиотека",
      tab_queue: "Очередь",
      tab_models: "Модели",
      tab_manual: "Вручную",
      tab_settings: "Настройки",
      filter_needs: "Ждут перевода",
      filter_movies: "Фильмы",
      filter_series: "Сериалы",
      filter_all: "Все",
      search_ph: "Поиск фильма или сериала...",
      scan: "Сканировать",
      scanning: "Скан...",
      translate: "Перевести",
      retranslate: "Готово · ↻",
      details: "Детали",
      accept_draft: "Принять черновик",
      force_retranslate: "Переперевести",
      st_needs_target: "! Нет субтитров",
      st_queued: "○ В очереди",
      st_running: "● Перевод",
      st_done: "✓ Готово",
      st_needs_review: "⚠ Проверка",
      st_failed: "✕ Ошибка",
      st_has_target: "✓ Есть RU",
      st_no_source_subs: "○ Без субтитров",
      st_unsupported_image_subs: "○ PGS/VobSub",
      st_skipped_audio: "○ Есть озвучка",
      empty_lib: "Библиотека пуста. Добавь media_roots в настройках и нажми «Сканировать».",
      queue_active: "Активный перевод",
      queue_pending: "Очередь",
      queue_history: "История",
      queue_none: "Нет активных задач",
      cancel: "Отменить",
      retry: "Повторить",
      manual_title: "Ручной перевод файла (.srt / видео)",
      manual_pick: "Нажми, чтобы выбрать .srt файл",
      manual_target: "Целевой язык",
      manual_model: "Модель",
      manual_glossary: "Глоссарий (EN=RU, по одному на строку)",
      manual_start: "Запустить перевод",
      manual_download: "Скачать результат",
      save_settings: "Сохранить настройки",
      saved: "Настройки сохранены",
      test: "Тест",
      copy: "Копировать",
      copied: "Скопировано",
      tm_stats: "Translation Memory",
      tm_clear: "Очистить TM",
      glossary_title: "Глоссарий сериала",
      glossary_add: "Добавить",
      tracks_title: "Дорожки",
      samples_title: "Примеры перевода",
      episodes_title: "Серии",
      log_show: "Лог ▴",
      log_hide: "Скрыть ▾",
      stage_extract: "Извлечение",
      stage_glossary: "Глоссарий",
      stage_translate: "Перевод",
      stage_verify: "Сверка (QE)",
      stage_notify: "Emby",
      style_label: "Стиль перевода",
      style_natural: "Естественный (разговорный)",
      style_uncensored: "Без цензуры (18+, мат)",
      style_neutral: "Нейтральный",
      opt_context: "Анализ контекста и сюжета",
      opt_polish: "Редакторский проход (aux LLM)",
      hw_gpu: "Видеокарта",
      hw_vram: "VRAM (эффект.)",
      hw_ram: "ОЗУ",
      hw_disk: "Свободно на диске",
      hw_cpu: "Потоки CPU",
      hw_refresh: "Обновить железо",
      hw_none_gpu: "Только CPU",
      rec_title: "Рекомендуемая связка под ваше железо",
      rec_apply: "Применить связку",
      rec_download_apply: "Скачать и применить",
      fit_optimal: "Идеально",
      fit_fits: "Подойдёт",
      fit_tight: "Впритык",
      fit_too_big: "Мало VRAM",
      mdl_installed: "Скачана",
      mdl_active_main: "Основная",
      mdl_active_aux: "Сверка (aux)",
      mdl_download: "Скачать",
      mdl_downloading: "Загрузка...",
      mdl_set_main: "Сделать основной",
      mdl_set_aux: "Для сверки",
      mdl_delete: "Удалить",
      mdl_custom_title: "Скачать любую модель Ollama по тегу",
      mdl_extra_title: "Другие установленные модели Ollama",
      mdl_openai_note: "Режим OpenAI-compatible: загрузка внутри приложения доступна только для Ollama.",
      mdl_confirm_del: "Удалить модель из Ollama?",
      series_badge: "Сериал",
      movie_badge: "Фильм",
      seasons_short: "сез.",
      episodes_short: "сер.",
      missing_badge: "Нет RU",
      all_ready: "Все готовы",
      open_series: "Открыть серии",
      open_btn: "Открыть",
      no_src_short: "без исх. субт.",
      drawer_tab_missing: "Отсутствуют",
      drawer_tab_all: "Все серии",
      drawer_tab_done: "Готово",
      translate_all_missing: "Перевести все отсутствующие",
      translate_season: "Перевести сезон",
      season_label: "Сезон",
      season_specials: "Спецвыпуски / Прочее",
      back_to_series: "← К сериалу",
      no_missing_episodes: "Все серии уже с субтитрами!",
      no_done_episodes: "Готовых серий пока нет.",
      confirm_bulk_prefix: "Поставить в очередь перевод",
      coverage_done: "Готово",
      coverage_of: "из",
      coverage_missing: "без RU",
      review_short: "Проверка",
      queued_short: "В очереди",
      queued_count_msg: "Поставлено в очередь",
      skipped_short: "пропущено",
    },
    en: {
      tab_library: "Library",
      tab_queue: "Queue",
      tab_models: "Models",
      tab_manual: "Manual",
      tab_settings: "Settings",
      filter_needs: "Needs translation",
      filter_movies: "Movies",
      filter_series: "Series",
      filter_all: "All",
      search_ph: "Search movie or show...",
      scan: "Scan",
      scanning: "Scanning...",
      translate: "Translate",
      retranslate: "Done · ↻",
      details: "Details",
      accept_draft: "Accept draft",
      force_retranslate: "Re-translate",
      st_needs_target: "! Missing target",
      st_queued: "○ Queued",
      st_running: "● Translating",
      st_done: "✓ Done",
      st_needs_review: "⚠ Review",
      st_failed: "✕ Failed",
      st_has_target: "✓ Target exists",
      st_no_source_subs: "○ No subtitles",
      st_unsupported_image_subs: "○ Image subs",
      st_skipped_audio: "○ Target audio",
      empty_lib: "Library is empty. Add media_roots in Settings and click Scan.",
      queue_active: "Active job",
      queue_pending: "Pending queue",
      queue_history: "History",
      queue_none: "No active job",
      cancel: "Cancel",
      retry: "Retry",
      manual_title: "Manual file translation (.srt / video)",
      manual_pick: "Click to choose a .srt file",
      manual_target: "Target language",
      manual_model: "Model",
      manual_glossary: "Glossary (EN=RU, one per line)",
      manual_start: "Start translation",
      manual_download: "Download result",
      save_settings: "Save settings",
      saved: "Settings saved",
      test: "Test",
      copy: "Copy",
      copied: "Copied",
      tm_stats: "Translation Memory",
      tm_clear: "Clear TM",
      glossary_title: "Series glossary",
      glossary_add: "Add",
      tracks_title: "Tracks",
      samples_title: "Sample translations",
      episodes_title: "Episodes",
      log_show: "Log ▴",
      log_hide: "Hide ▾",
      stage_extract: "Extract",
      stage_glossary: "Glossary",
      stage_translate: "Translate",
      stage_verify: "Verify (QE)",
      stage_notify: "Emby",
      style_label: "Translation style",
      style_natural: "Natural (conversational)",
      style_uncensored: "Uncensored (18+, profanity)",
      style_neutral: "Neutral",
      opt_context: "Context & synopsis analysis",
      opt_polish: "Editor polish pass (aux LLM)",
      hw_gpu: "GPU",
      hw_vram: "VRAM (eff.)",
      hw_ram: "RAM",
      hw_disk: "Disk free",
      hw_cpu: "CPU threads",
      hw_refresh: "Refresh hardware",
      hw_none_gpu: "CPU only",
      rec_title: "Recommended pair for your hardware",
      rec_apply: "Apply pair",
      rec_download_apply: "Download & apply",
      fit_optimal: "Optimal",
      fit_fits: "Fits",
      fit_tight: "Tight",
      fit_too_big: "Too big",
      mdl_installed: "Installed",
      mdl_active_main: "Main",
      mdl_active_aux: "Editor (aux)",
      mdl_download: "Download",
      mdl_downloading: "Downloading...",
      mdl_set_main: "Set Main",
      mdl_set_aux: "Set Aux",
      mdl_delete: "Delete",
      mdl_custom_title: "Pull any custom Ollama tag",
      mdl_extra_title: "Other installed Ollama models",
      mdl_openai_note: "OpenAI-compatible mode: in-app downloads require the Ollama provider.",
      mdl_confirm_del: "Delete model from Ollama?",
      series_badge: "Series",
      movie_badge: "Movie",
      seasons_short: "seas.",
      episodes_short: "ep.",
      missing_badge: "Missing",
      all_ready: "All ready",
      open_series: "Open episodes",
      open_btn: "Open",
      no_src_short: "no src subs",
      drawer_tab_missing: "Missing",
      drawer_tab_all: "All",
      drawer_tab_done: "Done",
      translate_all_missing: "Translate all missing",
      translate_season: "Translate season",
      season_label: "Season",
      season_specials: "Specials / Other",
      back_to_series: "← Back to series",
      no_missing_episodes: "All episodes already have subtitles!",
      no_done_episodes: "No completed episodes yet.",
      confirm_bulk_prefix: "Queue translation for",
      coverage_done: "Ready",
      coverage_of: "of",
      coverage_missing: "missing",
      review_short: "Review",
      queued_short: "Queued",
      queued_count_msg: "Queued",
      skipped_short: "skipped",
    },
  };

  const STAGES = ["extract", "glossary", "translate", "verify", "notify"];
  const bootLanguages = JSON.parse(document.getElementById("bootLanguages")?.textContent || '["Russian","English"]');

  const state = {
    lang: "ru",
    tab: "library",
    filter: "needs",
    search: "",
    scanning: false,
    items: [],
    counts: { all: 0, needs: 0, movies: 0, series: 0, done: 0 },
    jobs: [],
    settings: null,
    models: { presets: [], installed: [], health: { ok: false }, main_model: "", aux_model: "" },
    hwData: null,
    pulls: {},
    tmStats: { count: 0, db_size_bytes: 0 },
    liveExpanded: false,
    recentLogs: [],
    drawerOpen: false,
    drawerMode: null,
    drawerSeriesKey: null,
    drawerEpisodeFilter: "missing",
    collapsedSeasons: {},
    drawerData: null,
    lastTriggerEl: null,
    manualFile: null,
    manualTaskId: null,
    manualProgress: 0,
    manualStatus: "",
    manualDownloadReady: false,
  };

  function t(key) {
    return (I18N[state.lang] && I18N[state.lang][key]) || I18N.ru[key] || key;
  }

  function escapeHtml(val) {
    return String(val ?? "").replace(/[&<>"']/g, (ch) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[ch]));
  }

  let toastTimer = null;
  function showToast(msg) {
    const el = document.getElementById("toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.add("hidden"), 3200);
  }

  async function apiJson(url, opts = {}) {
    const resp = await fetch(url, opts);
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.error || `HTTP ${resp.status}`);
    }
    return data;
  }

  function badgeHtml(status, progress) {
    if (status === "running") {
      return `<span class="badge badge-run">${escapeHtml(t("st_running"))} ${Math.round(progress || 0)}%</span>`;
    }
    if (status === "done") return `<span class="badge badge-ok">${escapeHtml(t("st_done"))}</span>`;
    if (status === "has_target") return `<span class="badge badge-ok">${escapeHtml(t("st_has_target"))}</span>`;
    if (status === "needs_target") return `<span class="badge badge-needs">${escapeHtml(t("st_needs_target"))}</span>`;
    if (status === "queued") return `<span class="badge badge-run">${escapeHtml(t("st_queued"))}</span>`;
    if (status === "needs_review") return `<span class="badge badge-needs">${escapeHtml(t("st_needs_review"))}</span>`;
    if (status === "failed") return `<span class="badge badge-err">${escapeHtml(t("st_failed"))}</span>`;
    return `<span class="badge badge-neutral">${escapeHtml(t("st_" + status) || status)}</span>`;
  }

  function morphButtonHtml(item) {
    const runningJob = state.jobs.find((j) => j.item_id === item.id && j.status === "running");
    if (item.status === "running" || runningJob) {
      const pct = Math.round(runningJob ? runningJob.progress : 0);
      return `<button type="button" class="morph-btn is-running" disabled aria-busy="true">
        <span class="morph-fill" style="width:${pct}%"></span>
        <span class="morph-label">● ${pct}%</span>
      </button>`;
    }
    if (item.status === "done" || item.status === "has_target") {
      return `<button type="button" class="morph-btn is-done" data-action="translate-item" data-id="${item.id}" data-force="1">
        <span class="morph-label">${escapeHtml(t("retranslate"))}</span>
      </button>`;
    }
    return `<button type="button" class="morph-btn" data-action="translate-item" data-id="${item.id}" data-force="0">
      <span class="morph-label">+ ${escapeHtml(t("translate"))}</span>
    </button>`;
  }

  function updateHeader() {
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      const active = btn.dataset.tab === state.tab;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
      if (btn.dataset.tab === "queue") {
        const cnt = state.jobs.filter((j) => j.status === "queued" || j.status === "running").length;
        btn.textContent = cnt > 0 ? `${t("tab_queue")} · ${cnt}` : t("tab_queue");
      } else {
        btn.textContent = t("tab_" + btn.dataset.tab);
      }
    });
    const dot = document.getElementById("llmStatusDot");
    const txt = document.getElementById("llmStatusText");
    if (dot && txt) {
      const ok = Boolean(state.models.health && state.models.health.ok);
      dot.className = "dot " + (ok ? "dot-ok" : "dot-off");
      txt.textContent = ok
        ? (state.models.main_model || "LLM OK")
        : "LLM offline";
    }
    const langBtn = document.getElementById("langToggle");
    if (langBtn) langBtn.textContent = state.lang.toUpperCase();
  }

  function updateLiveBar() {
    const bar = document.getElementById("liveBar");
    if (!bar) return;
    const active = state.jobs.find((j) => j.status === "running") || state.jobs.find((j) => j.status === "queued");
    if (!active) {
      bar.classList.add("hidden");
      return;
    }
    bar.classList.remove("hidden");
    document.getElementById("liveTitle").textContent = active.item_title || `Job #${active.id}`;
    document.getElementById("liveStage").textContent = t("stage_" + active.stage) || active.stage;
    const pct = Math.round(active.progress || 0);
    document.getElementById("liveProgressFill").style.width = `${pct}%`;
    document.getElementById("livePct").textContent = `${pct}%`;
    document.getElementById("liveExpandLabel").textContent = state.liveExpanded ? t("log_hide") : t("log_show");
    document.getElementById("liveBarToggle").setAttribute("aria-expanded", String(state.liveExpanded));

    const panel = document.getElementById("liveBarPanel");
    panel.classList.toggle("hidden", !state.liveExpanded);
    if (state.liveExpanded) {
      const curIdx = STAGES.indexOf(active.stage);
      document.getElementById("liveStages").innerHTML = STAGES.map((st, idx) => {
        const cls = idx < curIdx ? "ok" : idx === curIdx ? "now" : "muted";
        const icon = idx < curIdx ? "✓" : idx === curIdx ? "●" : "○";
        const col = cls === "ok" ? "var(--ok)" : cls === "now" ? "var(--accent)" : "var(--muted)";
        return `<span style="color:${col}">${icon} ${escapeHtml(t("stage_" + st))}</span>`;
      }).join(" › ");
      document.getElementById("liveLogBox").textContent = state.recentLogs.slice(-6).join("\n") || "...";
    }
  }

  function formatEpCode(ep) {
    if (ep.season != null && ep.episode != null) {
      return `S${String(ep.season).padStart(2, "0")}E${String(ep.episode).padStart(2, "0")}`;
    }
    if (ep.episode != null) return `E${String(ep.episode).padStart(2, "0")}`;
    return "#";
  }

  function seriesStatusBadgeHtml(it) {
    const activeIds = it.active_item_ids || [];
    const runningJob = state.jobs.find((j) => j.status === "running" && activeIds.includes(j.item_id));
    if (runningJob) {
      return `<span class="badge badge-run">${escapeHtml(t("st_running"))} ${Math.round(runningJob.progress || 0)}%</span>`;
    }
    if ((it.active_count || 0) > 0) {
      return `<span class="badge badge-run">○ ${escapeHtml(t("queued_short"))} · ${it.active_count}</span>`;
    }
    if ((it.review_count || 0) > 0) {
      return `<span class="badge badge-needs">⚠ ${escapeHtml(t("review_short"))} · ${it.review_count}</span>`;
    }
    if ((it.missing_count || 0) > 0) {
      return `<span class="badge badge-needs">! ${escapeHtml(t("missing_badge"))}: ${it.missing_count}/${it.total_episodes}</span>`;
    }
    if ((it.done_count || 0) > 0) {
      return `<span class="badge badge-ok">✓ ${it.done_count}/${it.total_episodes}</span>`;
    }
    return badgeHtml(it.status, 0);
  }

  function renderSeriesCard(it) {
    const posterHtml = it.poster_source && it.poster_id
      ? `<img class="poster-img" src="/api/v2/poster/${encodeURIComponent(it.poster_source)}/${encodeURIComponent(it.poster_id)}" alt="" loading="lazy" onerror="this.remove()" />`
      : "";
    const seasonCount = (it.seasons || []).length;
    const typeLabel = seasonCount > 0
      ? `${t("series_badge")} · ${seasonCount} ${t("seasons_short")}`
      : t("series_badge");
    const total = it.total_episodes || 0;
    const done = it.done_count || 0;
    const missing = it.missing_count || 0;
    const donePct = total > 0 ? Math.round((done / total) * 100) : 0;
    let coverageText = `${t("coverage_done")} ${done} ${t("coverage_of")} ${total}`;
    if (missing > 0) coverageText += ` · ${t("coverage_missing")}: ${missing}`;
    else if ((it.no_subs_count || 0) > 0) coverageText += ` · ${t("no_src_short")}: ${it.no_subs_count}`;
    const skEsc = escapeHtml(it.series_key);
    const btnCls = missing > 0 ? "btn btn-accent series-open-btn" : "btn series-open-btn";
    const btnText = missing > 0
      ? `${t("open_btn")} · ${missing} ${t("coverage_missing")} ›`
      : `${t("open_series")} ›`;

    return `<article class="media-card card-series">
      <button type="button" class="media-art art-series" data-action="open-series" data-key="${skEsc}">
        ${posterHtml}
        <div class="art-top">
          <span class="badge badge-neutral">${escapeHtml(typeLabel)}</span>
          ${seriesStatusBadgeHtml(it)}
        </div>
        <div class="art-bottom">
          <span class="art-sub">${escapeHtml(it.year || "")}</span>
          <span class="art-sub">${total} ${escapeHtml(t("episodes_short"))}</span>
        </div>
      </button>
      <div class="media-body">
        <div>
          <button type="button" class="media-title" data-action="open-series" data-key="${skEsc}">${escapeHtml(it.title)}</button>
          <div class="series-coverage">
            <div class="coverage-track"><div class="coverage-fill" style="width:${donePct}%"></div></div>
            <div class="coverage-meta">${escapeHtml(coverageText)}</div>
          </div>
        </div>
        <div class="card-actions">
          <button type="button" class="${btnCls}" data-action="open-series" data-key="${skEsc}">${escapeHtml(btnText)}</button>
        </div>
      </div>
    </article>`;
  }

  function renderLibrary() {
    const chips = [
      { id: "needs", label: `${t("filter_needs")} (${state.counts.needs || 0})` },
      { id: "series", label: `${t("filter_series")} (${state.counts.series || 0})` },
      { id: "movies", label: `${t("filter_movies")} (${state.counts.movies || 0})` },
      { id: "all", label: `${t("filter_all")} (${state.counts.all || 0})` },
    ];
    const cards = state.items.map((it) => {
      if (it.entry_type === "series") return renderSeriesCard(it);
      const posterHtml = it.poster_source && it.poster_id
        ? `<img class="poster-img" src="/api/v2/poster/${encodeURIComponent(it.poster_source)}/${encodeURIComponent(it.poster_id)}" alt="" loading="lazy" onerror="this.remove()" />`
        : "";
      const subMeta = it.qe_score != null ? `QE ${Number(it.qe_score).toFixed(1)}/5` : (it.year || "");
      return `<article class="media-card">
        <button type="button" class="media-art" data-action="open-drawer" data-id="${it.id}">
          ${posterHtml}
          <div class="art-top">
            <span class="badge badge-neutral">${escapeHtml(t("movie_badge"))}</span>
            ${badgeHtml(it.status, 0)}
          </div>
          <div class="art-bottom">
            <span class="art-sub">${escapeHtml(subMeta)}</span>
          </div>
        </button>
        <div class="media-body">
          <div>
            <button type="button" class="media-title" data-action="open-drawer" data-id="${it.id}">${escapeHtml(it.title)}</button>
            <div class="media-meta">${escapeHtml(it.reason || "")}</div>
          </div>
          <div class="card-actions">
            ${morphButtonHtml(it)}
            <button type="button" class="btn" data-action="open-drawer" data-id="${it.id}">${escapeHtml(t("details"))}</button>
          </div>
        </div>
      </article>`;
    }).join("");

    return `<div class="toolbar">
        <div class="chip-row">
          ${chips.map((c) => `<button type="button" class="chip ${state.filter === c.id ? "active" : ""}" data-action="filter" data-filter="${c.id}">${escapeHtml(c.label)}</button>`).join("")}
        </div>
        <div class="search-group">
          <input type="search" id="libSearch" class="input" value="${escapeHtml(state.search)}" placeholder="${escapeHtml(t("search_ph"))}" />
          <button type="button" class="btn btn-accent" data-action="scan" ${state.scanning ? "disabled" : ""}>${escapeHtml(state.scanning ? t("scanning") : t("scan"))}</button>
        </div>
      </div>
      ${state.items.length ? `<div class="card-grid">${cards}</div>` : `<div class="empty-state">${escapeHtml(t("empty_lib"))}</div>`}`;
  }

  function renderQueue() {
    const running = state.jobs.find((j) => j.status === "running");
    const pending = state.jobs.filter((j) => j.status === "queued");
    const history = state.jobs.filter((j) => !["running", "queued"].includes(j.status)).slice(0, 20);

    let activeHtml = `<div class="empty-state">${escapeHtml(t("queue_none"))}</div>`;
    if (running) {
      const curIdx = STAGES.indexOf(running.stage);
      activeHtml = `<div class="stack">
        <div class="row-item">
          <div>
            <strong>${escapeHtml(running.item_title || `Job #${running.id}`)}</strong>
            <div class="media-meta">${escapeHtml(running.trigger)} · ${Math.round(running.progress || 0)}%</div>
          </div>
          <button type="button" class="btn btn-err" data-action="cancel-job" data-id="${running.id}">${escapeHtml(t("cancel"))}</button>
        </div>
        <div class="stages-grid">
          ${STAGES.map((st, idx) => {
            const cls = idx < curIdx ? "done" : idx === curIdx ? "now" : "";
            return `<div class="stage-pill ${cls}">${idx < curIdx ? "✓" : idx === curIdx ? "●" : "○"} ${escapeHtml(t("stage_" + st))}</div>`;
          }).join("")}
        </div>
        <pre class="log-box">${escapeHtml(state.recentLogs.slice(-10).join("\n") || "...")}</pre>
      </div>`;
    }

    return `<div class="panel"><h2>${escapeHtml(t("queue_active"))}</h2>${activeHtml}</div>
      <div class="grid-2">
        <div class="panel">
          <h3>${escapeHtml(t("queue_pending"))} (${pending.length})</h3>
          <div class="stack">
            ${pending.map((j) => `<div class="row-item">
              <div><strong>${escapeHtml(j.item_title || `Job #${j.id}`)}</strong><div class="media-meta">${escapeHtml(j.trigger)}</div></div>
              <button type="button" class="btn btn-err" data-action="cancel-job" data-id="${j.id}">${escapeHtml(t("cancel"))}</button>
            </div>`).join("") || `<div class="media-meta">—</div>`}
          </div>
        </div>
        <div class="panel">
          <h3>${escapeHtml(t("queue_history"))} (${history.length})</h3>
          <div class="stack">
            ${history.map((j) => `<div class="row-item">
              <div>
                <strong>${escapeHtml(j.item_title || `Job #${j.id}`)}</strong>
                <div class="media-meta">${j.duration_seconds != null ? `${Math.round(j.duration_seconds)}s · ` : ""}${j.qe_score != null ? `QE ${Number(j.qe_score).toFixed(1)}/5` : ""} ${j.emby_synced ? "· Emby ✓" : ""}</div>
              </div>
              <div style="display:flex;gap:6px;align-items:center">
                ${badgeHtml(j.status, j.progress)}
                ${j.status === "failed" ? `<button type="button" class="btn" data-action="retry-job" data-id="${j.id}">${escapeHtml(t("retry"))}</button>` : ""}
              </div>
            </div>`).join("") || `<div class="media-meta">—</div>`}
          </div>
        </div>
      </div>`;
  }

  function renderManual() {
    const langOpts = bootLanguages.map((l) => `<option value="${escapeHtml(l)}">${escapeHtml(l)}</option>`).join("");
    const modelVal = state.models.main_model || "qwen3.5:9b";
    return `<div class="panel">
      <h2>${escapeHtml(t("manual_title"))}</h2>
      <div class="field">
        <input type="file" id="manualFileInput" accept=".srt" class="hidden" />
        <button type="button" class="dropzone ${state.manualFile ? "has-file" : ""}" id="manualDropBtn">
          ${escapeHtml(state.manualFile ? `✓ ${state.manualFile.name}` : t("manual_pick"))}
        </button>
      </div>
      <div class="grid-2">
        <div class="field">
          <label for="manualLang">${escapeHtml(t("manual_target"))}</label>
          <select id="manualLang" class="select">${langOpts}</select>
        </div>
        <div class="field">
          <label for="manualModel">${escapeHtml(t("manual_model"))}</label>
          <input id="manualModel" class="input" type="text" value="${escapeHtml(modelVal)}" />
        </div>
      </div>
      <div class="field">
        <label for="manualGlossary">${escapeHtml(t("manual_glossary"))}</label>
        <textarea id="manualGlossary" class="textarea" placeholder="Lumon=Люмон"></textarea>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center">
        <button type="button" class="btn btn-accent" data-action="manual-start">${escapeHtml(t("manual_start"))}</button>
        ${state.manualDownloadReady && state.manualTaskId ? `<a class="btn btn-ok" href="/download/${encodeURIComponent(state.manualTaskId)}">${escapeHtml(t("manual_download"))}</a>` : ""}
        <span class="media-meta" id="manualStatus">${escapeHtml(state.manualStatus)}</span>
      </div>
    </div>`;
  }

  function renderSettings() {
    const s = state.settings;
    if (!s) return `<div class="empty-state">Loading...</div>`;
    const rootsText = (s.media_roots || []).map((r) => `${r.kind}:${r.path}`).join("\n");
    const webhookUrl = `${location.origin}/api/webhook/arr`;
    return `<form id="settingsForm" class="stack">
      <div class="grid-2">
        <div class="panel">
          <h3>LLM · Main &amp; Aux</h3>
          <div class="field"><label>Main provider</label>
            <select name="main_kind" class="select">
              <option value="ollama" ${s.main_llm.kind === "ollama" ? "selected" : ""}>Ollama</option>
              <option value="openai_compat" ${s.main_llm.kind === "openai_compat" ? "selected" : ""}>OpenAI-compatible (llama-server / LM Studio)</option>
            </select>
          </div>
          <div class="field"><label>Main URL</label><input name="main_url" class="input" value="${escapeHtml(s.main_llm.base_url)}" /></div>
          <div class="field"><label>Main model</label><input name="main_model" class="input" value="${escapeHtml(s.main_llm.model)}" /></div>
          <div class="field"><label>Main API key (${s.main_llm.api_key_configured ? "configured" : "empty"})</label><input name="main_key" type="password" class="input" placeholder="leave blank to keep" /></div>
          <div class="field"><label>Aux model (glossary / QE)</label><input name="aux_model" class="input" value="${escapeHtml(s.aux_llm.model)}" /></div>
          <button type="button" class="btn" data-action="test-int" data-target="main_llm">${escapeHtml(t("test"))} LLM</button>
        </div>

        <div class="panel">
          <h3>Automation &amp; Media Roots</h3>
          <div class="field"><label>media_roots (movies:/path or series:/path per line)</label>
            <textarea name="media_roots" class="textarea">${escapeHtml(rootsText)}</textarea>
          </div>
          <div class="grid-2">
            <div class="field"><label>source_lang</label><input name="source_lang" class="input" value="${escapeHtml(s.source_lang)}" /></div>
            <div class="field"><label>target_lang</label><input name="target_lang" class="input" value="${escapeHtml(s.target_lang)}" /></div>
          </div>
          <label class="check-row"><input type="checkbox" name="auto_translate_new_only" ${s.auto_translate_new_only ? "checked" : ""} /><span>auto_translate_new_only</span></label>
          <label class="check-row"><input type="checkbox" name="skip_if_target_audio" ${s.skip_if_target_audio ? "checked" : ""} /><span>skip_if_target_audio</span></label>
          <div class="field"><label>${escapeHtml(t("style_label"))}</label>
            <select name="translation_style" class="select">
              <option value="natural" ${(s.translation_style || "natural") === "natural" ? "selected" : ""}>${escapeHtml(t("style_natural"))}</option>
              <option value="uncensored" ${s.translation_style === "uncensored" ? "selected" : ""}>${escapeHtml(t("style_uncensored"))}</option>
              <option value="neutral" ${s.translation_style === "neutral" ? "selected" : ""}>${escapeHtml(t("style_neutral"))}</option>
            </select>
          </div>
          <label class="check-row"><input type="checkbox" name="use_context_analysis" ${s.use_context_analysis !== false ? "checked" : ""} /><span>${escapeHtml(t("opt_context"))}</span></label>
          <label class="check-row"><input type="checkbox" name="use_polish_pass" ${s.use_polish_pass !== false ? "checked" : ""} /><span>${escapeHtml(t("opt_polish"))}</span></label>
          <label class="check-row"><input type="checkbox" name="use_llm_judge" ${s.use_llm_judge ? "checked" : ""} /><span>LLM-as-judge QE</span></label>
          <label class="check-row"><input type="checkbox" name="use_back_translation" ${s.use_back_translation ? "checked" : ""} /><span>Back-translation</span></label>
          <div class="field" style="margin-top:8px">
            <label>Webhook URL (Radarr / Sonarr)</label>
            <div style="display:flex;gap:6px">
              <input class="input" readonly value="${escapeHtml(webhookUrl)}" />
              <button type="button" class="btn" data-action="copy-text" data-text="${escapeHtml(webhookUrl)}">${escapeHtml(t("copy"))}</button>
            </div>
          </div>
        </div>
      </div>

      <div class="grid-2">
        <div class="panel">
          <h3>Radarr / Sonarr / Emby</h3>
          ${["radarr", "sonarr", "emby"].map((name) => {
            const it = s[name];
            return `<div class="row-item" style="flex-direction:column;align-items:stretch;margin-bottom:8px">
              <div style="display:flex;justify-content:space-between;align-items:center">
                <label style="display:flex;align-items:center;gap:6px;font-weight:600"><input type="checkbox" name="${name}_enabled" ${it.enabled ? "checked" : ""} />${name.toUpperCase()}</label>
                <button type="button" class="btn" data-action="test-int" data-target="${name}">${escapeHtml(t("test"))}</button>
              </div>
              <input name="${name}_url" class="input" placeholder="http://127.0.0.1:..." value="${escapeHtml(it.url)}" />
              <input name="${name}_key" type="password" class="input" placeholder="API key (${it.api_key_configured ? "configured" : "empty"})" />
            </div>`;
          }).join("")}
        </div>

        <div class="panel">
          <h3>Telegram &amp; ${escapeHtml(t("tm_stats"))}</h3>
          <label class="check-row"><input type="checkbox" name="tg_enabled" ${s.telegram.enabled ? "checked" : ""} /><span>Telegram Bot notifications</span></label>
          <div class="field"><label>Bot token (${s.telegram.bot_token_configured ? "configured" : "empty"})</label><input name="tg_token" type="password" class="input" placeholder="leave blank to keep" /></div>
          <div class="field"><label>Chat ID</label><input name="tg_chat" class="input" value="${escapeHtml(s.telegram.chat_id)}" /></div>
          <div class="field"><label>Public URL</label><input name="tg_url" class="input" value="${escapeHtml(s.telegram.public_url)}" placeholder="https://example.com" /></div>
          <div style="display:flex;gap:8px;margin-bottom:14px">
            <button type="button" class="btn" data-action="test-int" data-target="telegram">${escapeHtml(t("test"))} Telegram</button>
          </div>
          <div class="row-item">
            <span class="media-meta">${escapeHtml(t("tm_stats"))}: ${state.tmStats.count || 0}</span>
            <button type="button" class="btn btn-err" data-action="clear-tm">${escapeHtml(t("tm_clear"))}</button>
          </div>
        </div>
      </div>

      <div>
        <button type="submit" class="btn btn-accent">${escapeHtml(t("save_settings"))}</button>
      </div>
    </form>`;
  }

  function renderModels() {
    const hd = state.hwData;
    if (!hd) {
      return `<div class="panel"><div class="media-meta">Loading hardware &amp; models...</div></div>`;
    }
    const hw = hd.hardware || {};
    const gpuName = (hw.gpus && hw.gpus.length)
      ? `${hw.gpus[0].name}${hw.gpus[0].unified ? " (unified)" : ""}`
      : t("hw_none_gpu");
    const rec = hd.recommended_pair || {};
    const models = hd.models || [];
    const byId = Object.fromEntries(models.map((m) => [m.id, m]));
    const recMainInstalled = Boolean(byId[rec.main] && byId[rec.main].installed);
    const recAuxInstalled = Boolean(byId[rec.aux] && byId[rec.aux].installed);
    const bothInstalled = recMainInstalled && recAuxInstalled;
    const isOllama = hd.provider_kind === "ollama";
    const missingPair = [rec.main, rec.aux].filter((id, idx, arr) => id && arr.indexOf(id) === idx && !(byId[id] && byId[id].installed));

    const cardsHtml = models.map((m) => {
      const pull = state.pulls[m.id] || m.pull || null;
      const isPulling = pull && (pull.status === "pulling" || pull.status === "queued");
      const pct = pull ? Math.round(pull.progress || 0) : 0;
      const canPull = isOllama && m.pullable_ollama !== false;
      const fitCls = `fit-badge fit-${escapeHtml(m.fit || "fits")}`;
      const isRec = Boolean(m.recommended_main || m.recommended_aux);
      return `<article class="model-card ${isRec ? "is-rec" : ""}" data-model-card="${escapeHtml(m.id)}">
        <div class="model-card-head">
          <div>
            <h4 class="model-title">${escapeHtml(m.name || m.id)}</h4>
            <div class="model-id">${escapeHtml(m.id)}</div>
          </div>
          <span class="${fitCls}" title="${escapeHtml(m.fit_reason || "")}">${escapeHtml(t("fit_" + (m.fit || "fits")))}</span>
        </div>
        <div class="model-role">${escapeHtml(m.role || "")}</div>
        <div class="model-badges">
          <span class="badge badge-neutral">${escapeHtml(m.vram || `~${m.vram_gb || "?"} GB`)}</span>
          ${m.size_gb ? `<span class="badge badge-neutral">${escapeHtml(m.size_gb)} GB</span>` : ""}
          ${m.installed ? `<span class="badge badge-ok">✓ ${escapeHtml(t("mdl_installed"))}</span>` : ""}
          ${m.active_main ? `<span class="badge badge-accent">${escapeHtml(t("mdl_active_main"))}</span>` : ""}
          ${m.active_aux ? `<span class="badge badge-run">${escapeHtml(t("mdl_active_aux"))}</span>` : ""}
        </div>
        <div class="pull-progress ${isPulling ? "" : "hidden"}" data-pull-box="${escapeHtml(m.id)}">
          <div class="pull-track"><div class="pull-fill" data-pull-fill="${escapeHtml(m.id)}" style="width:${pct}%"></div></div>
          <div class="pull-meta"><span data-pull-detail="${escapeHtml(m.id)}">${escapeHtml((pull && pull.detail) || "")}</span><span data-pull-pct="${escapeHtml(m.id)}">${pct}%</span></div>
        </div>
        <div class="model-actions">
          ${m.installed
            ? `${!m.active_main ? `<button type="button" class="btn btn-accent" data-action="select-model" data-model="${escapeHtml(m.id)}" data-role="main">${escapeHtml(t("mdl_set_main"))}</button>` : ""}
               ${!m.active_aux && m.can_be_aux !== false ? `<button type="button" class="btn" data-action="select-model" data-model="${escapeHtml(m.id)}" data-role="aux">${escapeHtml(t("mdl_set_aux"))}</button>` : ""}
               ${isOllama && !m.active_main && !m.active_aux ? `<button type="button" class="btn btn-err" data-action="delete-model" data-model="${escapeHtml(m.id)}">${escapeHtml(t("mdl_delete"))}</button>` : ""}`
            : canPull
              ? `<button type="button" class="btn btn-accent" data-action="pull-model" data-model="${escapeHtml(m.id)}" ${isPulling ? "disabled" : ""}>${escapeHtml(isPulling ? t("mdl_downloading") : t("mdl_download"))}</button>`
              : `<span class="media-meta">${escapeHtml(m.provider || "external")}</span>`}
        </div>
      </article>`;
    }).join("");

    const extras = (hd.extra_installed || []).map((id) => {
      const isMain = id === hd.main_model;
      const isAux = id === hd.aux_model;
      return `<div class="row-item">
        <div><strong>${escapeHtml(id)}</strong> ${isMain ? `<span class="badge badge-accent">${escapeHtml(t("mdl_active_main"))}</span>` : ""} ${isAux ? `<span class="badge badge-run">${escapeHtml(t("mdl_active_aux"))}</span>` : ""}</div>
        <div style="display:flex;gap:6px">
          ${!isMain ? `<button type="button" class="btn" data-action="select-model" data-model="${escapeHtml(id)}" data-role="main">${escapeHtml(t("mdl_set_main"))}</button>` : ""}
          ${!isAux ? `<button type="button" class="btn" data-action="select-model" data-model="${escapeHtml(id)}" data-role="aux">${escapeHtml(t("mdl_set_aux"))}</button>` : ""}
          ${isOllama && !isMain && !isAux ? `<button type="button" class="btn btn-err" data-action="delete-model" data-model="${escapeHtml(id)}">${escapeHtml(t("mdl_delete"))}</button>` : ""}
        </div>
      </div>`;
    }).join("");

    return `<div class="stack">
      <div class="hw-banner">
        <div><div class="hw-metric-label">${escapeHtml(t("hw_gpu"))}</div><div class="hw-metric-val">${escapeHtml(gpuName)}</div></div>
        <div><div class="hw-metric-label">${escapeHtml(t("hw_vram"))}</div><div class="hw-metric-val">${escapeHtml(hw.effective_vram_gb || 0)} GB (${escapeHtml(hw.tier || "cpu")})</div></div>
        <div><div class="hw-metric-label">${escapeHtml(t("hw_ram"))}</div><div class="hw-metric-val">${escapeHtml(hw.ram_gb || 0)} GB</div></div>
        <div><div class="hw-metric-label">${escapeHtml(t("hw_disk"))}</div><div class="hw-metric-val">${escapeHtml(hw.disk_free_gb || 0)} GB</div></div>
        <div><div class="hw-metric-label">${escapeHtml(t("hw_cpu"))}</div><div class="hw-metric-val">${escapeHtml(hw.cpu_count || 1)}</div></div>
        <div style="display:flex;align-items:center;justify-content:flex-end"><button type="button" class="btn" data-action="refresh-hw">${escapeHtml(t("hw_refresh"))}</button></div>
      </div>

      ${!isOllama ? `<div class="panel"><div class="media-meta">${escapeHtml(t("mdl_openai_note"))}</div></div>` : ""}

      <div class="rec-banner">
        <div>
          <div style="font-size:12px;color:var(--accent);font-weight:700">${escapeHtml(t("rec_title"))}</div>
          <div style="font-size:14px;margin-top:3px">Main: <strong>${escapeHtml(rec.main || "—")}</strong> · Aux: <strong>${escapeHtml(rec.aux || "—")}</strong></div>
        </div>
        ${bothInstalled
          ? `<button type="button" class="btn btn-ok" data-action="apply-rec-pair" data-main="${escapeHtml(rec.main)}" data-aux="${escapeHtml(rec.aux)}" data-missing="">${escapeHtml(t("rec_apply"))}</button>`
          : isOllama
            ? `<button type="button" class="btn btn-accent" data-action="apply-rec-pair" data-main="${escapeHtml(rec.main)}" data-aux="${escapeHtml(rec.aux)}" data-missing="${escapeHtml(missingPair.join(","))}">${escapeHtml(t("rec_download_apply"))}</button>`
            : ""}
      </div>

      <div class="model-grid">${cardsHtml}</div>

      ${isOllama ? `<div class="panel">
        <h3 style="margin:0 0 8px">${escapeHtml(t("mdl_custom_title"))}</h3>
        <form id="customPullForm" style="display:flex;gap:8px;flex-wrap:wrap">
          <input name="model" class="input" style="max-width:340px" placeholder="e.g. gemma4:e4b" />
          <button type="submit" class="btn btn-accent">${escapeHtml(t("mdl_download"))}</button>
        </form>
      </div>` : ""}

      ${extras ? `<div class="panel">
        <h3 style="margin:0 0 8px">${escapeHtml(t("mdl_extra_title"))}</h3>
        <div class="stack">${extras}</div>
      </div>` : ""}
    </div>`;
  }

  function renderMain() {
    updateHeader();
    updateLiveBar();
    const main = document.getElementById("mainContent");
    const activeEl = document.activeElement;
    const wasSearch = activeEl && activeEl.id === "libSearch";
    const selStart = wasSearch ? activeEl.selectionStart : null;

    if (state.tab === "library") main.innerHTML = renderLibrary();
    else if (state.tab === "queue") main.innerHTML = renderQueue();
    else if (state.tab === "models") main.innerHTML = renderModels();
    else if (state.tab === "manual") main.innerHTML = renderManual();
    else main.innerHTML = renderSettings();

    if (wasSearch) {
      const inp = document.getElementById("libSearch");
      if (inp) {
        inp.focus();
        if (selStart !== null) inp.setSelectionRange(selStart, selStart);
      }
    }
  }

  function episodeMatchesFilter(ep, filter) {
    if (filter === "missing") return !["done", "has_target", "skipped_audio"].includes(ep.status);
    if (filter === "done") return ["done", "has_target"].includes(ep.status);
    return true;
  }

  function renderGlossarySection(seriesKey, glossary) {
    const terms = Object.entries(glossary || {});
    return `<section class="stack">
      <h3 style="margin:0;font-size:13px;color:var(--muted)">${escapeHtml(t("glossary_title"))}</h3>
      <div class="glossary-chips">
        ${terms.map(([k, v]) => `<span class="glossary-chip">${escapeHtml(k)} → ${escapeHtml(v)} <button type="button" class="glossary-del" data-action="del-term" data-key="${escapeHtml(seriesKey)}" data-src="${escapeHtml(k)}">✕</button></span>`).join("")}
      </div>
      <form id="glossaryForm" data-key="${escapeHtml(seriesKey)}" style="display:flex;gap:8px">
        <input name="src" class="input" placeholder="Source" />
        <input name="tgt" class="input" placeholder="Target" />
        <button type="submit" class="btn">${escapeHtml(t("glossary_add"))}</button>
      </form>
    </section>`;
  }

  function renderSeriesDrawerBody() {
    const { series, seasons, glossary } = state.drawerData;
    const skEsc = escapeHtml(series.series_key);
    const total = series.total_episodes || 0;
    const done = series.done_count || 0;
    const missing = series.missing_count || 0;
    const donePct = total > 0 ? Math.round((done / total) * 100) : 0;
    const posterHtml = series.poster_source && series.poster_id
      ? `<img class="drawer-poster" src="/api/v2/poster/${encodeURIComponent(series.poster_source)}/${encodeURIComponent(series.poster_id)}" alt="" loading="lazy" onerror="this.remove()" />`
      : "";
    const metaParts = [];
    if (series.year) metaParts.push(String(series.year));
    if ((series.seasons || []).length) metaParts.push(`${series.seasons.length} ${t("seasons_short")}`);
    metaParts.push(`${total} ${t("episodes_short")}`);

    const epChips = [
      { id: "missing", label: `${t("drawer_tab_missing")} (${series.untranslated_count || 0})` },
      { id: "all", label: `${t("drawer_tab_all")} (${total})` },
      { id: "done", label: `${t("drawer_tab_done")} (${done})` },
    ];

    const visibleSeasons = (seasons || []).map((sec) => {
      const matched = (sec.episodes || []).filter((ep) => episodeMatchesFilter(ep, state.drawerEpisodeFilter));
      return { ...sec, matched };
    }).filter((sec) => state.drawerEpisodeFilter === "all" || sec.matched.length > 0);

    let seasonsHtml = "";
    if (!visibleSeasons.length) {
      seasonsHtml = `<div class="empty-state" style="padding:24px 14px">${escapeHtml(state.drawerEpisodeFilter === "missing" ? t("no_missing_episodes") : t("no_done_episodes"))}</div>`;
    } else {
      seasonsHtml = visibleSeasons.map((sec) => {
        const sKey = sec.season == null ? "null" : String(sec.season);
        const collapsed = Boolean(state.collapsedSeasons[sKey]);
        const sTitle = sec.season == null
          ? t("season_specials")
          : `${t("season_label")} ${sec.season}`;
        const sMeta = sec.missing > 0
          ? `${t("missing_badge")}: ${sec.missing} / ${sec.total}`
          : `✓ ${sec.done}/${sec.total}`;
        const showSeasonBulk = (seasons || []).length > 1 && sec.translatable > 0 && sec.season != null;

        const rowsHtml = collapsed ? "" : `<div class="episode-list">${sec.matched.map((ep) => {
          const runningJob = state.jobs.find((j) => j.item_id === ep.id && j.status === "running");
          const effStatus = runningJob ? "running" : ep.status;
          const pct = runningJob ? Math.round(runningJob.progress || 0) : 0;
          const epTitle = ep.episode_title || ep.title || formatEpCode(ep);
          const subParts = [];
          if (ep.qe_score != null) subParts.push(`QE ${Number(ep.qe_score).toFixed(1)}/5`);
          else if (["failed", "no_source_subs", "unsupported_image_subs"].includes(ep.status) && ep.reason) subParts.push(ep.reason);
          let actionHtml = "";
          if (effStatus === "running") {
            actionHtml = `<button type="button" class="btn btn-sm" disabled>● ${pct}%</button>`;
          } else if (effStatus === "queued") {
            actionHtml = `<button type="button" class="btn btn-sm" disabled>○</button>`;
          } else if (effStatus === "needs_target" || effStatus === "failed") {
            actionHtml = `<button type="button" class="btn btn-accent btn-sm" data-action="translate-item" data-id="${ep.id}" data-force="${effStatus === "failed" ? "1" : "0"}">${escapeHtml(t("translate"))}</button>`;
          } else if (effStatus === "needs_review") {
            actionHtml = `<button type="button" class="btn btn-ok btn-sm" data-action="accept-draft" data-id="${ep.id}" title="${escapeHtml(t("accept_draft"))}">✓</button><button type="button" class="btn btn-sm" data-action="translate-item" data-id="${ep.id}" data-force="1" title="${escapeHtml(t("force_retranslate"))}">↻</button>`;
          } else if (effStatus === "done" || effStatus === "has_target") {
            actionHtml = `<button type="button" class="btn btn-sm" data-action="translate-item" data-id="${ep.id}" data-force="1" title="${escapeHtml(t("force_retranslate"))}">↻</button>`;
          } else {
            actionHtml = `<button type="button" class="btn btn-sm" data-action="open-episode-detail" data-id="${ep.id}" title="${escapeHtml(t("details"))}">⋯</button>`;
          }

          return `<div class="episode-row" data-ep-id="${ep.id}">
            <span class="ep-code">${escapeHtml(formatEpCode(ep))}</span>
            <div class="ep-info">
              <button type="button" class="ep-title" data-action="open-episode-detail" data-id="${ep.id}">${escapeHtml(epTitle)}</button>
              ${subParts.length ? `<div class="media-meta">${escapeHtml(subParts.join(" · "))}</div>` : ""}
            </div>
            <div class="ep-status">${badgeHtml(effStatus, pct)}</div>
            <div class="ep-actions">${actionHtml}</div>
          </div>`;
        }).join("")}</div>`;

        return `<div class="season-block">
          <div class="season-head">
            <button type="button" class="season-toggle" data-action="toggle-season" data-season-key="${escapeHtml(sKey)}" aria-expanded="${collapsed ? "false" : "true"}">
              <span>${collapsed ? "▸" : "▾"} ${escapeHtml(sTitle)}</span>
              <span class="media-meta">${escapeHtml(sMeta)}</span>
            </button>
            ${showSeasonBulk ? `<button type="button" class="btn btn-accent btn-sm" data-action="translate-series-missing" data-key="${skEsc}" data-season="${sec.season}" data-count="${sec.translatable}">${escapeHtml(t("translate_season"))} (${sec.translatable})</button>` : ""}
          </div>
          ${rowsHtml}
        </div>`;
      }).join("");
    }

    return `
      <div class="series-drawer-hero">
        ${posterHtml}
        <div style="flex:1;min-width:0">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px">
            <div style="min-width:0">
              <h2 id="drawerTitle" style="margin:0">${escapeHtml(series.title)}</h2>
              <div class="media-meta">${escapeHtml(metaParts.join(" · "))}</div>
            </div>
            <button type="button" id="drawerCloseBtn" class="btn" data-action="close-drawer" aria-label="Close">✕</button>
          </div>
          <div class="series-coverage" style="margin-top:10px">
            <div class="coverage-track"><div class="coverage-fill" style="width:${donePct}%"></div></div>
            <div class="coverage-meta">${escapeHtml(`${t("coverage_done")} ${done} ${t("coverage_of")} ${total}${missing > 0 ? ` · ${t("coverage_missing")}: ${missing}` : ""}`)}</div>
          </div>
        </div>
      </div>
      ${series.translatable_count > 0 ? `<div>
        <button type="button" class="btn btn-accent" style="width:100%" data-action="translate-series-missing" data-key="${skEsc}" data-count="${series.translatable_count}">+ ${escapeHtml(t("translate_all_missing"))} (${series.translatable_count})</button>
      </div>` : ""}
      <div class="chip-row">
        ${epChips.map((c) => `<button type="button" class="chip ${state.drawerEpisodeFilter === c.id ? "active" : ""}" data-action="drawer-ep-filter" data-ep-filter="${c.id}">${escapeHtml(c.label)}</button>`).join("")}
      </div>
      <div class="stack">${seasonsHtml}</div>
      ${renderGlossarySection(series.series_key, glossary)}
    `;
  }

  function renderDrawer(preserveFocus = false) {
    const overlay = document.getElementById("detailDrawer");
    const panel = document.getElementById("drawerPanel");
    if (!state.drawerOpen || !state.drawerData) {
      overlay.classList.add("hidden");
      if (panel) panel.classList.remove("drawer-panel-wide");
      return;
    }
    const prevScroll = panel ? panel.scrollTop : 0;
    if (panel) panel.classList.toggle("drawer-panel-wide", state.drawerMode === "series");

    const body = document.getElementById("drawerBody");
    const activeInGlossary = body && body.contains(document.activeElement) && document.activeElement.closest("#glossaryForm");
    if (preserveFocus && activeInGlossary) {
      return;
    }
    if (state.drawerMode === "series") {
      body.innerHTML = renderSeriesDrawerBody();
      overlay.classList.remove("hidden");
      if (panel && preserveFocus) panel.scrollTop = prevScroll;
      if (!preserveFocus) {
        const closeBtn = document.getElementById("drawerCloseBtn");
        if (closeBtn) closeBtn.focus();
      }
      return;
    }

    const { item, glossary, episodes } = state.drawerData;
    const tracks = item.tracks || {};
    const emb = tracks.embedded || [];
    const sc = tracks.sidecars || [];
    const showBack = state.drawerMode === "episode" && state.drawerSeriesKey;

    body.innerHTML = `
      ${showBack ? `<div><button type="button" class="btn btn-sm" data-action="back-to-series">${escapeHtml(t("back_to_series"))}</button></div>` : ""}
      <div class="drawer-head">
        <div>
          <div style="margin-bottom:6px">${badgeHtml(item.status, 0)} ${item.qe_score != null ? `<span class="badge badge-neutral">QE ${Number(item.qe_score).toFixed(1)}/5</span>` : ""}</div>
          <h2 id="drawerTitle" style="margin:0">${escapeHtml(item.title)}</h2>
          <div class="media-meta" style="word-break:break-all">${escapeHtml(item.resolved_path)}</div>
        </div>
        <button type="button" id="drawerCloseBtn" class="btn" data-action="close-drawer" aria-label="Close">✕</button>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:8px">
        <button type="button" class="btn btn-accent" data-action="translate-item" data-id="${item.id}" data-force="1">${escapeHtml(t("force_retranslate"))}</button>
        ${item.status === "needs_review" ? `<button type="button" class="btn btn-ok" data-action="accept-draft" data-id="${item.id}">${escapeHtml(t("accept_draft"))}</button>` : ""}
      </div>
      <section class="stack">
        <h3 style="margin:0;font-size:13px;color:var(--muted)">${escapeHtml(t("tracks_title"))}</h3>
        ${emb.map((tr) => `<div class="row-item"><span>#${escapeHtml(tr.sub_index)} ${escapeHtml(tr.lang || "?")} · ${escapeHtml(tr.codec)}</span><span class="media-meta">${escapeHtml(tr.title || "")}${tr.is_forced ? " forced" : ""}${tr.is_sdh ? " SDH" : ""}</span></div>`).join("")}
        ${sc.map((s) => `<div class="row-item"><span>${escapeHtml(s.name)}</span><span class="media-meta">${escapeHtml(s.lang || "?")}${s.is_forced ? " forced" : ""}</span></div>`).join("")}
      </section>
      ${!showBack && episodes && episodes.length > 1 ? `<section class="stack">
        <h3 style="margin:0;font-size:13px;color:var(--muted)">${escapeHtml(t("episodes_title"))}</h3>
        ${episodes.map((ep) => `<div class="row-item">
          <span>${escapeHtml(ep.title)}</span>
          <div style="display:flex;gap:6px;align-items:center">${badgeHtml(ep.status, 0)}<button type="button" class="btn" data-action="translate-item" data-id="${ep.id}" data-force="1">↻</button></div>
        </div>`).join("")}
      </section>` : ""}
      ${item.sample_pairs && item.sample_pairs.length ? `<section class="stack">
        <h3 style="margin:0;font-size:13px;color:var(--muted)">${escapeHtml(t("samples_title"))}</h3>
        ${item.sample_pairs.map((p) => `<div class="row-item" style="flex-direction:column;align-items:flex-start;gap:4px">
          <div class="media-meta">${escapeHtml(p.source)}</div>
          <div>${escapeHtml(p.target)}</div>
        </div>`).join("")}
      </section>` : ""}
      ${item.series_key ? renderGlossarySection(item.series_key, glossary) : ""}
    `;
    overlay.classList.remove("hidden");
    if (panel && preserveFocus) panel.scrollTop = prevScroll;
    if (!preserveFocus) {
      const closeBtn = document.getElementById("drawerCloseBtn");
      if (closeBtn) closeBtn.focus();
    }
  }

  async function openSeriesDrawer(seriesKey, triggerEl, preserveUiState = false) {
    if (!preserveUiState) state.lastTriggerEl = triggerEl || document.activeElement;
    try {
      const data = await apiJson(`/api/v2/series?key=${encodeURIComponent(seriesKey)}`);
      if (preserveUiState && (!state.drawerOpen || state.drawerMode !== "series" || state.drawerSeriesKey !== seriesKey)) {
        return;
      }
      state.drawerMode = "series";
      state.drawerSeriesKey = seriesKey;
      state.drawerData = data;
      state.drawerOpen = true;
      if (!preserveUiState) {
        state.drawerEpisodeFilter = (data.series.untranslated_count || 0) > 0 ? "missing" : "all";
        const collapsed = {};
        if ((data.series.total_episodes || 0) > 30 && (data.seasons || []).length > 1) {
          let expandedFirst = false;
          data.seasons.forEach((sec) => {
            const sKey = sec.season == null ? "null" : String(sec.season);
            const hasMatch = (sec.episodes || []).some((ep) => episodeMatchesFilter(ep, state.drawerEpisodeFilter));
            if (!expandedFirst && hasMatch) {
              expandedFirst = true;
              collapsed[sKey] = false;
            } else {
              collapsed[sKey] = true;
            }
          });
        }
        state.collapsedSeasons = collapsed;
      }
      renderDrawer(preserveUiState);
    } catch (err) {
      showToast(err.message);
    }
  }

  async function openDrawer(itemId, triggerEl, fromSeriesKey = null, preserveFocus = false) {
    if (!fromSeriesKey && !preserveFocus) state.lastTriggerEl = triggerEl || document.activeElement;
    try {
      const data = await apiJson(`/api/v2/library/${itemId}`);
      if (preserveFocus && (!state.drawerOpen || state.drawerMode === "series" || state.drawerData?.item?.id !== itemId)) {
        return;
      }
      state.drawerData = data;
      state.drawerMode = fromSeriesKey ? "episode" : "movie";
      state.drawerSeriesKey = fromSeriesKey;
      state.drawerOpen = true;
      renderDrawer(preserveFocus);
    } catch (err) {
      showToast(err.message);
    }
  }

  function closeDrawer() {
    if (!state.drawerOpen) return;
    state.drawerOpen = false;
    state.drawerMode = null;
    state.drawerSeriesKey = null;
    state.drawerData = null;
    renderDrawer();
    if (state.lastTriggerEl && typeof state.lastTriggerEl.focus === "function") {
      state.lastTriggerEl.focus();
    }
  }

  async function loadLibrary() {
    const params = new URLSearchParams();
    params.set("grouped", "1");
    if (state.filter === "needs") params.set("status", "needs");
    else if (state.filter === "movies") params.set("kind", "movie");
    else if (state.filter === "series") params.set("kind", "series");
    if (state.search.trim()) params.set("q", state.search.trim());
    const data = await apiJson(`/api/v2/library?${params.toString()}`);
    state.items = data.items || [];
    state.counts = data.counts || { all: 0, needs: 0, movies: 0, series: 0, done: 0 };
  }

  async function loadJobs() {
    const data = await apiJson("/api/v2/jobs?limit=40");
    state.jobs = data.jobs || [];
  }

  async function loadMeta() {
    const [models, settings, tm] = await Promise.all([
      apiJson("/api/v2/models").catch(() => state.models),
      apiJson("/api/v2/settings").catch(() => ({ settings: state.settings })),
      apiJson("/tm/stats").catch(() => state.tmStats),
    ]);
    state.models = models;
    state.settings = settings.settings || state.settings;
    if (state.settings && state.settings.ui_lang) state.lang = state.settings.ui_lang;
    state.tmStats = tm;
  }

  async function loadHardware(refresh) {
    const url = refresh ? "/api/v2/hardware?refresh=1" : "/api/v2/hardware";
    state.hwData = await apiJson(url);
    state.models = {
      ...state.models,
      health: state.hwData.health || state.models.health,
      main_model: state.hwData.main_model || state.models.main_model,
      aux_model: state.hwData.aux_model || state.models.aux_model,
    };
    (state.hwData.models || []).forEach((m) => {
      if (m.pull) state.pulls[m.id] = m.pull;
    });
  }

  function updatePullProgressDOM(msg) {
    const model = msg.model;
    if (!model) return;
    const pct = Math.round(msg.progress || 0);
    const box = document.querySelector(`[data-pull-box="${CSS.escape(model)}"]`);
    if (box) {
      box.classList.toggle("hidden", msg.status === "done" || msg.status === "error");
      const fill = document.querySelector(`[data-pull-fill="${CSS.escape(model)}"]`);
      const det = document.querySelector(`[data-pull-detail="${CSS.escape(model)}"]`);
      const pctEl = document.querySelector(`[data-pull-pct="${CSS.escape(model)}"]`);
      if (fill) fill.style.width = `${pct}%`;
      if (det) det.textContent = msg.detail || msg.error || "";
      if (pctEl) pctEl.textContent = `${pct}%`;
    }
  }

  async function refreshAll() {
    await Promise.all([loadLibrary().catch(() => {}), loadJobs().catch(() => {})]);
    renderMain();
    if (state.drawerOpen) {
      if (state.drawerMode === "series" && state.drawerSeriesKey) {
        await openSeriesDrawer(state.drawerSeriesKey, null, true);
      } else if (state.drawerData && state.drawerData.item) {
        await openDrawer(state.drawerData.item.id, null, state.drawerSeriesKey, true);
      }
    }
  }

  function connectSSE() {
    if (typeof EventSource === "undefined") return;
    const es = new EventSource("/api/v2/events");
    es.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.message) {
          state.recentLogs.push(`[${msg.stage || "info"}] ${msg.message}`);
          if (state.recentLogs.length > 60) state.recentLogs.shift();
        }
        if (msg.type === "job_progress" && msg.job_id) {
          const j = state.jobs.find((x) => x.id === msg.job_id);
          if (j) {
            j.stage = msg.stage;
            j.progress = msg.progress;
            j.status = ["done", "failed", "needs_review", "cancelled"].includes(msg.stage) ? msg.stage : "running";
          }
          if (["done", "failed", "needs_review", "cancelled"].includes(msg.stage)) {
            if (state.tab === "settings" || state.tab === "manual") {
              Promise.all([loadLibrary().catch(() => {}), loadJobs().catch(() => {})]).then(() => {
                updateHeader();
                updateLiveBar();
              });
            } else {
              refreshAll();
            }
          } else {
            updateLiveBar();
            updateHeader();
            if (state.drawerOpen && state.drawerMode === "series") {
              renderDrawer(true);
            }
          }
        } else if (msg.type === "model_pull" && msg.model) {
          state.pulls[msg.model] = msg;
          if (state.tab === "models") {
            updatePullProgressDOM(msg);
          }
          if (msg.status === "done" || msg.status === "error") {
            if (msg.status === "error" && msg.error) showToast(msg.error);
            if (msg.status === "done") showToast(`${msg.model}: ${t("mdl_installed")}`);
            Promise.all([loadMeta().catch(() => {}), state.tab === "models" ? loadHardware(false).catch(() => {}) : Promise.resolve()]).then(() => {
              updateHeader();
              if (state.tab === "models") renderMain();
            });
          }
        } else if (msg.type === "job_error" || msg.type === "draft_accepted" || msg.type === "job_cancelled") {
          if (state.tab === "settings" || state.tab === "manual") {
            Promise.all([loadLibrary().catch(() => {}), loadJobs().catch(() => {})]).then(() => {
              updateHeader();
              updateLiveBar();
            });
          } else {
            refreshAll();
          }
        }
      } catch (_) {}
    };
  }

  // Event delegation
  document.addEventListener("click", async (e) => {
    const tabBtn = e.target.closest(".tab-btn");
    if (tabBtn) {
      state.tab = tabBtn.dataset.tab;
      if (state.tab === "settings" || state.tab === "manual") await loadMeta();
      if (state.tab === "models") await loadHardware(false).catch((err) => showToast(err.message));
      await refreshAll();
      return;
    }

    if (e.target.id === "langToggle") {
      state.lang = state.lang === "ru" ? "en" : "ru";
      renderMain();
      return;
    }

    if (e.target.closest("#liveBarToggle")) {
      state.liveExpanded = !state.liveExpanded;
      updateLiveBar();
      return;
    }

    if (e.target.id === "drawerBackdrop") {
      closeDrawer();
      return;
    }

    if (e.target.closest("#manualDropBtn")) {
      document.getElementById("manualFileInput")?.click();
      return;
    }

    const act = e.target.closest("[data-action]");
    if (!act) return;
    const action = act.dataset.action;

    if (action === "filter") {
      state.filter = act.dataset.filter;
      await loadLibrary();
      renderMain();
    } else if (action === "scan") {
      state.scanning = true;
      renderMain();
      try {
        const res = await apiJson("/api/v2/library/scan", { method: "POST" });
        showToast(`Scanned: ${res.scanned}, new: ${res.new}, queued: ${res.enqueued}`);
        await refreshAll();
      } catch (err) {
        showToast(err.message);
      } finally {
        state.scanning = false;
        renderMain();
      }
    } else if (action === "translate-item") {
      e.stopPropagation();
      const id = Number(act.dataset.id);
      const force = act.dataset.force === "1";
      try {
        await apiJson(`/api/v2/library/${id}/translate`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ force }),
        });
        showToast("Queued");
        await refreshAll();
      } catch (err) {
        showToast(err.message);
      }
    } else if (action === "accept-draft") {
      try {
        await apiJson(`/api/v2/library/${Number(act.dataset.id)}/accept-draft`, { method: "POST" });
        showToast("Draft accepted");
        if (state.drawerMode === "movie") closeDrawer();
        await refreshAll();
      } catch (err) {
        showToast(err.message);
      }
    } else if (action === "open-series") {
      await openSeriesDrawer(act.dataset.key, act, false);
    } else if (action === "drawer-ep-filter") {
      state.drawerEpisodeFilter = act.dataset.epFilter;
      renderDrawer(true);
    } else if (action === "toggle-season") {
      const sk = act.dataset.seasonKey;
      state.collapsedSeasons[sk] = !state.collapsedSeasons[sk];
      renderDrawer(true);
    } else if (action === "open-episode-detail") {
      await openDrawer(Number(act.dataset.id), act, state.drawerSeriesKey, false);
    } else if (action === "back-to-series") {
      if (state.drawerSeriesKey) await openSeriesDrawer(state.drawerSeriesKey, null, true);
    } else if (action === "translate-series-missing") {
      const key = act.dataset.key;
      const seasonRaw = act.dataset.season;
      const count = Number(act.dataset.count || 0);
      if (count >= 15 && !window.confirm(`${t("confirm_bulk_prefix")} (${count})?`)) return;
      const payload = { series_key: key };
      if (seasonRaw !== undefined && seasonRaw !== "" && seasonRaw !== "null") {
        payload.season = Number(seasonRaw);
      }
      try {
        const res = await apiJson("/api/v2/series/translate-missing", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        showToast(`${t("queued_count_msg")}: ${res.enqueued}${res.skipped ? ` (${t("skipped_short")}: ${res.skipped})` : ""}`);
        await refreshAll();
      } catch (err) {
        showToast(err.message);
      }
    } else if (action === "open-drawer") {
      await openDrawer(Number(act.dataset.id), act, null, false);
    } else if (action === "close-drawer") {
      closeDrawer();
    } else if (action === "cancel-job") {
      await apiJson(`/api/v2/jobs/${Number(act.dataset.id)}/cancel`, { method: "POST" }).catch((err) => showToast(err.message));
      await refreshAll();
    } else if (action === "retry-job") {
      await apiJson(`/api/v2/jobs/${Number(act.dataset.id)}/retry`, { method: "POST" }).catch((err) => showToast(err.message));
      await refreshAll();
    } else if (action === "refresh-hw") {
      await loadHardware(true).catch((err) => showToast(err.message));
      renderMain();
    } else if (action === "pull-model") {
      const model = act.dataset.model;
      try {
        await apiJson("/api/v2/models/pull", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ model }),
        });
        state.pulls[model] = { model, status: "queued", progress: 0, detail: "Queued" };
        showToast(`${model}: ${t("mdl_downloading")}`);
        renderMain();
      } catch (err) {
        showToast(err.message);
      }
    } else if (action === "apply-rec-pair") {
      const main = act.dataset.main;
      const aux = act.dataset.aux;
      const missing = (act.dataset.missing || "").split(",").filter(Boolean);
      try {
        if (missing.length) {
          await apiJson("/api/v2/models/pull", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ models: [main, aux].filter((x, i, a) => x && a.indexOf(x) === i), apply_pair: true }),
          });
          showToast(t("mdl_downloading"));
        } else {
          await apiJson("/api/v2/models/select", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ main_model: main, aux_model: aux }),
          });
          showToast(t("saved"));
          await loadHardware(false);
        }
        renderMain();
      } catch (err) {
        showToast(err.message);
      }
    } else if (action === "select-model") {
      try {
        await apiJson("/api/v2/models/select", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ model: act.dataset.model, role: act.dataset.role }),
        });
        showToast(t("saved"));
        await Promise.all([loadMeta(), loadHardware(false)]);
        renderMain();
      } catch (err) {
        showToast(err.message);
      }
    } else if (action === "delete-model") {
      const model = act.dataset.model;
      if (!window.confirm(`${t("mdl_confirm_del")}\n${model}`)) return;
      try {
        await apiJson("/api/v2/models/delete", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ model }),
        });
        showToast(`Deleted: ${model}`);
        await Promise.all([loadMeta(), loadHardware(false)]);
        renderMain();
      } catch (err) {
        showToast(err.message);
      }
    } else if (action === "del-term") {
      const key = act.dataset.key;
      const src = act.dataset.src;
      const terms = { ...(state.drawerData?.glossary || {}) };
      delete terms[src];
      try {
        const res = await apiJson("/api/v2/glossary", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ series_key: key, terms }),
        });
        if (state.drawerData) {
          state.drawerData.glossary = res.terms || terms;
          renderDrawer(true);
        }
      } catch (err) {
        showToast(err.message);
      }
    } else if (action === "test-int") {
      try {
        const res = await apiJson(`/api/v2/settings/test/${encodeURIComponent(act.dataset.target)}`, { method: "POST" });
        showToast(res.ok ? `${act.dataset.target}: OK` : `${act.dataset.target}: ${res.error || "failed"}`);
      } catch (err) {
        showToast(err.message);
      }
    } else if (action === "clear-tm") {
      try {
        await apiJson("/tm/clear", { method: "POST" });
        state.tmStats = await apiJson("/tm/stats");
        renderMain();
        showToast("TM cleared");
      } catch (err) {
        showToast(err.message);
      }
    } else if (action === "copy-text") {
      navigator.clipboard?.writeText(act.dataset.text || "").catch(() => {});
      showToast(t("copied"));
    } else if (action === "manual-start") {
      if (!state.manualFile) {
        showToast(t("manual_pick"));
        return;
      }
      const fd = new FormData();
      fd.append("file", state.manualFile);
      fd.append("lang", document.getElementById("manualLang")?.value || "Russian");
      fd.append("model", document.getElementById("manualModel")?.value || "qwen3.5:9b");
      fd.append("glossary", document.getElementById("manualGlossary")?.value || "");
      fd.append("use_tm", "on");
      fd.append("use_llm_judge", "on");
      try {
        const res = await apiJson("/translate", { method: "POST", body: fd });
        state.manualTaskId = res.task_id;
        state.manualStatus = "Starting...";
        state.manualDownloadReady = false;
        renderMain();
        const es = new EventSource(`/stream_progress/${encodeURIComponent(res.task_id)}`);
        es.onmessage = (ev) => {
          try {
            const d = JSON.parse(ev.data);
            state.manualStatus = d.status === "done" ? "Done!" : `${d.status} ${d.current || 0}/${d.total || 0}`;
            const statusEl = document.getElementById("manualStatus");
            if (statusEl) statusEl.textContent = state.manualStatus;
            if (d.status === "done") {
              state.manualDownloadReady = true;
              es.close();
              renderMain();
            } else if (d.status === "error") {
              state.manualStatus = d.error || "Error";
              if (statusEl) statusEl.textContent = state.manualStatus;
              es.close();
            }
          } catch (_) {}
        };
      } catch (err) {
        showToast(err.message);
      }
    }
  });

  document.addEventListener("change", (e) => {
    if (e.target.id === "manualFileInput" && e.target.files?.[0]) {
      state.manualFile = e.target.files[0];
      state.manualDownloadReady = false;
      state.manualStatus = "";
      renderMain();
    }
  });

  let searchDebounce = null;
  document.addEventListener("input", (e) => {
    if (e.target.id === "libSearch") {
      state.search = e.target.value;
      clearTimeout(searchDebounce);
      searchDebounce = setTimeout(async () => {
        await loadLibrary().catch(() => {});
        renderMain();
      }, 220);
    }
  });

  document.addEventListener("submit", async (e) => {
    if (e.target.id === "customPullForm") {
      e.preventDefault();
      const model = (e.target.model.value || "").trim();
      if (!model) return;
      try {
        await apiJson("/api/v2/models/pull", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ model }),
        });
        e.target.model.value = "";
        showToast(`${model}: ${t("mdl_downloading")}`);
        await loadHardware(false).catch(() => {});
        renderMain();
      } catch (err) {
        showToast(err.message);
      }
    } else if (e.target.id === "glossaryForm") {
      e.preventDefault();
      const key = e.target.dataset.key;
      const src = e.target.src.value.trim();
      const tgt = e.target.tgt.value.trim();
      if (!src || !tgt) return;
      const terms = { ...(state.drawerData?.glossary || {}), [src]: tgt };
      try {
        const res = await apiJson("/api/v2/glossary", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ series_key: key, terms }),
        });
        if (state.drawerData) {
          state.drawerData.glossary = res.terms || terms;
          renderDrawer(true);
        }
      } catch (err) {
        showToast(err.message);
      }
    } else if (e.target.id === "settingsForm") {
      e.preventDefault();
      const f = e.target;
      const roots = f.media_roots.value.split("\n").map((line) => line.trim()).filter(Boolean).map((line) => {
        const idx = line.indexOf(":");
        if (idx > 0 && (line.slice(0, idx) === "movies" || line.slice(0, idx) === "series")) {
          return { kind: line.slice(0, idx), path: line.slice(idx + 1).trim() };
        }
        return { kind: "movies", path: line };
      });
      const payload = {
        media_roots: roots,
        source_lang: f.source_lang.value.trim(),
        target_lang: f.target_lang.value.trim(),
        auto_translate_new_only: f.auto_translate_new_only.checked,
        skip_if_target_audio: f.skip_if_target_audio.checked,
        use_context_analysis: f.use_context_analysis.checked,
        use_polish_pass: f.use_polish_pass.checked,
        translation_style: f.translation_style.value,
        use_llm_judge: f.use_llm_judge.checked,
        use_back_translation: f.use_back_translation.checked,
        ui_lang: state.lang,
        main_llm: {
          kind: f.main_kind.value,
          base_url: f.main_url.value.trim(),
          model: f.main_model.value.trim(),
          api_key: f.main_key.value,
        },
        aux_llm: {
          model: f.aux_model.value.trim(),
        },
        radarr: { enabled: f.radarr_enabled.checked, url: f.radarr_url.value.trim(), api_key: f.radarr_key.value },
        sonarr: { enabled: f.sonarr_enabled.checked, url: f.sonarr_url.value.trim(), api_key: f.sonarr_key.value },
        emby: { enabled: f.emby_enabled.checked, url: f.emby_url.value.trim(), api_key: f.emby_key.value },
        telegram: {
          enabled: f.tg_enabled.checked,
          bot_token: f.tg_token.value,
          chat_id: f.tg_chat.value.trim(),
          public_url: f.tg_url.value.trim(),
        },
      };
      try {
        const res = await apiJson("/api/v2/settings", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        state.settings = res.settings;
        showToast(t("saved"));
        await loadMeta();
        renderMain();
      } catch (err) {
        showToast(err.message);
      }
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && state.drawerOpen) closeDrawer();
  });

  (async function init() {
    await Promise.all([loadMeta().catch(() => {}), loadLibrary().catch(() => {}), loadJobs().catch(() => {})]);
    renderMain();
    connectSSE();
  })();
})();
