// This script runs before the packed data is parsed. All snapshot values
// are rendered as text, including the time zone and coverage diagnostics.
function showOverview(summary) {
  const root = document.documentElement;
  const requested = new URLSearchParams(location.search).get("lang");
  if (["en", "ru"].includes(requested)) root.lang = requested;
  const en = root.lang === "en";
  const label = (ru, english) => en ? english : ru;
  const format = new Intl.NumberFormat(root.lang);
  const number = x => format.format(x);
  const dates = new Intl.DateTimeFormat("sv-SE", {timeZone: summary.timezone});
  const next = en ? "ru" : "en";
  const language = document.getElementById("overviewLanguage");
  language.href = "?lang=" + next;
  language.textContent = next.toUpperCase();
  language.lang = next;
  const title = label("Обзор расхода", "Usage overview");
  document.title = "AI Black Box · " + title;
  document.getElementById("overviewTitle").textContent = title;
  const period = summary.period;
  document.getElementById("overviewPeriod").textContent =
    dates.format(period[0]) + " — " + dates.format(period[1]-1) + " · " + summary.timezone;
  const health = document.getElementById("overviewHealth");
  health.textContent = label("Прочитано файлов ", "Files read ") +
    number(summary.read) + " / " + number(summary.seen);
  if (summary.partial) {
    health.className = "warning";
    health.textContent += label(" · Неполные данные", " · Partial data");
  } else if (summary.archive) {
    health.textContent += label(" · Предупреждения только за пределами периода", " · Warnings outside the period only");
  }
  const t = summary.totals;
  const cache = t.input ? new Intl.NumberFormat(root.lang, {
    style:"percent", minimumFractionDigits:1, maximumFractionDigits:1,
  }).format(t.cached / t.input) : "—";
  for (const [name, value] of [
    [label("Вызовы","Calls"), number(t.calls)],
    [label("Весь вход","Total input"), number(t.input)],
    [label("Доля кеша","Cache share"), cache],
    [label("Вне кеша · U","Uncached · U"), number(t.uncached)],
    [label("Выход","Output"), number(t.output)],
  ]) {
    const card = document.createElement("div");
    card.textContent = name;
    const total = document.createElement("strong");
    total.textContent = value;
    card.append(total);
    document.getElementById("overviewCards").append(card);
  }
  document.getElementById("overviewStatus").textContent = label(
    "Итоги за весь период. Загружаются фильтры и подробности…",
    "Totals for the entire period. Loading filters and details…"
  );
  performance.mark("overview-content");
}

async function unpackReport() {
  const preview = document.getElementById("overview");
  const packed = document.getElementById("packed");
  const frame = () => new Promise(done => requestAnimationFrame(done));
  try {
    await frame();
    await frame();
    performance.mark("overview-painted");
    const encoded = packed.textContent.trim();
    packed.remove();
    const bytes = typeof Uint8Array.fromBase64 === "function"
      ? Uint8Array.fromBase64(encoded)
      : Uint8Array.from(atob(encoded), c => c.charCodeAt(0));
    const decoded = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
    const snapshot = await new Response(decoded).json();
    if (snapshot.calls.length !== snapshot.totals.calls) throw new Error("Call count");
    const hadFocus = preview.contains(document.activeElement);
    startReport(snapshot);
    preview.remove();
    document.documentElement.classList.remove("opening");
    if (hadFocus) document.getElementById("language").focus();
    performance.mark("report-ready");
  } catch {
    document.getElementById("overviewStatus").textContent = document.documentElement.lang === "en"
      ? "Details could not be opened. Try an updated browser with gzip DecompressionStream support or regenerate the report."
      : "Не удалось открыть подробности. Используйте обновлённый браузер с поддержкой DecompressionStream для gzip или создайте отчёт заново.";
    performance.mark("report-error");
  }
}
