// NIFTY, the next 10 minutes: the app's lean as one block arrow. Data: the app's own public file, no passcode.
const DATA = "https://raw.githubusercontent.com/ramanauday1561/commodities-trading/site-data/next-nifty.json";
const PAGE = "https://ramanauday1561.github.io/commodities-trading/next.html";
const SAND = { light: "#EDC9AF", dark: "#23260F" }, INK = { light: "#2B2F14", dark: "#F7E8D8" }, SOFT = { light: "#57532F", dark: "#D3C4AC" };
const UP = { light: "#185C3B", dark: "#7CCF9E" }, DOWN = { light: "#A3261F", dark: "#FF9A8F" }, STAR = { light: "#F9A900", dark: "#23260F" };
const PALE = { light: "#2B2F1433", dark: "#F7E8D833" };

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

const TEN = 600000;
const ist = (date, hm) => Date.parse(date + "T" + hm + ":00+05:30");                          // the market's clock is IST
const clock = (ctx, ms) => formatOf(ctx.locale, { timeZone: "Asia/Kolkata", hour: "numeric", minute: "2-digit", hour12: ctx.units?.hours === 12 }).format(new Date(ms));
const slotAt = (date, slot) => ist(date, "09:35") + slot * TEN;                                 // the day's leans: 09:35, 09:45 ... 15:15
const points = (ctx, v) => new Intl.NumberFormat(ctx.locale, { maximumFractionDigits: 0 }).format(v);
const percent = v => Math.abs(v).toFixed(2) + "%";

// What the widget says at ctx.now. mode: none (no data), early (no price yet), live, over (the lean's 10 minutes have passed), closed
function view(ctx) {
  const s = ctx.state, { threshold } = settingsOf(ctx);
  if (!s.date) return { mode: "none", leans: [] };
  const last = s.leans[s.leans.length - 1], price = s.closes.length ? s.closes[s.closes.length - 1] : s.prev, move = s.prev ? (price / s.prev - 1) * 100 : 0;
  const open = s.status === "open" && ctx.now < ist(s.date, "15:30"), end = last ? slotAt(s.date, last.slot) + TEN : 0;
  const mode = !s.closes.length ? "early" : !open || !last ? "closed" : ctx.now < end ? "live" : "over";
  const done = s.leans.filter(l => l.right != null), stars = done.filter(l => l.star && l.size >= threshold);
  return { mode, last, end, price, move, open, big: !!last && last.star && last.size >= threshold, threshold,
    right: done.filter(l => l.right).length, done: done.length, starRight: stars.filter(l => l.right).length, stars: stars.length };
}

// The motif: one flat block arrow. A star lean carries its star inside
const arrow = (up, w, { star = false, color, faint = false } = {}) => {
  const y = v => (up ? v : 1 - v), h = Math.round(w * 1.14);
  const d = [["M", 0.5, y(0)], ["L", 1, y(0.5)], ["L", 0.74, y(0.5)], ["L", 0.74, y(1)], ["L", 0.26, y(1)], ["L", 0.26, y(0.5)], ["L", 0, y(0.5)], ["Z"]];
  return ZStack({ width: w, height: h, label: up ? "Up" : "Down" }, Path({ d, width: w, height: h, fill: faint ? PALE : color ?? (up ? UP : DOWN), accentable: true }),
    star && !faint ? Icon("star", { font: w > 50 ? 20 : 17, style: "fill", color: STAR }) : null);
};

const firstLean = ctx => "First lean " + clock(ctx, ist(ctx.state.date, "09:35"));

// The words of the hero, the same in each size: a label, the value, a line under it
function words(ctx, v, short) {
  const s = ctx.state;
  if (v.mode === "none") return { label: "NIFTY", value: "Next 10", line: ctx.loadError ? "No data now" : "Getting the lean", up: true, faint: true };
  if (v.mode === "live" || v.mode === "over") return { up: v.last.up, star: v.last.star, faint: v.mode === "over", value: v.last.up ? "Up" : "Down",
    label: v.mode === "over" ? "Last lean" : v.last.star ? (short ? "Star lean" : "Star lean, next 10 min") : "Next 10 minutes",
    line: v.mode === "over" ? "Over at " + clock(ctx, v.end) : (short ? "" : "Move " + points(ctx, v.last.size) + ", ") + (short ? "Until " : "until ") + clock(ctx, v.end) };
  const day = sayDay(dayOf(s.date), ctx.locale, short ? { month: "short", day: "numeric" } : undefined);
  return { up: v.move >= 0, value: points(ctx, v.price), label: "NIFTY, " + day, wide: true, faint: v.mode === "early",   // before the first candle: no direction yet
    line: v.mode === "early" ? (short ? "Last close" : firstLean(ctx)) : percent(v.move) + (v.move >= 0 ? " up" : " down") + (short ? "" : v.open ? "" : ", closed") };
}

const again = Button({ action: "refresh" }, Icon("arrow-clockwise", { label: "Refresh", font: 17, color: SOFT, width: 32, height: 32, frameAlign: "topTrailing" }));
const score = v => (v.done ? v.right + " of " + v.done + " leans right" : "No lean scored yet");
const starScore = v => (v.stars ? v.threshold + "+ stars " + v.starRight + " of " + v.stars : "No " + v.threshold + "+ stars");   // the stars at or over the Threshold

const hero = (ctx, v, big) => {
  const w = words(ctx, v);
  return Link(PAGE, HStack({ spacing: 12 }, arrow(w.up, big ? 64 : 44, { star: w.star, faint: w.faint }),
    VStack({ align: "leading", spacing: 2 }, second(w.label, big ? 15 : 13), t(w.value, big ? 34 : 28, "bold", { contentTransition: "numericText", accentable: true, color: w.faint ? SOFT : INK }), second(w.line, big ? 15 : 13))));
};

// Small, and the left side of medium
const tight = (ctx, v, size) => {
  const w = words(ctx, v, true), lean = v.mode === "live" || v.mode === "over", low = Spacer({ minLength: 4 });
  const open = node => (size > 13 ? Link(PAGE, node) : node);   // small is no place for a link over half its area
  if (w.wide) return open(VStack({ align: "leading", spacing: 0, ...FULL, frameAlign: "topLeading" }, second(w.label, size), t(w.value, 34, "bold", { accentable: true, minScale: 0.8, contentTransition: "numericText" }), low,
    HStack({ spacing: 8 }, arrow(w.up, 24, { faint: w.faint }), t(w.line, size, "semibold")), low, second(v.mode === "early" ? "Leans at " + clock(ctx, ist(ctx.state.date, "09:35")) : score(v), 13, { minScale: 0.85 })));
  return open(VStack({ align: "leading", spacing: 0, ...FULL, frameAlign: "topLeading" }, second(w.label, size), low,
    HStack({ spacing: 10 }, arrow(w.up, 44, { star: w.star, faint: w.faint }), VStack({ align: "leading", spacing: 2 }, t(w.value, !lean ? 17 : size > 13 ? 28 : 20, "bold", { accentable: true, color: w.faint ? SOFT : INK }), lean ? t("Move " + points(ctx, v.last.size), size, "semibold") : null)), low,
    second(w.line, 13), lean ? t(size > 13 ? score(v) : "NIFTY " + points(ctx, v.price), 13, "semibold", { margin: { top: 4 } }) : null));
};

const dayLine = (ctx, v, height) => {
  const c = ctx.state.closes, all = [...c, ctx.state.prev].filter(Boolean), low = Math.min(...all), high = Math.max(...all), air = (high - low) * 0.08 || 1;
  return c.length > 1 ? Chart({ type: "line", data: c, color: v.move >= 0 ? UP : DOWN, lineWidth: 2.5, goal: ctx.state.prev, domain: [low - air, high + air], mark: { at: -1, dot: 8 }, xAxis: false, yAxis: false, height, ...WIDE })
    : VStack({ height, ...WIDE }, second("From " + clock(ctx, ist(ctx.state.date, "09:15")), 13));
};
const lineHead = (ctx, v) => HStack({ align: "baseline", ...WIDE },
  v.mode === "live" || v.mode === "over" ? t("NIFTY " + points(ctx, v.price), 15, "semibold", LEFT) : t("The day", 15, "semibold", LEFT),
  v.mode === "live" || v.mode === "over" ? t((v.move >= 0 ? "+" : "−") + percent(v.move), 15, "semibold", { color: v.move >= 0 ? UP : DOWN, fixedSize: true }) : second("Dashed: " + points(ctx, ctx.state.prev) + " before", 13, { fixedSize: true }));

// Each 10-minute lean of the day is a tile: solid was right, pale was wrong, faint is still to come. 3 rows of 2 hours
const board = (ctx, v, width, corner = 0) => {
  const by = Object.fromEntries(ctx.state.leans.map(l => [l.slot, l])), slots = Array.from({ length: 35 }, (_, i) => i);
  const w = width - 52, cell = Math.floor(w / 12);
  return VStack({ align: "leading", spacing: 8, ...WIDE },
    HStack({ align: "baseline", ...WIDE, padding: { trailing: corner } }, t(score(v), 15, "semibold", LEFT), second(starScore(v), 15, { fixedSize: true })),
    HStack({ spacing: 8 }, VStack({ align: "leading", spacing: 0, width: 44 }, [0, 12, 24].map(i => second(clock(ctx, slotAt(ctx.state.date, i)).replace(/\s?[ap]\.?m\.?/i, ""), 13, { height: cell, monospacedDigit: true }))),
      Dots({ data: [...slots.map(i => (by[i]?.right == null ? 0 : by[i].right ? 1 : 0.42)), null], columns: 12, gap: 0.24, shape: "rounded", color: INK, width: cell * 12, height: cell * 3, label: "Each lean of the day, solid when right" })));
};

const history = (ctx, height) => {
  const days = ctx.state.days, sum = days.reduce((a, d) => a + d.pts, 0);
  return VStack({ align: "leading", spacing: 8, ...WIDE },
    HStack({ align: "baseline", ...WIDE }, t("Star leans by day", 15, "semibold", LEFT), second((sum >= 0 ? "+" : "−") + points(ctx, Math.abs(sum)) + " points", 15, { fixedSize: true })),
    days.length ? Chart({ type: "bar", data: days.map(d => ({ x: String(partsOf(dayOf(d.d)).n), y: d.pts, color: d.pts >= 0 ? UP : DOWN })), barWidth: 0.55, barRadius: 3, xAxis: true, yAxis: false, axisColor: SOFT, height, ...WIDE }) : second("The first day is still open", 13, { height }));
};

widget = {
  layout: 2,
  settings: { threshold: { title: "Threshold", type: "number", min: 5, max: 60, step: 1, default: 25 } },   // points: a star lean this large may lead a Smart Stack
  initialState: { date: null, status: "", prev: 0, closes: [], leans: [], days: [] },
  refreshMinutes: 10,
  async load(ctx) {
    const r = await fetch(DATA);
    if (!r.ok) throw new Error("HTTP " + r.status + " for the leans: " + (await r.text()).slice(0, 200));
    const d = await r.json(), c = d.candles || [], s = ctx.state;
    if (!d.date) throw new Error("The leans have no date");
    const at = new Map(c.map((x, i) => [x.time, i])), asOf = d.updated ? Date.parse(d.updated.slice(0, 16) + ":00Z") / 1000 : 0;
    s.leans = (d.leans || []).filter(l => l.at <= "15:15").map(l => {   // scored as the app's page does: only a finished candle
      const time = Date.parse(d.date + "T" + l.at + ":00Z") / 1000, i = at.get(time), ready = i > 0 && !c[i].paused && (i < c.length - 1 || asOf >= time + 600 || d.status === "closed");
      return { slot: Math.round((time - Date.parse(d.date + "T09:35:00Z") / 1000) / 600), up: l.lean === "up", star: !!l.confident, size: l.size || 0, right: ready ? Math.sign(c[i].close - c[i - 1].close) === (l.lean === "up" ? 1 : -1) : null };
    });
    s.date = d.date; s.status = d.status; s.prev = d.prev_close || 0; s.closes = c.map(x => x.close);
    s.days = (d.live_record?.by_day || []).slice(-10).map(x => ({ d: x.d, pts: x.star?.pts || 0 }));
  },
  timeline(ctx) {   // the lean's own end, then the market's close
    const v = view(ctx);
    return v.mode === "live" || v.mode === "over" ? [v.end, ist(ctx.state.date, "15:30")].filter((at, i, a) => at > ctx.now && a.indexOf(at) === i).map(at => ({ at: at + 1000, state: {} })) : [];
  },
  relevantNow(ctx) { const v = view(ctx); return v.mode === "live" && v.big; },
  leftOut: { small: ["refresh"] },
  actions: { async refresh(ctx) { await widget.load(ctx); } },
  render(ctx) {
    const v = view(ctx), f = ctx.family, room = ctx.width - 40;
    const lean = v.mode === "live" || v.mode === "over", moved = o => t((v.move >= 0 ? "+" : "−") + percent(v.move), 13, "semibold", { color: v.move >= 0 ? UP : DOWN, ...o });
    if (f === "small") return VStack({ ...root, align: "leading", spacing: 0 }, tight(ctx, v, 13));
    if (v.mode === "none") return VStack(root, HStack({ align: "top", ...WIDE }, hero(ctx, v, f !== "medium"), Spacer(), again), Spacer());
    if (f === "medium") return HStack({ ...root, spacing: 16 }, VStack({ align: "leading", spacing: 0, width: 140, maxHeight: "infinity" }, tight(ctx, v, 15)),
      VStack({ spacing: 4, ...FULL }, HStack({ align: "top", ...WIDE }, lean ? VStack({ align: "leading", spacing: 4, ...LEFT }, t("NIFTY " + points(ctx, v.price), 13, "semibold"), moved()) : second(starScore(v), 13, LEFT), again), dayLine(ctx, v, ctx.height - 80)));
    const top = HStack({ align: "top", ...WIDE }, hero(ctx, v, true), Spacer({ minLength: 0 }), again);
    if (f === "extraWide") {
      const hero2 = HStack(LEFT, hero(ctx, v, true), Spacer({ minLength: 0 }));
      const half = (room - 32) / 2;
      return ZStack({ ...root, align: "topTrailing" }, HStack({ spacing: 32, align: "top", ...FULL }, VStack({ spacing: 12, width: half, maxHeight: "infinity" }, hero2, lineHead(ctx, v), dayLine(ctx, v, ctx.height - 40 - 126)),
        VStack({ spacing: 20, width: half, maxHeight: "infinity" }, board(ctx, v, half, 40), history(ctx, ctx.height - 40 - 172))), again);
    }
    const tiles = Math.floor((room - 52) / 12) * 3 + 27, big = f === "extraLarge", past = big ? 136 : 0;
    return VStack({ ...root, spacing: 0 }, top, Spacer({ minLength: 8 }), lineHead(ctx, v), dayLine(ctx, v, ctx.height - 40 - 76 - 20 - tiles - 24 - (past ? past + 16 : 0)), Spacer({ minLength: 8 }), board(ctx, v, room),
      big ? VStack({ padding: { top: 16 }, ...WIDE }, history(ctx, past - 27)) : null);
  },
  extraWide: ctx => widget.render(ctx),
  lockScreen: {
    circular: ctx => { const v = view(ctx), w = words(ctx, v, true), lean = v.mode === "live"; return VStack({ spacing: 0 }, Icon(v.mode === "early" || v.mode === "none" ? "clock" : w.up ? "arrow-up" : "arrow-down", { font: 20, weight: "bold", label: v.mode === "early" || v.mode === "none" ? "Waiting" : w.up ? "Up" : "Down" }), Text(lean ? points(ctx, v.last.size) : v.mode === "none" ? "–" : v.mode === "early" ? "NIFTY" : Math.abs(v.move).toFixed(1) + "%", { font: 15, weight: "semibold", lineLimit: 1, minScale: 0.6 })); },
    rectangular: ctx => { const v = view(ctx), w = words(ctx, v, true), lean = v.mode === "live" || v.mode === "over";
      return VStack({ align: "leading", spacing: 0, ...LEFT }, Text(v.mode === "none" ? "NIFTY" : "NIFTY " + points(ctx, v.price), { font: 15, weight: "semibold", lineLimit: 1 }),
        Text(lean ? w.value + ", move " + points(ctx, v.last.size) + (v.last.star ? ", star" : "") : v.mode === "none" ? "Getting the lean" : w.line, { font: 15, lineLimit: 1 }),
        Text(lean ? w.line : v.mode === "none" ? "Next 10 minutes" : v.mode === "early" ? firstLean(ctx) : score(v), { font: 15, lineLimit: 1, minScale: 0.8, color: "secondary" })); },
    inline: ctx => { const v = view(ctx); return Text(v.mode === "none" ? "NIFTY next 10 minutes" : v.mode === "live" ? "NIFTY next 10 min: " + (v.last.up ? "up" : "down") : "NIFTY " + points(ctx, v.price) + (v.mode === "early" ? "" : (v.move >= 0 ? " +" : " −") + percent(v.move)), { lineLimit: 1 }); },
  },
};
