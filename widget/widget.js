// The money the NIFTY app makes, after charges: an estimate for 1 lot from the app's own public file. The real fills stay behind the Money page's passcode.
const DATA = "https://raw.githubusercontent.com/ramanauday1561/commodities-trading/site-data/shadow-nifty.json";
const PAGE = "https://ramanauday1561.github.io/commodities-trading/money.html";
const SAND = { light: "#EDC9AF", dark: "#23260F" }, INK = { light: "#2B2F14", dark: "#F7E8D8" }, SOFT = { light: "#57532F", dark: "#D3C4AC" };
const UP = { light: "#185C3B", dark: "#7CCF9E" }, DOWN = { light: "#A3261F", dark: "#FF9A8F" }, PALE = { light: "#2B2F1433", dark: "#F7E8D833" };

const FULL = { maxWidth: "infinity", maxHeight: "infinity" }, WIDE = { maxWidth: "infinity" }, LEFT = { ...WIDE, frameAlign: "leading" };
const root = { containerBackground: { linear: [SAND, SAND] }, tint: UP, color: INK, lineGap: 3, padding: 4, ...FULL };
const t = (s, font, weight, o = {}) => Text(String(s), { font, weight, color: INK, lineLimit: 1, ...o });
const second = (s, font = 15, o = {}) => t(s, font, "regular", { color: SOFT, ...o });

// from start.js, as they are
const DAY = 86400000;
const dayAt = (year, month, day) => Date.UTC(year, month - 1, day) / DAY;
const FORMATS = new Map(), formatOf = (locale, options) => { const key = locale + JSON.stringify(options); if (!FORMATS.has(key)) FORMATS.set(key, new Intl.DateTimeFormat(locale, options)); return FORMATS.get(key); };
const dayOf = (when, zone) => {
  if (typeof when === "string" && /^\d{4}-\d{2}-\d{2}([T ][\d:.]+)?$/.test(when)) return dayAt(+when.slice(0, 4), +when.slice(5, 7), +when.slice(8, 10));
  if (typeof when === "number" && Math.abs(when) < 1e7) return when;
  const date = new Date(typeof when === "number" && when >= 1e9 && when < 4e9 ? when * 1000 : when ?? NaN), p = {};
  if (isNaN(date)) return NaN;
  for (const { type, value } of formatOf("en-US", { timeZone: zone, year: "numeric", month: "numeric", day: "numeric" }).formatToParts(date)) p[type] = +value;
  return dayAt(p.year, p.month, p.day);
};
const partsOf = day => { const d = new Date(day * DAY); return { year: d.getUTCFullYear(), month: d.getUTCMonth() + 1, n: d.getUTCDate(), weekday: d.getUTCDay() }; };
const sayDay = (day, locale, options = { weekday: "short", month: "short", day: "numeric" }) => formatOf(locale, { ...options, timeZone: "UTC" }).format(new Date(day * DAY));

// Copy of the guide's line: read values only by it
const settingsOf = ctx => ctx.settings ?? Object.fromEntries(Object.entries(widget.settings).map(([key, s]) => [key, s.default]));

// The server's settings on each day (minimum|trend switch|strikes out|stop %). From LIVE on the minimum is the Threshold
const START = "2026-11-26", LIVE = "2026-12-25", MINS = [18, 21, 25], keyOf = (min, trend) => min + "|" + trend + "|2|10";
const oldKey = d => (d < "2026-12-15" ? keyOf(25, 0) : d < "2026-12-17" ? keyOf(18, 0) : keyOf(18, 1));

const rupees = (ctx, v) => (v > 0 ? "+" : v < 0 ? "−" : "") + "₹" + new Intl.NumberFormat(ctx.locale, { maximumFractionDigits: 0 }).format(Math.abs(v));
const tone = v => (v > 0 ? UP : v < 0 ? DOWN : INK);
const add = list => list.reduce((a, x) => a + x.rs, 0);
const shortDay = (ctx, d) => sayDay(dayOf(d), ctx.locale, { month: "short", day: "numeric" });

// What the widget says: each day's rupees, the total, the last day, its month
function view(ctx) {
  const { threshold } = settingsOf(ctx), min = MINS.reduce((a, b) => (Math.abs(b - threshold) < Math.abs(a - threshold) ? b : a));
  const days = ctx.state.book.map(([d, rs]) => ({ d, rs: Array.isArray(rs) ? rs[MINS.indexOf(min)] : rs }));
  if (!days.length) return { none: true };
  const last = days[days.length - 1], month = days.filter(x => x.d.slice(0, 7) === last.d.slice(0, 7));
  let sum = 0;
  const run = [0, ...days.map(x => (sum += x.rs))];
  return { days, run, total: sum, last, month: add(month), monthName: sayDay(dayOf(last.d), ctx.locale, { month: "long" }),
    best: Math.max(...days.map(x => x.rs)), worst: Math.min(...days.map(x => x.rs)) };
}

// The motif: one flat block arrow, up for money made, down for money lost
const arrow = (up, w, faint = false) => {
  const y = v => (up ? v : 1 - v), h = Math.round(w * 1.14);
  const d = [["M", 0.5, y(0)], ["L", 1, y(0.5)], ["L", 0.74, y(0.5)], ["L", 0.74, y(1)], ["L", 0.26, y(1)], ["L", 0.26, y(0.5)], ["L", 0, y(0.5)], ["Z"]];
  return Path({ d, width: w, height: h, fill: faint ? PALE : up ? UP : DOWN, accentable: true, privacy: true, label: up ? "Up" : "Down" });
};

const again = Button({ action: "refresh" }, Icon("arrow-clockwise", { label: "Refresh", font: 17, color: SOFT, width: 32, height: 32, frameAlign: "topTrailing" }));
const money = (ctx, v, font, o = {}) => t(rupees(ctx, v), font, "semibold", { color: tone(v), privacy: true, ...o });
const total = (ctx, v, font) => t(rupees(ctx, v.total), font, "bold", { color: tone(v.total), privacy: true, accentable: true, minScale: 0.6, contentTransition: "numericText" });

const waiting = ctx => VStack({ align: "leading", spacing: 4 }, second("Estimated profit", 13), t(ctx.loadError ? "No data now" : "Adding it up", 17, "bold"));

const hero = (ctx, v) => Link(PAGE, HStack({ spacing: 12 }, arrow(v.total >= 0, 64),
  VStack({ align: "leading", spacing: 2 }, second("Estimated profit"), total(ctx, v, 34),
    HStack({ spacing: 6 }, second(sayDay(dayOf(v.last.d), ctx.locale)), money(ctx, v.last.rs, 15)))));

// Small, and the left side of medium
const tight = (ctx, v, size) => {
  const node = VStack({ align: "leading", spacing: 0, ...FULL, frameAlign: "topLeading" }, second("Estimated profit", size, { minScale: 0.85 }), total(ctx, v, 34), Spacer({ minLength: 4 }),
    HStack({ spacing: 8 }, arrow(v.last.rs >= 0, 24, !v.last.rs), money(ctx, v.last.rs, 17)), Spacer({ minLength: 4 }),
    second("on " + shortDay(ctx, v.last.d), 13));
  return size > 13 ? Link(PAGE, node) : node;   // small is no place for a link over half its area
};

// The running total, dashed at zero
const runLine = (ctx, v, height) => {
  const low = Math.min(...v.run), high = Math.max(...v.run), air = (high - low) * 0.08 || 1;
  return Chart({ type: "line", data: v.run, color: v.total >= 0 ? UP : DOWN, lineWidth: 2.5, goal: 0, domain: [low - air, high + air], mark: { at: -1, dot: 8 }, xAxis: false, yAxis: false, height, privacy: true, ...WIDE });
};
const sumHead = (ctx, v) => HStack({ align: "baseline", ...WIDE }, t("Since " + shortDay(ctx, START), 15, "semibold", LEFT), second(v.monthName, 15, { fixedSize: true, margin: { trailing: 6 } }), money(ctx, v.month, 15, { fixedSize: true }));

const byDay = (ctx, v, height, n, corner = 0) => VStack({ align: "leading", spacing: 8, ...WIDE },
  HStack({ align: "baseline", ...WIDE, padding: { trailing: corner } }, t("By day", 15, "semibold", LEFT), second(v.days.slice(-n).filter(x => x.rs > 0).length + " up, " + v.days.slice(-n).filter(x => x.rs < 0).length + " down", 15, { fixedSize: true })),
  Chart({ type: "bar", data: v.days.slice(-n).map(x => ({ x: String(partsOf(dayOf(x.d)).n), y: x.rs, color: x.rs >= 0 ? UP : DOWN })), barWidth: 0.55, barRadius: 3, xAxis: true, yAxis: false, axisColor: SOFT, height, privacy: true, ...WIDE }));

const FACT = 28;
const facts = (ctx, v) => VStack({ spacing: 0, ...WIDE }, [["Last 5 trading days", add(v.days.slice(-5))], ["Best day", v.best], ["Worst day", v.worst]]
  .map(([name, rs]) => HStack({ height: FACT, ...WIDE }, second(name, 15, LEFT), money(ctx, rs, 15, { fixedSize: true, monospacedDigit: true }))));

widget = {
  layout: 2,
  settings: { threshold: { title: "Threshold", type: "number", min: 5, max: 60, step: 1, default: 25 } },   // points: the server's minimum move, taken as 18, 21 or 25
  initialState: { book: [] },   // [day, rupees], from LIVE on [day, [rupees at 18, 21, 25]]
  refreshMinutes: 60,
  async load(ctx) {
    const r = await fetch(DATA);
    if (!r.ok) throw new Error("HTTP " + r.status + " for the money: " + (await r.text()).slice(0, 200));
    const all = (await r.json())?.settings, of = key => all?.[key]?.days;
    if (!MINS.every(m => of(keyOf(m, 1)) && of(keyOf(m, 0)))) throw new Error("The money file has no days");
    ctx.state.book = Object.keys(of(keyOf(25, 1))).filter(d => d >= START).sort().slice(-600)
      .map(d => [d, d < LIVE ? of(oldKey(d))[d] || 0 : MINS.map(m => of(keyOf(m, 1))[d] || 0)]);
  },
  leftOut: { small: ["refresh"] },
  actions: { async refresh(ctx) { await widget.load(ctx); } },
  render(ctx) {
    const v = view(ctx), f = ctx.family, room = ctx.width - 40;
    if (v.none) return VStack(root, HStack({ align: "top", ...WIDE }, waiting(ctx), Spacer({ minLength: 0 }), f === "small" ? null : again), Spacer());
    if (f === "small") return VStack({ ...root, align: "leading", spacing: 0 }, tight(ctx, v, 13));
    if (f === "medium") return HStack({ ...root, spacing: 16 }, VStack({ align: "leading", spacing: 0, width: 140, maxHeight: "infinity" }, tight(ctx, v, 15)),
      VStack({ spacing: 4, ...FULL }, HStack({ align: "top", ...WIDE }, VStack({ align: "leading", spacing: 4, ...LEFT }, second(v.monthName, 13), money(ctx, v.month, 13)), again), runLine(ctx, v, ctx.height - 80)));
    const top = HStack({ align: "top", ...WIDE }, hero(ctx, v), Spacer({ minLength: 0 }), again);
    if (f === "extraWide") {
      const half = (room - 32) / 2;
      return ZStack({ ...root, align: "topTrailing" }, HStack({ spacing: 32, align: "top", ...FULL },
        VStack({ spacing: 12, width: half, maxHeight: "infinity" }, HStack(LEFT, hero(ctx, v), Spacer({ minLength: 0 })), sumHead(ctx, v), runLine(ctx, v, ctx.height - 40 - 126)),
        VStack({ spacing: 16, width: half, maxHeight: "infinity" }, byDay(ctx, v, ctx.height - 40 - 27 - 16 - 3 * FACT - 4, 14, 40), facts(ctx, v))), again);
    }
    const big = f === "extraLarge", extra = big ? 3 * FACT + 12 : 0, charts = ctx.height - 40 - 76 - 20 - 27 - 28 - extra;
    return VStack({ ...root, spacing: 0 }, top, Spacer({ minLength: 8 }), sumHead(ctx, v), runLine(ctx, v, Math.floor(charts * 0.52)), Spacer({ minLength: 8 }), byDay(ctx, v, Math.floor(charts * 0.48), 10),
      big ? VStack({ padding: { top: 12 }, ...WIDE }, facts(ctx, v)) : null);
  },
  extraWide: ctx => widget.render(ctx),
  lockScreen: {
    circular: ctx => { const v = view(ctx); return VStack({ spacing: 0 }, Icon(v.none ? "clock" : v.total >= 0 ? "arrow-up" : "arrow-down", { font: 20, weight: "bold", label: v.none ? "Waiting" : v.total >= 0 ? "Up" : "Down", privacy: true }),
      Text(v.none ? "–" : "₹" + new Intl.NumberFormat(ctx.locale, { notation: "compact", maximumFractionDigits: 1 }).format(Math.abs(v.total)), { font: 15, weight: "semibold", lineLimit: 1, minScale: 0.6, privacy: true })); },
    rectangular: ctx => { const v = view(ctx); return VStack({ align: "leading", spacing: 0, ...LEFT }, Text("Estimated profit", { font: 15, weight: "semibold", lineLimit: 1 }),
      Text(v.none ? "Adding it up" : rupees(ctx, v.total), { font: 15, lineLimit: 1, privacy: true }),
      Text(v.none ? "Since " + shortDay(ctx, START) : shortDay(ctx, v.last.d) + ": " + rupees(ctx, v.last.rs), { font: 15, lineLimit: 1, minScale: 0.8, color: "secondary", privacy: true })); },
    inline: ctx => { const v = view(ctx); return Text(v.none ? "Estimated profit" : "Est. profit " + rupees(ctx, v.total), { lineLimit: 1, privacy: true }); },
  },
};
