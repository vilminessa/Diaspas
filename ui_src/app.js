/* Diaspas — фронтенд.
 *
 * Мост с Python (ui/webapp.py):
 *   JS  → Python : window.pywebview.api.<method>()  (promise)
 *   Python → JS  : window.diaspas.emit(kind, payload) — вызывается из
 *                  evaluate_js; подписки через window.diaspas.on(kind, fn)
 *
 * Правило: любой долгий вызов (пробы, A/B, перебор) — в api-потоке
 * pywebview, UI остаётся отзывчивым; прогресс приходит emit'ом.
 */
"use strict";

window.diaspas = (() => {
  const handlers = {};
  return {
    on(kind, fn) { (handlers[kind] ||= []).push(fn); },
    emit(kind, payload) {
      (handlers[kind] || []).forEach(fn => {
        try { fn(payload); } catch (e) { console.error(e); }
      });
    },
  };
})();

const $ = (sel) => document.querySelector(sel);
const api = () => window.pywebview.api;

/* ── язык окна (Этап D, волна 1) ───────────────────────────────────── */
const I18N = window.__I18N || { ru: {}, en: {}, by_text: {} };

function normI18n(s) {
  // держать в паре с _norm в i18n.py: nbsp -> пробел, … -> ...,
  // схлопнуть пробелы, убрать пробел перед многоточием
  return String(s || "").replace(/\u00a0/g, " ").replace(/…/g, "...")
    .replace(/\s+/g, " ").trim().replace(/ \.\.\./g, "...");
}

/* Статический текст окна переводится по словарю «русский текст -> en»:
   текст сам себе ключ (как gettext msgid) - data-атрибуты в HTML не нужны.
   Переключение работает вживую в обе стороны: оригинал (RU) запоминается
   при первом проходе, EN восстанавливается из него - reload в WebView2
   зависает (диагностика R1: навигация стартует и не завершается). */
function applyStaticLang(lang) {
  const map = I18N.by_text || {};
  document.querySelectorAll("body *").forEach((el) => {
    if (el.tagName === "SCRIPT" || el.tagName === "STYLE") return;
    if (el.children.length) return;         // только листья
    if (el._ruText === undefined) el._ruText = el.textContent;
    el.textContent = lang === "en"
      ? (map[normI18n(el._ruText)] || el._ruText)
      : el._ruText;
  });
  // title-тултипы: полные подсказки, ушедшие из абзацев, тоже переводим
  document.querySelectorAll("body [title]").forEach((el) => {
    if (el._ruTitle === undefined) {
      el._ruTitle = el.getAttribute("title") || "";
    }
    const src = el._ruTitle;
    el.setAttribute("title", lang === "en"
      ? (map[normI18n(src)] || src)
      : src);
  });
}

/* Переключение языка без навигации: статику переводит applyStaticLang,
   view-слой перерисовывают существующие функции - все они читают t()/tx()
   в момент отрисовки. Каждый рендер в safe: упавший не должен срывать
   переключение целиком. */
async function rerenderAll() {
  const safe = (fn) => {
    try { fn(); } catch (e) { console.error("rerender", e); }
  };
  safe(() => renderVersion(S.version));
  safe(renderLog);
  // событие state разбудит renderState и renderTg (оба подписаны)
  if (S.state) safe(() => window.diaspas.emit("state", S.state));
  if (S.presets) safe(() => renderPresets(S.presets));
  if (S.probes) safe(() => renderProbes(S.probes));
  if (S.lastSelect) {
    safe(() => renderSelectRows(S.lastSelect.results, S.lastSelect.best));
  }
  if (S.releaseRepos) safe(() => renderReleaseTable(currentRepo()));
  if (!S.busy) {
    safe(() => { $("#statusbar-text").textContent = tx("готов"); });
  }
  for (const fn of [refreshStrategies, refreshVersions, refreshHistory,
                    refreshUserGroups]) {
    try { await fn(); } catch (e) { console.error("rerender", e); }
  }
  safe(updateBgChip);
}

/* Перевод по ключу каталога (волна 2 мигрирует сюда остальные строки):
   словарь - window.__I18N, {поля} подставляются как в Python str.format. */
function t(key, vars) {
  const table = I18N[(I18N.lang || "ru")] || {};
  let s = table[key] || (I18N.ru || {})[key] || key;
  if (vars) {
    Object.keys(vars).forEach((k) => {
      s = s.split("{" + k + "}").join(String(vars[k]));
    });
  }
  return s;
}

/* Перевод константного текста по by_text (best effort): тосты, модалы и
   статус-бар переводятся здесь без правки каждого вызова; строкам с
   переменными нужен t() на месте вызова. */
function tx(s) {
  const en = (I18N.by_text || {})[normI18n(s)];
  return (I18N.lang === "en" && en) ? en : s;
}

/* ── состояние фронтенда ─────────────────────────────────────── */
const S = {
  tab: "overview",
  state: null,
  presets: [],
  probes: null,      // последний отчёт пробы
  versions: null,    // реестр установленных версий zapret
  strategies: null,  // стратегии активной установки
  releaseRepos: null, // доступные версии обоих источников
  lastSelectBest: null, // лучшая стратегия последнего перебора
  busy: false,
  logs: [],          // строки журнала (объекты {ts, level, text})
  logFilter: "all",
  version: null,     // {version, label, beta} - подпись сборки в статус-баре
  autoRunning: false,   // один автоцикл за раз (на фронте и в Python)
  autoStarted: false,   // авто при старте не повторяем после первой проверки
  lastSelect: null,     // итог ручного перебора — для «Применить лучшую»
  selectOutside: null,  // перебор идёт без окна: строка для чипа статус-бара
};

/* ── мелкие утилиты ─────────────────────────────────────────── */
function toast(text, kind = "") {
  const el = $("#toast");
  el.textContent = tx(text);
  el.className = `toast ${kind}`;
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add("hidden"), 4200);
}

function confirmBox(title, body) {
  title = tx(title);
  body = tx(body);
  return new Promise((resolve) => {
    $("#modal-title").textContent = title;
    $("#modal-body").textContent = body;
    $("#modal-extra").classList.add("hidden");   // третья кнопка - только close
    $("#modal").classList.remove("hidden");
    const ok = $("#modal-ok"), cancel = $("#modal-cancel");
    const done = (val) => {
      $("#modal").classList.add("hidden");
      ok.onclick = cancel.onclick = null;
      ok.textContent = t("ui.btn.ok");
      cancel.textContent = t("ui.btn.cancel");
      resolve(val);
    };
    ok.onclick = () => done(true);
    cancel.onclick = () => done(false);
  });
}

/* Трёхкнопочный диалог закрытия окна при живом авто/переборе.
   Возвращает "close" | "tray" | "cancel". */
function closeConfirmBox(title, body) {
  title = tx(title);
  body = tx(body);
  return new Promise((resolve) => {
    $("#modal-title").textContent = title;
    $("#modal-body").textContent = body;
    const extra = $("#modal-extra");
    extra.classList.remove("hidden");
    extra.textContent = t("ui.close.btn_tray");
    $("#modal").classList.remove("hidden");
    const ok = $("#modal-ok"), cancel = $("#modal-cancel");
    ok.textContent = t("ui.close.btn_close");
    cancel.textContent = t("ui.btn.cancel");
    const done = (val) => {
      $("#modal").classList.add("hidden");
      ok.onclick = cancel.onclick = extra.onclick = null;
      extra.classList.add("hidden");
      ok.textContent = t("ui.btn.ok");
      cancel.textContent = t("ui.btn.cancel");
      resolve(val);
    };
    ok.onclick = () => done("close");
    extra.onclick = () => done("tray");
    cancel.onclick = () => done("cancel");
  });
}

function promptBox(title, body, value = "") {
  title = tx(title);
  body = tx(body);
  return new Promise((resolve) => {
    $("#modal-input-title").textContent = title;
    $("#modal-input-body").textContent = body;
    const field = $("#modal-input-field");
    field.value = value;
    $("#modal-input").classList.remove("hidden");
    const ok = $("#modal-input-ok"), cancel = $("#modal-input-cancel");
    const done = (val) => {
      $("#modal-input").classList.add("hidden");
      ok.onclick = cancel.onclick = null;
      resolve(val);
    };
    ok.onclick = () => done(field.value);
    cancel.onclick = () => done(null);
    field.focus();
  });
}

function setBusy(busy, label) {
  S.busy = busy;
  $("#busy-ind").classList.toggle("hidden", !busy);
  // «Отменить» доступна пока операция идёт: отказ от долгой закачки -
  // нормальное действие, а не ошибка
  $("#btn-cancel-op").classList.toggle("hidden", !busy);
  if (label !== undefined) $("#statusbar-text").textContent = tx(label);
  // блокировка действий: пока занято, кнопки не дёргают
  document.querySelectorAll(".tab, #preset-grid button, .card .btn, .card select")
    .forEach((b) => { b.disabled = busy; });
  $("#auto-strategy").disabled = busy;
  syncStrategyControls();
}

async function cancelOperation() {
  try {
    const res = await api().cancel_operation();
    toast(res && res.ok ? "отмена запрошена — дождитесь точки остановки"
                        : "сейчас нет операции, которую можно отменить", "");
  } catch (e) {
    toast("Ошибка отмены: " + e, "err");
  }
}

/* ── вкладки ─────────────────────────────────────────────────── */
function switchTab(name) {
  S.tab = name;
  document.querySelectorAll(".tab").forEach((t) =>
    t.classList.toggle("active", t.dataset.tab === name));
  document.querySelectorAll(".panel").forEach((p) =>
    p.classList.toggle("active", p.id === `tab-${name}`));
}

/* ── состояние ───────────────────────────────────────────────── */
function renderState(st) {
  S.state = st;
  const run = st.running;
  // Четыре разных состояния вместо двух: «скачал релиз» ≠ «служба стоит».
  // Раньше отсутствие службы показывалось как «Установка не найдена»,
  // и после успешного скачивания экран выглядел сломанным.
  let cls, headline, sub;
  if (run) {
    cls = "ok"; headline = "Обход работает";
    sub = st.zapret_dir || "";
  } else if (st.installed) {
    cls = "warn"; headline = "Служба остановлена";
    sub = st.zapret_dir || "";
  } else if (st.dir_ok) {
    cls = "warn"; headline = "Служба не установлена";
    const src = st.dir_source === "settings"
      ? "Папка релиза" : "Папка из автопоиска (старая установка)";
    sub = `${src}: ${st.zapret_dir} — пресет ещё не применён`;
  } else {
    cls = "unknown"; headline = "Папка zapret не найдена";
    sub = "Скачай последний релиз или укажи папку вручную";
  }

  const pill = $("#top-status");
  pill.className = `status-pill status-${cls}`;
  pill.querySelector(".status-text").textContent =
    run ? "работает" : (st.installed ? "остановлена" : "нет службы");

  $("#state-dot").className = `big-dot ${cls}`;
  $("#state-headline").textContent = headline;
  $("#state-sub").textContent = sub;

  $("#v-service").textContent = st.installed
    ? (run ? "работает" : "остановлена") : "не установлена";
  $("#v-strategy").textContent = (st.strategy_label || st.strategy || "—")
    + (st.strategy_mode === "auto" ? " · авто" : "");
  $("#v-preset").textContent = st.preset_title || "не распознан";
  $("#v-pid").textContent = st.pid ? String(st.pid) : "—";
  $("#zapret-path").textContent = st.zapret_dir || "папка не найдена";
  $("#zapret-path").title = st.zapret_dir || "";

  renderStrategy(st);
  renderTray(st);

  // контекстная CTA: одна primary-кнопка = следующий шаг из состояния.
  // Раньше здесь жили две отдельные кнопки (создать службу / восстановить)
  // — они прыгали по экрану; теперь действие одно, а состояние меняет
  // только его подпись и подсказку.
  const cta = $("#btn-cta");
  const next = $("#state-next");
  let ctaLabel = "", ctaFn = null, hint = "";
  if (!st.dir_ok) {
    ctaLabel = t("msg.install.last");
    ctaFn = installRelease;
    hint = t("msg.cta.hint.no_dir");
  } else if (!st.installed) {
    const key = st.suggested_preset;
    const name = (S.presets.find((p) => p.key === key) || {}).title;
    ctaLabel = name ? t("msg.cta.create_service_named", { name: name })
                    : t("msg.cta.create_service");
    ctaFn = () => createService(key);
    hint = t("msg.cta.hint.create");
  } else if (st.needs_restore) {
    ctaLabel = t("msg.cta.restore");
    ctaFn = () => restoreAfterRestart(st.suggested_preset);
    hint = t("msg.cta.hint.restore");
  } else if (!run) {
    // служба остановлена: применение пресета пересоздаст её
    const key = st.preset_key || st.suggested_preset;
    const p = S.presets.find((x) => x.key === key);
    if (p && !p.off) {
      ctaLabel = t("msg.cta.run", { title: p.title });
      ctaFn = () => applyPreset(p);
    }
    hint = t("msg.cta.hint.stopped");
  } else {
    hint = t("msg.cta.hint.ok");
  }
  if (ctaFn) {
    cta.classList.remove("hidden");
    cta.textContent = ctaLabel;
    cta.onclick = ctaFn;
  } else {
    cta.classList.add("hidden");
  }
  next.textContent = hint;
  next.classList.remove("hidden");

  $("#v-zver").textContent = st.release_note || "—";

  // подсветка активного пресета
  document.querySelectorAll(".preset-card").forEach((c) => {
    c.classList.toggle("active", !!st.preset_key && c.dataset.key === st.preset_key);
    const mark = c.querySelector(".mark");
    if (mark) mark.textContent = (st.preset_key && c.dataset.key === st.preset_key) ? "▸" : "";
  });

  if (st.release_note) $("#release-note").textContent = st.release_note;
}

/* ── смена стратегии ────────────────────────────────────────── */
const AUTO_REASON = {
  off: "режим выключен",
  full: "всё отвечает — менять нечего",
  cooldown: "подбор был недавно — пауза",
  preset_off: "пресет «Выкл»: обход выключен намеренно",
  none: "полной стратегии не найдено — оставляю текущую",
  already: "лучшая стратегия уже активна",
};

function fmtMinutes(sec) {
  const m = Math.max(1, Math.round(sec / 60));
  return m >= 60 ? t("fmt.hours", { h: Math.round(m / 60) })
    : t("fmt.minutes", { m: m });
}

function agoText(epoch) {
  const min = Math.max(0, Math.round((Date.now() / 1000 - epoch) / 60));
  if (min < 1) return t("msg.just_now");
  if (min < 60) return t("msg.N_min_ago", { m: min });
  const hours = Math.round(min / 60);
  return hours < 48 ? t("msg.N_hours_ago", { h: hours })
    : t("msg.N_days_ago", { d: Math.round(hours / 24) });
}

/* Последняя ФАКТИЧЕСКАЯ стратегия службы и сигнатура списка опций:
   state-события приходят постоянно (tg, cooldown, операции), и перетирать
   ими выбор пользователя нельзя - иначе селект «сам» прыгает обратно на
   текущую стратегию (например, ALT11), а кнопка «Применить» прячется. */
let _selSig = "";
let _lastSvcStrat = "";

function renderStrategy(st) {
  const sel = $("#strategy-select");
  const list = st.strategies || [];
  const sig = list.map((s) => s.file).join("|");
  if (sig !== _selSig) {
    _selSig = sig;
    sel.innerHTML = list.length
      ? list.map((s) => `<option value="${escapeHtml(s.file)}">` +
                        `${escapeHtml(s.label)}</option>`).join("")
      : `<option value="">${escapeHtml(t("msg.no_strategies"))}</option>`;
  }
  const active = list.find((s) => s.active);
  const svc = active ? active.file : (st.strategy_file || "");
  // выбор пользователя держится, пока служба не сменила стратегию сама
  if (svc !== _lastSvcStrat || !sel._userPicked) {
    if (sel.value !== svc) sel.value = svc;
    sel._userPicked = false;
  }
  _lastSvcStrat = svc;

  $("#auto-strategy").checked = st.strategy_mode === "auto";
  syncStrategyControls();

  const note = [];
  if (st.strategy_mode === "auto") {
    note.push(t("msg.strategy.auto_note"));
    if (st.auto_cooldown_left > 0) {
      note.push(t("msg.strategy.next_pick",
                  { when: fmtMinutes(st.auto_cooldown_left) }));
    }
  } else {
    note.push(t("msg.strategy.manual_note"));
  }
  if (st.auto_last_strategy) {
    note.push(t("msg.strategy.auto_applied", { label: labelOf(st.auto_last_strategy) }) +
              (st.auto_last_at ? ` · ${agoText(st.auto_last_at)}` : ""));
  }
  $("#strategy-note").textContent = note.join(" · ");
}

/** Доступность контролов стратегии: занято / авто-режим / нет папки. */
function syncStrategyControls() {
  const busy = S.busy;
  const auto = !!S.state && S.state.strategy_mode === "auto";
  const noDir = !S.state || !S.state.dir_ok;
  const sel = $("#strategy-select");
  const btn = $("#btn-apply-strategy");
  const box = $("#auto-strategy");
  sel.disabled = busy || auto || noDir;
  btn.disabled = busy || auto || noDir;
  box.disabled = busy || noDir;
  box.closest(".check").classList.toggle("off", box.disabled);
}

/* ── трей ─────────────────────────────────────────────────────── */
/** Трей: чекбокс показывает включённость, кнопка — скрытие окна.
    «Иконка не поднялась» отличается от «трей выключен»: мягкий отказ
    (нет интерактивного десктопа) должен быть виден, а не молчать. */
function renderTray(st) {
  const box = $("#tray-enabled");
  box.checked = !!st.tray;
  box.disabled = S.busy;
  box.closest(".check").classList.toggle("off", box.disabled);

  const hidden = !!st.window_hidden;
  const btn = $("#btn-hide-window");
  btn.disabled = !st.tray_running || hidden || S.busy;
  btn.textContent = hidden ? "Окно скрыто" : "Скрыть окно";

  // сводка на Обзоре: трей включён/выключен одним словом
  $("#v-tray").textContent = !st.tray ? "выключен"
    : (st.tray_running ? "вкл" : "вкл, иконка не поднялась");

  $("#tray-note").textContent = st.tray
    ? (st.tray_running
        ? "иконка в трее: меню меняет пресет и стратегию, обход не выключается"
        : "трей включён, но иконка не поднялась (нет интерактивного десктопа)")
    : "трей выключен: закрытие окна выходит из приложения";
}

async function setTray(on) {
  if (S.busy) return;
  setBusy(true, on ? "включаю трей…" : "выключаю трей…");
  try {
    const res = await api().set_tray(!!on);
    if (res && res.ok) {
      toast(on ? "Трей включён" : "Трей выключен", "ok");
    } else {
      toast("Трей: " + ((res && res.error) || "не удалось"), "err");
      $("#tray-enabled").checked = false;   // отказ - чекбокс не врёт
    }
  } catch (e) {
    toast("Ошибка: " + e, "err");
    $("#tray-enabled").checked = false;
  } finally {
    setBusy(false, "готов");
    await refreshState();
  }
}

async function hideWindow() {
  if (S.busy) return;
  try {
    const res = await api().hide_window();
    if (res && res.ok) {
      toast("Окно скрыто — открывай двойным кликом по иконке трея", "ok");
    } else {
      toast("Скрыть не удалось: " + ((res && res.error) || "нет трея"), "err");
    }
    await refreshState();
  } catch (e) {
    toast("Ошибка: " + e, "err");
  }
}

async function applyStrategy(file) {
  if (S.busy) return;
  const target = file || $("#strategy-select").value;
  if (!target) {
    toast(t("msg.strat_not_selected"), "err");
    return;
  }
  const label = labelOf(target);
  const ok = await confirmBox(t("msg.change_strat.title"),
    t("msg.change_strat.confirm", { label: label }));
  if (!ok) return;

  setBusy(true, t("msg.change_strat.running", { label: label }));
  try {
    const res = await api().apply_strategy(target);
    if (res && res.ok) toast(t("msg.preset.strat_line", { strategy: label }), "ok");
    else toast(t("err.error_prefix") +
               ((res && res.error) || t("msg.unknown")), "err");
  } catch (e) {
    toast(t("err.error_prefix") + e, "err");
  } finally {
    setBusy(false, t("msg.ready"));
    await refreshState();
  }
}

async function toggleAutoMode() {
  const box = $("#auto-strategy");
  const want = box.checked ? "auto" : "manual";
  if (want === "auto") {
    const ok = await confirmBox(t("msg.auto.title"), t("msg.auto.confirm"));
    if (!ok) {
      box.checked = false;
      return;
    }
  }
  try {
    const res = await api().set_strategy_mode(want);
    if (!res || !res.ok) {
      toast(t("err.error_prefix") +
            ((res && res.error) || t("msg.unknown")), "err");
    }
  } catch (e) {
    toast(t("err.error_prefix") + e, "err");
  }
  await refreshState();
}

async function runAuto(label = t("msg.auto.running")) {
  if (S.busy || S.autoRunning) return null;
  S.autoRunning = true;
  setBusy(true, label);
  try {
    const res = await api().auto_run();
    if (res && res.probes) renderProbes(res.probes);
    if (res && res.results && res.results.length) {
      $("#select-table tbody").innerHTML = res.results.map(rowHtml).join("");
    }
    if (!res || !res.ok) {
      toast(t("err.auto_prefix") +
            ((res && res.error) || t("msg.cant_start")), "err");
    } else if (res.applied) {
      toast(t("msg.auto.applied", { label: res.label || labelOf(res.best) }), "ok");
    } else {
      toast(t("err.auto_prefix") +
            tx(AUTO_REASON[res.reason] || res.reason || t("msg.auto.no_changes")), "");
    }
    return res;
  } catch (e) {
    toast(t("err.auto_error") + e, "err");
  } finally {
    S.autoRunning = false;
    setBusy(false, t("msg.ready"));
    await refreshState();
  }
}

async function createService(key) {
  const p = S.presets.find((x) => x.key === key);
  if (!p || p.off || !key) {
    toast("Выберите пресет в разделе «Пресеты»", "");
    return;
  }
  const strat = p.strategy_label || labelOf(p.strategy);
  const okBox = await confirmBox("Создать службу",
    `Папка релиза на месте, но служба zapret не установлена.\n\n` +
    `Применить пресет «${p.title}» со стратегией ${strat}? ` +
    `Он создаст службу и включит обход.`);
  if (!okBox) return;
  // confirmed=true: вопрос уже задан - applyPreset не должен спрашивать снова
  await applyPreset(p, true);
}

async function restoreAfterRestart(key) {
  const p = S.presets.find((x) => x.key === key);
  if (!p || p.off || !key) {
    toast("Выберите пресет в разделе «Пресеты»", "");
    return;
  }
  const okBox = await confirmBox("Восстановить после перезапуска",
    `Служба запущена, но Diaspas не распознал текущий пресет\n` +
    `(правки через service.bat или автозапуск после перезагрузки).\n\n` +
    `Применить пресет «${p.title}» для синхронизации состояния?`);
  if (!okBox) return;
  await applyPreset(p, true);
}

/* ── версии zapret: несколько установленных, одна активная ─────────── */

async function refreshVersions() {
  try {
    const v = await api().versions();
    renderVersions(v);
    return v;
  } catch (e) {
    toast(t("err.error_prefix") + e, "err");
    return null;
  }
}

/* ── стратегии активной установки: выбор и применение ─────────────── */

async function refreshStrategies() {
  try {
    const st = await api().strategies();
    S.strategies = st;
    renderStrategies(st);
    return st;
  } catch (e) {
    toast("Ошибка: " + e, "err");
    return null;
  }
}

function renderStrategies(st) {
  const sel = $("#strategy-select");
  renderPresetSelect($("#strategy-preset"), st && st.target_preset);
  renderYoutubeWs(st && st.youtube_ws);
  sel.innerHTML = "";
  if (!st || !st.ok || !st.items || !st.items.length) {
    const opt = document.createElement("option");
    opt.textContent = st && st.ok ? t("msg.no_strategies") : t("msg.no_zapret_dir");
    opt.value = "";
    sel.appendChild(opt);
    $("#btn-apply-strategy").classList.add("hidden");
    $("#btn-save-strategy").classList.add("hidden");
    $("#strategy-layout").textContent = "";
    $("#strategy-current").textContent = "";
    return;
  }
  const mismatched = new Set(st.mismatched || []);
  st.items.forEach((name) => {
    const opt = document.createElement("option");
    opt.value = name;
    // bat из чужого релиза: подпись вместо неожиданной ошибки при применении
    opt.textContent = labelOf(name) +
      (mismatched.has(name) ? " — " + t("msg.not_for_version") : "");
    sel.appendChild(opt);
  });
  // подсвечиваем ФАКТИЧЕСКУЮ стратегию службы, а не обещание пресета:
  // иначе кнопка «Применить» висит на пункте, который уже стоит, и
  // «текущая стратегия» выглядит врём
  sel.value = st.current_strategy || st.preset_strategy || st.items[0];
  // явное обновление от API (после операции/смены версии) - авторитетно:
  // незавершённый выбор пользователя сбрасывается
  sel._userPicked = false;
  _lastSvcStrat = st.current_strategy || sel.value;
  const layout = st.layout === "winws"
    ? "win-bundle (preset*.cmd)" : "Flowseal (general*.bat)";
  $("#strategy-layout").textContent = layout;
  $("#strategy-current").textContent = st.current_strategy
    ? t("msg.strategy.current", { label: labelOf(st.current_strategy) }) : "";
  const bestBox = $("#strategy-best");
  if (st.best) {
    const ago = fmtAge(st.best_age);
    bestBox.textContent = st.best_stale
      ? t("msg.strategy.best_stale", { label: labelOf(st.best), ago: ago })
      : t("msg.strategy.best", { label: labelOf(st.best), ago: ago });
  } else {
    bestBox.textContent = "";
  }
  updateStrategyButtons();
}

/* Целевой пресет выбирается явно: без этого стратегия привязывалась
   только к маркеру active_preset, и служба, поставленная service.bat,
   переключаться не давала вовсе. «Выкл» не принимает стратегию. */
function renderPresetSelect(sel, target) {
  sel.innerHTML = "";
  const list = S.presets.filter((p) => !p.off);
  list.forEach((p) => {
    const opt = document.createElement("option");
    opt.value = p.key;
    opt.textContent = p.title;
    sel.appendChild(opt);
  });
  if (!list.length) return;
  sel.value = list.some((p) => p.key === target) ? target : list[0].key;
}

function strategyTargetKey() {
  const sel = $("#strategy-preset");
  return sel.value || (S.strategies && S.strategies.target_preset) || null;
}

/* ── YouTube WS (zapret 2.0.0+): профиль GooglevideoWS ───────────── */

const WS_LABELS = {
  disabled: "выключен",
  "ws-fake": "fake — фейк + disorder",
  "ws-disorder": "disorder (по умолчанию)",
  "ws-disorder2": "disorder2",
};

function renderYoutubeWs(ws) {
  const row = $("#youtube-ws-row");
  const sel = $("#youtube-ws-select");
  if (!row || !sel) return;
  row.classList.toggle("hidden", !ws);
  if (!ws) return;
  sel.innerHTML = "";
  (ws.modes || ["disabled", "ws-fake", "ws-disorder", "ws-disorder2"])
    .forEach((mode) => {
      const opt = document.createElement("option");
      opt.value = mode;
      opt.textContent = tx(WS_LABELS[mode] || mode);
      sel.appendChild(opt);
    });
  sel.value = ws.mode || "disabled";
}

/* Режим читается service.bat только при сборке аргументов, поэтому метод
   сам пересоздаёт службу; при отказе селектор возвращаем к записанному -
   иначе он показывал бы выбор, которого нет в службе. */
async function changeYoutubeWs(ev) {
  const sel = ev.target;
  const mode = sel.value;
  const res = await api().set_youtube_ws(mode).catch((e) => ({ ok: false, error: String(e) }));
  if (!res || !res.ok) {
    toast("YouTube WS: " + ((res && res.error) || t("msg.error_word")), "err");
    renderYoutubeWs(S.strategies && S.strategies.youtube_ws);
    return;
  }
  if (S.strategies && S.strategies.youtube_ws) {
    S.strategies.youtube_ws.mode = mode;
  }
  toast("YouTube WS: " + tx(WS_LABELS[mode] || mode), "ok");
  await refreshStrategies();
}

function updateStrategyButtons() {
  const chosen = $("#strategy-select").value;
  const running = S.strategies && S.strategies.current_strategy;
  const stored = S.strategies && S.strategies.preset_strategy;
  // «Применить» - только когда есть что менять по факту службы
  $("#btn-apply-strategy").classList.toggle(
    "hidden", !chosen || chosen === running);
  // «Запомнить» - выбор без перезапуска службы, если он отличается от
  // записанного для пресета (следующее применение пресета его использует)
  $("#btn-save-strategy").classList.toggle(
    "hidden", !chosen || chosen === stored);
  // «Попробовать» имеет смысл только против работающей службы: без неё
  // проверять нечего, и возвратить тоже нечего
  $("#btn-try-strategy").classList.toggle(
    "hidden", !chosen || !running || chosen === running);
  loadStrategyDetail(chosen);
}

/* Разбор аргументов winws: имя файла ничего не говорит пользователю,
   поэтому под селектором показываем флаги и diff к тому, что стоит. */
async function loadStrategyDetail(name) {
  const box = $("#strategy-detail");
  if (!name) { box.classList.add("hidden"); return; }
  try {
    const res = await api().strategy_detail(name);
    if (!res || !res.ok) {
      box.classList.remove("hidden");
      box.textContent = t("err.detail_prefix") +
        ((res && res.error) || t("msg.no_answer"));
      return;
    }
    box.classList.remove("hidden");
    box.textContent = strategyDetailText(res);
  } catch (e) {
    box.classList.remove("hidden");
    box.textContent = t("err.detail_error") + e;
  }
}

function strategyDetailText(res) {
  const d = res.detail || {};
  const parts = [];
  if (!d.ok) return t("msg.detail.unparsable") + (d.error || t("msg.error_word"));
  if (d.applies === false) {
    parts.push(t("msg.detail.not_for_version", { exe: d.exe }));
  }
  if (d.headline && d.headline.length) parts.push(d.headline.join(" "));
  const diff = res.diff || {};
  if (diff.unknown_baseline) {
    parts.push(t("msg.detail.no_baseline"));
  } else if (diff.same) {
    parts.push(t("msg.detail.no_diff"));
  } else {
    if (diff.added && diff.added.length) parts.push("+ " + diff.added.join(" "));
    if (diff.removed && diff.removed.length) parts.push("- " + diff.removed.join(" "));
    if (diff.changed && diff.changed.length) parts.push("~ " + diff.changed.join("  "));
  }
  if (res.best) {
    const ago = fmtAge(res.best_age);
    parts.push(res.best_stale
      ? t("msg.detail.best_stale", { ago: ago, label: labelOf(res.best) })
      : t("msg.detail.best", { label: labelOf(res.best), ago: ago }));
  }
  parts.push(t("msg.detail.size", { size: d.size, flags: d.features.count }));
  return parts.join("\n");
}

async function tryChosenStrategy() {
  // оценка рекомендации до пересоздания службы: probe -> apply -> probe -> возврат
  const chosen = $("#strategy-select").value;
  const key = strategyTargetKey();
  if (!chosen || !key || key === "off") return;
  const okBox = await confirmBox(t("msg.try.title"),
    t("msg.try.confirm", { label: labelOf(chosen) }));
  if (!okBox) return;
  setBusy(true, t("msg.try.running", { label: labelOf(chosen) }));
  try {
    const res = await api().try_strategy(key, chosen);
    if (!res || !res.ok) {
      toast(t("err.probe_prefix") +
            ((res && res.error) || t("msg.cant")), "err");
      if (res && res.restored === false) {
        toast(t("msg.try.not_restored"), "err");
      }
    } else {
      const b = res.before || {}, a = res.after || {};
      const score = t("msg.try.score", {
        label: labelOf(chosen),
        b1: b.count, b2: b.total, a1: a.count, a2: a.total,
      });
      toast(score + (res.better ? t("msg.try.better") : t("msg.try.not_better")),
            res.better ? "ok" : "");
      $("#strategy-detail").textContent =
        t("msg.try.detail", {
          b1: b.count, b2: b.total, bs: b.state,
          a1: a.count, a2: a.total, as: a.state,
        }) + " " +
        (res.restored ? t("msg.try.restored_yes") : t("msg.try.restored_no"));
    }
  } catch (e) {
    toast(t("err.probe_error") + e, "err");
  } finally {
    setBusy(false, t("msg.ready"));
    await refreshState();
    await refreshStrategies();
  }
}

/* ── перенос связки пресета ─────────────────────────────────────────── */

async function exportCurrentPreset() {
  const key = (S.state && S.state.preset_key)
    || (S.strategies && S.strategies.target_preset);
  if (!key) { toast("Нет текущего пресета для экспорта", "err"); return; }
  try {
    const res = await api().export_preset(key);
    if (!res || !res.ok) {
      toast("Экспорт: " + ((res && res.error) || "не удалось"), "err");
      return;
    }
    try {
      await navigator.clipboard.writeText(res.json);
      toast("Связка скопирована в буфер обмена", "ok");
    } catch {
      await promptBox("Экспорт связки", "Сохраните текст:", res.json);
    }
  } catch (e) {
    toast("Ошибка экспорта: " + e, "err");
  }
}

async function finishPresetImport(res) {
  if (res && res.ok) {
    toast(t("msg.preset.imported", { key: res.key }), "ok");
    await refreshPresets();
    await refreshStrategies();
  } else {
    toast(t("err.import_short") +
            ((res && res.error) || t("msg.cant")), "err");
  }
}

async function importPresetBundle() {
  const text = await promptBox("Импорт связки",
    "Вставьте json связки (title обязателен). Стратегия проверяется по " +
    "этой установке: чужой файл не запишется.", "");
  if (!text) return;
  try {
    await finishPresetImport(await api().import_preset(text));
  } catch (e) {
    toast(t("err.import_error") + e, "err");
  }
}

/* Импорт из файла: тот же api().import_preset - валидация (название,
   стратегия этой установки) идёт на стороне Python до записи в настройки. */
async function importPresetFile() {
  const input = document.createElement("input");
  input.type = "file";
  input.accept = ".json,application/json";
  input.onchange = async () => {
    const file = input.files && input.files[0];
    if (!file) return;
    try {
      await finishPresetImport(await api().import_preset(await file.text()));
    } catch (e) {
      toast(t("err.import_file") + e, "err");
    }
  };
  input.click();
}

/* ── самообновление Diaspas (Этап F3) ───────────────────────────────── */

async function runSelfUpdate() {
  if (S.busy) return;
  setBusy(true, t("msg.selfupdate.checking"));
  try {
    const res = await api().app_update_check();
    if (!res || !res.ok) {
      toast(t("err.update_prefix") +
            ((res && res.error) || t("msg.cant")), "err");
      return;
    }
    if (!res.update_available) {
      const text = t("update.none", { current: res.label || res.current });
      $("#selfupdate-note").textContent = text;
      toast(text, "ok");
      return;
    }
    const ok = await confirmBox(t("msg.selfupdate.title"),
      t("update.confirm", { latest: res.latest, current: res.current }));
    if (!ok) return;
    setBusy(true, t("msg.selfupdate.running"));
    const run = await api().app_update_run();
    if (!run || !run.ok) {
      toast(t("err.update_prefix") +
            ((run && run.error) || t("msg.cant")), "err");
    }
    // ok: окно закроется само, babysitter запустит новую сборку
  } catch (e) {
    toast(t("err.selfupdate_error") + e, "err");
  } finally {
    setBusy(false, t("msg.ready"));
  }
}

async function applyChosenStrategy() {
  const chosen = $("#strategy-select").value;
  if (!chosen) return;
  const key = strategyTargetKey();
  if (!key || key === "off") {
    toast(t("msg.need_preset"), "");
    return;
  }
  const p = S.presets.find((x) => x.key === key);
  const title = p ? p.title : key;
  const okBox = await confirmBox(t("msg.apply_strat.title"),
    t("msg.apply_strat.confirm", { title: title, label: labelOf(chosen) }));
  if (!okBox) return;
  setBusy(true, t("msg.apply_strat.running", { label: labelOf(chosen) }));
  try {
    // verify=true: проверка пробами с откатом — смена стратегии опаснее,
    // чем применение пресета с его базовой стратегией
    const res = await api().apply_preset(key, chosen, true);
    if (res && res.ok) {
      const a = res.after || {};
      const verdict = a.total
        ? " " + t("msg.apply_strat.verdict", { count: a.count, total: a.total })
        : "";
      toast(t("msg.apply_strat.applied", { title: title, label: labelOf(chosen) }) +
            verdict, "ok");
    } else if (res && res.rolled_back) {
      const b = res.before || {}, a = res.after || {};
      toast(t("msg.apply_strat.rolled_back",
               { b1: b.count, b2: b.total, a2: a.total }) +
            (res.restore_ok ? "" : t("msg.apply_strat.restore_failed")), "err");
    } else {
      toast(t("err.error_prefix") +
            ((res && res.error) || t("msg.unknown")), "err");
    }
  } catch (e) {
    toast(t("err.error_prefix") + e, "err");
  } finally {
    setBusy(false, t("msg.ready"));
    await refreshState();
    await refreshStrategies();
    await refreshVersions();
    await refreshPresets();
  }
}

async function saveChosenStrategy() {
  // выбор без перезапуска службы: применится при следующем действии
  const chosen = $("#strategy-select").value;
  const key = strategyTargetKey();
  if (!chosen || !key || key === "off") return;
  setBusy(true, t("msg.save_strat.running"));
  try {
    const res = await api().set_preset_strategy(key, chosen);
    if (res && res.ok) {
      toast(t("msg.save_strat.saved", { label: labelOf(chosen) }), "ok");
    } else {
      toast(t("err.error_prefix") +
            ((res && res.error) || t("msg.unknown")), "err");
    }
  } catch (e) {
    toast(t("err.error_prefix") + e, "err");
  } finally {
    setBusy(false, t("msg.ready"));
    await refreshPresets();
    await refreshStrategies();
  }
}

async function takeBestStrategy() {
  // «взять лучшую» = применить целевой пресет с рекомендованной стратегией
  const best = S.lastSelectBest;
  const key = strategyTargetKey();
  if (!best) return;
  if (!key || key === "off") {
    toast(t("msg.need_preset"), "");
    return;
  }
  const p = S.presets.find((x) => x.key === key);
  const okBox = await confirmBox(t("msg.take_best.title"),
    t("msg.take_best.confirm",
      { title: p ? p.title : key, label: labelOf(best) }));
  if (!okBox) return;
  setBusy(true, t("msg.apply_strat.running", { label: labelOf(best) }));
  try {
    const res = await api().apply_preset(key, best, true);
    if (res && res.ok) {
      toast(t("msg.take_best.applied", { label: labelOf(best) }), "ok");
      $("#btn-take-best").classList.add("hidden");
    } else if (res && res.rolled_back) {
      toast(t("msg.take_best.rolled_back"), "err");
    } else {
      toast(t("err.error_prefix") +
            ((res && res.error) || t("msg.unknown")), "err");
    }
  } catch (e) {
    toast(t("err.error_prefix") + e, "err");
  } finally {
    setBusy(false, t("msg.ready"));
    await refreshState();
    await refreshStrategies();
    await refreshPresets();
  }
}

/* ── скачивание любой доступной версии ────────────────────────────── */

async function listReleases() {
  setBusy(true, t("msg.releases.requesting"));
  let res;
  try {
    res = await api().available_releases();
  } catch (e) {
    // без catch любая ошибка молчала: ни тоста, ни таблицы — «кнопка не работает»
    res = { ok: false, error: String(e) };
  } finally {
    setBusy(false, t("msg.ready"));
  }
  if (!res || !res.ok) {
    toast(t("err.error_prefix") +
          ((res && res.error) || t("msg.github_offline")), "err");
    return;
  }
  S.releaseRepos = res.repos || [];
  renderRepoSelect(S.releaseRepos);
  renderReleaseTable(currentRepo());
}

function currentRepo() {
  if (!S.releaseRepos || !S.releaseRepos.length) return null;
  const name = $("#release-repo").value;
  return S.releaseRepos.find((r) => r.repo === name) || S.releaseRepos[0];
}

function renderRepoSelect(repos) {
  const sel = $("#release-repo");
  sel.innerHTML = "";
  if (!repos || !repos.length) {
    // пустой select не бывает: либо источники, либо честное «нет данных»
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = t("ui.table.no_data");
    opt.disabled = true;
    sel.appendChild(opt);
    return;
  }
  repos.forEach((r) => {
    const opt = document.createElement("option");
    opt.value = r.repo;
    const short = r.repo.split("/").pop();
    opt.textContent = `${short} (${r.entries.length})` +
      (r.stale ? t("ui.release.offline_cache") : "");
    sel.appendChild(opt);
  });
}

function renderReleaseTable(repoData) {
  const tbody = $("#release-table tbody");
  if (!repoData || !repoData.entries || !repoData.entries.length) {
    tbody.innerHTML = `<tr><td colspan="4" class="muted">${escapeHtml(t("ui.release.none"))}</td></tr>`;
    return;
  }
  tbody.innerHTML = "";
  repoData.entries.forEach((e) => {
    const tr = document.createElement("tr");
    const size = e.branch ? t("ui.release.branch")
      : (e.size ? t("ui.release.size_mb", { mb: (e.size / 1048576).toFixed(1) })
                : "—");
    const date = e.published ? e.published.slice(0, 10) : "—";
    tr.innerHTML =
      `<td class="mono">${escapeHtml(e.tag)}</td>` +
      `<td class="mono">${escapeHtml(date)}</td>` +
      `<td class="mono">${escapeHtml(size)}</td>` +
      `<td><button class="btn" data-repo="${escapeHtml(e.repo)}" ` +
      `data-tag="${escapeHtml(e.tag)}">${escapeHtml(t("ui.release.download"))}</button></td>`;
    tr.querySelector("button").onclick = () =>
      downloadChosen(e.repo, e.tag);
    tbody.appendChild(tr);
  });
}

async function downloadChosen(repo, tag) {
  const short = repo.split("/").pop();
  const okBox = await confirmBox(t("msg.download.title"),
    t("msg.download.confirm", { short: short, tag: tag }));
  if (!okBox) return;
  setBusy(true, t("msg.download.running", { short: short, tag: tag }));
  try {
    const res = await api().download_release(repo, tag);
    if (res && res.ok) {
      toast(t("msg.download.done", { tag: tag }), "ok");
      if (res.needs_preset && res.active_preset) {
        await createService(res.active_preset);
      }
      await offerStale(res.stale);
    } else {
      toast(t("err.error_prefix") +
            ((res && res.error) || t("msg.unknown")), "err");
    }
  } catch (e) {
    toast(t("err.error_prefix") + e, "err");
  } finally {
    setBusy(false, t("msg.ready"));
    await refreshState();
    await refreshVersions();
    await refreshStrategies();
    await refreshPresets();
  }
}

function renderVersions(v) {
  S.versions = v;
  const sel = $("#version-select");
  sel.innerHTML = "";
  if (!v.items || !v.items.length) {
    const opt = document.createElement("option");
    opt.textContent = t("ui.versions.none");
    opt.value = "";
    sel.appendChild(opt);
  } else {
    v.items.forEach((it) => {
      const opt = document.createElement("option");
      opt.value = it.path;
      const mark = it.path === v.active ? t("ui.versions.active") : "";
      const broken = it.valid ? "" : t("ui.versions.broken");
      const layout = it.layout === "winws" ? "win-bundle" :
        (it.layout === "flowseal" ? "flowseal" : "");
      opt.textContent = `${it.version}${mark ? " — " + mark : ""}` +
        `${layout ? " [" + layout + "]" : ""}${broken}`;
      opt.disabled = !it.valid;
      sel.appendChild(opt);
    });
    sel.value = v.active || (v.items[0] && v.items[0].path) || "";
  }

  // кнопки видны, только когда есть что делать
  const selected = sel.value;
  $("#btn-switch-version").classList.toggle(
    "hidden", !(selected && selected !== v.active));
  $("#btn-rollback").classList.toggle("hidden", !v.rollback);
  $("#btn-remove-version").classList.toggle(
    "hidden", !(selected && selected !== v.active));

  if (v.best_strategy) {
    $("#statusbar-last").textContent =
      t("ui.versions.best", { label: labelOf(v.best_strategy) });
  }
}

async function switchVersion() {
  const sel = $("#version-select");
  const path = sel.value;
  if (!path || !S.versions || path === S.versions.active) return;
  const name = path.split("\\").pop() || path;
  const okBox = await confirmBox(t("msg.switch.title"),
    t("msg.switch.confirm", { name: name }));
  if (!okBox) return;
  setBusy(true, t("msg.switch.running", { name: name }));
  try {
    const res = await api().switch_version(path);
    if (res && res.ok) {
      toast(t("msg.switch.done", { name: name }), "ok");
    } else {
      toast(t("err.error_prefix") +
            ((res && res.error) || t("msg.unknown")), "err");
    }
  } catch (e) {
    toast(t("err.error_prefix") + e, "err");
  } finally {
    setBusy(false, t("msg.ready"));
    await refreshState();
    await refreshVersions();
    // активная установка сменилась - список стратегий и дефолты пресетов
    // другие (переопределения хранятся по установке)
    await refreshStrategies();
    await refreshPresets();
  }
}

async function rollbackVersion() {
  if (!S.versions || !S.versions.rollback) return;
  const name = S.versions.rollback.split("\\").pop();
  const okBox = await confirmBox(t("msg.rollback.title"),
    t("msg.rollback.confirm", { name: name }));
  if (!okBox) return;
  setBusy(true, t("msg.rollback.running", { name: name }));
  try {
    const res = await api().rollback_version();
    if (res && res.ok) toast(t("msg.rollback.done", { name: name }), "ok");
    else toast(t("err.error_prefix") +
              ((res && res.error) || t("msg.unknown")), "err");
  } catch (e) {
    toast(t("err.error_prefix") + e, "err");
  } finally {
    setBusy(false, t("msg.ready"));
    await refreshState();
    await refreshVersions();
    await refreshStrategies();
    await refreshPresets();
  }
}

async function removeVersion() {
  const sel = $("#version-select");
  const path = sel.value;
  if (!path || !S.versions || path === S.versions.active) return;
  const name = path.split("\\").pop() || path;
  const okBox = await confirmBox(t("msg.remove_ver.title"),
    t("msg.remove_ver.confirm", { name: name }));
  if (!okBox) return;
  try {
    const res = await api().remove_version(path);
    if (res && res.ok) toast(t("msg.remove_ver.done", { name: name }), "ok");
    else toast(t("err.error_prefix") +
              ((res && res.error) || t("msg.unknown")), "err");
  } catch (e) {
    toast(t("err.error_prefix") + e, "err");
  }
  await refreshVersions();
}

async function offerStale(stale) {
  // версии сверх лимита после установки/обновления - предложить убрать
  if (!stale || !stale.length) return;
  const names = stale.map((s) => s.version).join(", ");
  const okBox = await confirmBox(t("msg.cleanup.title"),
    t("msg.cleanup.confirm", { names: names }));
  if (!okBox) return;
  for (const s of stale) {
    const res = await api().remove_version(s.path);
    if (!(res && res.ok)) {
      toast(t("err.error_prefix") +
            ((res && res.error) || t("msg.unknown")), "err");
      break;
    }
  }
  toast(t("msg.cleanup.done"), "ok");
  await refreshVersions();
}

async function checkUpdate() {
  setBusy(true, t("msg.check_update.running"));
  let res;
  try {
    res = await api().check_update();
  } finally {
    setBusy(false, t("msg.ready"));
  }
  if (!res || !res.ok) {
    toast(t("err.error_prefix") +
          ((res && res.error) || t("msg.github_offline")), "err");
    return;
  }
  if (!res.update_available) {
    toast(t("msg.check_update.current", { version: res.current || "?" }), "ok");
    return;
  }
  await updateLatest(res.latest);
}

async function updateLatest(tag) {
  const okBox = await confirmBox(t("msg.update.title"),
    t("msg.update.available", { tag: tag }));
  if (!okBox) return;
  setBusy(true, t("msg.update.running", { tag: tag }));
  try {
    const res = await api().update_latest();
    if (res && res.ok && res.up_to_date) {
      toast(t("msg.update.current"), "ok");
    } else if (res && res.ok) {
      toast(t("msg.update.done", { tag: res.tag }), "ok");
      await offerStale(res.stale);
    } else if (res && res.rolled_back) {
      toast(t("msg.update.rolled_back",
              { error: res.error || t("msg.update.fallback_error") }), "err");
    } else {
      toast(t("err.error_prefix") +
            ((res && res.error) || t("msg.unknown")), "err");
    }
  } catch (e) {
    toast(t("err.error_prefix") + e, "err");
  } finally {
    setBusy(false, t("msg.ready"));
    await refreshState();
    await refreshVersions();
    await refreshStrategies();
    await refreshPresets();
  }
}

async function checkInstall() {
  setBusy(true, t("msg.check_files.running"));
  let res;
  try {
    res = await api().check_install();
  } finally {
    setBusy(false, t("msg.ready"));
  }
  if (!res || !res.ok) {
    toast(t("err.error_prefix") +
          ((res && res.error) || t("msg.check_files.no_dir")), "err");
    return;
  }
  if (!res.missing || !res.missing.length) {
    toast(t("msg.check_files.intact", { version: res.version }), "ok");
    return;
  }
  const list = res.missing.slice(0, 6).join(", ") +
               (res.missing.length > 6 ? `… (+${res.missing.length - 6})` : "");
  const okBox = await confirmBox(t("msg.check_files.broken"),
    t("msg.check_files.missing",
      { count: res.missing.length, list: list }));
  if (!okBox) return;
  setBusy(true, t("msg.check_files.restoring"));
  try {
    const r2 = await api().repair_install();
    if (r2 && r2.ok) toast(t("msg.check_files.restored", { count: r2.restored }), "ok");
    else toast(t("err.error_prefix") +
               ((r2 && r2.error) || t("msg.check_files.no_archive")), "err");
  } catch (e) {
    toast(t("err.error_prefix") + e, "err");
  } finally {
    setBusy(false, t("msg.ready"));
  }
}

async function refreshState() {
  try {
    renderState(await api().state());
  } catch (e) {
    toast(t("err.state_read") + e, "err");
  }
}

/* ── пресеты ─────────────────────────────────────────────────── */
function renderPresets(presets) {
  S.presets = presets;
  const grid = $("#preset-grid");
  grid.innerHTML = "";
  presets.forEach((p) => {
    const b = document.createElement("button");
    b.className = "preset-card";
    b.dataset.key = p.key;
    // стратегия видна на карточке: без неё «везде ALT11» читалось как
    // неизменяемое, хотя переопределение существовало в настройках
    const strat = p.off ? "" :
      `<span class="strat${p.overridden ? " custom" : ""}">` +
      `${escapeHtml(p.strategy_label || labelOf(p.strategy))}` +
      `${p.overridden ? t("ui.preset.changed_mark") : ""}</span>`;
    const acts = `<span class="preset-acts">` +
      `<span class="preset-act" data-act="edit">${t("ui.act.edit")}</span>` +
      `<span class="preset-act" data-act="dup">${t("ui.act.dup")}</span>` +
      (p.custom
        ? `<span class="preset-act" data-act="del">${t("ui.act.del")}</span>`
        : ``) +
      `</span>`;
    b.innerHTML = `<span class="name">${escapeHtml(p.title)}<span class="mark"></span></span>
                   ${strat}
                   <span class="desc">${escapeHtml(p.description || "")}</span>
                   ${acts}`;
    b.onmouseenter = () => { $("#preset-hint").textContent = p.description || ""; };
    b.onclick = (e) => {
      const act = e.target && e.target.dataset ? e.target.dataset.act : "";
      if (act) {
        e.preventDefault();
        e.stopPropagation();
        presetAction(act, p);
        return;
      }
      applyPreset(p);
    };
    grid.appendChild(b);
  });
  // сетка пересобрана - подсветку активного пресета надо вернуть
  if (S.state) renderState(S.state);
}

async function refreshPresets() {
  try {
    renderPresets(await api().presets());
  } catch (e) {
    toast("Не удалось обновить пресеты: " + e, "err");
  }
}

/* ── CRUD пресетов (Этап C) ─────────────────────────────────────────── */

function splitList(value) {
  return String(value || "").split(/[\s,;]+/)
    .map((s) => s.trim()).filter(Boolean);
}

async function presetAction(act, p) {
  if (S.busy) return;
  if (act === "edit") return openPresetEditor(p);
  if (act === "dup") {
    setBusy(true, "дублирую пресет…");
    try {
      const res = await api().preset_duplicate(p.key);
      if (res && res.ok) {
        toast(t("msg.preset.duplicated", { title: p.title }), "ok");
        await refreshPresets();
      } else {
        toast(t("err.copy_prefix") +
                ((res && res.error) || t("msg.cant")), "err");
      }
    } catch (e) {
      toast(t("err.copy_error") + e, "err");
    } finally {
      setBusy(false, "готов");
    }
    return;
  }
  if (act === "del") {
    const ok = await confirmBox(t("msg.preset.delete_title"),
      t("msg.preset.delete_confirm", { title: p.title }));
    if (!ok) return;
    setBusy(true, "удаляю пресет…");
    try {
      const res = await api().preset_delete(p.key);
      if (res && res.ok) {
        toast("Пресет удалён", "ok");
        await refreshPresets();
      } else {
        toast(t("err.delete_prefix") +
                ((res && res.error) || t("msg.cant")), "err");
      }
    } catch (e) {
      toast(t("err.delete_error") + e, "err");
    } finally {
      setBusy(false, "готов");
    }
  }
}

async function openPresetEditor(p) {
  // встроенный пресет редактируется как «новый»: ключ пуст, при сохранении
  // ядро создаст пользовательскую копию (builtin не изменяются)
  S.editingPreset = p.custom ? p.key : "";
  $("#pe-heading").textContent = p.custom
    ? t("ui.editor.title_edit", { title: p.title })
    : t("ui.editor.title_new", { title: p.title });
  $("#pe-title").value = p.title;
  $("#pe-game").value = p.game_filter || "";
  $("#pe-ipset").value = p.ipset || "";
  $("#pe-exclude").value = (p.exclude_domains || []).join(", ");
  $("#pe-general").value = (p.general_domains || []).join(", ");
  $("#pe-ips").value = (p.exclude_ips || []).join(", ");
  $("#pe-desc").value = p.description || "";
  $("#pe-error").classList.add("hidden");

  const sel = $("#pe-strategy");
  sel.innerHTML = "";
  const addOpt = (v, label) => {
    const o = document.createElement("option");
    o.value = v;
    o.textContent = label;
    sel.appendChild(o);
  };
  let items = [];
  try {
    const st = await api().strategies();
    items = (st && st.items) || [];
  } catch (e) { /* без установки список не собрать - оставим текущую */ }
  // текущая стратегия - из самого пресета (default), а не effective:
  // переопределение селектора редактор не трогает
  const current = p.default_strategy || "";
  if (current && items.indexOf(current) === -1) items = [current, ...items];
  if (!current) addOpt("", "выкл (пресет без обхода)");
  items.forEach((name) => addOpt(name, labelOf(name)));
  if (!items.length && current) addOpt(current, labelOf(current));
  sel.value = current;

  $("#preset-modal").classList.remove("hidden");
}

function closePresetEditor() {
  $("#preset-modal").classList.add("hidden");
  S.editingPreset = null;
}

async function savePresetEditor() {
  if (S.busy) return;
  const data = {
    key: S.editingPreset || "",
    title: $("#pe-title").value.trim(),
    strategy: $("#pe-strategy").value,
    game_filter: $("#pe-game").value,
    ipset: $("#pe-ipset").value,
    exclude_domains: splitList($("#pe-exclude").value),
    general_domains: splitList($("#pe-general").value),
    exclude_ips: splitList($("#pe-ips").value),
    description: $("#pe-desc").value.trim(),
  };
  const errBox = $("#pe-error");
  errBox.classList.add("hidden");
  setBusy(true, "сохраняю пресет…");
  try {
    const res = await api().preset_save(data);
    if (!res || !res.ok) {
      errBox.textContent = (res && res.error) || t("msg.preset.save_failed");
      errBox.classList.remove("hidden");
      return;
    }
    toast(res.copied
      ? t("msg.preset.created_copy", { title: data.title })
      : t("msg.preset.saved", { title: data.title }), "ok");
    closePresetEditor();
    await refreshPresets();
  } catch (e) {
    errBox.textContent = t("err.error_prefix") + e;
    errBox.classList.remove("hidden");
  } finally {
    setBusy(false, "готов");
  }
}

async function applyPreset(p, confirmed = false) {
  if (S.busy) return;
  // один вопрос на операцию: createService уже спросил - второй раз не спрашиваем
  if (!confirmed) {
    const what = p.off
      ? t("msg.preset.off_confirm")
      : t("msg.preset.strat_line", { strategy: p.strategy_label || p.strategy }) +
        `${p.game_filter ? `, Game Filter: ${p.game_filter}` : ""}` +
        `${p.ipset ? `, IPSet: ${p.ipset}` : ""}` +
        (p.exclude_domains && p.exclude_domains.length
          ? t("msg.preset.exclusions", { list: p.exclude_domains.join(", ") })
          : "") +
        (p.exclude_ips && p.exclude_ips.length
          ? t("msg.preset.ip_exclusions", { list: p.exclude_ips.join(", ") })
          : "");
    const ok = await confirmBox(t("msg.preset.confirm_title", { title: p.title }),
                                what + t("msg.preset.confirm_go"));
    if (!ok) return;
  }

  setBusy(true, t("msg.preset.applying", { title: p.title }));
  try {
    const res = await api().apply_preset(p.key);
    if (res && res.ok) {
      toast(t("msg.preset.applied", { title: p.title }), "ok");
    } else {
      toast(t("err.error_prefix") +
              ((res && res.error) || t("msg.unknown")), "err");
    }
  } catch (e) {
    toast(t("err.error_prefix") + e, "err");
  } finally {
    setBusy(false, "готов");
    await refreshState();
    await refreshStrategies();
    await refreshPresets();
  }
}

/* ── пробы ───────────────────────────────────────────────────── */
function chipHtml(state, label, count, total) {
  return `<span class="chip ${state}"><span class="dot"></span>${escapeHtml(label)}` +
         `<span class="count">${count}/${total}</span></span>`;
}

function renderProbes(report) {
  S.probes = report;
  const groups = report.groups || {};
  const names = Object.keys(groups);
  const html = names.map((g) => {
    const r = groups[g];
    return chipHtml(r.state === "full" ? "ok" : (r.state === "partial" ? "warn" : "err"),
      g, r.count, r.total);
  }).join("");
  const summary = `<span class="chip ${report.state === "full" ? "ok" : (report.state === "none" ? "err" : "warn")}">
      <span class="dot"></span>${escapeHtml(t("ui.probes.total"))}<span class="count">${report.count}/${report.total}</span></span>`;
  $("#probe-chips").innerHTML = html
    || `<span class='muted'>${escapeHtml(t("ui.table.no_data"))}</span>`;
  $("#overview-probes").innerHTML = summary + " " + html;

  // таблица целей
  const rows = [];
  names.forEach((g) => {
    const t = groups[g].targets || {};
    Object.keys(t).forEach((name) => {
      const x = t[name];
      rows.push(`<tr>
        <td>${escapeHtml(g)}</td><td class="mono">${escapeHtml(name)}</td>
        <td class="${x.ok ? "ok" : "err"}">${x.ok ? "✓" : "✗"}</td>
        <td class="mono">${x.ms ?? ""}</td>
        <td class="muted">${escapeHtml(x.why || "")}</td></tr>`);
    });
  });
  $("#probe-table tbody").innerHTML = rows.length
    ? rows.join("")
    : `<tr><td colspan='5' class='muted'>${escapeHtml(t("ui.table.no_data"))}</td></tr>`;
}

async function runProbes() {
  if (S.busy) return;
  setBusy(true, t("msg.probes.running"));
  let report = null;
  try {
    report = await api().probes_run();
    renderProbes(report);
    $("#statusbar-text").textContent =
      t("msg.probes.result", { count: report.count, total: report.total });
  } catch (e) {
    toast(t("err.probes_prefix") + e, "err");
  } finally {
    setBusy(false, t("msg.ready"));
    await refreshHistory();
  }
}

/* ── диагноз одной кнопкой ─────────────────────────────────────────── */
async function runDiagnose() {
  if (S.busy) return;
  setBusy(true, t("msg.diagnose.running"));
  try {
    const res = await api().diagnose();
    const box = $("#diagnose-result");
    if (!res || !res.ok) {
      toast(t("err.diag_prefix") +
            ((res && res.error) || t("msg.no_answer")), "err");
      return;
    }
    box.classList.remove("hidden");
    const lines = [res.title, res.recommendation];
    if ((res.changes || []).length) {
      lines.push(t("msg.diag.changes") + res.changes.join(", "));
    }
    box.textContent = lines.join("\n");
    // сирота: служба остановлена, но winws жив - даём кнопку зачистки
    $("#orphan-row").classList.toggle("hidden", res.kind !== "orphan");
    toast(res.title, res.kind === "ok" ? "ok" : "err");
  } catch (e) {
    toast(t("err.diag_prefix") + e, "err");
  } finally {
    setBusy(false, t("msg.ready"));
    await refreshHistory();
  }
}

/* ── история замеров ───────────────────────────────────────────────── */
function fmtTs(ts) {
  if (!ts) return "—";
  const d = new Date(ts * 1000);
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

async function refreshHistory() {
  try {
    const res = await api().probe_history(15);
    renderHistory((res && res.items) || []);
  } catch (e) {
    toast(t("err.history_prefix") + e, "err");
  }
}

function renderHistory(items) {
  const body = $("#history-table tbody");
  if (!items.length) {
    body.innerHTML = `<tr><td colspan='5' class='muted'>${escapeHtml(t("ui.history.none"))}</td></tr>`;
    return;
  }
  const rows = items.map((it, i) => {
    const prev = items[i - 1];
    let delta = "";
    if (prev && prev.total) {
      const d = (it.count || 0) - (prev.count || 0);
      delta = d > 0 ? `+${d}` : (d < 0 ? `${d}` : "0");
    }
    const cls = it.state === "full" ? "ok" : (it.state === "none" ? "err" : "warn");
    return `<tr>
      <td class="mono">${fmtTs(it.ts)}</td>
      <td class="mono">${escapeHtml(it.strategy || "—")}</td>
      <td>${escapeHtml(it.preset || "—")}</td>
      <td class="${cls}">${it.count || 0}/${it.total || 0}</td>
      <td class="mono muted">${delta}</td></tr>`;
  }).reverse().join("");
  body.innerHTML = rows;
}

/* ── свои цели пробы ───────────────────────────────────────────────── */
async function refreshUserGroups() {
  try {
    const res = await api().probe_groups();
    if (!res || !res.ok) return;
    const names = Object.keys(res.user || {});
    $("#user-groups").innerHTML = names.length
      ? names.map((n) => `<span class="chip"><span class="dot"></span>${escapeHtml(n)}
          <span class="count">${(res.user[n] || []).length}</span></span>`).join("")
      : `<span class='muted'>${escapeHtml(t("msg.probe_groups.none"))} ` +
        escapeHtml((res.builtin || []).join(", ")) + "</span>";
  } catch (e) {
    toast(t("err.probe_groups_read") + e, "err");
  }
}

async function addProbeTarget() {
  const name = $("#pg-name").value.trim();
  const url = $("#pg-url").value.trim();
  if (!name || !url) { toast(t("err.probe_need_fields"), "err"); return; }
  try {
    const res = await api().probe_groups_add(name, url);
    if (res && res.ok) {
      toast(t("msg.probe.added", { name: name }), "ok");
      $("#pg-url").value = "";
      await refreshUserGroups();
    } else {
      toast(t("err.add_prefix") +
            ((res && res.error) || t("msg.cant")), "err");
    }
  } catch (e) {
    toast(t("err.add_error") + e, "err");
  }
}

async function removeProbeGroup() {
  const name = $("#pg-name").value.trim();
  if (!name) { toast(t("err.group_name_required"), "err"); return; }
  const okBox = await confirmBox(t("ui.group.delete_title"),
    t("msg.group.delete_confirm", { name: name }));
  if (!okBox) return;
  try {
    const res = await api().probe_groups_remove(name);
    if (res && res.ok) {
      toast(t("msg.group.deleted", { name: name }), "ok");
      await refreshUserGroups();
    } else {
      toast(t("err.delete_prefix") +
            ((res && res.error) || t("msg.cant")), "err");
    }
  } catch (e) {
    toast(t("err.delete_error") + e, "err");
  }
  // В авто-режиме сбой проб - триггер: подбор и применение лучшей стратегии.
  // (было `report` - необъявленная переменная: strict mode бросал
  // ReferenceError сразу после успешного удаления группы)
  const report = S.probes;
  if (report && S.state && S.state.strategy_mode === "auto"
      && report.state !== "full" && report.total > 0) {
    await runAuto(t("msg.auto.after_failure"));
  }
}

/* ── A/B ─────────────────────────────────────────────────────── */
/* Ключи каталога, а не тексты: таблица вычисляется при загрузке, а язык
   может переключиться позже - t() вызывается в момент вывода. */
const VERDICT_MARK = {
  zapret_needed: ["good", "ab.mark.zapret_needed"],
  zapret_breaks: ["bad", "ab.mark.zapret_breaks"],
  works_always: ["mixed", "ab.mark.works_always"],
  works_without: ["mixed", "ab.mark.works_without"],
  blocked_anyway: ["bad", "ab.mark.blocked_anyway"],
  blocked_always: ["bad", "ab.mark.blocked_always"],
};

async function runAb() {
  if (S.busy) return;
  const group = $("#ab-group").value;
  const ok = await confirmBox(t("ui.ab.title"),
    t("msg.ab.confirm", { group: group }));
  if (!ok) return;

  setBusy(true, t("msg.ab.running", { group: group }));
  const out = $("#ab-result");
  out.classList.remove("hidden");
  out.className = "verdict";
  out.textContent = t("msg.ab.steps");
  try {
    const res = await api().ab_run(group);
    if (!res.ok) {
      out.classList.add("bad");
      out.textContent = t("err.error_prefix") +
        (res.error || t("msg.unknown"));
    } else {
      const [kind, markKey] = VERDICT_MARK[res.verdict] || ["", ""];
      out.classList.add(kind);
      out.textContent =
        `${markKey ? t(markKey) : (res.verdict || "")}\n` +
        t("msg.ab.scores", {
          with_: res.with ? res.with.count + "/" + res.with.total : "—",
          without_: res.without ? res.without.count + "/" + res.without.total : "—",
        }) + "\n" +
        `${res.hint || ""}`;
    }
  } catch (e) {
    out.classList.add("bad");
    out.textContent = t("err.error_prefix") + e;
  } finally {
    setBusy(false, t("msg.ready"));
    await refreshState();
  }
}

/* ── автоподбор ──────────────────────────────────────────────── */
function renderSelectProgress(p) {
  const total = p.total || 0, done = p.done || 0;
  const kind = p.auto ? t("ui.select.kind_auto") : t("ui.select.kind_manual");
  const text = `${kind} ${done}/${total}` +
    (p.best ? t("msg.select.best_short", { label: labelOf(p.best) }) : "");
  $("#select-progress").textContent = text;
  $("#select-bar").style.width = total ? `${done * 100 / total}%` : "0%";
  renderSelectRows(p.results, p.best);
  if (S.busy) $("#statusbar-text").textContent = text;
}

/* ── индикатор фона (H2): перебор без окна / TgWsProxy ────────────────
   Busy-операции уже видны в statusbar-text, здесь — то, чего иначе не
   видно: чип показывает невидимую фоновую активность, без фона скрыт. */
function updateBgChip() {
  const chip = $("#bg-chip");
  let label = null;
  if (S.selectOutside) label = S.selectOutside;
  else if (S.tg && S.tg.running) label = t("ui.bg.tg");
  if (!label) {
    chip.classList.add("hidden");
    return;
  }
  $("#bg-chip-text").textContent = label;
  chip.classList.remove("hidden");
}

let _outsideTimer = null;

function stopOutsideSelect() {
  if (_outsideTimer) {
    clearInterval(_outsideTimer);
    _outsideTimer = null;
  }
  S.selectOutside = null;
  $("#btn-select-cancel").disabled = true;
  updateBgChip();
}

async function pollOutsideSelect() {
  try {
    const res = await api().select_progress_now();
    if (!res || !res.ok) {
      stopOutsideSelect();
      return;
    }
    const p = res.progress;
    if (p) {
      renderSelectProgress(p);
      S.selectOutside =
        t("ui.bg.select_outside", { done: p.done || 0, total: p.total || 0 });
    }
    if (!res.active) {
      stopOutsideSelect();
      const best = p && p.best ? labelOf(p.best) : t("msg.select.none");
      toast(t("msg.select.finished_outside", { best: best }), "ok");
      await refreshState();
    }
    updateBgChip();
  } catch (e) {
    // сбой опроса не должен рвать таймер - пробуем на следующем тике
  }
}

function startOutsideSelect() {
  if (_outsideTimer) return;
  S.selectOutside = t("ui.bg.select_outside", { done: 0, total: 0 });
  $("#btn-select-cancel").disabled = false;
  $("#select-best").classList.add("hidden");
  updateBgChip();
  pollOutsideSelect();
  _outsideTimer = setInterval(pollOutsideSelect, 2500);
}

/* Средний отклик по целим целям строки - как avg_ms в core/autoselect. */
function rowMs(r) {
  const vals = (r.targets || []).filter((t) => t.ok)
    .map((t) => Number(t.ms) || 0);
  return vals.length
    ? Math.round((vals.reduce((a, b) => a + b, 0) / vals.length) * 10) / 10
    : 0;
}

/* Таблица сортируется как pick_best в ядре: больше ответивших целей,
   затем быстрее средний отклик, затем имя - «первая подошедшая» не должна
   выглядеть рекомендацией. */
function sortSelectRows(rows) {
  return rows.slice().sort((a, b) => {
    const ca = Number(a.count) || 0, cb = Number(b.count) || 0;
    if (ca !== cb) return cb - ca;
    const ma = rowMs(a) || 1e9, mb = rowMs(b) || 1e9;
    if (ma !== mb) return ma - mb;
    if (String(a.name) < String(b.name)) return -1;
    return String(a.name) > String(b.name) ? 1 : 0;
  });
}

/* Общий рендер таблицы перебора: сортировка + подсветка лучшей строки. */
function renderSelectRows(list, bestName) {
  const rows = sortSelectRows(list || []);
  rows.forEach((r) => { r.best = !!bestName && r.name === bestName; });
  const html = rows.map(rowHtml).join("");
  if (html) $("#select-table tbody").innerHTML = html;
}

function rowHtml(r) {
  const cell = (v) => v ? `<span class="ok">+</span>` : `<span class="err">−</span>`;
  const targets = {};
  (r.targets || []).forEach((t) => {
    if (!t.ok) targets[t.group] = false;
    else if (targets[t.group] === undefined) targets[t.group] = true;
  });
  const stateCls = r.state === "full" ? "ok" : (r.state === "partial" ? "warn" : "err");
  return `<tr class="${r.best ? "best-row" : ""}">
    <td class="mono">${escapeHtml(labelOf(r.name))}</td>
    <td class="${stateCls}">${escapeHtml(r.state || "")}</td>
    <td class="mono">${r.count}/${r.total}</td>
    <td class="mono">${rowMs(r) || "—"}</td>
    <td>${cell(targets.discord)}</td><td>${cell(targets.youtube)}</td>
    <td>${cell(targets.ea)}</td><td>${cell(targets.ubisoft)}</td></tr>`;
}

async function runSelect(failedOnly) {
  if (S.busy) return;
  const title = failedOnly ? t("ui.select.repeat") : t("ui.select.title");
  const msg = failedOnly ? t("msg.select.failed_confirm") : t("msg.select.confirm");
  const ok = await confirmBox(title, msg);
  if (!ok) return;

  setBusy(true, t("msg.select.running"));
  $("#btn-select-cancel").disabled = false;
  $("#btn-select-failed").disabled = true;
  $("#select-best").classList.add("hidden");
  try {
    const res = failedOnly ? await api().select_run(null, true)
      : await api().select_run();
    if (!res || !res.ok) {
      toast(t("err.select_prefix") +
            ((res && res.error) || t("msg.cant_start")), "err");
    } else {
      renderSelectRows(res.results, res.best);
      $("#select-bar").style.width = "100%";
      const best = res.best ? labelOf(res.best) : t("msg.select.none");
      $("#select-best").classList.remove("hidden");
      $("#select-best").textContent =
        t("msg.select.recommended", { best: best }) +
        (res.early ? "" : t("msg.select.tried",
                            { done: res.done || 0, total: res.total || 0 }));
      // рекомендация должна применяться, а не только отображаться
      S.lastSelectBest = res.best || null;
      if (res.best) {
        $("#btn-take-best").classList.remove("hidden");
        $("#btn-take-best").textContent = t("msg.select.take_best", { best: best });
      }
      toast(t("msg.select.best", { best: best }), "ok");
      S.lastSelect = res;
      // повтор имеет смысл только при проваленных строках
      const failed = (res.results || []).filter((r) => r.state !== "full");
      $("#btn-select-failed").disabled = failed.length === 0;
    }
  } catch (e) {
    toast(t("err.select_error") + e, "err");
  } finally {
    setBusy(false, t("msg.ready"));
    $("#btn-select-cancel").disabled = true;
    await refreshState();
  }
}

function labelOf(file) {
  // general (ALT11).bat / general (ALT11) -> ALT11; general.bat -> general;
  // preset1_example.cmd -> preset1_example (win-bundle)
  const name = String(file || "");
  if (!name) return "";
  const m = name.match(/^general\s*\(([^)]+)\)/i);
  if (m) return m[1];
  return name.replace(/\.(bat|cmd)$/i, "") || "general";
}

/* Возраст подбора человеческим языком - для пометки «подобран давно». */
function fmtAge(sec) {
  const s = Math.max(0, Math.round(Number(sec) || 0));
  if (s < 90) return t("fmt.seconds", { s: s });
  if (s < 5400) return t("fmt.minutes", { m: Math.round(s / 60) });
  if (s < 129600) return t("fmt.hours", { h: Math.round(s / 3600) });
  return t("fmt.days", { d: Math.round(s / 86400) });
}

/* ── журнал ──────────────────────────────────────────────────── */
function appendLog(entry) {
  // entry: строка формата "YYYY-MM-DD HH:MM:SS [level] text"
  const m = entry.match(/^\S+ \S+ \[(\w+)\] ([\s\S]*)$/);
  const level = m ? m[1] : "info";
  const text = m ? m[2] : entry;
  S.logs.push({ level, text, raw: entry });
  if (S.logs.length > 3000) S.logs.shift();
  renderLog();
}

function renderLog() {
  const view = $("#log-view");
  const f = S.logFilter;
  const lines = S.logs.filter((l) => f === "all" || l.level === f);
  view.innerHTML = lines.map((l) => {
    const raw = l.raw || l.text;
    const m = raw.match(/^(\S+ \S+) \[(\w+)\] ([\s\S]*)$/);
    if (!m) return `<span class="log-line lvl-old">${escapeHtml(raw)}</span>`;
    return `<span class="log-line"><span class="ts">${escapeHtml(m[1])}</span> ` +
      `<span class="lvl-${m[2]}">[${m[2]}]</span> ${escapeHtml(m[3])}</span>`;
  }).join("");
  view.scrollTop = view.scrollHeight;
  const last = lines[lines.length - 1];
  if (last) $("#statusbar-last").textContent = last.raw || last.text;
}

/* ── установка релиза ────────────────────────────────────────── */
async function installRelease() {
  if (S.busy) return;
  const ok = await confirmBox(t("msg.install.last"),
    t("msg.install.confirm"));
  if (!ok) return;
  setBusy(true, t("msg.install.running"));
  try {
    const res = await api().install_release();
    if (res && res.ok) {
      toast(t("msg.install.done") + (res.tag || ""), "ok");
      // замыкаем цикл: релиз даёт только папку, службу создаёт пресет.
      // Пресеты и стратегии перечитываются под НОВУЮ папку - у неё может
      // быть другой layout, и стратегия дефолта тоже другая
      await refreshPresets();
      await refreshStrategies();
      if (res.needs_preset) {
        if (res.active_preset) {
          await createService(res.active_preset);
        } else {
          toast(t("msg.install.need_preset"), "");
        }
      }
      await offerStale(res.stale);
    } else {
      toast(t("err.error_prefix") +
            ((res && res.error) || t("msg.unknown")), "err");
    }
  } catch (e) {
    toast(t("err.error_prefix") + e, "err");
  } finally {
    setBusy(false, t("msg.ready"));
    await refreshState();
    await refreshVersions();
    await refreshStrategies();
    await refreshPresets();
  }
}

async function pickDir() {
  try {
    const res = await api().pick_dir();
    if (res && res.ok) toast(t("msg.dir_prefix") + res.path, "ok");
    if (res && res.error) toast(res.error, "err");
  } catch (e) {
    toast(t("err.error_prefix") + e, "err");
  }
  // папка сменилась - список стратегий и дефолты пресетов берутся из неё
  await refreshState();
  await refreshStrategies();
  await refreshPresets();
}

/* ── helpers ─────────────────────────────────────────────────── */
function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/** Подпись сборки в статус-баре: тег релиза/беты или «unreleased». */
function renderVersion(v) {
  S.version = v || null;
  const el = $("#app-version");
  if (!v) {
    el.textContent = "";
    el.classList.remove("beta");
    return;
  }
  const label = v.label || "unreleased";
  el.textContent = v.beta ? t("ui.version.beta_suffix", { label: label })
                          : label;
  el.classList.toggle("beta", !!v.beta);
  el.title = v.built_from_tag
    ? t("ui.version.built_from_tag", { label: label, version: v.version })
    : t("ui.version.not_from_tag", { version: v.version });
}

/* ── инициализация ───────────────────────────────────────────── */
document.addEventListener("DOMContentLoaded", () => {
  // вкладки
  document.querySelectorAll(".tab").forEach((t) =>
    t.onclick = () => switchTab(t.dataset.tab));
  document.querySelectorAll("[data-goto]").forEach((b) =>
    b.onclick = () => switchTab(b.dataset.goto));

  // кнопки
  $("#btn-refresh").onclick = refreshState;
  // язык: сохранить и перечитать окно (каталог вшит в бандл)
  $("#lang-select").onchange = async (e) => {
    const lang = e.target.value;
    try {
      const res = await api().set_lang(lang);
      if (!res || !res.ok) {
        toast(t("err.lang_prefix") + ((res && res.error) || t("msg.cant")),
              "err");
        return;
      }
      // Без перезагрузки страницы: навигация в WebView2 зависает
      // (диагностика R1 — навигация стартует и страница больше не
      // приходит никогда). Статику переводит applyStaticLang,
      // view-слой перерисовывают существующие функции - все они читают
      // t()/tx() в момент отрисовки.
      I18N.lang = lang;
      applyStaticLang(lang);
      await rerenderAll();
      toast(t("msg.lang_switched"), "ok");
    } catch (err) {
      toast(t("err.lang_prefix") + err, "err");
    }
  };
  $("#btn-cancel-op").onclick = cancelOperation;
  $("#btn-pick-dir").onclick = pickDir;
  $("#btn-install").onclick = installRelease;
  $("#btn-quick-probe").onclick = () => { switchTab("diagnostics"); runProbes(); };
  $("#btn-probe").onclick = runProbes;
  $("#btn-diagnose").onclick = runDiagnose;
  $("#btn-kill-orphan").onclick = async () => {
    const okBox = await confirmBox(t("ui.orphan.kill_confirm"),
                                   t("ui.orphan.kill_body"));
    if (!okBox) return;
    setBusy(true, t("ui.orphan.killing"));
    try {
      const res = await api().orphan_cleanup();
      if (res && res.ok) toast(t("ui.orphan.killed"), "ok");
      else toast(t("err.error_prefix") +
                 ((res && res.error) || t("msg.cant")), "err");
    } catch (e) {
      toast(t("err.error_prefix") + e, "err");
    } finally {
      setBusy(false, t("msg.ready"));
      await refreshState();
      await runDiagnose();   // вердикт пересчитать: сирота должна уйти
    }
  };
  $("#btn-history-refresh").onclick = refreshHistory;
  $("#btn-pg-add").onclick = addProbeTarget;
  $("#btn-pg-remove").onclick = removeProbeGroup;
  $("#btn-ab").onclick = runAb;
  $("#btn-select").onclick = () => runSelect(false);
  $("#btn-select-failed").onclick = () => runSelect(true);
  $("#btn-select-cancel").onclick = () => api().select_cancel();
  $("#btn-take-best").onclick = takeBestStrategy;
  // стратегии: выбор, применение и запоминание без перезапуска службы
  $("#btn-apply-strategy").onclick = applyChosenStrategy;
  $("#btn-save-strategy").onclick = saveChosenStrategy;
  $("#btn-try-strategy").onclick = tryChosenStrategy;
  $("#strategy-select").onchange = (e) => {
    e.target._userPicked = true;   // не перетирать выбор state-событиями
    updateStrategyButtons();
  };
  $("#strategy-preset").onchange = updateStrategyButtons;
  // авто-режим при запуске и трей
  $("#auto-strategy").onchange = toggleAutoMode;
  $("#youtube-ws-select").onchange = changeYoutubeWs;
  $("#tray-enabled").onchange = (e) => setTray(e.target.checked);
  $("#btn-hide-window").onclick = hideWindow;
  $("#btn-selfupdate").onclick = runSelfUpdate;
  // перенос связки «пресет + стратегия + списки»
  $("#btn-export-preset").onclick = exportCurrentPreset;
  $("#btn-import-preset").onclick = importPresetBundle;
  $("#btn-import-file").onclick = importPresetFile;
  $("#pe-cancel").onclick = closePresetEditor;
  $("#pe-save").onclick = savePresetEditor;
  // скачивание версий
  $("#btn-list-releases").onclick = listReleases;
  $("#release-repo").onchange = () => renderReleaseTable(currentRepo());
  // версии zapret
  $("#btn-switch-version").onclick = switchVersion;
  $("#btn-rollback").onclick = rollbackVersion;
  $("#btn-remove-version").onclick = removeVersion;
  $("#btn-check-update").onclick = checkUpdate;
  $("#btn-check-install").onclick = checkInstall;
  $("#version-select").onchange = () => {
    // кнопки зависят от выбора: переключить/удалить - только неактивную
    const sel = $("#version-select");
    const act = S.versions && S.versions.active;
    const chosen = sel.value;
    $("#btn-switch-version").classList.toggle(
      "hidden", !chosen || chosen === act);
    $("#btn-remove-version").classList.toggle(
      "hidden", !chosen || chosen === act);
    // список стратегий зависит от установки: у другой версии - свои
    refreshStrategies();
  };
  $("#log-filter").onchange = (e) => { S.logFilter = e.target.value; renderLog(); };
  $("#btn-log-copy").onclick = async () => {
    const text = S.logs.map((l) => l.raw || l.text).join("\n");
    try { await navigator.clipboard.writeText(text); toast(t("msg.copied"), "ok"); }
    catch { toast(t("msg.copy_failed"), "err"); }
  };
  $("#btn-log-open").onclick = () => api().open_log();

  // подписки на события Python
  window.diaspas.on("log", (line) => appendLog(line));
  window.diaspas.on("state", (st) => renderState(st));
  window.diaspas.on("probes", (rep) => renderProbes(rep));
  window.diaspas.on("select_progress", (p) => renderSelectProgress(p));
  window.diaspas.on("busy", (b) => setBusy(!!b.busy, b.label));
  window.diaspas.on("toast", (t) => toast(t.text, t.kind));
  // трей просит подтвердить закрытие: авто/перебор ещё работают
  window.diaspas.on("close_confirm", async () => {
    const action = await closeConfirmBox(t("ui.close.title"),
                                         t("ui.close.body"));
    try {
      await api().close_answer(action);
    } catch (e) {
      toast(t("err.error_prefix") + e, "err");
    }
  });
  // трей просит конкретную вкладку («Журнал») - окно может быть скрыто
  window.diaspas.on("tab", (t) => { if (t && t.tab) switchTab(t.tab); });

  // pywebview сообщает о готовности
  window.addEventListener("pywebviewready", init, { once: true });
  // если событие уже прошло (скрипт в конце body)
  if (window.pywebview) setTimeout(init, 0);
});

let _inited = false;
async function init() {
  if (_inited) return;
  _inited = true;
  try {
    // доказательство живости моста: Python получит вызов и запишет в журнал
    const hello = await api().hello();
    // язык - до первой отрисовки: статический текст окна переводится прогоном
    const lang = (hello && hello.lang) || "ru";
    I18N.lang = lang;
    applyStaticLang(lang);
    $("#lang-select").value = lang;
    renderVersion(await api().version());
    // хвост журнала прошлого запуска + текущие строки
    const lines = await api().log_tail(400);
    (lines || []).forEach(appendLog);
    renderPresets(await api().presets());
    await refreshState();
    await refreshVersions();
    await refreshStrategies();
    await refreshHistory();
    await refreshUserGroups();
    $("#statusbar-text").textContent = "готов";
    await warmupPrivileges();
    // Перебор уже идёт без окна (задача DiaspasSelector запущена ранее):
    // показываем прогресс и НЕ даём авто-старту запустить второй цикл
    // (autoselect перед новым стартом гасит чужую задачу).
    let outsideSelect = false;
    try {
      const act = await api().select_active();
      outsideSelect = !!(act && act.active);
    } catch (e) {
      // недоступность опроса не должна блокировать запуск
    }
    if (outsideSelect) {
      startOutsideSelect();
    } else if (S.state && S.state.strategy_mode === "auto"
               && S.state.running && !S.autoStarted) {
      // Авто-режим при старте: проверка доступности и, если есть сбои,
      // подбор + применение лучшей стратегии. Один раз на сессию.
      S.autoStarted = true;
      setTimeout(() => {
        runAuto("авто: проверяю доступность при запуске…");
      }, 400);
    }
    // список источников/версий - авто-загрузка, чтобы select «источник» не
    // был пустым до кликов; с задержкой, чтобы не занять busy-флаг раньше
    // авто-режима (кэш/сеть с офлайн-фолбэком на стороне API)
    setTimeout(() => { listReleases(); }, 1500);
  } catch (e) {
    toast("Ошибка инициализации: " + e, "err");
  }
}

/* ── TgWsProxy: вкладка Telegram ─────────────────────────────────────
 * Карточка читает state.tg (событие state приходит каждые 5 с) и зовёт
 * api().tg_*; мутации проходят через oplock на стороне Python. */
(() => {
  const $ = (s) => document.querySelector(s);
  const api = () => window.pywebview.api;
  let T = null;

  function renderTg(tg) {
    if (!tg) return;
    T = tg;
    S.tg = tg;               // состояние для чипа статус-бара (H2)
    const dot = $("#tg-dot");
    if (!tg.installed) {
      dot.className = "big-dot unknown";
      $("#tg-headline").textContent = "не установлено";
      $("#tg-sub").textContent = "официальный релиз с проверкой sha256";
    } else if (tg.running) {
      dot.className = tg.listening === false ? "big-dot warn" : "big-dot ok";
      $("#tg-headline").textContent =
        tg.listening === false ? "запущен, но порт молчит" : "работает";
      $("#tg-sub").textContent = tg.host + ":" + tg.port +
        (tg.listening === false ? "" : " принимает соединения");
    } else {
      dot.className = "big-dot warn";
      $("#tg-headline").textContent = "установлено, не запущено";
      $("#tg-sub").textContent = tg.host + ":" + tg.port;
    }
    $("#tg-tag").textContent = tg.tag || "—";
    $("#tg-addr").textContent = tg.host + ":" + tg.port +
      (tg.link ? " · ссылка готова" : " · секрета нет");
    // подключение: клиенты на порту (событие state каждые 5 с)
    $("#tg-conn").textContent = !tg.installed ? "—"
      : (tg.connected ? `да · клиентов ${tg.clients}` : "нет клиентов");
    $("#tg-auto").textContent = tg.autostart ? "вкл" : "выкл";
    $("#tg-zlist").textContent = tg.zapret_list ? "добавлены" : "не добавлены";
    $("#tg-btn-autostart").textContent =
      "Автозапуск: " + (tg.autostart ? "вкл" : "выкл");
    $("#tg-btn-zapret").textContent =
      "Telegram-домены: " + (tg.zapret_list ? "вкл" : "выкл");
    $("#tg-btn-start").disabled = !tg.installed || tg.running;
    $("#tg-btn-stop").disabled = !tg.running;
    $("#tg-btn-link").disabled = !tg.link;
    $("#tg-status").textContent = tg.installed
      ? (tg.running ? "онлайн" : "офлайн") : "";
    const notes = [];
    if (tg.foreign && tg.foreign.length) {
      notes.push("чужая копия процесса: " + tg.foreign.join(", "));
    }
    if (!tg.config_found) {
      notes.push("конфиг не найден — запустите прокси один раз");
    }
    $("#tg-note").textContent = notes.join(" · ");
    updateBgChip();           // TgWsProxy запущен/остановлен - чип актуален
  }

  async function tgCall(name, ...args) {
    try {
      const res = await api()[name](...args);
      if (!res || !res.ok) {
        toast("TgWsProxy: " + ((res && res.error) || "не удалось"), "err");
      }
      return res;
    } catch (e) {
      toast("TgWsProxy: " + e, "err");
      return null;
    }
  }
  async function tgRefresh() {
    const res = await tgCall("tg_state");
    if (res && res.tg) renderTg(res.tg);
  }

  $("#tg-btn-install").onclick = async () => {
    setBusy(true, "устанавливаю TgWsProxy…");
    try {
      const res = await tgCall("tg_install");
      if (res && res.ok) {
        toast("TgWsProxy " + (res.updated ? "обновлён" : "установлен") +
              ": " + res.tag, "ok");
      }
      await tgRefresh();
    } finally {
      setBusy(false, "готов");
      await refreshState();
    }
  };
  $("#tg-btn-check").onclick = async () => {
    const res = await tgCall("tg_check_update");
    if (res && res.ok) {
      if (res.update_available) {
        toast("Доступна версия " + res.latest +
              " (стоит " + (res.current || "нет") + ")");
      } else {
        toast("Установлена последняя версия (" +
              (res.current || "?") + ")", "ok");
      }
    }
  };
  $("#tg-btn-start").onclick = async () => {
    await tgCall("tg_start");
    await tgRefresh();
  };
  $("#tg-btn-stop").onclick = async () => {
    await tgCall("tg_stop");
    await tgRefresh();
  };
  $("#tg-btn-link").onclick = async () => {
    const res = await tgCall("tg_link");
    if (!res || !res.ok) return;
    try {
      await navigator.clipboard.writeText(res.link);
      toast("Ссылка скопирована — вставьте в «Избранное» Telegram", "ok");
    } catch {
      window.prompt("Скопируйте ссылку:", res.link);
    }
  };
  $("#tg-btn-dir").onclick = () => tgCall("tg_open_dir");
  $("#tg-btn-connect").onclick = async () => {
    const res = await tgCall("tg_connect");
    if (res && res.ok) {
      toast(res.running
        ? "Диалог подключения открыт — подтвердите в Telegram"
        : "Диалог открыт, но прокси не запущен — сначала «Запустить»",
        res.running ? "ok" : "");
    }
  };
  $("#tg-btn-check-conn").onclick = async () => {
    const res = await tgCall("tg_check_conn");
    if (res && res.ok) {
      if (res.connected) {
        toast(`Подключено: клиентов ${res.clients}` +
              (res.telegram ? " (Telegram)" : ""), "ok");
      } else {
        toast("Клиентов нет — Telegram не подключён к прокси", "err");
      }
      await tgRefresh();
    }
  };
  $("#tg-btn-autostart").onclick = async () => {
    const res = await tgCall("tg_autostart", !(T && T.autostart));
    if (res && res.ok) await tgRefresh();
  };
  $("#tg-btn-dc").onclick = async () => {
    const res = await tgCall("tg_fix_dc");
    if (res && res.ok) {
      toast(res.changed ? "dc_ip исправлен (оставлен DC 4)"
                        : "dc_ip уже в норме", "ok");
    }
    await tgRefresh();
  };
  $("#tg-btn-zapret").onclick = async () => {
    setBusy(true, "обновляю список zapret…");
    try {
      await tgCall("tg_zapret_list", !(T && T.zapret_list));
      await tgRefresh();
    } finally {
      setBusy(false, "готов");
      await refreshState();
    }
  };

  window.diaspas.on("state", (st) => {
    if (st && st.tg) renderTg(st.tg);
  });
  tgRefresh();
})();

async function warmupPrivileges() {
  // Единственный UAC за весь срок: задача планировщика регистрируется
  // при старте, а не посреди операции - иначе окно Windows легко
  // не заметить за окном Diaspas, и «ничего не произошло».
  const info = await api().prepare_privileges();
  if (!info || info.have_task) return;
  const ok = await confirmBox(info.title || "Права администратора",
                              info.body || "Подтвердить?");
  if (!ok) {
    toast(info.declined || "Отклонено: UAC потребуется при операциях", "err");
    return;
  }
  setBusy(true, "регистрирую служебную задачу…");
  try {
    const res = await api().register_task_now();
    if (res && res.registered) {
      toast("Готово: дальше операции без запросов прав", "ok");
    } else {
      toast("Не подтверждено: операции будут спрашивать права", "err");
    }
  } finally {
    setBusy(false, "готов");
    await refreshState();
  }
}
