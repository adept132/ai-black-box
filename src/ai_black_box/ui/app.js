"use strict";
const messages = /*EN*/;
const root = document.documentElement;
const requested = new URLSearchParams(location.search).get("lang");
const language = !root.hasAttribute("data-site") && ["en", "ru"].includes(requested)
  ? requested : root.lang;
root.lang = language;

// Translate only trusted UI strings, before adding any report data to the DOM.
function tr(source) {
  if (language === "ru") return source;
  const key = source.trim();
  if (!Object.hasOwn(messages, key)) return source;
  return source.replace(key, () => messages[key]);
}
if (D.demo)
  document.querySelector("footer").textContent = "Демо · Использованы только синтетические данные.";
if (language === "en") {
  document.title = tr(document.title);
  const nodes = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (nodes.nextNode()) {
    const node = nodes.currentNode;
    if (node.parentNode.tagName !== "SCRIPT") node.data = tr(node.data);
  }
  for (const el of document.querySelectorAll("[aria-label]"))
    el.setAttribute("aria-label", tr(el.getAttribute("aria-label")));
}
const changeLanguage = document.getElementById("language");
const nextLanguage = language === "ru" ? "en" : "ru";
changeLanguage.textContent = nextLanguage.toUpperCase();
changeLanguage.setAttribute("aria-label", nextLanguage === "en" ? "EN — English" : "RU — Русский");
changeLanguage.hreflang = changeLanguage.lang = nextLanguage;
changeLanguage.title = tr("Для каждого языка свой набор фильтров");
if (!root.hasAttribute("data-site")) changeLanguage.href = "?lang=" + nextLanguage;

const $ = (id) => document.getElementById(id),
  fmt = new Intl.NumberFormat(language),
  n = (x) => (x == null ? "—" : fmt.format(x)),
  pct = (a, b) =>
    b ? ((100 * a) / b).toFixed(1).replace(".", language === "ru" ? "," : ".") + "%" : "—",
  sum = (v, k = "uncached") => v.reduce((a, x) => a + x[k], 0),
  med = (a) => {
    if (!a.length) return null;
    a.sort((a, b) => a - b);
    return (
      (a[Math.floor(a.length / 2)] + a[Math.floor((a.length - 1) / 2)]) / 2
    );
  };
const df = new Intl.DateTimeFormat("sv-SE", {
    timeZone: D.timezone,
    dateStyle: "short",
    timeStyle: "medium",
  }),
  date = (t) => df.format(t).slice(0, 10),
  shift = (d, i) =>
    new Date(Date.parse(d) + 86400000 * i).toISOString().slice(0, 10);
// Keep one shape for decoded calls and drop transport arrays once decoded.
const queueIndex = Symbol("queueIndex");
const shape = Object.fromEntries(["action", "pair", ...D.columns, "day", "role", queueIndex].map(k => [k, null]));
const logs = {}, days = new Map(), all = D.calls;
const dayBucket = D.timezone === "UTC" ? 86400000 : 60000;
const roles = [tr("Основной"), tr("Субагент")];
const choices = Object.fromEntries(
  ["project_alias", "group_alias", "model", "role", "class", "flags"].map(k => [k,new Set()]),
);
// A fixed layout avoids millions of dynamic property assignments on the
// common path. Fall back to the supplied schema for any other column order.
const layout = "project_alias project_source log_alias group_alias call_index task_alias timestamp_ms model input cached uncached output reasoning gap_ms new_turn compacted tool_chars has_image child class flags pause_bin low";
const commonLayout = D.columns.join(" ") === layout;
function decodeCall(a, row) {
  const dict = D.dictionaries;
  const pair = D.pair_keys?.[D.pair_codes[row]];
  const action = D.actions[a[D.columns.length]];
  if (commonLayout) return {
    action, pair,
    project_alias: dict[0][a[0]], project_source: dict[1][a[1]],
    log_alias: dict[2][a[2]], group_alias: dict[3][a[3]],
    call_index: a[4], task_alias: a[5], timestamp_ms: a[6],
    model: dict[7][a[7]], input: a[8], cached: a[9], uncached: a[10],
    output: a[11], reasoning: a[12], gap_ms: a[13],
    new_turn: dict[14][a[14]], compacted: dict[15][a[15]],
    tool_chars: a[16], has_image: dict[17][a[17]], child: dict[18][a[18]],
    class: dict[19][a[19]], flags: a[20], pause_bin: dict[21][a[21]],
    low: dict[22][a[22]], day:null, role:null, [queueIndex]:row
  };
  const x = { ...shape, action, pair, [queueIndex]:row };
  for (let i = 0; i < D.columns.length; i++) {
    x[D.columns[i]] = dict[i] === null ? a[i] : dict[i][a[i]];
  }
  return x;
}
for (let row = 0; row < all.length; row++) {
  const x = decodeCall(all[row],row);
  (logs[x.log_alias] ??= []).push(x);
  const bucket = Math.floor(x.timestamp_ms / dayBucket);
  if (!days.has(bucket)) days.set(bucket, date(x.timestamp_ms));
  x.day = days.get(bucket);
  x.role = roles[Number(x.child)];
  choices.project_alias.add(x.project_alias);
  choices.group_alias.add(x.group_alias);
  choices.model.add(x.model);
  choices.role.add(x.role);
  choices.class.add(x.class);
  for (const flag of x.flags) choices.flags.add(flag);
  all[row] = x;
}
days.clear();
const [start, end] = D.period,
  first = date(start),
  last = date(end - 1),
  fullStart = date(start - 1) !== first ? first : shift(first, 1),
  fullEnd = date(end),
  names = {
    A: tr("После паузы"),
    B: tr("После сжатия"),
    C: tr("Другие пики"),
    D: tr("Остальные"),
  },
  labels = { quick_zero: tr("Быстрый промах"), large_tool: tr("Крупный вывод") };
let view = [],
  page = 0,
  peaks = [],
  current;
const tbl = (heads, rows) =>
  "<table><thead><tr>" +
  heads.map((x) => "<th>" + x + "</th>").join("") +
  "</tr></thead><tbody>" +
  rows
    .map((r) => "<tr>" + r.map((x) => "<td>" + x + "</td>").join("") + "</tr>")
    .join("") +
  "</tbody></table>";
$("scope").textContent =
  (D.demo
    ? tr("ДЕМО · Синтетические данные")
    : tr("Личный отчёт · ") +
      (Object.keys(D.project_names).length
        ? tr("содержит названия проектов")
        : tr("псевдонимы проектов")) +
      tr(" · точное время") +
      (D.experiments ? tr(" · история экспериментов включена") : "")) +
  tr("  /  Правила v") +
  D.rules_version;
$("period").textContent = first + " — " + last + " · " + D.timezone;
if (!D.demo) {
  const iso = (ms) => new Date(ms).toISOString();
  $("rangeArgs").value =
    "--from " + iso(start) + " --to " + iso(end) + " --tz " + D.timezone;
  $("repeat").hidden = false;
}
const coverage = D.coverage,
  partial = D.warnings.length > 0 && !D.archive_only,
  unavailable = partial && !all.length;
const coverageStatus = D.archive_only
  ? tr("Предупреждения только за пределами периода")
  : unavailable
    ? tr("Детализация недоступна")
    : partial
      ? tr("Неполные данные · По доступным вызовам")
      : tr("Диагностика покрытия");
$("health").textContent =
  tr("Прочитано файлов ") +
  coverage.files_read +
  tr(" из ") +
  coverage.files_seen +
  " · " +
  coverageStatus +
  (coverage.unsupported ? tr(" · схема без per-response usage") : "");
$("health").classList.toggle("warning", partial);
const diagnostics = $("coverage");
element(
  diagnostics,
  "p",
  tr("Охват всего снимка · ") +
    first +
    " — " +
    last +
    tr(". Фильтры его не меняют. Один файл со старой схемой учитывается один раз. Число пропущенных вызовов неизвестно."),
);
for (const [key, title] of [
  ["inside", tr("В периоде")],
  ["outside", tr("Только вне периода")],
  ["unknown", tr("Время не определено")],
]) {
  element(diagnostics, "h3", title);
  element(
    diagnostics,
    "div",
    tr("Файлов только с token_count · ") +
      n(coverage["unsupported_" + key]) +
      tr(" · Отклонённых записей расхода · ") +
      n(coverage["rejected_" + key]),
  );
}
element(
  diagnostics,
  "p",
  tr("Без надёжной даты · повреждённых строк ") +
    n(coverage.invalid_lines) +
    tr(", слишком длинных строк ") +
    n(coverage.oversize) +
    tr(", незавершённых концов файлов ") +
    n(coverage.incomplete_tail) +
    tr(". Для ошибок чтения и конфликтов влияние на период неизвестно."),
);
if (coverage.mixed_without_detail) {
  element(diagnostics, "p", tr("В части файлов за этот период есть только контрольные события token_count. В итог включены лишь вызовы с подробными данными. Число пропусков неизвестно."));
}
element(diagnostics, "h3", tr("Счётчики всего сканирования"));
element(
  diagnostics,
  "small",
  tr("Включают причины отклонения записей выше. Не складывайте эти показатели."),
);
const counters = {
  files_seen: tr("Найдено файлов"),
  files_read: tr("Прочитано файлов"),
  compressed: tr("Сжатых файлов"),
  mixed_without_detail: tr("Смешанных файлов без детализации за период"),
  unsupported: tr("Файлов без детализации"),
  unreadable: tr("Ошибок доступа"),
  broken_archive: tr("Повреждённых архивов"),
  invalid_lines: tr("Повреждённых строк"),
  oversize: tr("Слишком длинных строк"),
  incomplete_tail: tr("Незавершённых концов файлов"),
  records: tr("Записей расхода в периоде до проверки"),
  invalid_usage: tr("Записей с ошибками расхода или времени"),
  missing_fields: tr("Событий с недостающими данными"),
  unknown_owner: tr("Записей без владельца"),
  conflicts: tr("Конфликтов идентификаторов"),
  duplicate: tr("Дубликатов"),
  inherited: tr("Унаследованных записей"),
  unknown_events: tr("Неизвестных событий"),
  active_threads: tr("Активных потоков"),
  empty_threads: tr("Потоков без вызовов"),
  mixed_threads: tr("Потоков со сменой проекта"),
  project_unknown: tr("Вызовов без проекта"),
  cwd_overrides: tr("Уточнений проекта по каталогу хода"),
  orphans: tr("Потоков без найденного родителя"),
  cycles: tr("Циклов в связях потоков"),
  control_difference: tr("Расхождений с контрольной записью"),
  control_compaction_zero: tr("Из них нулевых после сжатия при неизменном итоге"),
  control_unexplained: tr("Прочих расхождений с контрольной записью"),
  out_of_order: tr("Нарушений порядка событий"),
};
const counts = element(diagnostics, "dl", "");
for (const [key, label] of Object.entries(counters)) {
  if (coverage[key] == null) continue;
  element(counts, "dt", label);
  element(counts, "dd", n(coverage[key]));
}
const actionNames = {
  handoff: tr("Передать контекст"),
  "split-work": tr("Разделить работу"),
  "trim-output": tr("Сократить вывод"),
  checkpoints: tr("Добавить контрольные точки"),
  "issue-draft": tr("Подготовить описание проблемы"),
};
const address = (x) =>
  tr("Проект ") +
  x.project_alias +
  tr(" · диалог ") +
  x.group_alias +
  tr(" · поток ") +
  x.log_alias +
  tr(" · вызов ") +
  x.call_index;
const options = {
  project_alias: tr("Проект"),
  group_alias: tr("Диалог"),
  model: tr("Модель"),
  role: tr("Роль"),
  class: tr("Класс"),
  flags: tr("Метка"),
};
$("filters").innerHTML =
  Object.entries(options)
    .map(
      ([k, title]) =>
        "<label>" +
        title +
        '<select id="f' +
        k +
        tr('"><option value="">Все</option>') +
        [...choices[k]]
          .sort()
          .map(
            (v) =>
              '<option value="' + v + '">' + (labels[v] || v) + "</option>",
          )
          .join("") +
        "</select></label>",
    )
    .join("") +
  [tr("С"), tr("По")]
    .map(
      (t, i) =>
        "<label>" +
        t +
        '<input type="date" id="d' +
        i +
        '" min="' +
        first +
        '" max="' +
        last +
        '"></label>',
    )
    .join("") +
  tr('<button type="button" id="reset">Сбросить</button>');
$("border").value = shift(fullEnd, -7);
const weekWarning = partial ? " " + tr("Покрытие снимка неполное. Показаны подтверждённые вызовы. Пропуски могут влиять на обе недели.") : "";
function compare(base) {
  const b = $("border").value;
  $("weekScope").textContent = "";
  const from = b && shift(b, -7), until = b && shift(b, 7);
  if (!b || from < fullStart || until > fullEnd) {
    $("weeks").textContent = tr("Нужны два полных окна по семь дней");
    return;
  }
  const applied = ["project_alias", "group_alias", "model", "role"].map((k) => {
    const field = $("f" + k);
    return options[k] + " · " + field.selectedOptions[0].textContent;
  });
  $("weekScope").textContent =
    from +
    " — " +
    shift(b, -1) +
    tr(" и ") +
    b +
    " — " +
    shift(b, 6) +
    ". " +
    applied.join(" / ") + weekWarning;
  const bins = [
    base.filter((x) => x.day >= from && x.day < b),
    base.filter((x) => x.day >= b && x.day < until),
  ];
  const keys = new Set(bins[0].map((x) => x.task_alias)),
    cross = new Set(
      bins[1].map((x) => x.task_alias).filter((t) => t && keys.has(t)),
    );
  let rates = [];
  const r = bins.map((v, i) => {
    let tasks = new Map();
    for (let x of v)
      if (x.task_alias && !cross.has(x.task_alias)) {
        if (!tasks.has(x.task_alias)) tasks.set(x.task_alias, []);
        tasks.get(x.task_alias).push(x);
      }
    let a = v.filter((x) => x.pause_bin >= 2),
      low = a.filter((x) => x.low).length;
    rates.push(a.length >= 10 ? low / a.length : null);
    return [
      i ? tr("После") : tr("До"),
      low + "/" + a.length,
      pct(low, a.length),
      n(med(a.map((x) => x.uncached))),
      a.length + "/" + v.filter((x) => x.new_turn).length,
      tasks.size,
      ...["uncached", "output"].map((k) =>
        n(med([...tasks.values()].map((v) => sum(v, k)))),
      ),
      partial && !v.length ? "—" : n(v.length),
      partial && !v.length ? "—" : n(sum(v, "uncached")),
    ];
  });
  $("weeks").innerHTML =
    tbl(
      [
        tr("Окно"),
        tr("Низкий кеш ≥30 мин"),
        tr("Доля"),
        tr("Медиана U"),
        tr("Из новых ходов"),
        tr("Задачи"),
        tr("U / задача"),
        tr("Выход / задача"),
        tr("Вызовы"),
        tr("Всего U"),
      ],
      r,
    ) +
    "<p>" +
    (rates.includes(null)
      ? tr("Мало данных · нужно по 10 наблюдений")
      : n(Number(((rates[1] - rates[0]) * 100).toFixed(1)) || 0) + tr(" п. п.")) +
    tr(" · Исключено общих задач ") +
    cross.size +
    tr(". Крайние задачи могут быть неполными. Вызовов без ключа задачи ") +
    bins.flat().filter((x) => !x.task_alias).length +
    ".</p>";
}
let savedPeriod = null;
const chart = $("chart");
function markDay(button) {
  const previous = chart.querySelector('[tabindex="0"]');
  if (previous && previous !== button) previous.tabIndex = -1;
  button.tabIndex = 0;
  $("activeDay").textContent = button.getAttribute("aria-label");
}
function drawDays(byDay, a, b) {
  const mx = Math.max(1, ...byDay.values()),
    rows = [];
  chart.replaceChildren();
  for (let d = a; d <= b && rows.length < 366; d = shift(d, 1)) {
    const value = byDay.get(d),
      partialDay = d < fullStart || d >= fullEnd;
    const day = d + (partialDay ? tr(" · неполные сутки") : "");
    const amount = value == null ? tr("Нет наблюдений") : n(value);
    rows.push([day, amount]);
    const button = element(chart, "button", "");
    button.tabIndex = -1;
    button.dataset.day = d;
    button.setAttribute(
      "aria-label",
      day + " · " + (value == null ? amount : tr("Вне кеша ") + amount),
    );
    if (value == null) button.setAttribute("aria-disabled", "true");
    const bar = element(button, "span", "");
    bar.style.height = Math.max(3, ((value || 0) * 80) / mx) + "%";
    const tick = element(button, "span", d.slice(-2) + (partialDay ? "*" : ""));
    tick.setAttribute("aria-hidden", "true");
  }
  const lastDay = chart.lastElementChild.dataset.day;
  $("range").textContent =
    a + " — " + lastDay + (lastDay < b ? tr(" · первые 366 дней") : "");
  $("dayRows").innerHTML = tbl([tr("Дата"), tr("Вне кеша")], rows);
  $("restoreDays").hidden = a !== b;
  const initial = chart.firstElementChild;
  markDay(initial);
  chart.scrollLeft = 0;
  $("dayRows").scrollTop = 0;
}
chart.addEventListener("focusin", (e) => markDay(e.target));
chart.onkeydown = (e) => {
  const button = e.target;
  const target = {
    ArrowRight: button.nextElementSibling,
    ArrowLeft: button.previousElementSibling,
    Home: chart.firstElementChild,
    End: chart.lastElementChild,
  };
  if (!Object.hasOwn(target, e.key)) return;
  e.preventDefault();
  target[e.key]?.focus();
};
chart.onclick = (e) => {
  const button = e.target.closest("button[data-day]");
  if (!button) return;
  markDay(button);
  if (button.getAttribute("aria-disabled") === "true") return;
  const day = button.dataset.day;
  if (chart.childElementCount === 1) return;
  savedPeriod = [$("d0").value, $("d1").value, day];
  $("d0").value = $("d1").value = day;
  draw();
  chart.firstElementChild.focus({ preventScroll: true });
};
$("restoreDays").onclick = () => {
  const [from, to, day] = savedPeriod || ["", "", $("d0").value];
  savedPeriod = null;
  $("d0").value = from;
  $("d1").value = to;
  draw();
  const previous = Array.from(chart.children).find(
    (el) => el.dataset.day === day,
  );
  (previous || chart.firstElementChild).focus();
};
const byU = (x, y) =>
  y.uncached - x.uncached || x.timestamp_ms - y.timestamp_ms;
let selectionMs = 0,
  weeklyKey,
  weeklyRows,
  renderedProject,
  renderedPage,
  renderedRows = [];

// Keep at most two selections, only in this tab. Sort operations copy the array.
const largeReport = all.length >= 50000;
const selections = new Map();
const selectionMasks = new WeakMap();
let selectionFacts;
let weeklyObserver;
function renderWeeks() {
  const weeks = $("weeks");
  if (weeks.dataset.filter !== weeklyKey) {
    compare(weeklyRows);
    weeks.dataset.filter = weeklyKey;
  }
}
if (largeReport && "IntersectionObserver" in window) {
  function revealWeeks() {
    if (!weeklyObserver) return;
    weeklyObserver.disconnect();
    weeklyObserver = null;
    renderWeeks();
  }
  $("weekly").addEventListener("focusin", revealWeeks, { once: true });
  weeklyObserver = new IntersectionObserver(entries => {
    if (entries.some(e => e.isIntersecting)) revealWeeks();
  }, {rootMargin:"300px"});
  weeklyObserver.observe($("weekly"));
}

// Calls are immutable within a report. Only these four filters affect the weekly comparison.
// For large tables, sort contiguous numeric keys instead of chasing object
// references for every comparison. The original index breaks exact ties.
function sortUncached(rows) {
  const size = rows.length;
  if (size < 50000) return rows.sort(byU);
  const keys = new Float64Array(size);
  for (let i = 0; i < size; i++) {
    const u = rows[i].uncached;
    if (!Number.isSafeInteger(u) || u < 0 || u > Math.floor(Number.MAX_SAFE_INTEGER / size))
      return rows.sort(byU);
    keys[i] = i - u * size;
  }
  keys.sort();
  const ordered = new Array(size);
  let start = 0;
  for (let i = 0; i < size; i++) {
    const row = rows[(keys[i] % size + size) % size];
    ordered[i] = row;
    if (i && ordered[i-1].uncached === row.uncached) continue;
    if (i - start > 1) sortTies(i);
    start = i;
  }
  if (size - start > 1) sortTies(size);
  function sortTies(end) {
    const ties = ordered.slice(start, end).sort(byU);
    for (let j = 0; j < ties.length; j++) ordered[start+j] = ties[j];
  }
  return ordered;
}

function selectRows(a, b) {
  const project = $("fproject_alias").value,
    group = $("fgroup_alias").value,
    model = $("fmodel").value,
    role = $("frole").value,
    kind = $("fclass").value,
    flag = $("fflags").value,
    order = $("sort").value;
  const key = JSON.stringify([project, group, model, role, all.length]);
  const startTime = performance.now();
  if (key !== weeklyKey) {
    weeklyRows = !project && !group && !model && !role ? all : all.filter(
      (x) =>
        (!project || x.project_alias === project) &&
        (!group || x.group_alias === group) &&
        (!model || x.model === model) &&
        (!role || x.role === role),
    );
    weeklyKey = key;
  }
  const selectionKey = JSON.stringify([key, kind, flag, a, b, order]);
  const previous = selections.get(selectionKey);
  if (previous) {
    selections.delete(selectionKey);
    selections.set(selectionKey, previous);
    view = previous.view;
    peaks = previous.peaks;
    selectionMs = performance.now() - startTime;
    return previous;
  }
  const classes = Object.fromEntries(
    Object.keys(names).map((k) => [k, { k, v: [], u: 0 }]),
  );
  const byDay = new Map(),
    groups = new Map(),
    pauses = Array.from({length:4}, () => ({values:[], low:0}));
  let u = 0,
    input = 0,
    cached = 0,
    output = 0;
  // A narrower selection preserves the stable ordering of the full table.
  // Retain masks only while the corresponding cached views are reachable.
  const sorted = largeReport && [...selections.values()].find(
    result => result.view.length === all.length && result.order === order,
  );
  const mask = sorted ? new Uint8Array(all.length) : null;
  view = [];
  let primary, firstSeen=Infinity, lastSeen=-Infinity, hasAdvice=false;
  for (const x of weeklyRows) {
    if (
      (kind && x.class !== kind) ||
      (flag && !x.flags.includes(flag)) ||
      x.day < a ||
      x.day > b
    )
      continue;
    firstSeen=Math.min(firstSeen,x.timestamp_ms);
    lastSeen=Math.max(lastSeen,x.timestamp_ms);
    if (x.action && x.project_alias!=="P00") hasAdvice=true;
    if (mask) mask[x[queueIndex]] = 1;
    else view.push(x);
    if (!primary || byU(x, primary) < 0) primary = x;
    u += x.uncached;
    input += x.input;
    cached += x.cached;
    output += x.output;
    classes[x.class].v.push(x);
    classes[x.class].u += x.uncached;
    if (x.pause_bin != null) {
      const pause = pauses[x.pause_bin];
      pause.values.push(x.uncached);
      if (x.low) pause.low++;
    }
    byDay.set(x.day, (byDay.get(x.day) || 0) + x.uncached);
    let stream = groups.get(x.log_alias);
    if (!stream) {
      stream = {rows:[], own:0, peaks:0, peakU:0};
      groups.set(x.log_alias, stream);
    }
    stream.rows.push(x);
    stream.own += x.uncached;
    if (x.class !== "D") {
      stream.peaks++;
      stream.peakU += x.uncached;
    }
  }
  if (sorted) {
    // Keep the sort order in a contiguous index for subsequent masks.
    const indices = sorted.indices;
    peaks = [];
    for (const i of indices) {
      if (!mask[i]) continue;
      const x = all[i];
      view.push(x);
      if (order === "uncached" && (x.class !== "D" || x.flags.length)) peaks.push(x);
    }
    // Peak navigation always uses uncached rank, even when the table does not.
    if (order !== "uncached") peaks = sorted.peaks.filter(x => mask[x[queueIndex]]);
    selectionMasks.set(view, mask);
  } else {
    const isPeak = x => x.class !== "D" || x.flags.length;
    if (order === "uncached") {
      view = sortUncached(view);
      peaks = view.filter(isPeak);
    } else {
      peaks = sortUncached(view.filter(isPeak));
      view.sort((x, y) => y[order] - x[order] || x.timestamp_ms - y.timestamp_ms);
    }
  }
  selectionMs = performance.now() - startTime;
  const result = {
    view, peaks, order,
    u,
    input,
    cached,
    output,
    primary,
    cats: Object.values(classes), firstSeen, lastSeen, hasAdvice,
    byDay,
    groups,
    pauses: pauses.map(({values, low}) => ({count:values.length, low, median:med(values)})),
  };
  if (largeReport) {
    if (view.length === all.length) {
      result.indices = new Uint32Array(view.length);
      for (let i=0; i<view.length; i++) result.indices[i] = view[i][queueIndex];
    }
    if (selections.size === 2) selections.delete(selections.keys().next().value);
    selections.set(selectionKey, result);
  }
  return result;
}

let updatePreset = () => {};
function draw() {
  updatePreset();
  const a = $("d0").value || first,
    b = $("d1").value || last;
  selectionFacts = selectRows(a, b);
  const { u, input, cached, output, primary, cats, byDay, groups, pauses } = selectionFacts;
  const dates = [$("d0"), $("d1")];
  const outside = dates.some((d) => !d.validity.valid);
  const reversed = !outside && a > b;
  const invalid = outside || reversed;
  const message = outside
    ? tr("Укажите даты в пределах снимка ") + first + " — " + last + "."
    : reversed
      ? tr("Дата начала позже даты окончания. Выберите более раннюю дату начала.")
      : "";
  $("dateError").textContent = message;
  for (const d of dates) {
    d.setAttribute("aria-describedby", "dateError");
    d.setAttribute("aria-invalid", String(reversed || !d.validity.valid));
  }
  $("repair").hidden = !invalid;
  $("swap").hidden = !reversed;
  $("csv").disabled = invalid || !view.length;
  const project = $("fproject_alias").value,
    group = $("fgroup_alias").value;
  const conflict =
    project &&
    group &&
    !projectList.find((p) => p.alias === project)?.groups.includes(group);
  $("conflict").hidden = !conflict;
  $("conflictText").textContent = conflict
    ? tr("Диалог ") + group + tr(" не относится к проекту ") + project + "."
    : "";
  $("selection").textContent =
    !invalid && all.length
      ? (a === b ? tr("Один день · ") + a : tr("Выборка · ") + a + " — " + b) +
        tr(" · Вызовов ") +
        n(view.length)
      : "";

  const empty = invalid || !view.length;
  refreshQueue();
  scenarioBase = empty ? null : u;
  scenarioCached = cached;
  calculateScenario();
  renderPriorities();
  const limits = Object.keys(options)
    .map((k) => $("f" + k))
    .filter((el) => el.value)
    .map(
      (el) =>
        options[el.id.slice(1)] + " · " + el.selectedOptions[0].textContent,
    );
  if ($("d0").value || $("d1").value) limits.unshift(a + " — " + b);
  $("activeScope").textContent =
    empty || !limits.length ? "" : tr("В выборке · ") + limits.join(" / ");
  $("filters").hidden = !all.length;
  $("jump").hidden = empty;
  for (const back of document.querySelectorAll(".backToSections")) back.hidden = empty;
  $("analysis").hidden = empty;
  $("cards").hidden = invalid || (!view.length && !!all.length);
  $("cards").innerHTML = [
    tr("Вызовы"),
    tr("Весь вход"),
    tr("Доля кеша"),
    tr("Вне кеша · U"),
    tr("Выход"),
  ]
    .map(
      (k, i) =>
        "<div>" +
        k +
        "<strong>" +
        (unavailable
          ? "—"
          : [n(view.length), n(input), pct(cached, input), n(u), n(output)][
              i
            ]) +
        "</strong></div>",
    )
    .join("");
  if (empty) {
    peaks = [];
    $("lead").textContent = invalid
      ? tr("Исправьте период в фильтрах.")
      : all.length
        ? tr("Нет совпадений по фильтрам. Измените условия или нажмите «Сбросить».")
        : unavailable
          ? tr("Детализация недоступна. ") +
            (coverage.unsupported_inside || coverage.unsupported_unknown || coverage.mixed_without_detail
              ? tr("Для token_count нельзя определить расход отдельных вызовов. Выберите журналы с token_usage_record.")
              : tr("Есть пропуски при чтении. Проверьте диагностику покрытия и повторите сканирование."))
          : tr("Нет событий с расходом в этом периоде. Попробуйте другой период сканирования.");
    view = [];
    refreshGrowth();
    return;
  }
  refreshGrowth();
  updateProject();
  $("classes").innerHTML = cats
    .map(
      ({ k, v, u: q }) =>
        '<div class="line"><span>' +
        k +
        " · " +
        names[k] +
        "</span><span>" +
        n(v.length) +
        " × · " +
        n(q) +
        " · " +
        pct(q, u) +
        '</span></div><div class="bar"><div style="width:' +
        (u ? (100 * q) / u : 0) +
        '%"></div></div>',
    )
    .join("");
  const top = cats
    .slice(0, 3)
    .filter((x) => x.v.length)
    .sort((a, b) => b.u - a.u)[0];
  const largest = (rows) =>
    rows.reduce((best, x) => (byU(x, best) < 0 ? x : best));

  $("previewCard").textContent =
    tr("посмотрите Markdown для максимума · ") +
    primary.log_alias +
    " / " +
    primary.call_index;
  $("previewCard").onclick = () => {
    openRow(primary);
    $("md").parentElement.open = true;
    $("md").focus();
  };
  const lead = $("lead");
  lead.replaceChildren();
  const peak = element(lead, "div", "", "line");
  const summary = element(peak, "span", "", "peakSummary");
  element(summary, "span", tr("Крупнейший вход вне кеша"));
  const amount = element(summary,"div","","peakAmount");
  element(amount, "b", n(primary.uncached));
  if (u > 0) element(amount,"span",pct(primary.uncached,u)+" "+tr("от U выборки"),"peakShare");
  element(summary, "span", address(primary), "peakLocation");
  element(summary,"small",signalLabel(primary),"peakSignal");
  const stream = groups.get(primary.log_alias).rows;
  if (stream.length > 1 && primary.uncached > 0) {
    const start = Math.max(0, Math.min(stream.indexOf(primary) - 17, stream.length - 35));
    const rows = stream.slice(start, start + 35);
    const trace = element(peak, "div", "", "trace");
    const plot = element(trace, "div", "", "plot");
    plot.setAttribute("aria-hidden", "true");
    for (const row of rows) {
      const bar = element(plot, "i", "");
      bar.style.height = (100 * row.uncached / primary.uncached) + "%";
      if (row === primary) bar.className = "peakBar";
    }
    element(trace, "span", primary.log_alias + tr(" · вход вне кеша у пика"));
    trace.setAttribute("role", "img");
    trace.setAttribute("aria-label", tr("Вход вне кеша в потоке ") + primary.log_alias +
      tr(" по порядку, вызовов на графике ") + rows.length +
      tr(". Максимум ") + n(primary.uncached) + tr(" в вызове ") + primary.call_index);
  }
  const inspect = element(peak, "button", tr("Соседи"));
  summary.id = "peakSummary";
  inspect.id = "inspect";
  inspect.setAttribute("aria-describedby", summary.id);
  inspect.setAttribute("aria-haspopup", "dialog");
  inspect.onclick = () => openRow(primary);
  if (primary.action) {
    const button = element(peak, "button", primary.action === "issue-draft" ? tr("Описать пик") : tr("Что сделать"));
    button.id = "center";
    button.onclick = () => {
      openRow(primary);
      $("action").tabIndex = -1;
      $("action").focus({ preventScroll: true });
      $("action").scrollIntoView({ block: "nearest" });
    };
  }
  const contribution = element(lead, "div", "", "line");
  if (top) {
    const label = element(
      contribution,
      "span",
      tr("Наибольшая сумма среди A–C · "),
    );
    element(label, "b", top.k + " · " + names[top.k]);
    label.append(
      tr(" · Эпизодов ") +
        n(top.v.length) +
        " · " +
        pct(top.u, u) +
        tr(" входа вне кеша"),
    );
    const inspectClass = element(
      contribution,
      "button",
      tr("Пик класса ") + top.k,
    );
    inspectClass.id = "inspectClass";
    inspectClass.setAttribute("aria-label",tr("Проверить пик класса ")+top.k);
    inspectClass.onclick = () => openRow(largest(top.v));
  } else {
    contribution.textContent = tr("Нет совпадений A–C по выбранным условиям");
  }
  if (selectionFacts.hasAdvice) {
    const route=element(contribution,"button",tr("Рекомендации"),"reviewRoute");
    route.id="reviewFirst";
    route.onclick=()=>{
      const section=$("priorities");
      section.open=true;
      section.querySelector("summary").focus();
      section.scrollIntoView({block:"start"});
    };
  }
  drawDays(byDay, a, b);
  delegationTree(groups);
  $("pauses").innerHTML = tbl(
    [tr("Минуты"), tr("Случаи"), tr("Доля"), tr("Медиана U")],
    ["< 5", "5 – 30", "30 – 60", "≥ 60"].map((k, i) => {
      const {low, count, median} = pauses[i];
      return [k, low + "/" + count, pct(low, count), n(median)];
    }),
  );
  if (!weeklyObserver) renderWeeks();
  page = 0;
  show();
}
function sortTable() {
  page = 0;
  let k = $("sort").value;
  view = view.slice().sort((a, b) => b[k] - a[k] || a.timestamp_ms - b.timestamp_ms);
  show();
}
function show() {
  const rows = view.slice(page * 100, page * 100 + 100);
  const changed =
    page !== renderedPage ||
    rows.length !== renderedRows.length ||
    rows.some((row, index) => row !== renderedRows[index]);
  $("count").textContent = tr("Вызовы · ") + n(view.length);
  if (changed) {
    renderedPage = page;
    renderedRows = rows;
    $("table").scrollTo(0, 0);
    $("table").innerHTML = tbl(
      [
        tr("Диалог"),
        tr("Время"),
        tr("Класс"),
        tr("Модель"),
        tr("Вход"),
        tr("Кеш"),
        tr("Вне кеша"),
        tr("Выход"),
        tr("Символы"),
        tr("Метки"),
      ],
      rows.map((x, i) => [
        '<button data-row="' +
          (page * 100 + i) +
          '">' +
          x.group_alias +
          " / " +
          x.log_alias +
          " #" +
          x.call_index +
          "</button>",
        df.format(x.timestamp_ms),
        x.class,
        x.model,
        n(x.input),
        n(x.cached),
        n(x.uncached),
        n(x.output),
        n(x.tool_chars),
        x.flags.map((f) => labels[f]).join(", "),
      ]),
    );
  }
  $("page").textContent =
    tr("Строки ") +
    n(page * 100 + 1) +
    "–" +
    n(Math.min(view.length, (page + 1) * 100)) +
    tr(" из ") +
    n(view.length);
  const pages = Math.ceil(view.length / 100);
  $("paging").hidden = pages <= 1;
  $("pageNumber").max = pages;
  $("pageNumber").value = page + 1;
  $("pageTotal").textContent = tr("из") + " " + n(pages);
  $("back").disabled = !page;
  $("next").disabled = (page + 1) * 100 >= view.length;
}
let initialCall;
function signalLabel(x) {
  return [names[x.class], ...x.flags.map(f => labels[f]), x.child ? tr("Субагент") : ""].filter(Boolean).join(" · ");
}
function alternative(x) {
  if (x.flags.includes("quick_zero")) return tr("Проверьте смену модели и начало нового хода. Причина промаха кеша неизвестна.");
  if (x.flags.includes("large_tool")) return tr("Большой вывод мог быть нужен для проверки. Сопоставьте его с изменением входа.");
  if (x.class === "A") return tr("После паузы могла начаться другая задача. Сверьте идентификаторы задач.");
  if (x.class === "B") return tr("После сжатия мог добавиться новый запрос. Проверьте соседние ходы.");
  if (x.child) return tr("Похожее чтение могло быть независимой проверкой.");
  return tr("Сверьте соседние вызовы. Пик может отражать объём самой задачи.");
}
function openRow(x) {
  current = x;
  let a = logs[x.log_alias],
    i = x.call_index - 1,
    v = a.slice(Math.max(0, i - 1), i + 2);
  const panel = $("panel");
  $("title").textContent = address(x);
  if (!panel.open) {
    initialCall = x;
    $("fullCalls").open = window.matchMedia("(min-width: 851px)").matches;
  }
  const fromButton = document.activeElement;
  // Keep the controls mounted so a second key press moves in the same direction.
  for (const [offset, id, label] of [
    [-1, "prevCall", tr("До")],
    [0, "selectedCall", tr("Выбрано")],
    [1, "nextCall", tr("После")],
  ]) {
    const y = a[i + offset];
    const cell = $(id);
    cell.replaceChildren();
    element(cell, "span", label);
    element(cell, "strong", n(y?.uncached));
    const outside = y && !view.includes(y);
    if (!y) element(cell, "small", tr("Нет вызова"));
    else if (outside) element(cell, "small", tr("Вне фильтра"));
    if (!offset) continue;
    cell.disabled = !y;
    cell.onclick = y ? () => openRow(y) : null;
    const direction = offset < 0 ? tr("Предыдущий вызов") : tr("Следующий вызов");
    cell.setAttribute(
      "aria-label",
      label + " · " + direction + (y
        ? " " + y.call_index + tr(" · Вне кеша ") + n(y.uncached) +
          (outside ? " · " + tr("Вне фильтра") : "")
        : " · " + tr("Нет вызова")),
    );
  }
  $("returnCall").hidden = x === initialCall;
  $("returnCall").onclick = () => openRow(initialCall);
  $("neighbors").scrollLeft = 0;
  $("neighbors").innerHTML = tbl(
    [
      tr("Сосед"),
      tr("Время"),
      tr("Пауза, с"),
      tr("Вход"),
      tr("Кеш"),
      "U",
      tr("Выход"),
      tr("Модель"),
      tr("Ход"),
      tr("Задача"),
      tr("Метки"),
    ],
    v.map((y) => [
      (y === x ? tr("Выбран") : y.call_index < i + 1 ? tr("До") : tr("После")) +
        (view.includes(y) ? "" : tr(" · скрыт")),
      df.format(y.timestamp_ms),
      y.gap_ms == null ? "—" : n(y.gap_ms / 1000),
      n(y.input),
      n(y.cached),
      n(y.uncached),
      n(y.output),
      y.model,
      y.new_turn == null ? "—" : y.new_turn ? tr("Новый") : tr("Тот же"),
      y.task_alias || "—",
      y.class + " " + y.flags.map((f) => labels[f]).join(", "),
    ]),
  );
  $("facts").innerHTML =
    tr("<p><b>Факт</b> · ") +
    names[x.class] +
    tr(". Вне кеша ") +
    n(x.uncached) +
    ". " +
    (i && x.pair==="eligible"
      ? tr("Изменение входа ") + n(x.input - a[i - 1].input) + ". "
      : tr("Рост не рассчитан") + " · " + (pairLabels[x.pair] || tr("Нет данных")) + ". ") +
    (a[i + 1] ? "" : tr("Следующего вызова в окне нет.")) +
    tr("</p><p><b>Что известно</b> · Журнал не объясняет решение сервера о кеше. Совпадение во времени не доказывает причину.</p>");
  const facts = $("facts");
  element(facts,"strong",signalLabel(x),"signalLabel");
  element(facts,"p",tr("Возможное объяснение")+" · "+alternative(x),"signalReason");
  const scope = element(facts,"p","","signalScope");
  if (view.includes(x) && scenarioBase != null) {
    const alike = selectionFacts.cats.find(c=>c.k===x.class);
    scope.textContent = tr("Класс")+" "+x.class+" · "+n(alike.v.length)+" / "+n(view.length)+" · "+pct(alike.u,scenarioBase)+" "+tr("от U выборки")+" · "+df.format(selectionFacts.firstSeen)+" — "+df.format(selectionFacts.lastSeen);
  } else scope.textContent = tr("Вне фильтра");
  if (partial) scope.append(" · "+tr("Неполное покрытие"));
  $("md").value = [
    "## AI Black Box · v" + D.rules_version,
    "",
    tr("Δt (мс) | Вход | Кеш | U | Выход | Класс | Метки"),
    "---|---|---|---|---|---|---",
    ...v.map((y) =>
      [
        y.timestamp_ms - x.timestamp_ms,
        y.input,
        y.cached,
        y.uncached,
        y.output,
        y.class,
        y.flags.join(","),
      ].join(" | "),
    ),
  ].join("\n");
  const j = peaks.indexOf(x);
  const position =
    j < 0
      ? tr("Вне рейтинга пиков")
      : tr("Пик ") + n(j + 1) + tr(" из ") + n(peaks.length) + tr(" по убыванию U");
  $("episodeStatus").textContent =
    tr("Поток ") +
    x.log_alias +
    tr(" · вызов ") +
    n(x.call_index) +
    tr(" · Вне кеша ") +
    n(x.uncached) +
    (view.includes(x) ? "" : " · " + tr("Вне фильтра")) +
    " · " +
    position;
  $("later").textContent = j < 0 ? tr("К первому пику по U") : tr("Следующий по U");
  $("earlier").disabled = j < 1;
  $("later").disabled = j + 1 >= peaks.length;
  $("earlier").onclick = () => openRow(peaks[j - 1]);
  $("later").onclick = () => openRow(peaks[j + 1]);
  actions(x);
  if (!panel.open) {
    panel.showModal();
    panel.scrollTop = 0;
  } else if (fromButton === $("returnCall")) {
    $("close").focus();
    panel.scrollTop = 0;
  } else if (fromButton === $("prevCall") && fromButton.disabled) {
    $("nextCall").focus();
  } else if (fromButton === $("nextCall") && fromButton.disabled) {
    $("prevCall").focus();
  } else if (fromButton === $("earlier") && fromButton.disabled) {
    $("later").focus();
  } else if (fromButton === $("later") && fromButton.disabled) {
    ($("earlier").disabled ? $("close") : $("earlier")).focus();
  } else if (!panel.contains(document.activeElement)) {
    $("close").focus();
  }
}
const plans = {
  "trim-output": { effort: 1, risk: 2,
    trial: tr("На неделю ограничьте длинный вывод нужными строками. Сохраните доступ к оригиналу."),
    success: tr("Доля крупных выводов снизилась. В каждой неделе есть хотя бы 10 подходящих переходов. Проверки по полному выводу пройдены."),
    rollback: tr("Верните полный вывод и повторите пропущенные проверки.") },
  "handoff": { effort: 2, risk: 2,
    trial: tr("Перед новым этапом передайте краткую сводку и ссылки на решения."),
    success: tr("Медиана U на задачу снизилась. Все требования из исходного диалога выполнены."),
    rollback: tr("Вернитесь к исходному диалогу и восстановите пропущенный контекст.") },
  "checkpoints": { effort: 2, risk: 1,
    trial: tr("После каждого этапа сохраняйте краткий итог и ссылки на проверки."),
    success: tr("Вызовов B на 100 задач стало меньше. Решения можно восстановить по записям."),
    rollback: tr("Прекратите вести дополнительные записи и вернитесь к прежнему процессу.") },
  "split-work": { effort: 3, risk: 3,
    trial: tr("Сначала подтвердите дублирование на конкретных вызовах. Только затем разделите задания агентов."),
    success: tr("Медиана U на задачу с учётом субагентов снизилась. Все части задачи проверены."),
    rollback: tr("Верните прежнее распределение задач и проверьте пропущенные области.") },
  "issue-draft": { effort: 1, risk: 1,
    trial: tr("Сравните соседние вызовы и повторите эпизод на синтетических данных."),
    success: tr("Пик воспроизводится и описан без личных данных. Экономия не оценивается."),
    rollback: tr("Удалите локальный черновик. Ничего не отправляется.") },
};
function showPlan(box, action) {
  const plan = plans[action];
  const info = D.advice[action];
  const note = element(box,"div","","adviceNote");
  element(note,"b",info.study ? tr("Пилот")+" "+info.study : tr("Сигнал в истории"));
  element(note,"span",action === "issue-draft" ? tr("Только диагностика") : tr("Экономия не подтверждена"));
  element(note,"p",tr("Риск")+" · "+tr(info.risk));
  const detail = element(box,"details","","trialPlan");
  const toggle = element(detail,"summary",tr("Проверка и откат"));
  toggle.setAttribute("aria-label",toggle.textContent+" · "+actionNames[action]);
  const scope = info.study
    ? tr("Проектов в пилоте")+" "+n(info.projects)+" · "+tr("Проверено задач")+" "+n(info.tasks)+" · "+tr("Пар запусков")+" "+n(info.pairs)
    : tr("Для этого действия нет отдельного пилота.");
  element(detail,"p",scope+" · "+tr(info.scope_limit),"adviceScope");
  const facts = element(detail,"dl","","adviceFacts");
  for (const [field,label] of [
    ["applies",tr("Где применимо")],["text",tr("Объём текста")],
    ["quality",tr("Качество решений")],["tokens",tr("Токены")],
    ["check",tr("Что проверить")]
  ]) {
    element(facts,"dt",label);
    element(facts,"dd",tr(info[field]));
  }
  element(detail,"div",tr("Проверка на вашем проекте"),"adviceHeading");
  element(detail,"p",plan.trial);
  if (action !== "issue-draft")
    element(detail,"p",tr("Сравните две сопоставимые недели до и после одного изменения. Нужны хотя бы 10 завершённых задач в каждой, полное покрытие и подтверждение, что качество не ухудшилось."));
  element(detail,"b",tr("Критерий успеха"));
  element(detail,"p",plan.success);
  element(detail,"b",tr("Как отменить"));
  element(detail,"p",plan.rollback);
  if (action !== "issue-draft")
    element(detail,"small",tr("Правки проекта требуют согласия владельца. Если применили блок AGENTS.md, отмените его по ID эксперимента."));
}

function rankSignals(rows, incomplete, rates) {
  const groups = new Map();
  for (const x of rows) {
    if (!x.action || x.project_alias === "P00") continue;
    const key = x.project_alias + "/" + x.action;
    let g = groups.get(key);
    if (!g) {
      g = {key, action:x.action, peak:x, examples:[], u:0, calls:0, tasks:new Set()};
      groups.set(key,g);
    }
    g.calls++;
    g.u += x.uncached;
    g.examples.push(x);
    g.examples.sort((a,b)=>b.uncached-a.uncached);
    if (g.examples.length>3) g.examples.pop();
    g.peak = g.examples[0];
    if (x.task_alias && g.tasks.size < 20) g.tasks.add(x.task_alias);
  }
  for (const g of groups.values()) {
    g.review = g.action === "issue-draft" || g.action === "split-work";
    g.confidence = incomplete || g.review || g.tasks.size < 10 ? 1 : g.tasks.size < 20 ? 2 : 3;
    g.saving = g.review ? null : (BigInt(g.u)*BigInt(rates[g.action])+50n)/100n;
  }
  return [...groups.values()].sort((a,b) => b.u-a.u || (a.key < b.key ? -1 : a.key > b.key ? 1 : 0));
}

function projectCheck(g, incomplete) {
  if (incomplete) return tr("Сначала проверьте пропуски в истории и повторите анализ.");
  if (g.review) return alternative(g.peak);
  if (g.tasks.size < 10) return tr("Соберите ещё примеры. Сравните пик с соседними вызовами до изменения правил.");
  return D.advice[g.action] ? tr(D.advice[g.action].check) : alternative(g.peak);
}
function renderPriorities() {
  if (!$("priorities").open) return;
  const list = $("priorityList"), rates = {};
  list.replaceChildren();
  const fields = $("priorityRates").querySelectorAll("input");
  for (const field of fields) {
    field.setAttribute("aria-invalid",String(!field.validity.valid));
    if (field.validity.valid) rates[field.name] = field.valueAsNumber;
  }
  if (Object.keys(rates).length !== fields.length) {
    element(list,"p",tr("Введите целый процент от 0 до 100."));
    return;
  }
  const groups = rankSignals(scenarioBase == null ? [] : view,partial,rates);
  if (reviewOrder.value==="review")
    groups.sort((a,b)=> b.confidence-a.confidence || plans[a.action].risk-plans[b.action].risk || b.u-a.u);
  if (!groups.length) {
    element(list,"p",tr("В выборке нет рекомендаций с определённым проектом."));
    return;
  }
  if (partial) element(list,"p",tr("Неполное покрытие"),"checkWarning");
  const names = new Map(fixed.map(p => [p.alias,label(p)]));
  const levels = [null,tr("низкая"),tr("средняя"),tr("высокая")];
  const more = element(list,"button",tr("Показать ещё"));
  let index = 0;
  function next() {
    const previous = index;
    const end = Math.min(index+10,groups.length);
    const block = document.createDocumentFragment();
    for (;index<end;index++) {
      const g = groups[index], plan = plans[g.action];
      const card = element(block,"article","","priorityCard");
      element(card,"strong","№ "+n(index+1)+(g.review ? " · "+tr("Сначала проверить") : "")+" · "+
        (names.get(g.peak.project_alias) || g.peak.project_alias)+" · "+actionNames[g.action]);
      const bases=D.advice[g.action];
      element(card,"p",tr("Факт")+" · "+tr("Вызовы")+" "+n(g.calls)+" · "+tr("Измерено в выборке · U")+" "+n(g.u),"usageFact");
      element(card,"p",bases.scenario_basis==="unknown" ? tr("Экономия неизвестна") :
        tr("Сценарий снижения")+" · " +tr("пример")+" "+n(g.saving)+" U ("+n(rates[g.action])+"%)","usageEstimate");
      element(card,"p",tr("Гипотеза")+" · "+tr("Эффект на вашем проекте не проверен."),"usageHypothesis");
      element(card,"p",tr("Повторяемость сигнала")+" · "+levels[g.confidence]+" · "+tr("Задачи")+" "+n(g.tasks.size)+(g.tasks.size===20?"+":""));
      element(card,"p",tr("Трудоёмкость")+" · "+levels[plan.effort]+" · "+tr("Риск для качества")+" · "+n(plan.risk)+"/3");
      const share = element(card,"div","","usageShare");
      element(share,"span",pct(g.u,scenarioBase)+" "+tr("от U выборки")+" · "+n(g.calls)+" / "+n(view.length)+" "+tr("вызовов"));
      if (scenarioBase>0) {
        const bar = element(share,"meter","");
        bar.max=scenarioBase;
        bar.value=g.u;
        bar.setAttribute("aria-label",tr("Доля входа вне кеша"));
      }
      const check=element(card,"div","","projectCheck");
      element(check,"b",tr("Следующий шаг")+" · "+address(g.peak));
      element(check,"p",projectCheck(g,partial));
      element(check,"small",tr("Почему этот пример")+" · "+signalLabel(g.peak));
      g.examples.forEach((row,i) => {
        const title = i ? tr("Открыть пример")+" "+n(i+1) : tr("Открыть крупнейший вызов");
        element(card,"button",title+" · "+n(row.uncached)+" U").onclick = () => openRow(row);
      });
      if (g.action !== "issue-draft") {
        const draft=element(card,"button",tr("Проверить запрос для Codex"),"prepareRequest");
        draft.setAttribute("aria-haspopup","dialog");
        draft.onclick=()=>{
          openRow(g.peak);
          $("transfer").click();
        };
      }
      showPlan(card,g.action);
    }
    list.insertBefore(block,more);
    more.hidden = index === groups.length;
    if (previous) {
      const first = list.children[previous].querySelector("strong");
      first.tabIndex = -1;
      first.focus();
    }
  }
  more.onclick = next;
  next();
}
// Keep the return route available even after the last page of results.
for (const link of $("jump").querySelectorAll("a")) {
  const target = $(link.hash.slice(1));
  if (!target) continue;
  if (target.tagName === "DETAILS") {
    const back = element(target,"a",tr("К разделам выборки"),"backToSections");
    back.href = "#jump";
    link.addEventListener("click", event => {
      event.preventDefault();
      target.open = true;
      target.scrollIntoView({block:"start"});
      target.querySelector("summary").focus({preventScroll:true});
    });
  } else {
    target.tabIndex = -1;
  }
}
const sortLabel = document.createElement("label");
sortLabel.textContent=tr("Порядок проверки");
const reviewOrder=element(sortLabel,"select","");
reviewOrder.id="reviewOrder";
reviewOrder.add(new Option(tr("Сначала наибольший расход"),"usage"));
reviewOrder.add(new Option(tr("Повторяемость и риск"),"review"));
$("priorityList").before(sortLabel);
reviewOrder.onchange=renderPriorities;
$("priorities").ontoggle = renderPriorities;
for (const name of ["handoff","trim-output","checkpoints"]) {
  const field = element($("priorityRates"),"label",actionNames[name]+" · "+tr("Пробное снижение U, %"));
  Object.assign(element(field,"input",""),{name,type:"number",min:0,max:100,step:1,value:10,required:true});
}
$("priorityRates").oninput = renderPriorities;
const studyBox = $("contextStudy");
element(studyBox,"summary",tr(D.context_study.title));
for (const field of ["status","pilot","reserve","limit"])
  element(studyBox,"p",tr(D.context_study[field]));

function actions(x) {
  $("md").parentElement.open = false;
  $("md").parentElement.querySelector(".copyStatus").textContent = "";
  const a = x.action,
    el = $("action");
  if (!a) {
    el.textContent =
      tr("Нет рекомендации для этого вызова. Можно проверить соседние пики.");
    return;
  }
  let [rule, metric] = D.rules[a].map(tr),
    issue = a === "issue-draft";
  el.innerHTML =
    "<h2>Action Center · " +
    actionNames[a] +
    "</h2><p>" +
    rule +
    "</p><p>" +
    metric +
    " · " +
    (issue
      ? tr("Файлы проекта не меняются.")
      : a === "handoff"
        ? tr("Ручное наблюдение.")
        : tr("Временно в задаче или в AGENTS.md после одобрения. Отмена по ID опыта.")) +
    tr("</p><p>Альтернатива — сохранить карточку и сопоставить с другим эпизодом.</p>") +
    (issue
      ? ""
      : (D.demo
          ? tr("<p><b>Демо.</b> Запрос можно посмотреть. Копирование запроса и применение отключены.</p>")
          : "") +
        tr('<button id="rule">Показать правило</button> <button id="transfer">Подготовить запрос для Codex</button> ')) +
    tr('<button id="skip">Пропустить</button><div id="prompt"></div>');
  el.querySelector("h2").append(" · " + $("title").textContent);
  const technical = element(el, "details", "");
  element(technical, "summary", tr("Код действия для CLI"));
  element(technical, "code", a);
  showPlan(el,a);
  $("skip").onclick = () => $("panel").close();
  if (issue) {
    $("md").parentElement.open = true;
    return;
  }
  if (language === "en" && !D.demo && a !== "handoff")
    element(el, "p", tr("Перевод для ознакомления. Перед изменением проверьте точный текст правила в локальном предпросмотре CLI."));
  const show = (transfer) => {
    $("prompt").innerHTML =
      (D.demo
        ? ""
        : tr("<p>При отправке в Codex будет виден текст запроса, а после запуска CLI — краткая диагностика. Копирование не меняет файлы и не запускает наблюдение.</p>")) +
      "<label for='request'>" +
      (transfer ? tr("Запрос для Codex") : tr("Текст правила")) +
      tr("</label><textarea readonly id='request'></textarea><button id='clip'>Скопировать запрос</button>");
    $("request").value = transfer
      ? tr("$ai-black-box Проверь применимость ") +
        a +
        tr(" в открытом проекте. Объясни сигнал и ограничения. ") +
        previewRequest(a)
      : rule;
    const request = $("request");
    request.style.height =
      Math.min(request.scrollHeight + 2, innerHeight * 0.55) + "px";
    request.setSelectionRange(0, 0);
    request.focus();
    request.scrollTop = 0;
    $("clip").disabled = D.demo;
    if (!transfer) $("clip").textContent = tr("Скопировать правило");
    if (transfer) {
      const guide=document.createElement("p");
      guide.className="scopeCheck";
      guide.textContent=D.demo ? tr("Демо. Посмотрите пример запроса. Копирование отключено.") :
        tr("Сверьте проект в Codex. Запрос содержит только код действия и инструкции для проверки.");
      $("prompt").prepend(guide);
      const discard=element($("prompt"),"button",tr("Убрать запрос"),"discardRequest");
      discard.onclick=()=>{
        $("prompt").replaceChildren();
        $("transfer").focus();
      };
    }
    copyControl($("request"), $("clip"), transfer);
  };
  $("rule").onclick = () => show(false);
  $("transfer").onclick = () => show(true);
}
function download(name, data) {
  let a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([data], { type: "text/plain;charset=utf-8" }),
  );
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}
function previewRequest(action) {
  const safe = tr(" Не применяй изменения и не запускай эксперимент.");
  if (action === "handoff")
    return tr("Предложи ручную передачу контекста без записи файлов.") + safe;
  if (action === "split-work")
    return (
      tr("Сначала уточни, дублируют ли агенты работу. До подтверждения не создавай предпросмотр.") +
      safe
    );
  return (
    tr("Если применимо, покажи корень проекта, точный добавляемый блок AGENTS.md, срок и метрику через action preview.") +
    safe
  );
}
function copyControl(field, button, request = false) {
  const status = element(button.parentElement, "div", "", "copyStatus");
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");
  button.onclick = async () => {
    const text = field.value;
    status.textContent = "";
    try {
      await navigator.clipboard.writeText(text);
      if (field.value === text)
        status.textContent = request
          ? tr("Скопировано. Вставьте в нужный проект в Codex и проверьте текст перед отправкой.")
          : tr("Скопировано. Файлы проекта не изменены.");
    } catch {
      if (
        !field.isConnected ||
        field.value !== text ||
        !field.getClientRects().length
      )
        return;
      field.focus();
      field.select();
      status.textContent =
        tr("Текст выделен. Нажмите Ctrl+C или выберите «Копировать».");
    }
  };
}
copyControl($("md"), $("copy"));
$("download").onclick = () => download("episode.md", $("md").value);
$("csv").onclick = () =>
  download(
    "calls.csv",
    D.columns.join(",").replace("timestamp_ms", "timestamp_iso") +
      "\n" +
      view
        .map((x) =>
          D.columns
            .map((k) =>
              k === "timestamp_ms"
                ? new Date(x[k]).toISOString()
                : k === "flags"
                  ? x[k].join("|")
                  : x[k],
            )
            .join(","),
        )
        .join("\n"),
  );
$("swap").onclick = () => {
  savedPeriod = null;
  const a = $("d0"),
    b = $("d1");
  [a.value, b.value] = [b.value, a.value];
  draw();
  a.focus();
};
$("clearDates").onclick = () => {
  savedPeriod = null;
  $("d0").value = $("d1").value = "";
  draw();
  $("d0").focus();
};
$("clearGroup").onclick = () => {
  $("fgroup_alias").value = "";
  draw();
  $("fgroup_alias").focus();
};
$("filters").onchange = (e) => {
  if (e.target.type === "date") savedPeriod = null;
  draw();
};
$("reset").onclick = () => {
  savedPeriod = null;
  HTMLFormElement.prototype.reset.call($("filters"));
  draw();
};
$("sort").onchange = sortTable;
$("border").onchange = () => compare(weeklyRows);
$("paging").onsubmit = event => {
  event.preventDefault();
  page = $("pageNumber").valueAsNumber - 1;
  show();
  $("table").focus();
  $("table").scrollIntoView({ block: "center" });
};
$("back").onclick = () => {
  page--;
  show();
};
$("next").onclick = () => {
  page++;
  show();
};
$("close").onclick = () => $("panel").close();
$("group").onclick = () => {
  $("panel").close();
  $("fgroup_alias").value = current.group_alias;
  draw();
};
document.addEventListener("click", (e) => {
  const { g, row } = e.target.dataset;
  if (g) {
    $("fgroup_alias").value = g;
    draw();
  }
  if (row != null) openRow(view[+row]);
});
const profiles = {
  development: tr("Разработка"),
  research: tr("Исследования"),
  analytics: tr("Аналитика"),
  unknown: tr("Профиль не определён"),
};
const hints = {
  development:
    tr("Укажите версию, затронутые модули, результаты сборки и открытые ошибки. Сохраните обязательные тесты."),
  research:
    tr("Фиксируйте тезис, источники, точные ссылки и нерешённые вопросы. Проверяйте цитаты по оригиналам."),
  analytics:
    tr("Фиксируйте версию данных, фильтры, размеры выборок и ссылки на расчёты. Проверяйте выбросы отдельно."),
  unknown: tr("Сохраните исходные материалы и критерии проверки результата."),
};
const projectName = (p) =>
  p.alias === "P00" ? tr("Не определено") : D.project_names[p.alias] || p.alias;
const label = (p) =>
  projectName(p) === p.alias ? p.alias : p.alias + " · " + projectName(p);
const projectList = D.projects;
const fixed = projectList.filter((p) => p.alias !== "P00");
$("projectCount").textContent = " / " + fixed.length;
$("projectScope").textContent =
  tr("Весь снимок без фильтров") +
  (partial ? tr(" · Только доступные вызовы") : "") +
  (Object.keys(D.project_names).length
    ? tr(" · Личный HTML с названиями")
    : tr(" · Названия скрыты"));
$("resolution").textContent =
  tr("Вызовов без привязки ") +
  n(coverage.project_unknown) +
  tr(" · Потоков со сменой проекта ") +
  n(coverage.mixed_threads) +
  tr(" · Уточнений по каталогу хода ") +
  n(coverage.cwd_overrides);
function element(parent, tag, text, cls) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (cls) node.className = cls;
  parent.append(node);
  return node;
}
function selectProject(p) {
  $("fproject_alias").value = p.alias;
  draw();
  if (!view.length) $("filters").scrollIntoView();
}
for (let p of projectList) {
  const option = [...$("fproject_alias").options].find(
    (x) => x.value === p.alias,
  );
  if (option) option.textContent = label(p);
  const button = element($("projectList"), "button", "", "projectRow");
  button.dataset.project = p.alias;
  const line = element(button, "div", "", "line");
  element(line, "b", label(p));
  element(
    line,
    "span",
    n(p.uncached) + " · " + pct(p.uncached, D.totals.uncached),
  );
  const bar = element(button, "div", "", "bar");
  element(bar, "div", "").style.width =
    (100 * p.uncached) / Math.max(1, D.totals.uncached) + "%";
  element(
    button,
    "small",
    profiles[p.profile] +
      tr(" · Групп ") +
      p.groups.length +
      tr(" · Вызовов ") +
      n(p.calls),
  );
  button.onclick = () => selectProject(p);
}
function updateProject() {
  const id = $("fproject_alias").value;
  if (renderedProject === id) return;
  renderedProject = id;
  const p = projectList.find((p) => p.alias === id) || projectList[0];
  const box = $("projectDetail");
  box.replaceChildren();
  if (!p) {
    box.textContent = tr("Нет вызовов в окне");
    return;
  }
  for (let el of $("projectList").children)
    el.setAttribute("aria-pressed", String(el.dataset.project === id));
  element(box, "small", id ? tr("ВЫБРАННЫЙ ПРОЕКТ") : tr("ПЕРВАЯ СТРОКА РЕЙТИНГА"));
  element(box, "h2", label(p));
  element(
    box,
    "small",
    profiles[p.profile] +
      " · " +
      p.groups.slice(0, 8).join(", ") +
      (p.groups.length > 8 ? " …" : ""),
  );
  element(
    box,
    "p",
    tr("Эпизодов после паузы — ") +
      n(p.counts.A || 0) +
      tr(", их доля — ") +
      pct(p.volumes.A || 0, p.uncached) +
      tr(" входа вне кеша. Эпизодов после сжатия — ") +
      n(p.counts.B || 0) +
      tr(". Доля субагентов — ") +
      pct(p.child, p.uncached) +
      tr(". Крупный вывод — ") +
      n(p.large) +
      tr(" из ") +
      n(p.eligible) +
      ".",
  );
  const a = p.action;
  const why = {
    "split-work": tr("На субагентов приходится не менее 35% входа вне кеша."),
    handoff: tr("Повторные входы после пауз составляют значительную часть U."),
    "trim-output":
      tr("Крупный вывод встречается минимум в 5% подходящих переходов."),
    checkpoints: tr("В журнале повторяются сжатия."),
    "issue-draft": tr("Есть пики без установленной причины."),
  };
  if (a) {
    element(box, "b", actionNames[a] + " · " + why[a]);
    element(box, "p", tr(D.rules[a][0]) + " " + hints[p.profile]);
    showPlan(box,a);
    if (a !== "issue-draft") {
      const draft = element(box, "details", "");
      element(draft, "summary", tr("Заметка для ручного использования"));
      const field = element(draft, "textarea", "");
      field.readOnly = true;
      field.setAttribute("aria-label", tr("Заметка для ручного использования"));
      field.value =
        "## " +
        profiles[p.profile] +
        "\n\n" +
        tr(D.rules[a][0]) +
        " " +
        hints[p.profile];
      element(
        draft,
        "small",
        tr("Показатель · ") + tr(D.rules[a][1]) + tr(". Только текст. Файлы не меняются."),
      );
      const btn = element(draft, "button", tr("Скопировать"));
      copyControl(field, btn);
      if (a === "handoff") {
        element(
          box,
          "p",
          tr("Передача контекста выполняется вручную. AGENTS.md не меняется."),
        );
      } else {
        const preview = element(box, "details", "");
        element(preview, "summary", tr("Предпросмотр изменения AGENTS.md"));
        element(
          preview,
          "p",
          tr("В правку входит стандартное правило с границами блока. Совет по профилю остаётся в ручной заметке."),
        );
        element(preview, "blockquote", tr(D.rules[a][0]));
        if (language === "en")
          element(preview, "p", tr("Точный блок AGENTS.md будет на русском языке."));
        if (D.demo) {
          element(
            preview,
            "p",
            tr("Демо. Показан пример правила. Для точного предпросмотра нужен локальный проект."),
          );
        } else {
          element(
            preview,
            "p",
            tr("В терминале нужного проекта проверьте корень и точный блок. Команда сохраняет только локальный предпросмотр на 30 минут. Правка требует отдельного согласия."),
          );
          if (a === "split-work")
            element(
              preview,
              "p",
              tr("Используйте --confirm-overlap только после подтверждения дублирования работы."),
            );
          element(
            preview,
            "code",
            "ai-black-box action preview " +
              a +
              " --project . --local-preview" +
              (language === "en" ? " --lang en" : "") +
              (a === "split-work" ? " --confirm-overlap" : ""),
          );
          element(
            preview,
            "p",
            p.alias +
              tr(" — метка снимка. Для применения нужен ключ предпросмотра P с 16 знаками. После изменения файла повторите предпросмотр."),
          );
        }
      }
    }
  } else
    element(
      box,
      "p",
      p.alias === "P00"
        ? tr("Не удалось надёжно определить каталог. Эти вызовы сохранены в общих суммах.")
        : tr("Недостаточно сигналов для изменения правил."),
    );
  element(
    box,
    "small",
    tr("Источники привязки · ход ") +
      n(p.sources.turn || 0) +
      tr(" · заголовок ") +
      n(p.sources.session || 0) +
      tr(" · родитель ") +
      n(p.sources.parent || 0),
  );
  const focus = element(box, "button", tr("К выборке проекта"), "primary");
  focus.onclick = () => {
    selectProject(p);
    if (view.length) {
      $("lead").focus();
      $("lead").scrollIntoView();
    }
  };
}
let scenarioBase = null, scenarioCached = 0;
// Each source owns a disjoint share of U. Cache only the surviving input.
// Rates use half-percentage points so even 1% can be halved exactly.
function modelScenario(total, cached, shares, rates, factor) {
  const cuts = rates.map(rate => Math.min(200, rate * factor));
  const removed = shares.reduce((s, share, i) => s + share * cuts[i], 0);
  const residual = total * BigInt(20000 - removed);
  const newlyCached = residual * BigInt(cuts[3]);
  const saved = (total * 4000000n - residual * 200n + newlyCached + 2000000n) / 4000000n;
  return {
    cuts: cuts.map(x => x / 2),
    saved, remaining: total - saved,
    cacheShare: pct(Number(cached * 4000000n + newlyCached), Number(cached * 4000000n + residual * 200n)),
  };
}

function showScenarios(output, total, periods) {
  const shares = ["repeatShare","toolShare","contextShare"].map(id => $(id).valueAsNumber);
  const rates = ["repeatCut","toolCut","contextCut","cacheGain"].map(id => $(id).valueAsNumber);
  const allocated = shares.reduce((a,b) => a+b, 0);
  if (allocated > 100) {
    element(output, "p", tr("Сумма долей превышает 100%. Распределите каждый токен только один раз."), "checkWarning");
    return;
  }
  const cached = BigInt(scenarioCached) * periods;
  element(output,"p",tr("При прежнем объёме") + " · " + n(total) + " U · " +
    tr("Доля кеша") + " " + pct(scenarioCached,scenarioCached+scenarioBase));
  element(output,"p",tr("Вне трёх групп") + " · " + n(100-allocated) + "%");
  const grid = element(output,"div","","experimentFields");
  const titles = [tr("Консервативный"),tr("Базовый"),tr("Оптимистичный")];
  const labels = [tr("Повторные вызовы"),tr("Вывод инструментов"),tr("Другой контекст"),tr("В кеш из остатка")];
  [1,2,4].forEach((factor,i) => {
    const result = modelScenario(total,cached,shares,rates,factor);
    const card = element(grid,"div","","estimate");
    element(card,"strong",titles[i]);
    element(card,"p",tr("По сценарию") + " · " + n(result.remaining) + " U");
    element(card,"b",tr("Разница") + " · " + n(result.saved) + " U");
    element(card,"p",tr("Доля кеша") + " · " + result.cacheShare);
    result.cuts.forEach((cut,j) => element(card,"small",labels[j] + " · " +
      (j < 3 ? n(shares[j]) + "% × " : "") + n(cut) + "%"));
  });
}

function calculateScenario() {
  const output = $("scenarioResult"), rate = $("reduction"), times = $("periods");
  $("scenarioBase").textContent = scenarioBase == null ? "" :
    tr("Измерено в выборке · U") + " " + n(scenarioBase) + (partial ? " · " + tr("Неполное покрытие") : "");
  output.replaceChildren();
  const bySource = $("scenarioMode").value === "sources";
  $("simpleRate").hidden = bySource;
  $("sourceRates").hidden = !bySource;
  const fields = bySource ? [times,...$("sourceRates").querySelectorAll("input")] : [rate,times];
  for (const field of fields) field.setAttribute("aria-invalid", String(!field.validity.valid));
  if (scenarioBase == null) {
    output.textContent = tr("Для расчёта выберите вызовы.");
    return;
  }
  if (fields.some(field => !field.validity.valid)) {
    output.textContent = tr("Введите целые числа от 0 до 100 для процента и от 1 до 365 для периодов.");
    return;
  }
  const total = BigInt(scenarioBase) * BigInt(times.valueAsNumber);
  if (bySource) return showScenarios(output,total,BigInt(times.valueAsNumber));
  const change = (total * BigInt(rate.valueAsNumber) + 50n) / 100n;
  element(output, "strong", tr("Сценарий · расчёт в токенах"));
  element(output, "p", tr("При прежнем объёме") + " " + n(total) + " → " +
    tr("По сценарию") + " " + n(total - change) + " · " + tr("Разница") + " " + n(change));
}
$("scenario").oninput = calculateScenario;

const reworkDrafts = new WeakMap();
function showRework(card,x,blockers) {
  const section=element(card,"details","","rework");
  element(section,"summary",tr("Повторные исправления"));
  const totals=x.samples.map(s=>s.tasks);
  if (totals.some(total=>!Number.isSafeInteger(total)||total<=0)) {
    element(section,"p",tr("Нужны завершённые задачи за обе недели."));
    return;
  }
  element(section,"p",tr("Сколько завершённых задач пришлось исправлять повторно? Считайте каждую один раз. Ввод остаётся в памяти вкладки до перезагрузки."));
  const fields=element(section,"div","","experimentFields");
  const values=reworkDrafts.get(x) || ["",""];
  reworkDrafts.set(x,values);
  const inputs=totals.map((total,i)=>{
    const label=element(fields,"label",(i?tr("После"):tr("До"))+" · 0–"+n(total));
    const input=element(label,"input","");
    Object.assign(input,{type:"number",min:0,max:total,step:1,value:values[i],autocomplete:"off"});
    return input;
  });
  const result=element(section,"p","","reworkStatus");
  result.setAttribute("role","status");
  function refresh(){
    const invalid=inputs.map((field,i)=>{
      values[i]=field.value;
      const bad=!field.validity.valid;
      field.setAttribute("aria-invalid",String(bad));
      return bad;
    });
    if (invalid.some(Boolean)) result.textContent=tr("Укажите целое число в пределах каждой недели.");
    else if (values.includes("")) result.textContent=tr("Нет оценки за обе недели. Пустое поле не означает ноль.");
    else {
      const rates=values.map((v,i)=>pct(Number(v),totals[i]));
      const worse=Number(values[1])*totals[0]>Number(values[0])*totals[1];
      result.textContent=rates.join(" → ")+" · "+(blockers.length || x.legacy || !x.personal
        ? tr("Условия сравнения не выполнены. Доли показаны для справки.")
        : worse ? tr("Доля повторных правок выросла. Проверьте качество.") : tr("Ручная оценка. Причина изменения неизвестна."));
    }
  }
  fields.oninput=refresh;
  element(section,"button",tr("Очистить оценку")).onclick=()=>{
    for (const input of inputs) input.value="";
    refresh();
  };
  refresh();
}
function setupTrends(card, experiment) {
  const series = experiment.series;
  if (!series) {
    element(card, "p", tr("Для этого замера нет дневной статистики."));
    return;
  }
  const details = element(card, "details", "", "trends");
  element(details, "summary", tr("Динамика по дням и распределение U"));
  details.ontoggle = () => {
    if (!details.open) return;
    details.ontoggle = null;
    const day = 86400000;
    const names = [tr("До"), tr("После")];
    const controls = element(details, "label", tr("Показатель по дням"));
    const metric = element(controls, "select", "");
    const metrics = {
      u: tr("Вход вне кеша") + " · U",
      cache: tr("Доля кеша, %"),
      calls: tr("Вызовы"),
      child_calls: tr("Вызовы субагентов"),
      child_u: tr("U субагентов"),
      perCall: tr("U на вызов"),
    };
    for (const [key,title] of Object.entries(metrics)) metric.add(new Option(title,key));
    function value(d, key) {
      if (!d) return null;
      if (key === "cache") return d.u+d.cached ? 100*d.cached/(d.u+d.cached) : null;
      if (key === "perCall") return d.u/d.calls;
      return d[key];
    }
    const scale = element(details, "p", "");
    const plots = element(details, "div", "", "plots");
    const status = element(details, "p", "", "dayReading");
    status.setAttribute("role","status");
    const days = series.flatMap(sample => sample?.days || Array(7).fill(null));
    const buttons = [];
    const instant = i => experiment.start + (i-7)*day;
    let selected = Math.max(0, days.findIndex(Boolean));
    const pending = i => i >= 7 && experiment.state === "active" &&
      (!experiment.checked || instant(i) >= experiment.checked);
    const end = i => experiment.state === "active" && i >= 7 && !pending(i)
      ? Math.min(instant(i+1),experiment.checked) : instant(i+1);
    function reading(i) {
      const result = value(days[i],metric.value);
      return df.format(instant(i)) + " → " + df.format(end(i)) + " · " +
        (pending(i) ? tr("Ещё нет замера") : result == null ? tr("Нет данных") :
          metrics[metric.value] + " · " + n(result));
    }
    function selectDay(i) {
      selected = i;
      buttons.forEach((button,j) => button.setAttribute("aria-pressed",String(i === j)));
      status.textContent = reading(i);
    }
    names.forEach((name,side) => {
      const panel = element(plots, "div", "", "weekPlot");
      element(panel, "b", name + " · " + (side ? tr("Старт наблюдения") : tr("Начало базы")));
      element(panel, "small", df.format(instant(side*7)));
      const bars = element(panel, "div", "", "dailyBars");
      for (let j=0; j<7; j++) {
        const i = side*7+j;
        const button = element(bars, "button", "");
        buttons.push(button);
        element(button,"span","");
        element(button,"small", (side ? "+" : "−") + (side ? j+1 : 7-j));
        button.onclick = () => selectDay(i);
        button.onfocus = () => selectDay(i);
      }
      element(panel,"small",(side ? tr("Конец наблюдения") : tr("Старт наблюдения")) +
        " · " + df.format(instant(side*7+7)));
    });
    function refresh() {
      const values = days.map(d => value(d,metric.value));
      const max = metric.value === "cache" ? 100 : Math.max(0,...values);
      scale.textContent = tr("Общая шкала") + " · 0–" + n(max) + " · " + D.timezone;
      buttons.forEach((button,i) => {
        const v = values[i];
        button.title = reading(i);
        button.setAttribute("aria-label",button.title);
        button.dataset.missing = String(v == null);
        button.firstChild.style.height = (v && max ? Math.max(1,92*v/max) : 0) + "px";
        button.firstChild.textContent = v == null ? "—" : v === 0 ? "0" : "";
      });
      selectDay(selected);
    }
    metric.onchange = refresh;
    refresh();
    element(details,"p",tr("Сутки по 24 часа от старта. Прочерк означает отсутствие данных. Учитываются только вызовы завершённых задач."));
    if (experiment.state === "active") element(details,"p",tr("После старта показаны данные до последней проверки. Последние сутки могут быть неполными."),"checkWarning");
    if (series.some(sample => !sample)) element(details,"p",tr("Одно из окон не содержит нового замера."),"checkWarning");
    if (series.some(sample => sample?.partial)) element(details,"p",tr("Неполное покрытие"),"checkWarning");
    if (series.some(sample => sample && sample.tasks < 20))
      element(details,"p",tr("В одном из окон меньше 20 задач. Верхние процентили чувствительны к отдельным задачам."),"checkWarning");
    const totals = series.map(sample => {
      const valid = sample?.days.filter(Boolean);
      if (!valid?.length) return null;
      return Object.fromEntries(["u","cached","calls","child_calls","child_u"].map(k => [k,sum(valid,k)]));
    });
    const rows = [];
    function add(title,fn) {
      rows.push([title,...series.map((sample,i) => sample && totals[i] ? n(fn(sample,totals[i])) : "—")]);
    }
    add(tr("Задачи"),s => s.tasks);
    for (const [key,title] of Object.entries(metrics)) add(title,(_,t) => value(t,key));
    add(tr("Доля U субагентов, %"),(_,t) => t.u ? 100*t.child_u/t.u : null);
    add(tr("Среднее U на задачу"),(s,t) => t.u/s.tasks);
    for (const [key,title] of [["task_u",tr("U на задачу")],["call_u",tr("U на вызов")]])
      [tr("Медиана"),"P75","P90","P95"].forEach((p,i) => add(title + " · " + p,s => s[key]?.[i]));
    const table = element(details, "div", "", "scroll");
    table.tabIndex = 0;
    table.setAttribute("role","region");
    table.setAttribute("aria-label",tr("Сводка двух окон"));
    table.innerHTML = tbl([tr("Показатель"),...names],rows);
  };
}

const pairLabels = {
    eligible: tr("Сопоставимые вызовы"),
    first: tr("Начало потока"), gap: tr("Разрыв или смена проекта"),
    order: tr("Неоднозначный порядок"), model: tr("Другая или неизвестная модель"),
    turn: tr("Граница задачи или хода"), compaction: tr("Сжатие контекста"),
    image: tr("Изображение без счётчика"),
  };

function setupUsage() {
  const usage = D.context_growth?.usage, section = $("usageOverview");
  if (!usage || !D.pair_keys) {
    section.hidden = true;
    $("jump").querySelector('a[href="#usageOverview"]').hidden = true;
    return;
  }
  section.ontoggle = () => {
    if (!section.open) return;
    section.ontoggle = null;
    const box = $("usageBody");
    const total = D.totals.uncached, covered = usage.eligible;
    element(box,"p",tr("Весь снимок без фильтров")+" · "+tr("Вызовы")+" "+n(all.length)+" · "+n(total)+" U");
    if (partial) element(box,"p",tr("Неполное покрытие"),"checkWarning");
    element(box,"p",tr("Каждый вызов учитывается один раз. Для исключённых вызовов расход U известен, но рост входа не рассчитывается."));
    const coverage = element(box,"div","","experimentFields toolCoverage");
    for (const [title,amount,base,unit] of [
      [tr("Покрытие по вызовам"),covered.calls,all.length,""],
      [tr("Покрытие по расходу"),covered.uncached,total," U"],
    ]) {
      const card = element(coverage,"div","");
      element(card,"strong",title+" · "+pct(amount,base));
      element(card,"p",n(amount)+" / "+n(base)+unit);
    }
    const groups = element(box,"div","","usageGroups");
    groups.setAttribute("role","group");
    groups.setAttribute("aria-label",tr("Выбрать группу вызовов"));
    const title = element(box,"h3",tr("Крупнейшие вызовы по U"));
    const status = element(box,"p","");
    status.setAttribute("role","status");
    const list = element(box,"div","","usageList");
    const more = element(box,"button",tr("Показать ещё"));
    const buttons = new Map();
    let shown = 0, ranked = [];
    function append() {
      const from = shown, end = Math.min(ranked.length,from+10);
      for (;shown<end;shown++) {
        const row = ranked[shown];
        const button = element(list,"button","");
        element(button,"strong","#"+n(shown+1)+" · "+n(row.uncached)+" U");
        element(button,"span",row.project_alias+" · "+row.log_alias+" · "+tr("Вызов")+" "+n(row.call_index));
        element(button,"span",pairLabels[row.pair]);
        button.onclick = () => openRow(row);
      }
      more.hidden = shown >= ranked.length;
      if (from) list.children[from].focus();
    }
    function choose(key) {
      for (const [name,button] of buttons) button.setAttribute("aria-pressed",String(key===name));
      // Retain only the largest 100. Ties keep the snapshot order after time.
      ranked = [];
      for (const row of all) {
        if (!row.uncached || !(key==="all" || row.pair===key || (key==="excluded" && row.pair!=="eligible"))) continue;
        if (ranked.length===100 && byU(row,ranked[99])>=0) continue;
        let lo=0, hi=ranked.length;
        while (lo<hi) {
          const mid=(lo+hi)>>1;
          if (byU(row,ranked[mid])<0) hi=mid;
          else lo=mid+1;
        }
        ranked.splice(lo,0,row);
        if (ranked.length>100) ranked.pop();
      }
      title.textContent = tr("Крупнейшие вызовы по U")+" · "+buttons.get(key).firstChild.textContent;
      status.textContent = ranked.length ? tr("До 100 вызовов с U больше нуля")+" · "+n(ranked.length)+" · "+
        n(sum(ranked))+" U · "+tr("Из них вне сравнения")+" "+n(ranked.filter(row=>row.pair!=="eligible").length)
        : tr("В этой группе нет расхода вне кеша.");
      shown = 0;
      list.replaceChildren();
      append();
    }
    function group(key,name,count,u) {
      const button = element(groups,"button","");
      button.dataset.reason = key;
      buttons.set(key,button);
      element(button,"span",name);
      element(button,"span",tr("Вызовы")+" "+n(count));
      element(button,"strong",n(u)+" U");
      button.onclick = () => choose(key);
    }
    group("all",tr("Все вызовы"),all.length,total);
    group("eligible",pairLabels.eligible,covered.calls,covered.uncached);
    group("excluded",tr("Вне сравнения"),all.length-covered.calls,total-covered.uncached);
    const reasons = Object.keys(usage).filter(k=>k!=="eligible" && usage[k].calls)
      .sort((a,b)=>usage[b].uncached-usage[a].uncached);
    if (reasons.length) {
      element(groups,"small",tr("Причины исключения · входят в строку «Вне сравнения»"));
      for (const key of reasons) group(key,pairLabels[key],usage[key].calls,usage[key].uncached);
    }
    more.onclick = append;
    choose("all");
  };
}

function toolDiagnostics(box, groups, obs) {
  const panel = element(box,"details","","toolDiagnostics");
  element(panel,"summary",tr("Объём вывода инструментов"));
  element(panel,"p",tr("Каждая сопоставимая пара входит в одну группу. Смешанные пары содержат несколько типов событий. Связь с объёмом вывода не доказывает причину роста."));
  element(panel,"p",tr("Медиана и P95 учитывают нулевой рост при неизменном или меньшем входе. U относится ко второму вызову. Стрелки показывают число пар с ростом, без изменений и со снижением U."));
  const labels = {
    no_tool: tr("Без события инструмента"), no_text: tr("Событие без измеренного текста"),
    "1_511": "1–511", "512_1999": "512–1 999", "2000_7999": "2 000–7 999", "8000_plus": "8 000+",
  };
  for (const [key,label] of Object.entries(labels)) {
    const g = groups[key], row = element(panel,"div","","toolGroup");
    const title = element(row,"div","");
    element(title,"strong",label + (key.startsWith("no_") ? "" : " " + tr("символов")));
    element(title,"small",tr("Пар")+" · "+n(g.pairs)+" ("+pct(g.pairs,obs.pairs)+")");
    if (g.pairs && g.pairs < 20) element(title,"small",tr("Малая выборка (менее 20 пар)"),"checkWarning");
    if (!g.pairs) continue;
    for (const [heading,value] of [
      [tr("Пар с ростом"),n(g.positive)+" ("+pct(g.positive,g.pairs)+")"],
      [tr("Медиана роста / P95"),n(g.median)+" / "+n(g.p95)],
      [tr("Доля общего роста"),pct(g.growth,obs.growth)+" · "+n(g.growth)],
      [tr("Смешанные пары"),n(g.mixed)],
      ["U",n(g.uncached)],
      ["ΔU","↑ "+n(g.up)+" · = "+n(g.flat)+" · ↓ "+n(g.down)],
    ]) {
      const field = element(row,"div","");
      element(field,"small",heading);
      element(field,"span",value);
    }
  }
}

// The table can be sorted or filtered. Only original stream neighbours form pairs.
function growthWindow(rows) {
  const included = rows === all ? null : new Set(rows);
  const totals = () => ({calls:0,pairs:0,positive:0,growth:0,u:0,di:0,dc:0,du:0});
  const byRole = roles.map(totals), total = totals(), excluded = {}, gains = [];
  for (const x of rows) {
    const role = byRole[Number(x.child)];
    role.calls++;
    total.calls++;
    const before = logs[x.log_alias][x.call_index-2];
    const reason = x.pair !== "eligible" ? x.pair :
      !before || (included && !included.has(before)) ? "outside" : null;
    if (reason) {
      excluded[reason] = (excluded[reason] || 0) + 1;
      continue;
    }
    const di = x.input-before.input, dc = x.cached-before.cached;
    for (const item of [total,role]) {
      item.pairs++;
      item.di += di;
      item.dc += dc;
      item.du += di-dc;
      item.u += x.uncached;
      if (di > 0) {
        item.positive++;
        item.growth += di;
      }
    }
    if (di > 0) gains.push({x,before,di});
  }
  gains.sort((a,b) => b.di-a.di || a.x.timestamp_ms-b.x.timestamp_ms ||
    a.x.log_alias.localeCompare(b.x.log_alias) || a.x.call_index-b.x.call_index);
  return {total,byRole,excluded,gains};
}

function similarGains(gains, target) {
  if (target.x.project_alias === "P00") return [];
  const nearest = [];
  for (const item of gains) {
    const a = item.x, b = target.x;
    if (item === target || a.project_alias !== b.project_alias || a.role !== b.role ||
        a.model !== b.model) continue;
    const distance = Math.abs(item.before.input-target.before.input);
    let i = 0;
    while (i < nearest.length && nearest[i].distance <= distance) i++;
    if (i < 3) {
      nearest.splice(i,0,{item,distance});
      if (nearest.length > 3) nearest.pop();
    }
  }
  return nearest.map(entry => entry.item);
}

function gainButton(box, {x,before,di}) {
  const button = element(box,"button",x.day+" · "+x.project_alias+" · "+x.role+" · "+
    x.log_alias+" #"+n(x.call_index)+" · ΔI +"+n(di),"gainCall");
  button.onclick = () => openRow(x);
  element(box,"small","I "+n(before.input)+" → "+n(x.input)+" · ΔC "+n(x.cached-before.cached)+
    " · U "+n(x.uncached)+" · ΔU "+n(x.uncached-before.uncached));
}

function gainPages(box, gains) {
  const panel = element(box,"details","","gainPages");
  element(panel,"summary",tr("Все приросты входа")+" · "+n(gains.length));
  const toolbar = element(panel,"div","","line");
  const back = element(toolbar,"button",tr("Назад"));
  const status = element(toolbar,"span","");
  status.setAttribute("role","status");
  const next = element(toolbar,"button",tr("Далее"));
  const list = element(panel,"div","","gainList");
  const size = 10;
  function move(offset, focus) {
    list.replaceChildren();
    const end = Math.min(offset+size,gains.length);
    back.disabled = !offset;
    next.disabled = end === gains.length;
    back.onclick = () => move(offset-size,true);
    next.onclick = () => move(offset+size,true);
    status.textContent = n(offset+1)+"–"+n(end)+" / "+n(gains.length);
    for (const item of gains.slice(offset,end)) {
      const card = element(list,"div","","gainCard");
      gainButton(card,item);
      const compare = element(card,"details","");
      element(compare,"summary",tr("Сравнить похожие эпизоды"));
      compare.ontoggle = () => {
        if (!compare.open) return;
        compare.ontoggle = null;
        element(compare,"p",tr("До трёх других приростов в этом обзоре с теми же проектом, ролью и моделью. Ближайшие по размеру входа до прироста."));
        const matches = similarGains(gains,item);
        if (!matches.length) element(compare,"p",tr("Нет похожих эпизодов."));
        for (const match of matches) gainButton(compare,match);
      };
    }
    if (focus) list.querySelector("button").focus();
  }
  move(0,false);
}

let refreshGrowth = () => {};
function setupGrowthWindow(section) {
  if (!D.pair_keys) return;
  const controls = element(section,"div","","line");
  const label = element(controls,"label",tr("Анализ роста"));
  const scope = element(label,"select","");
  scope.id = "growthScope";
  scope.add(new Option(tr("Весь снимок"),"all"));
  scope.add(new Option(tr("Текущая выборка"),"view"));
  const summary = element(section,"div","");
  summary.id = "growthWindow";
  section.insertBefore(controls,$("growthBody"));
  section.insertBefore(summary,$("growthBody"));
  let dirty = true;
  function update() {
    if (!section.open || !dirty) return;
    dirty = false;
    const filtered = scope.value === "view";
    $("growthBody").hidden = filtered;
    const rows = filtered ? view : all;
    const {total,byRole,excluded,gains} = growthWindow(rows);
    summary.replaceChildren();
    if (filtered) {
      element(summary,"p",$("activeScope").textContent || $("selection").textContent);
      if (partial) element(summary,"p",tr("Неполное покрытие"),"checkWarning");
    }
    element(summary,"p",tr("Только исходные соседние вызовы внутри выбранных границ. U учитывает вторые вызовы пар. Разница между ролями не доказывает дублирование."));
    const cards = element(summary,"div","","experimentFields gainStats");
    for (const [i,v] of [total,...byRole].entries()) {
      const card = element(cards,"div","");
      element(card,"b",i ? roles[i-1] : tr("Обе роли"));
      element(card,"p",tr("Вызовы")+" · "+n(v.calls)+" · "+tr("Пар")+" · "+n(v.pairs));
      if (!v.pairs) {
        element(card,"small",tr("Нет сопоставимых пар."));
        continue;
      }
      element(card,"p",tr("С ростом")+" · "+n(v.positive)+" · U "+n(v.u));
      element(card,"p",tr("Рост входа")+" · "+n(v.growth));
      element(card,"small","ΔI "+n(v.di)+" · ΔC "+n(v.dc)+" · ΔU "+n(v.du));
    }
    if (Object.keys(excluded).length) {
      const names = {...pairLabels,outside:tr("Предыдущий вызов вне выборки")};
      element(summary,"p",tr("Вне сравнения")+" · "+Object.entries(excluded)
        .map(([k,count]) => names[k]+" "+n(count)).join(" · "));
    }
    if (gains.length) gainPages(summary,gains);
    else if (total.pairs) element(summary,"p",tr("Вход не увеличивался."));
  }
  section.addEventListener("toggle",update);
  scope.onchange = () => { dirty = true; update(); };
  refreshGrowth = () => { if (scope.value === "view") scope.onchange(); };
}

function setupGrowth() {
  const data = D.context_growth, section = $("growth");
  if (!data) {
    section.hidden = true;
    $("jump").querySelector('a[href="#growth"]').hidden = true;
    return;
  }
  setupGrowthWindow(section);
  const obs = data.observed;
  const labels = {
    user: tr("Сообщения пользователя"), tool: tr("Результаты инструментов"),
    assistant: tr("Сохранённые ответы ассистента"), instructions: tr("Инструкции"),
    unknown: tr("Неизвестный источник"),
  };
  const excluded = pairLabels;
  const reasons = {
    missing: tr("Нет разметки входа"), invalid: tr("Разметка непригодна"),
    partial: tr("Размечена часть прироста"),
  };
  const box = $("growthBody");
  element(box,"p",tr("Весь снимок без фильтров") + " · " + tr("Сопоставимые пары") + " " +
    n(obs.pairs) + " / " + n(all.length) + " · " + tr("С ростом") + " " + n(obs.positive));
  if (partial) element(box,"p",tr("Неполное покрытие"),"checkWarning");
  if (obs.pairs) {
    element(box,"strong",tr("Измеренный рост входа") + " · " + n(obs.growth));
    element(box,"p",tr("Сумма положительных изменений входа в токенах. Рост U при неизменном входе не увеличивает эту сумму."));
    element(box,"p",tr("С учётом уменьшений") + " · ΔI " + n(obs.delta_input) +
      " · ΔC " + n(obs.delta_cached) + " · ΔU " + n(obs.delta_uncached));
    element(box,"small",tr("I — весь вход, C — кеш, U — вход вне кеша. ΔU = ΔI − ΔC."));
  } else element(box,"p",tr("Нет сопоставимых пар."));
  const tools = data.tool_coverage;
  if (!tools) element(box,"p",tr("Старый снимок. Нет раздельных счётчиков событий и непустого текста."),"checkWarning");
  if (tools && obs.pairs) {
    const coverage = element(box,"div","","experimentFields toolCoverage");
    for (const [label,count,growth] of [
      [tr("Событие инструмента"),tools.event_pairs,tools.event_growth],
      [tr("Из них с непустым текстом"),tools.text_pairs,obs.with_tool],
    ]) {
      const card = element(coverage,"div","");
      element(card,"strong",label);
      element(card,"p",tr("Пар") + " · " + n(count) + " (" + pct(count,obs.pairs) + ")");
      element(card,"p",tr("Рост входа") + " · " + n(growth) + " (" + pct(growth,obs.growth) + ")");
    }
    element(box,"small",tr("Доли от всех сопоставимых пар и от всего роста. Событие может не содержать измеримого текста. Показатели пересекаются.") + " " +
      tr("Совпадение по времени не доказывает вклад инструмента."));
  }
  if (data.tool_groups && obs.pairs) toolDiagnostics(box,data.tool_groups,obs);
  if (obs.growth) {
    const signals = element(box,"details","");
    element(signals,"summary",tr("Какие события предшествовали росту"));
    element(signals,"p",tr("Здесь весь прирост пары относится к одной группе событий. Это наблюдение, его нельзя прибавлять к оценкам ниже."));
    for (const [key,value] of Object.entries(data.signals)) {
      const name = key==="mixed" ? tr("Несколько типов") : key==="none" ? tr("Нет распознанных событий") : labels[key];
      element(signals,"p",name+" · "+n(value)+" ("+pct(value,obs.growth)+")");
    }
    element(box,"h3",tr("Оценка по источникам"));
    element(box,"small",tr("Оценки зависят от разметки журнала. Ошибки в названиях источников могут остаться незамеченными."));
    const totals = {...data.estimates,unknown:data.unknown};
    const legend = element(box,"div","","growthBars");
    for (const [key,total] of Object.entries(totals)) {
      const row = element(legend,"div","");
      const label = labels[key] + " · " + (total || key==="unknown" ?
        n(total) + " (" + pct(total,obs.growth) + ")" : "—");
      element(row,"span",label);
      const meter = element(row,"meter","");
      meter.max = obs.growth;
      meter.value = total;
      meter.setAttribute("aria-label",label);
      if (key === "unknown") row.className = "unknownGrowth";
    }
    element(box,"p",tr("Доли рассчитаны от всего роста. Прочерк означает отсутствие подтверждённых диапазонов токенов. Без разметки источники остаются неизвестными."));
    for (const [key,value] of Object.entries(data.unknown_reasons))
      element(box,"p",reasons[key]+" · "+n(value));
  }
  if (Object.keys(data.excluded).length) {
    const details = element(box,"details","");
    element(details,"summary",tr("Исключённые вызовы")+" · "+n(all.length-obs.pairs));
    for (const [key,count] of Object.entries(data.excluded))
      element(details,"p",excluded[key]+" · "+n(count));
  }
  if (data.peaks.length) element(box,"h3",tr("Крупнейшие приросты входа"));
  for (const peak of data.peaks) {
    const row = logs[peak.stream]?.[peak.index-1];
    if (!row) continue;
    const card = element(box,"div","","growthPeak");
    element(card,"button",peak.stream+" · #"+n(peak.index)+" · ΔI +"+n(peak.growth)).onclick = () => openRow(row);
    element(card,"p","ΔC "+n(peak.delta_cached)+" · ΔU "+n(peak.delta_uncached));
    element(card,"small",Object.entries({...peak.estimates,unknown:peak.unknown})
      .filter(([,value])=>value).map(([k,v])=>labels[k]+" "+n(v)).join(" · "));
  }
}

function setupCalendar() {
  const history = D.experiments, info = $("calendarInfo");
  if (!history) {
    info.textContent = D.demo ? tr("Для примеров запустите demo --include-experiments.") :
      tr("История не включена. При следующем сканировании добавьте --include-experiments.");
    return;
  }
  const timeline = history.timeline || [];
  const project = $("calendarProject"), state = $("calendarState");
  const statuses = {active: tr("Активен"), cancelled: tr("Отменён"), finished: tr("Завершён")};
  const names = new Map(fixed.map(p => [p.alias, label(p)]));
  info.textContent = (D.demo ? tr("Синтетические примеры.") + " " : "") +
    tr("По дате начала · весь снимок. Две недели по 168 часов. Проверка запускается вручную.") +
    " " + df.format(D.generated_ms) + " · " + D.timezone;
  if (history.incompatible.length) element(info, "span", " " + tr("Несовместимые записи скрыты."));
  if (!timeline.length) {
    $("calendarCount").textContent = tr("Нет экспериментов для этих проектов и источника.");
    return;
  }
  $("calendarFilters").hidden = false;
  project.add(new Option(tr("Все проекты"), ""));
  for (const id of new Set(timeline.map(x => x.project))) project.add(new Option(names.get(id) || id, id));
  state.add(new Option(tr("Все состояния"), ""));
  for (const [key, text] of Object.entries(statuses)) state.add(new Option(text, key));
  const ranking = document.createElement("div");
  ranking.id = "fieldRanking";
  $("timeline").before(ranking);
  function rank(rows) {
    ranking.replaceChildren();
    const latest = new Map();
    for (const x of rows) {
      if (x.state !== "finished" || x.due > D.generated_ms || x.status === "observing") continue;
      const key = x.project + "/" + x.action;
      if (!latest.has(key) || latest.get(key).start < x.start) latest.set(key,x);
    }
    const scores = [];
    for (const x of latest.values()) {
      const delta = x.personal?.median_u_delta;
      const base = x.samples?.[0]?.median_u;
      const valid = !x.personal?.blockers?.length && ["same","better"].includes(x.quality) && Number.isFinite(delta) && base > 0;
      if (valid || x.quality === "worse")
        scores.push({x, pct: valid ? 100*delta/base : null});
    }
    if (!scores.length) return;
    element(ranking,"strong",tr("Последняя завершённая проверка каждого правила по проектам"));
    element(ranking,"p",tr("По изменению медианы U на задачу. Сравнение недель не доказывает эффект правила."));
    for (const {x,pct} of scores.sort((a,b)=>(a.pct ?? Infinity)-(b.pct ?? Infinity))) {
      const warning = pct === null || pct > 0;
      const text = pct === null ? tr("Качество хуже") : (pct>0?"+":"")+n(pct)+"%";
      element(ranking,"p",(names.get(x.project)||x.project)+" · "+actionNames[x.action]+" · "+text,warning?"checkWarning":"");
      if (warning) element(ranking,"small",tr("Проверьте состав задач и действующее правило. Если ухудшение подтвердится, согласуйте откат через experiment revert. Автоматических изменений нет."));
    }
  }
  function display() {
    const list = $("timeline");
    list.replaceChildren();
    const rows = timeline.filter(x => (!project.value || x.project === project.value)
      && (!state.value || x.state === state.value));
    rank(rows);
    $("calendarCount").textContent = tr("Экспериментов") + " · " + n(rows.length);
    for (const x of rows) {
      const card = element(list, "li", "");
      card.dataset.state = x.state;
      const header = element(card, "div", "", "line");
      element(header, "strong", (names.get(x.project) || x.project) + " · " + actionNames[x.action]);
      element(header, "b", statuses[x.state]);
      element(card, "p", tr("Начало") + " · " + df.format(x.start));
      if (x.state === "cancelled") {
        if (x.cancelled) element(card, "p", tr("Отмена") + " · " + df.format(x.cancelled));
        continue;
      }
      setupTrends(card, x);
      if (x.samples) {
        const weeks = element(card,"div","","experimentFields personalWeeks");
        x.samples.forEach((sample,i) => {
          const cell = element(weeks,"div","");
          element(cell,"strong",i ? tr("Неделя наблюдения") : tr("Исходная неделя"));
          const end = i ? (x.state === "active" ? x.checked : x.due) : x.start;
          element(cell,"small",df.format(i ? x.start : x.start-604800000)+" → "+(end ? df.format(end) : "—"));
          element(cell,"p",tr("Прочитано файлов, %")+" · "+(sample.coverage == null ? "—" : n(100*sample.coverage)));
          element(cell,"p",tr("Медиана U на задачу")+" · "+(sample.median_u == null ? "—" : n(sample.median_u)));
          if (sample.partial) element(cell,"small",tr("Неполное покрытие"));
        });
      }
      if (x.state === "active" || x.due > D.generated_ms || x.status === "observing") {
        element(card, "p", (x.due > D.generated_ms ? tr("Проверить после") : tr("Пора проверить")) +
          " " + df.format(x.due));
        if (x.progress) {
          element(card, "p", tr("Промежуточный замер") + " · " + df.format(x.checked) +
            " · " + tr("Задачи") + " " + n(x.progress.tasks) +
            (x.action === "trim-output" ? " · " + tr("Переходы") + " " + n(x.progress.eligible) : "") +
            (x.progress.partial ? " · " + tr("Неполное покрытие") : ""));
        }
        if (x.due > D.generated_ms)
          element(card, "p", tr("До проверки, ч") + " · " + n(Math.ceil((x.due-D.generated_ms)/3600000)));
        if (x.due <= D.generated_ms && !D.demo)
          element(card, "code", "ai-black-box experiment check E_ID --project . --json");
        continue;
      }
      const trim = x.action === "trim-output";
      const [before,after] = x.samples;
      const counts = key => n(before[key]) + " / " + n(after[key]);
      element(card, "p", tr("Задач до / после") + " · " + counts("tasks") +
        (trim ? " · " + tr("Переходов до / после") + " · " + counts("eligible") : ""));
      if (x.legacy) element(card,"p",tr("Архивный замер. Сопоставимость моделей и состава задач не проверялась."));
      const reasons = {
        partial:tr("Неполное покрытие"), few_tasks:tr("Меньше 10 завершённых задач"),
        few_transitions:tr("Меньше 10 подходящих переходов"), missing_metric:tr("Нет основной метрики"),
        coverage_gap:tr("Покрытие различается более чем на 10 п. п."),
        model_mix:tr("Изменился состав моделей"), unknown_models:tr("Неизвестна модель более чем у 10% вызовов"),
        task_mix:tr("Изменился состав задач по числу вызовов"),
        intensity:tr("Число задач различается более чем вдвое"),
        profile_missing:tr("Для сравнения нужна новая база"),
        quality_worse:tr("Качество хуже"),
        quality_unknown:tr("Качество не оценено"),
        usage_missing:tr("Нет данных о расходе на задачу"),
        incomplete_coverage:tr("Прочитаны не все файлы или данные неполны"),
      };
      const quality = {better:tr("Лучше"), same:tr("Без изменений"), worse:tr("Качество хуже"), unknown:tr("Нет оценки")};
      element(card, "p", tr("Качество") + " · " + quality[x.quality]);
      const blockers = x.personal?.blockers ?? x.reasons ?? [];
      if (blockers.length)
        element(card,"p",blockers.map(k => reasons[k]).filter(Boolean).join(" · "),"checkWarning");
      const change = x.personal?.median_u_delta;
      showRework(card,x,blockers);
      const verdict = element(card,"div","","personalResult");
      if (change == null) {
        element(verdict,"b",tr("Для оценки расхода не хватает данных."));
      } else {
        element(verdict,"b",tr("Условия сравнения выполнены"));
        const relative = before.median_u ? " ("+n(100*change/before.median_u)+"%)" : "";
        element(verdict,"p",tr("Изменение медианы U на задачу")+" · "+(change>0?"+":"")+n(change)+relative);
      }
      element(verdict,"p",tr("Сравнение недель не подтверждает экономию."));
      if (x.models_pp != null || x.sizes_pp != null) {
        const checks=element(card,"details","","comparability");
        element(checks,"summary",tr("Сопоставимость и контрольные показатели"));
        element(checks,"p",tr("Различие долей, п. п. · модели / группы задач") + " · " +
          n(x.models_pp) + " / " + n(x.sizes_pp));
        element(checks,"p",tr("Порог для каждого распределения — 25 п. п. Группы по числу вызовов в задаче — 1, 2–5, 6–20, 21 и более."));
        for (const [key,title] of [["median_u",tr("Медиана U на задачу")],["median_output",tr("Медиана выхода на задачу")],["excluded_tasks",tr("Исключено задач")]])
          element(checks,"p",title+" · "+counts(key));
        element(checks,"p",tr("Доля U субагентов, %") + " · " + x.samples.map(v => v.child_share == null ? "—" : n(100*v.child_share)).join(" / "));
      }
      if (x.status === "incomparable") {
        element(card,"b",tr("Несопоставимо"));
        continue;
      }
      if (x.status === "insufficient" || x.baseline == null || x.observed == null) {
        element(card, "b", tr("Недостаточно сопоставимых данных"));
        continue;
      }
      if (x.quality === "unknown")
        element(card, "p", tr("Оцените качество при повторной проверке. Изменение метрики не доказывает пользу."));
      if (!trim && x.action !== "checkpoints") continue;
      const metric = trim ? tr("Доля крупных выводов, %") : tr("Сжатий на 100 задач");
      element(card, "b", metric+" · "+n(x.baseline)+" → "+n(x.observed));
      if (x.delta != null && x.status !== "quality_warning")
        element(card, "p", tr("Изменение") + " · " + (x.delta > 0 ? "+" : "") + n(x.delta) +
          (trim ? tr(" п. п.") : "") + (x.relative_pct == null ? "" : " (" + n(x.relative_pct) + "%)"));
      if (x.delta < 0 && before.median_u != null && after.median_u > before.median_u)
        element(card, "p", tr("Основная метрика снизилась, но медиана U выросла. Проверьте задачи перед решением."), "checkWarning");
    }
  }
  project.onchange = state.onchange = display;
  display();
}

function showHistory() {
  const box = $("checks"),
    history = D.experiments;
  box.replaceChildren();
  $("snapshot").textContent =
    tr("Снимок создан ") +
    df.format(D.generated_ms) +
    " · " +
    D.timezone +
    tr(". Данные обновляются при новом сканировании.");
  if (!history) {
    element(
      box,
      "p",
      D.demo
        ? tr("Демо. Личная история не загружается.")
        : tr("История не включена. При следующем сканировании добавьте --include-experiments."),
    );
    return;
  }
  const states = {
    decreased: tr("Снизилось"),
    increased: tr("Выросло"),
    unchanged: tr("Без изменений"),
    quality_warning: tr("Качество хуже"),
    insufficient: tr("Мало данных"),
    observing: tr("Наблюдение"),
    incomparable: tr("Несопоставимо"),
  };
  const quality = {
    unknown: tr("Нет оценки"),
    better: tr("Лучше"),
    same: tr("Без изменений"),
    worse: tr("Хуже"),
  };
  const active = fixed.filter((p) => history.active[p.alias]);
  for (const p of active) {
    const x = history.active[p.alias];
    element(
      box,
      "p",
      label(p) +
        " · " +
        actionNames[x.action] +
        " · " +
        (D.generated_ms >= x.due ? tr("Пора проверить") : tr("Проверить после")) +
        " " +
        df.format(x.due) +
        " · " +
        D.timezone,
    );
  }
  if (history.incompatible.length)
    element(
      box,
      "p",
      tr("Есть несовместимые замеры. Изменилась версия правил или привязки проекта. Нужна новая база."),
    );
  const checked = fixed.filter((p) => history.finished[p.alias]);
  if (!checked.length)
    element(box, "p", tr("Нет завершённых проверок для проектов этого снимка."));
  else {
    const table = element(box, "div", "");
    table.innerHTML = tbl(
      [
        tr("Проект"),
        tr("Действие"),
        tr("Задач до / после"),
        tr("Переходов до / после"),
        tr("Изменение"),
        tr("Итог"),
        tr("Качество"),
      ],
      checked.map((p) => {
        const x = history.finished[p.alias],
          trim = x.action === "trim-output";
        const counts = (k) => x.samples.map((v) => n(v[k])).join(" / ");
        const partial = x.samples.some((v) => v.partial);
        const missing = x.samples.some(
          (v) => v.tasks == null || (trim && v.eligible == null),
        );
        const small = x.samples.some(
          (v) => v.tasks < 10 || (trim && v.eligible < 10),
        );
        const reason = missing
          ? tr("Повторите проверку для размера выборки")
          : partial
            ? tr("Неполное покрытие")
            : small || x.status === "insufficient"
              ? tr("Мало данных")
              : null;
        const unit = trim
          ? tr(" п. п.")
          : x.action === "checkpoints"
            ? tr(" сжатий на 100 задач")
            : tr(" токенов вне кеша на задачу");
        return [
          p.alias,
          actionNames[x.action],
          counts("tasks"),
          trim ? counts("eligible") : "—",
          reason || x.delta == null ? "—" : n(x.delta) + unit,
          reason || states[x.status],
          quality[x.quality],
        ];
      }),
    );
    element(
      box,
      "p",
      tr("Показана последняя проверка каждого проекта. Нужны 10 завершённых задач в каждом окне и для сокращения вывода ещё по 10 подходящих переходов. Разница не доказывает экономию подписки. Учитывайте качество работы."),
    );
  }
  element(
    box,
    "p",
    tr("В терминале соответствующего проекта найдите ID опыта и подставьте его вместо E_ID. Используйте тот же источник журналов."),
  );
  for (const op of ["list", "check E_ID"])
    element(
      box,
      "code",
      "ai-black-box experiment " + op + " --project . --json",
    );
}
$("compareProjects").onclick = () => {
  const [lo, mid, hi] = D.comparisons.bounds;
  // Count distinct observed task IDs per project and week before completion checks.
  const observed = new Map(fixed.map((p) => [p.alias, [new Set(), new Set()]]));
  const unkeyed = [0, 0];
  const complete = [lo >= start, mid >= start];
  for (const x of all) {
    const t = x.timestamp_ms,
      pair = observed.get(x.project_alias);
    if (!pair || t < lo || t >= hi) continue;
    const i = t < mid ? 0 : 1;
    if (x.task_alias) pair[i].add(x.task_alias);
    else unkeyed[i]++;
  }
  $("windowDates").textContent =
    tr("Фиксированные недели · Медиана U на задачу · ") +
    date(lo) +
    " – " +
    shift(date(mid), -1) +
    tr(" и ") +
    date(mid) +
    " – " +
    shift(date(hi), -1) +
    tr(". Все определённые проекты без фильтров. Вызовов без ключа задачи до / после · ") +
    unkeyed.map((v, i) => (complete[i] ? n(v) : "—")).join(" / ") +
    "." + weekWarning;
  $("projectWeeks").innerHTML = tbl(
    [
      tr("Проект"),
      tr("До · задач"),
      tr("U до"),
      tr("После · задач"),
      tr("U после"),
      tr("Изменение"),
      tr("Исключено задач до / после"),
    ],
    fixed.map((p) => {
      const [a, b] = p.weeks;
      const delta =
        a.n >= 10 && b.n >= 10
          ? a.median
            ? ((b.median / a.median - 1) * 100).toFixed(1).replace(".", language === "ru" ? "," : ".") +
              "%"
            : n(b.median - a.median) + " U"
          : tr("Мало данных");
      const excluded = observed
        .get(p.alias)
        .map((v, i) => (complete[i] ? n(v.size - p.weeks[i].n) : "—"));
      return [
        p.alias,
        complete[0] ? a.n : "—",
        n(a.median),
        complete[1] ? b.n : "—",
        n(b.median),
        delta,
        excluded.join(" / "),
      ];
    }),
  );
  if (lo < start) {
    $("windowDates").textContent +=
      tr(" Снимок короче 14 полных дней. Для полного сравнения расширьте период сканирования.");
    $("projectWeeks").setAttribute("aria-label", tr("Неполные недели"));
  }
  showHistory();
  for (const table of document.querySelectorAll("#comparison tbody"))
    for (const row of table.rows) {
      const p = fixed.find((p) => p.alias === row.cells[0].textContent);
      row.cells[0].textContent = label(p);
    }
  $("comparison").showModal();
};

// Store only option positions and ISO dates for this generated snapshot.
const linkIssues = {
  missing: tr("Родительский поток не найден"),
  cycle: tr("Цикл разомкнут"),
  conflict: tr("Противоречивые метаданные"),
};

function delegationTree(groups) {
  const nodes = new Map(D.groups.map(g => [g.log_alias,
    {...g, own:0, peaks:0, peakU:0, ...groups.get(g.log_alias), kids:[], descendants:0, visible:false}]));
  const stack = [];
  for (const node of nodes.values()) {
    if (node.parent) nodes.get(node.parent).kids.push(node);
    else stack.push(node);
  }
  stack.sort((a,b) => b.group_alias.localeCompare(a.group_alias));
  const order = [];
  while (stack.length) {
    const node = stack.pop();
    order.push(node);
    for (let i=node.kids.length-1;i>=0;i--) stack.push(node.kids[i]);
  }
  // Propagate each subtree exactly once, including zero-U calls and empty ancestors.
  for (let i=order.length-1;i>=0;i--) {
    const node = order[i];
    node.visible ||= groups.has(node.log_alias);
    if (node.parent) {
      const parent = nodes.get(node.parent);
      parent.visible ||= node.visible;
      parent.descendants += node.own + node.descendants;
    }
  }
  const tree = [];
  for (const g of order) {
    if (!g.visible) continue;
    let name = g.parent ? g.parent+" → "+tr("Дочерний поток ")+g.log_alias :
      '<button data-g="'+g.group_alias+tr('">Весь диалог ')+g.group_alias+tr("</button> · Поток ")+g.log_alias;
    const issue = g.link_issue || (g.orphan ? "missing" : "");
    if (issue) name += " · "+linkIssues[issue];
    tree.push([name,n(g.own),n(g.descendants),n(g.peaks)+" / "+n(g.peakU)]);
  }
  $("tree").innerHTML = tbl([tr("Диалог и поток"),tr("Свой U"),tr("Потомки"),"A–C / U"],tree);
}

// Use the original adjacent calls, even when the visible rows are re-sorted.
function* delegationPieces(run) {
  const [a,b] = run.evidence;
  const l=logs[a.stream], m=logs[b.stream];
  let i=a.first, j=b.first, index=0;
  while (i<a.last && j<b.last) {
    const from=Math.max(l[i-1].timestamp_ms,m[j-1].timestamp_ms);
    const x=l[i].timestamp_ms, y=m[j].timestamp_ms, to=Math.min(x,y);
    if (to>from) {
      yield {from,to,i,j,similarity:run.similarity?.[index]};
      index++;
    }
    if (x<=y) i++;
    if (y<=x) j++;
  }
}

let refreshQueue = () => {};
function setupQueue(panel,data,relations) {
  const queue=element(panel,"details","");
  panel.insertBefore(queue,$("delegationBody"));
  queue.id="reviewQueue";
  element(queue,"summary",tr("Очередь проверки пересечений"));
  const scope=element(queue,"p","");
  const fields=element(queue,"div","","experimentFields");
  function picker(id,label) {
    const el=element(element(fields,"label",label),"select","");
    el.id=id;
    return el;
  }
  const task=picker("queueTask",tr("Проект · диалог · задача"));
  const relation=picker("queueRelation",tr("Тип связи"));
  relation.add(new Option(tr("Все связи"),""));
  for (const [key,name] of Object.entries(relations)) relation.add(new Option(name,key));
  const sort=picker("queueSort",tr("Сначала"));
  sort.add(new Option(tr("Длинные пересечения"),"duration"));
  sort.add(new Option(tr("Больше U в конце интервалов"),"u"));
  let signal;
  if (data.similarity_version) {
    sort.add(new Option(tr("Больше совпадений"),"matches"));
    signal=picker("queueSignal",tr("Результат сравнения"));
    signal.add(new Option(tr("Все фрагменты"),""));
    signal.add(new Option(tr("Только совпадения"),"match"));
    signal.add(new Option(tr("Нет данных для сравнения"),"missing"));
    signal.onchange=select;
  }
  else element(queue,"p",tr("Для сравнения обращений и вывода создайте отчёт с --similarity."));
  // A verdict belongs to a single fragment in this open report. Keep it
  // separate from report data, saved filters and project actions.
  const verdicts=new Map();
  const labels=[
    ["",tr("Не проверено")],
    ["setup",tr("Общая подготовка")],
    ["independent",tr("Независимая проверка")],
    ["waiting",tr("Ожидание")],
    ["repeat",tr("Подтверждённая повторная работа")],
    ["unknown",tr("Недостаточно данных")],
  ];
  const review=picker("queueReview",tr("Фильтр по оценке"));
  review.add(new Option(tr("Все оценки"),"*"));
  for (const [id,label] of labels) review.add(new Option(label,id));
  review.onchange=select;
  const guide=element(queue,"details","");
  element(guide,"summary",tr("Как различать результаты проверки"));
  element(guide,"p",tr("Общая подготовка даёт исходные данные для разных задач. Независимая проверка повторяет шаг для контроля. Если ветвь ждала ответа, выберите ожидание."));
  element(guide,"p",tr("Подтверждайте повторную работу только после сверки целей и результатов обеих ветвей. Если известны лишь совпадения, выберите «Недостаточно данных»."));
  const summary=element(queue,"p","");
  summary.id="reviewSummary";
  summary.setAttribute("role","status");
  element(queue,"p",tr("Оценки исчезнут при перезагрузке или смене языка. Они не разрешают правки проекта."));
  const limits=element(queue,"small","");
  const nav=element(queue,"div","","line");
  const prev=element(nav,"button",tr("Назад"));
  const count=element(nav,"span","");
  count.setAttribute("role","status");
  const next=element(nav,"button",tr("Далее"));
  prev.id="queuePrev";
  next.id="queueNext";
  const jump=element(element(nav,"label",tr("Страница")),"input","");
  jump.id="queuePage";
  jump.type="number";
  jump.min="1";
  jump.onchange=()=>{
    if (jump.value && jump.validity.valid) display((jump.valueAsNumber-1)*size);
    else jump.value=String(1+offset/size);
  };
  const cards=element(queue,"div","");
  const size=6;
  let dirty=true, offset=0, candidates=[], rows=[], filtered=[];
  const time=ms=>df.format(ms)+"."+String(ms%1000).padStart(3,"0");
  // Build immutable fragments only when the queue is first opened. Each
  // fragment keeps its identity through period, sort and verdict changes.
  let fragments, boundaries;
  const scopes=new WeakMap();
  function buildFragments() {
    fragments=[];
    for (const e of data.episodes) {
      const key=[e.project,e.dialog,e.task].join(" · ");
      for (const r of e.runs || []) {
        const [a,b]=r.evidence.map(side=>logs[side.stream]);
        for (const f of delegationPieces(r)) {
          const left=a[f.i], right=b[f.j];
          const sim=f.similarity;
          const matches=sim && (sim.requests!==null || sim.outputs!==null)
            ? Number(sim.requests===true)+Number(sim.outputs===true) : -1;
          fragments.push({index:fragments.length,key,relation:e.relation,left,right,from:f.from,to:f.to,
            startLeft:a[f.i-1][queueIndex],startRight:b[f.j-1][queueIndex],
            duration:f.to-f.from,u:left.uncached+right.uncached,matches,sim});
        }
      }
    }
    fragments.sort((a,b)=>b.duration-a.duration || a.from-b.from);
    // Read four adjacent integers per fragment on each scope change.
    if (largeReport) {
      boundaries = new Uint32Array(fragments.length * 4);
      let i = 0;
      for (const f of fragments) {
        boundaries[i++] = f.startLeft;
        boundaries[i++] = f.startRight;
        boundaries[i++] = f.left[queueIndex];
        boundaries[i++] = f.right[queueIndex];
      }
    }
  }
  function scopeRows() {
    if ($("dateError").textContent || !view.length) return {items:[],tasks:new Set()};
    const saved=scopes.get(view);
    if (saved) return saved;
    const full=view.length===all.length;
    let visible=selectionMasks.get(view);
    if (!full && !visible) {
      visible=new Uint8Array(all.length);
      for (const x of view) visible[x[queueIndex]]=1;
    }
    const items=full ? fragments : [];
    const tasks=new Set();
    for (let i=0; i<fragments.length; i++) {
      const f = fragments[i];
      if (visible) {
        const j = 4*i;
        const included = boundaries
          ? visible[boundaries[j]] && visible[boundaries[j+1]] &&
            visible[boundaries[j+2]] && visible[boundaries[j+3]]
          : visible[f.startLeft] && visible[f.startRight] &&
            visible[f.left[queueIndex]] && visible[f.right[queueIndex]];
        if (!included) continue;
        items.push(f);
      }
      tasks.add(f.key);
    }
    const result={items,tasks};
    scopes.set(view,result);
    return result;
  }
  function collect() {
    if (!queue.open || !dirty) return;
    dirty=false;
    if (!fragments) buildFragments();
    const {items,tasks}=scopeRows();
    candidates=items;
    const excluded=fragments.length-items.length;
    const chosen=task.value;
    const options = document.createDocumentFragment();
    options.append(new Option(tr("Все задачи"),""));
    for (const key of [...tasks].sort()) options.append(new Option(key,key));
    task.replaceChildren(options);
    if (tasks.has(chosen)) task.value=chosen;
    scope.textContent=tr("Фильтры отчёта")+" · "+($("fproject_alias").value || tr("Все проекты"))+
      " · "+($("d0").value || first)+" — "+($("d1").value || last)+". "+
      tr("Скрыты фрагменты с границами вне выборки")+" · "+n(excluded);
    limits.textContent=tr("Исключено во всём снимке")+" · "+tr("Ненадёжная связь")+" · "+
      n(data.coverage.unreliable || 0)+" "+tr("вызовов")+" · "+tr("Разрывы интервалов")+" · "+n(data.coverage.breaks || 0);
    select();
  }
  function select() {
    const chosen=task.value, type=relation.value, match=signal?.value, order=sort.value;
    filtered=chosen || type || match ? candidates.filter(x=>(!chosen || chosen===x.key) &&
      (!type || type===x.relation) &&
      (!match || (match==="match" ? x.matches>0 : x.matches<0))) : candidates;
    if (order!=="duration") {
      if (filtered===candidates) filtered=candidates.slice();
      filtered.sort((a,b)=>b[order]-a[order] || a.from-b.from || a.index-b.index);
    }
    updateReview(0);
  }
  function updateReview(start) {
    const totals=new Map(labels.map(([id])=>[id,0]));
    const selected=review.value;
    if (!verdicts.size) {
      totals.set("",filtered.length);
      rows=selected==="*" || selected==="" ? filtered : [];
    } else {
      rows=selected==="*" ? filtered : [];
      for (const x of filtered) {
        const id=verdicts.get(x) || "";
        totals.set(id,totals.get(id)+1);
        if (selected===id) rows.push(x);
      }
    }
    for (const [i,[id,label]] of labels.entries())
      review.options[i+1].text=label+" · "+n(totals.get(id));
    summary.textContent=tr("Проверено до фильтра по оценке")+" · "+
      n(filtered.length-totals.get(""))+" / "+n(filtered.length);
    if (start!==null) display(Math.min(start,Math.max(0,Math.floor((rows.length-1)/size)*size)));
  }
  function display(start) {
    offset=start;
    cards.replaceChildren();
    count.textContent=rows.length ? n(offset+1)+"–"+n(Math.min(rows.length,offset+size))+" / "+n(rows.length) : tr("Нет пересечений в выборке");
    jump.disabled=!rows.length;
    jump.max=String(Math.max(1,Math.ceil(rows.length/size)));
    jump.value=String(1+offset/size);
    prev.disabled=!offset;
    next.disabled=offset+size>=rows.length;
    for (const row of rows.slice(offset,offset+size)) {
      const card=element(cards,"article","","queueCard");
      element(card,"h4",row.key+" · "+relations[row.relation]);
      element(card,"p",time(row.from)+" → "+time(row.to)+" · "+D.timezone);
      const metrics=element(card,"div","","queueMetrics");
      const result=v=>v===null?tr("Нет данных для сравнения"):v?tr("Совпадение"):tr("Нет совпадения");
      const values={duration:n(row.duration/1000)+" "+tr("сек."),u:"U "+n(row.u)};
      if (row.sim) values.matches=tr("Обращения")+" · "+result(row.sim.requests)+" / "+tr("Вывод инструментов")+" · "+result(row.sim.outputs);
      element(metrics,"strong",values[sort.value]);
      for (const [key,value] of Object.entries(values)) if (key!==sort.value) element(metrics,"span",value);
      const sides=element(card,"div","","experimentFields");
      for (const end of [row.left,row.right]) {
        const side=element(sides,"div","","queueSide");
        element(side,"strong",end.log_alias);
        for (const call of [logs[end.log_alias][end.call_index-2],end]) {
          const button=element(side,"button",(call===end?tr("Конец"):tr("Начало"))+" #"+n(call.call_index));
          button.setAttribute("aria-label",end.log_alias+" · "+button.textContent);
          button.onclick=()=>openRow(call);
        }
      }
      const verdict=element(element(card,"label",tr("Ваша оценка фрагмента")),"select","","queueVerdict");
      for (const [id,label] of labels) verdict.add(new Option(label,id));
      verdict.value=verdicts.get(row) || "";
      verdict.onchange=()=>{
        if (verdict.value) verdicts.set(row,verdict.value);
        else verdicts.delete(row);
        const removed=review.value!=="*" && review.value!==verdict.value;
        updateReview(removed ? offset : null);
        if (removed) (cards.querySelector(".queueVerdict") || review).focus();
      };
      element(card,"small",tr("Время может включать ожидание. U двух завершающих вызовов может повторяться. Проверьте цель обеих ветвей."));
    }
  }
  prev.onclick=()=>display(offset-size);
  next.onclick=()=>display(offset+size);
  task.onchange=relation.onchange=sort.onchange=select;
  queue.ontoggle=collect;
  refreshQueue=()=>{dirty=true;collect();};
}

function setupDelegation() {
  const data = D.delegation, panel = $("delegation");
  if (!data) {
    panel.hidden = true;
    $("jump").querySelector('a[href="#delegation"]').hidden = true;
    return;
  }
  panel.ontoggle = () => {
    if (!panel.open) return;
    panel.ontoggle = null;
    const body = $("delegationBody"), coverage = data.coverage;
    const nodes = new Map(D.groups.map(g=>[g.log_alias,g]));
    const dialogs = new Map();
    for (const g of D.groups) {
      if (!dialogs.has(g.group_alias)) dialogs.set(g.group_alias,{nodes:[],episodes:[],own:0});
      const dialog = dialogs.get(g.group_alias);
      dialog.nodes.push(g);
      dialog.own += g.own;
    }
    for (const e of data.episodes) dialogs.get(e.dialog).episodes.push(e);
    element(body,"p",tr("Весь снимок без фильтров")+" · "+tr("Задач с интервалами нескольких потоков")+" "+n(data.shared_tasks)+
      " · "+tr("С пересечением")+" "+n(data.overlapping_tasks)+" · "+tr("Пар потоков по задачам")+" "+n(data.episodes.length));
    if (partial) element(body,"p",tr("Неполное покрытие"),"checkWarning");
    element(body,"p",tr("Сравниваются соседние вызовы одного хода с интервалом до пяти минут в одной задаче и проекте. Соседние фрагменты без паузы образуют участок. Длительности разных пар могут пересекаться. Внутри интервала могло быть ожидание."));
    element(body,"small",tr("Вызовы в диалогах без ветвления")+" "+n(coverage.single || 0)+" · "+
      tr("Ненадёжная связь")+" "+n(coverage.unreliable || 0)+" · "+tr("Нет проекта или задачи")+" "+n(coverage.missing || 0));
    element(body,"p",tr("Доля субагентов и совпадение по времени не доказывают дублирование. Сравните задания и результаты обоих потоков."));
    if (!dialogs.size) return;
    const filter = element(body,"label",tr("Диалог и число пересечений"));
    const select = element(filter,"select","");
    select.id = "delegationDialog";
    for (const [id,d] of [...dialogs].sort((a,b)=>b[1].episodes.length-a[1].episodes.length || b[1].own-a[1].own))
      select.add(new Option(id+" · "+n(d.episodes.length)+" · U "+n(d.own),id));
    const relations = {direct:tr("Родитель и субагент"),siblings:tr("Субагенты одного родителя"),branches:tr("Другие ветви")};
    setupQueue(panel,data,relations);
    let selectedScope = "snapshot";
    function comparison(parent,task) {
      if (!data.snapshot) return;
      const scopes = {
        snapshot:[tr("Весь снимок"),data.snapshot],
        dialog:[tr("Весь диалог")+" · "+select.value,data.dialogs[select.value]],
      };
      if (task) scopes.task = [tr("Проект и задача")+" · "+task.project+" / "+task.task,task.comparison];
      const panel = element(parent,"div","","branchComparison");
      const scope = element(element(panel,"label",tr("Сравнение ветвей")),"select","");
      scope.id = "branchScope";
      for (const [key,[name]] of Object.entries(scopes)) scope.add(new Option(name,key));
      scope.value = scopes[selectedScope] ? selectedScope : "dialog";
      const box = element(panel,"div","");
      box.setAttribute("aria-live","polite");
      function show() {
        box.replaceChildren();
        const result = scopes[scope.value][1];
        element(box,"p",tr("Весь U в выбранных границах")+" · "+n(result.scope_uncached));
        for (const [key,title] of Object.entries({all:tr("Все связи"),...relations})) {
          const v = result[key];
          const row = element(box,"div","","branchRow");
          row.dataset.relation = key;
          element(row,"strong",title);
          for (const [label,value] of [
            [tr("Пары"),n(v.pairs)],
            [tr("Участки"),n(v.intervals)],
            [tr("Время без повторов"),n(v.union_ms/1000)+" "+tr("сек.")],
            [tr("Пик потоков"),n(v.peak_streams)],
            [tr("Вызовы"),n(v.calls)],
            [tr("U пересечений"),n(v.uncached)],
          ]) {
            const field = element(row,"div","");
            element(field,"small",label);
            element(field,"span",value);
            if (label===tr("Время без повторов") && v.union_ms>=60000) {
              const seconds = Math.floor(v.union_ms/1000);
              const clock = [Math.floor(seconds/3600),Math.floor(seconds/60)%60,seconds%60];
              element(field,"small",clock.map(x=>String(x).padStart(2,"0")).join(":")+" "+tr("ч:мм:сс"));
            }
          }
        }
      }
      scope.onchange = () => {selectedScope = scope.value; show();};
      show();
      element(panel,"small",tr("Пик учитывает разные потоки, участвующие в пересечениях одновременно. Общие промежутки времени и завершающие вызовы учитываются один раз. Строки могут пересекаться, поэтому их нельзя складывать."));
      element(panel,"small",tr("U пересечений включает весь вход вне кеша завершающих вызовов исходных интервалов. Этот показатель не измеряет экономию."));
    }
    const facts = element(body,"div","");
    const path = id => {
      const chain = [];
      while (id) {
        chain.push(id);
        id = nodes.get(id).parent;
      }
      return chain.reverse().join(" → ");
    };
    function update() {
      facts.replaceChildren();
      const d = dialogs.get(select.value);
      const root = d.nodes.find(g=>!g.parent);
      const cards = element(facts,"div","","experimentFields gainStats");
      for (const [label,value] of [[tr("Весь диалог"),d.own],[tr("Свой U")+" · "+root.log_alias,root.own],[tr("Потомки"),root.children]]) {
        const card = element(cards,"div","");
        element(card,"small",label);
        element(card,"strong","U "+n(value));
      }
      element(facts,"small",tr("Итог равен сумме собственного U всех потоков. Вложенные суммы уже входят в итог."));
      const links = element(facts,"details","");
      element(links,"summary",tr("Связи потоков")+" · "+n(d.nodes.length));
      for (const g of d.nodes) {
        const row = element(links,"div","","line");
        element(row,"span",(g.parent ? g.parent+" → " : "")+g.log_alias+" · "+tr("Свой U")+" "+n(g.own)+" · "+tr("Потомки")+" "+n(g.children));
        const first = logs[g.log_alias]?.[0];
        if (first) element(row,"button",tr("Первый вызов")+" · "+g.log_alias).onclick = () => openRow(first);
      }
      const issue = d.nodes.find(g=>g.link_issue);
      if (issue) {
        element(facts,"p",issue.log_alias+" · "+linkIssues[issue.link_issue]+" · "+tr("Пересечения не проверялись."),"checkWarning");
        return;
      }
      const summaries = (data.tasks || []).filter(t=>t.dialog===select.value);
      if (summaries.length) {
        const overview = element(facts,"details","","delegationSummary");
        element(overview,"summary",tr("Сводка по задачам")+" · "+n(summaries.length));
        element(overview,"small",tr("Учтены задачи с интервалами хотя бы двух потоков. Участки разных пар могут идти одновременно."));
        const table = element(overview,"div","","scroll");
        table.tabIndex = 0;
        table.setAttribute("role","region");
        table.setAttribute("aria-label",tr("Сводка по задачам"));
        const columns = [tr("Проект и задача"),tr("Потоки"),tr("Пары"),tr("Участки"),tr("Фрагменты"),tr("U задачи"),tr("U пересечений")];
        table.innerHTML = tbl(columns,summaries.map(t=>["",n(t.streams),n(t.pairs),n(t.runs),n(t.fragments),n(t.comparison?.scope_uncached),n(t.comparison?.all.uncached)]));
        table.querySelectorAll("tbody tr").forEach((row,i)=>{
          const t = summaries[i], key = t.project+" · "+t.task;
          if (!t.pairs) row.cells[0].textContent = key;
          else element(row.cells[0],"button",key).onclick = () => {
            const task = $("delegationTask");
            task.value = key;
            task.onchange();
            task.focus();
          };
        });
      }
      if (!d.episodes.length) {
        comparison(facts,null);
        element(facts,"p",tr("В доступных интервалах пересечений не найдено. Это не исключает повторов."));
        return;
      }
      const taskLabel = element(facts,"label",tr("Проект и задача"));
      const choice = element(taskLabel,"select","");
      choice.id = "delegationTask";
      const tasks = new Map();
      for (const e of d.episodes) {
        const key = e.project+" · "+e.task;
        if (!tasks.has(key)) tasks.set(key,[]);
        tasks.get(key).push(e);
      }
      for (const [key,pairs] of tasks)
        choice.add(new Option(key+" · "+tr("Пар")+" "+n(pairs.length),key));
      const detail = element(facts,"div","");
      function showTask() {
        detail.replaceChildren();
        const pairs = tasks.get(choice.value);
        const currentTask = summaries.find(t=>t.project===pairs[0].project && t.task===pairs[0].task);
        comparison(detail,currentTask);
        const streams = new Set(pairs.flatMap(e=>e.evidence.map(s=>s.stream)));
        const count = pairs.reduce((s,e)=>s+(e.runs?.length || 0),0);
        element(detail,"p",tr("Потоков с пересечениями")+" "+n(streams.size)+" · "+tr("Пар")+" "+n(pairs.length)+
          (count ? " · "+tr("Участков по парам")+" "+n(count) : ""));
        const pair = element(element(detail,"label",tr("Пара потоков")),"select","");
        pair.id = "delegationPair";
        for (const e of pairs)
          pair.add(new Option(e.evidence.map(x=>x.stream).join(" / ")+" · "+relations[e.relation]));
        const box = element(detail,"div","");
        pair.onchange = () => showPair(pairs[pair.selectedIndex],box);
        pair.onchange();
      }
      function showPair(e,box) {
        box.replaceChildren();
        const time = ms => df.format(ms)+"."+String(ms%1000).padStart(3,"0");
        const duration = ms => n(ms/1000)+" "+tr("сек.");
        const sides = element(box,"div","");
        sides.setAttribute("aria-live","polite");
        function endpoints(evidence,start,end) {
          sides.replaceChildren();
          element(sides,"p",time(start)+" → "+time(end)+" · "+D.timezone+" · "+duration(end-start));
          const columns = element(sides,"div","","experimentFields gainStats");
          for (const side of evidence) {
            const card = element(columns,"div","","delegationSide");
            element(card,"strong",path(side.stream));
            for (const index of [side.first,side.last]) {
              const x = logs[side.stream][index-1];
              element(card,"button",side.stream+" #"+n(index)+" · "+time(x.timestamp_ms)+" · U "+n(x.uncached)).onclick = () => openRow(x);
            }
          }
        }
        const first = () => {
          const at = Math.max(...e.evidence.map(s=>logs[s.stream][s.first-1].timestamp_ms));
          endpoints(e.evidence,at,at+e.overlap_ms);
        };
        if (!e.runs?.length) {
          element(box,"p",tr("Доступен только первый пример 0.7.0."));
          first();
          return;
        }
        const tools = element(box,"div","");
        box.prepend(tools);
        if (e.calls != null)
          element(tools,"p",tr("Уникальные завершающие вызовы пары")+" · "+n(e.calls)+" · U "+n(e.uncached));
        const stats = element(tools,"div","","experimentFields gainStats");
        for (const [name,value] of [[tr("Участки пары"),n(e.runs.length)],
          [tr("Общая длительность пары"),duration(e.total_ms)],
          [tr("Первый участок"),duration(e.runs[0].end_ms-e.runs[0].start_ms)],
          [tr("Самый длинный участок"),duration(e.runs[e.longest_index].end_ms-e.runs[e.longest_index].start_ms)]]) {
          const card = element(stats,"div","");
          element(card,"small",name);
          element(card,"strong",value);
        }
        const channels = [["requests",tr("Обращения")],["outputs",tr("Вывод инструментов")]];
        if (e.similarity) {
          const review = element(tools,"section","");
          review.id = "pairSimilarity";
          element(review,"h4",tr("Сходство в паре"));
          const grid = element(review,"div","","experimentFields gainStats");
          for (const [key,label] of channels) {
            const metric = e.similarity[key];
            const cell = element(grid,"div","");
            element(cell,"strong",label);
            element(cell,"p",metric.available ? tr("Общих значений в задаче")+" · "+n(metric.common) : tr("Нет данных для сравнения"));
            element(cell,"small",tr("Совпало / сравнимо / всего фрагментов")+" · "+[metric.matched,metric.comparable,e.fragments].map(x=>n(x)).join(" / "));
            if (metric.comparable) element(cell,"p",tr("Самая длинная серия")+" · "+(metric.longest>=2?n(metric.longest):tr("Серии нет")));
          }
          element(review,"p",tr("Служебные ожидания в задаче")+" · "+n(e.similarity.waits)+". "+tr("Ожидания исключены. Совпадение не доказывает повторную работу."));
        }
        const run = element(element(tools,"label",tr("Непрерывный участок")),"select","");
        run.id = "delegationRun";
        for (const [i,r] of e.runs.entries())
          run.add(new Option(n(i+1)+" · "+time(r.start_ms)+" · "+duration(r.end_ms-r.start_ms)+(i===e.longest_index?" ★":""),String(i)));
        const longest = element(tools,"button",tr("К самому длинному участку"));
        const controls = element(tools,"div","");
        function showRun(original=false) {
          controls.replaceChildren();
          const r = e.runs[run.selectedIndex];
          const fragments = element(element(controls,"label",tr("Границы для проверки")),"select","");
          fragments.id = "delegationFragment";
          if (!run.selectedIndex) fragments.add(new Option(tr("Фрагмент")+" 1 · "+tr("Первый пример 0.7.0")+" · "+duration(e.overlap_ms),"original"));
          fragments.add(new Option(tr("Весь участок")+" · "+duration(r.end_ms-r.start_ms),"run"));
          const pieces = [...delegationPieces(r)];
          const [a,b] = r.evidence;
          for (const [index,f] of pieces.entries()) {
            if (run.selectedIndex || index) fragments.add(new Option(tr("Фрагмент")+" "+n(index+1)+" · "+duration(f.to-f.from),String(index)));
          }
          fragments.onchange = () => {
            if (fragments.value==="run") return endpoints(r.evidence,r.start_ms,r.end_ms);
            const selected = fragments.value==="original" ? 0 : Number(fragments.value);
            if (fragments.value==="original") first();
            else {
              const f = pieces[selected];
              endpoints([{stream:a.stream,first:f.i,last:f.i+1},{stream:b.stream,first:f.j,last:f.j+1}],f.from,f.to);
            }
            if (r.similarity) {
              const result = r.similarity[selected];
              const detail = channels.map(([key,label])=>label+" · "+(result[key]===null?tr("Нет данных для сравнения"):result[key]?tr("Совпадение"):tr("Нет совпадения")));
              sides.prepend(element(sides,"p",detail.join(" / "),"fragmentSimilarity"));
            }
          };
          fragments.value = original ? "original" : "run";
          fragments.onchange();
        }
        longest.onclick = () => { run.selectedIndex=e.longest_index; showRun(); run.focus(); };
        run.onchange = () => showRun();
        showRun(true);
      }
      choice.onchange = showTask;
      showTask();
    }
    select.onchange = update;
    update();
  };
}

function setupEpisodes(review) {
  if (!review) return;
  const {episodes, partial, observed_tasks, excluded_calls} = review;
  const panel = $("episodeReview"), rule = $("episodeRule"), task = $("episodeTask");
  panel.hidden = false;
  $("episodeCoverage").textContent = [
    partial ? tr("Неполный снимок") : "",
    tr("Задач в анализе") + " · " + n(observed_tasks),
    tr("Исключено вызовов") + " · " + n(excluded_calls),
    tr("Сопоставлено выводов") + " · " + n(review.compared_calls),
    tr("Сигналов") + " · " + n(episodes.length),
  ].filter(Boolean).join(" / ");
  const facts = $("episodeFacts");
  if (!episodes.length) {
    facts.textContent = tr("Совпадений по правилам нет. Это не исключает повторов.");
    return;
  }
  const rules = {
    long_task: [tr("Длительная серия"), tr("От 10 вызовов за 30 минут или дольше. Проверьте, не входили ли в интервал ожидание или опрос статуса.")],
    tool_cycle: [tr("Повтор вывода"), tr("Три вызова получили одинаковый текст результатов. Между ними могли быть другие вызовы. Проверьте, требовалось ли повторное чтение.")],
    sibling_overlap: [tr("Общие результаты субагентов"), tr("Два субагента получили два одинаковых результата за пересекающиеся интервалы. Общие исходные данные не доказывают дублирование работы.")],
  };
  const buckets = new Map();
  for (const item of episodes) {
    if (!buckets.has(item.rule)) buckets.set(item.rule, []);
    buckets.get(item.rule).push(item);
  }
  for (const [key, items] of buckets) {
    rule.add(new Option(rules[key][0] + " · " + n(items.length), key));
  }
  $("episodeControls").hidden = false;
  function showFacts() {
    const item = buckets.get(rule.value)[task.selectedIndex];
    facts.replaceChildren();
    element(facts, "strong", item.confidence === "medium"
      ? tr("Средняя уверенность") : tr("Низкая уверенность"));
    element(facts, "p", rules[item.rule][1]);
    $("episodeAccuracy").textContent = {
      long_task: tr("Два ложных сигнала из пяти отрицательных примеров. Два пропуска из пяти положительных."),
      tool_cycle: tr("Два ложных сигнала из шести отрицательных примеров. Два пропуска из шести положительных."),
      sibling_overlap: tr("Один ложный сигнал из шести отрицательных примеров. Нет пропусков в шести положительных примерах."),
    }[item.rule];
    for (const e of item.evidence) {
      const stream = logs[e.stream], first = stream[e.first - 1], last = stream[e.last - 1];
      const box = element(facts, "div", "", "episodeRange");
      element(box, "b", (e.parent ? e.parent + " → " : "") + e.stream +
        " · #" + e.first + "–" + e.last);
      element(box, "p", tr("U за весь диапазон") + " · " + n(e.uncached));
      if (e.matches) {
        const matched = e.matches.map(index => stream[index - 1]);
        element(box, "p", tr("U в отмеченных вызовах") + " · " + n(sum(matched)) +
          " (" + n(matched.length) + tr(" из ") + n(e.calls) + ")", "matchedUsage");
      }
      element(box, "p", df.format(first.timestamp_ms) + " — " + df.format(last.timestamp_ms) + " · " + D.timezone);
      element(box, "p", e.sizes ? tr("Символы") + " · " + e.sizes.map(n).join(" → ")
        : tr("Максимальная пауза, с") + " · " + n(e.max_gap_ms / 1000));
      const buttons = element(box, "div", "", "line");
      const indices = e.matches || [e.first, e.last];
      for (const index of indices) {
        const button = element(buttons, "button", tr("Вызов") + " #" + index);
        button.setAttribute("aria-label", e.stream + " · " + button.textContent);
        button.onclick = () => openRow(stream[index - 1]);
      }
    }
  }
  function chooseRule() {
    task.replaceChildren();
    const fragment = document.createDocumentFragment();
    for (const item of buckets.get(rule.value)) {
      fragment.append(new Option([item.project, item.dialog, item.task].join(" · ")));
    }
    task.append(fragment);
    showFacts();
  }
  rule.onchange = chooseRule;
  task.onchange = showFacts;
  chooseRule();
}

function setupPreset() {
  if (!all.length) return;
  $("savedFilters").hidden = false;
  const key = "abb.filters.v1." + D.snapshot_id + "." + language;
  const fields = Array.from($("filters").querySelectorAll("select"));
  const status = $("saveStatus");
  let saved;
  const snapshot = () => [fields.map(f => f.selectedIndex), $("d0").value, $("d1").value];
  updatePreset = () => {
    const preview = $("savedPreview");
    preview.hidden = !saved;
    if (!saved) {
      preview.textContent = "";
      return;
    }
    const [positions, a, b] = saved;
    const parts = fields.flatMap((f, i) => positions[i]
      ? [options[f.id.slice(1)] + " · " + f.options[positions[i]].textContent] : []);
    if (a || b) parts.push((a || first) + " — " + (b || last));
    const same = JSON.stringify(snapshot()) === JSON.stringify(saved);
    preview.textContent = (same ? tr("Набор активен") : tr("Текущие фильтры отличаются")) +
      " · " + (parts.join(" / ") || tr("Все вызовы"));
  };
  function enabled(hasSaved) {
    if (!hasSaved) saved = null;
    updatePreset();
    $("restoreFilters").disabled = $("forgetFilters").disabled = !hasSaved;
    $("saveFilters").textContent = hasSaved ? tr("Заменить набор") : tr("Сохранить фильтры");
  }
  function blocked() {
    status.textContent = tr("Хранилище браузера недоступно. Фильтры работают до закрытия страницы.");
  }
  function restore() {
    let raw;
    try {
      raw = localStorage.getItem(key);
    } catch {
      blocked();
      return;
    }
    enabled(raw !== null);
    if (raw === null) {
      status.textContent = tr("Нет сохранённого набора.");
      return;
    }
    try {
      const [positions, a, b] = JSON.parse(raw);
      const valid = (d) => typeof d === "string" && (!d ||
        (/^\d{4}-\d{2}-\d{2}$/.test(d) && d >= first && d <= last && shift(d, 0) === d));
      if (!Array.isArray(positions) || positions.length !== fields.length ||
          !positions.every((v, i) => Number.isInteger(v) && v >= 0 && v < fields[i].length) ||
          !valid(a) || !valid(b) || (a && b && a > b)) throw new Error();
      saved = [positions, a, b];
      fields.forEach((field, i) => field.selectedIndex = positions[i]);
      $("d0").value = a;
      $("d1").value = b;
      savedPeriod = null;
      status.textContent = tr("Набор применён.");
    } catch {
      saved = null;
      status.textContent = tr("Набор повреждён. Сохраните новый или удалите старый.");
    }
  }
  enabled(false);
  restore();
  $("restoreFilters").onclick = () => { restore(); draw(); };
  $("saveFilters").onclick = () => {
    const a = $("d0").value, b = $("d1").value;
    if (!$("filters").reportValidity() || (a && b && a > b)) {
      status.textContent = tr("Исправьте период в фильтрах.");
      return;
    }
    try {
      const value = snapshot();
      localStorage.setItem(key, JSON.stringify(value));
      saved = value;
      enabled(true);
      status.textContent = tr("Фильтры сохранены в этом браузере.");
    } catch { blocked(); }
  };
  $("forgetFilters").onclick = () => {
    try {
      localStorage.removeItem(key);
      enabled(false);
      status.textContent = tr("Набор удалён.");
    } catch { blocked(); }
  };
}

function setupPeriods() {
  if (!fixed.length) return;
  const panel = $("periodCompare"), project = $("periodProject");
  panel.hidden = false;
  for (const p of fixed) project.add(new Option(label(p), p.alias));
  if (fixed.some(p => p.alias === $("fproject_alias").value))
    project.value = $("fproject_alias").value;
  const split = shift(last, -6);
  const initial = split > first
    ? [shift(split, -7) < first ? first : shift(split, -7), shift(split, -1), split, last]
    : [first, first, last, last];
  const fields = ["aStart", "aEnd", "bStart", "bEnd"].map((id, i) => {
    const el = $(id);
    el.min = first;
    el.max = last;
    el.required = true;
    el.value = initial[i];
    return el;
  });
  function update() {
    const output = $("periodResult");
    const [a,b,c,d] = fields.map(f => f.value);
    if (fields.some(f => !f.validity.valid) || a > b || c > d) {
      output.textContent = tr("Проверьте даты обоих периодов в пределах снимка.");
      return;
    }
    function summarize(lo, hi) {
      let calls = 0, u = 0;
      for (const x of all) {
        if (x.project_alias !== project.value || x.day < lo || x.day > hi) continue;
        calls++;
        u += x.uncached;
      }
      const clipped = lo < fullStart || hi >= fullEnd;
      const coverage = [];
      if (partial) coverage.push(tr("В снимке есть пропуски"));
      if (clipped) coverage.push(tr("Неполные сутки"));
      // ISO date labels, not elapsed local hours (DST days can be 23 or 25 hours).
      const days = 1 + (Date.parse(hi) - Date.parse(lo)) / 86400000;
      const daily = clipped || (partial && !calls) ? null : u / days;
      return {calls, u, days, daily, coverage: coverage.join(" · ") || tr("Полные сутки")};
    }
    const left = summarize(a,b), right = summarize(c,d);
    const show = (x, k) => partial && !x.calls ? "—" : n(x[k]);
    output.innerHTML = tbl([tr("Показатель"), "A", "B"], [
      [tr("Вызовы"), show(left,"calls"), show(right,"calls")],
      [tr("Всего U"), show(left,"u"), show(right,"u")],
      [tr("Календарных дней"), n(left.days), n(right.days)],
      [tr("U в день"), n(left.daily), n(right.daily)],
      [tr("Покрытие"), left.coverage, right.coverage],
    ]);
    const change = (base, value) =>
      !base || value == null ? tr("Недостаточно данных") : pct(value - base, base);
    element(output, "p", tr("Изменение U · ") +
      change(left.u, partial && !right.calls ? null : right.u) +
      tr(" · Изменение U в день · ") + change(left.daily, right.daily) +
      (partial ? tr(" · Только доступные вызовы") : ""));
  }
  panel.onchange = update;
  panel.ontoggle = () => { if (panel.open) update(); };
}
setupUsage();
setupGrowth();
setupCalendar();
setupEpisodes(D.episode_review);
setupDelegation();
setupPreset();
setupPeriods();
draw();
