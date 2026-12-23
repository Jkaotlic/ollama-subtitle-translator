/* SubForge Option A ("Kinozal") SPA — vanilla JS, zero build step, full XSS escaping. */
(function () {
  "use strict";

  const I18N = {
    ru: {
      tab_library: "Библиотека",
      tab_queue: "Очередь",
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
    },
    en: {
      tab_library: "Library",
      tab_queue: "Queue",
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
    counts: { all: 0, needs: 0, done: 0 },
    jobs: [],
    settings: null,
    models: { presets: [], installed: [], health: { ok: false }, main_model: "" },
    tmStats: { count: 0, db_size_bytes: 0 },
    liveExpanded: false,
    recentLogs: [],
    drawerOpen: false,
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

  function renderLibrary() {
    const chips = [
      { id: "needs", label: `${t("filter_needs")} (${state.counts.needs || 0})` },
      { id: "movies", label: t("filter_movies") },
      { id: "series", label: t("filter_series") },
      { id: "all", label: `${t("filter_all")} (${state.counts.all || 0})` },
    ];
    const cards = state.items.map((it) => {
      const artCls = it.kind === "series" ? "media-art art-series" : "media-art";
      const posterHtml = it.poster_source && it.poster_id
        ? `<img class="poster-img" src="/api/v2/poster/${encodeURIComponent(it.poster_source)}/${encodeURIComponent(it.poster_id)}" alt="" loading="lazy" onerror="this.remove()" />`
        : "";
      const subMeta = it.qe_score != null ? `QE ${Number(it.qe_score).toFixed(1)}/5` : (it.year || "");
      return `<article class="media-card">
        <button type="button" class="${artCls}" data-action="open-drawer" data-id="${it.id}">
          ${posterHtml}
          <div class="art-top">
            <span class="badge badge-neutral">${escapeHtml(it.kind === "series" ? "Series" : "Movie")}</span>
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

  function renderMain() {
    updateHeader();
    updateLiveBar();
    const main = document.getElementById("mainContent");
    const activeEl = document.activeElement;
    const wasSearch = activeEl && activeEl.id === "libSearch";
    const selStart = wasSearch ? activeEl.selectionStart : null;

    if (state.tab === "library") main.innerHTML = renderLibrary();
    else if (state.tab === "queue") main.innerHTML = renderQueue();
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

  function renderDrawer() {
    const overlay = document.getElementById("detailDrawer");
    if (!state.drawerOpen || !state.drawerData) {
      overlay.classList.add("hidden");
      return;
    }
    const { item, glossary, episodes } = state.drawerData;
    const body = document.getElementById("drawerBody");
    const terms = Object.entries(glossary || {});
    const tracks = item.tracks || {};
    const emb = tracks.embedded || [];
    const sc = tracks.sidecars || [];

    body.innerHTML = `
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
      ${episodes && episodes.length > 1 ? `<section class="stack">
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
      ${item.series_key ? `<section class="stack">
        <h3 style="margin:0;font-size:13px;color:var(--muted)">${escapeHtml(t("glossary_title"))}</h3>
        <div class="glossary-chips">
          ${terms.map(([k, v]) => `<span class="glossary-chip">${escapeHtml(k)} → ${escapeHtml(v)} <button type="button" class="glossary-del" data-action="del-term" data-key="${escapeHtml(item.series_key)}" data-src="${escapeHtml(k)}">✕</button></span>`).join("")}
        </div>
        <form id="glossaryForm" data-key="${escapeHtml(item.series_key)}" style="display:flex;gap:8px">
          <input name="src" class="input" placeholder="Source" />
          <input name="tgt" class="input" placeholder="Target" />
          <button type="submit" class="btn">${escapeHtml(t("glossary_add"))}</button>
        </form>
      </section>` : ""}
    `;
    overlay.classList.remove("hidden");
    const closeBtn = document.getElementById("drawerCloseBtn");
    if (closeBtn) closeBtn.focus();
  }

  async function openDrawer(itemId, triggerEl) {
    state.lastTriggerEl = triggerEl || document.activeElement;
    try {
      state.drawerData = await apiJson(`/api/v2/library/${itemId}`);
      state.drawerOpen = true;
      renderDrawer();
    } catch (err) {
      showToast(err.message);
    }
  }

  function closeDrawer() {
    if (!state.drawerOpen) return;
    state.drawerOpen = false;
    state.drawerData = null;
    renderDrawer();
    if (state.lastTriggerEl && typeof state.lastTriggerEl.focus === "function") {
      state.lastTriggerEl.focus();
    }
  }

  async function loadLibrary() {
    const params = new URLSearchParams();
    if (state.filter === "needs") params.set("status", "needs");
    else if (state.filter === "movies") params.set("kind", "movie");
    else if (state.filter === "series") params.set("kind", "series");
    if (state.search.trim()) params.set("q", state.search.trim());
    const data = await apiJson(`/api/v2/library?${params.toString()}`);
    state.items = data.items || [];
    state.counts = data.counts || { all: 0, needs: 0, done: 0 };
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

  async function refreshAll() {
    await Promise.all([loadLibrary().catch(() => {}), loadJobs().catch(() => {})]);
    renderMain();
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
        closeDrawer();
        await refreshAll();
      } catch (err) {
        showToast(err.message);
      }
    } else if (action === "open-drawer") {
      await openDrawer(Number(act.dataset.id), act);
    } else if (action === "close-drawer") {
      closeDrawer();
    } else if (action === "cancel-job") {
      await apiJson(`/api/v2/jobs/${Number(act.dataset.id)}/cancel`, { method: "POST" }).catch((err) => showToast(err.message));
      await refreshAll();
    } else if (action === "retry-job") {
      await apiJson(`/api/v2/jobs/${Number(act.dataset.id)}/retry`, { method: "POST" }).catch((err) => showToast(err.message));
      await refreshAll();
    } else if (action === "del-term") {
      const key = act.dataset.key;
      const src = act.dataset.src;
      const terms = { ...(state.drawerData?.glossary || {}) };
      delete terms[src];
      await apiJson(`/api/v2/glossary/${encodeURIComponent(key)}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ terms }),
      });
      state.drawerData.glossary = terms;
      renderDrawer();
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
    if (e.target.id === "glossaryForm") {
      e.preventDefault();
      const key = e.target.dataset.key;
      const src = e.target.src.value.trim();
      const tgt = e.target.tgt.value.trim();
      if (!src || !tgt) return;
      const terms = { ...(state.drawerData?.glossary || {}), [src]: tgt };
      await apiJson(`/api/v2/glossary/${encodeURIComponent(key)}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ terms }),
      });
      state.drawerData.glossary = terms;
      renderDrawer();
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
