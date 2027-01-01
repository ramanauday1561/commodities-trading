# Handoff: everything discussed and built with Claude (to 10 Nov 2026)

This file carries the context of the long Claude Code session that built most of this app (Oct - 10 Nov 2026), so a
new session can pick up without it. `CLAUDE.md` has the standing rules; this file has the history, the numbers and
the open items. Dates are IST. Nothing secret is in here (keys live only in GitHub secrets).

---

## 1. What the app is

- **Owner:** trades NIFTY options; watches the app on an iPhone (home-screen web app, iOS 26), mostly the **Next 10**
  screen. Wants honest, tested numbers and plain short explanations.
- **Site:** GitHub Pages from `docs/` on `main`. Pages: `next.html` (opens first since 6 Nov), `today.html`,
  `status.html`, `live.html`, `index.html` (Forecast), `history.html`, `kite.html` (morning Kite login).
- **UI:** Liquid Glass look (Glisse 0.5.0 on React 18.3.1, bundled by esbuild from `ui/` into
  `docs/vendor/glass-ui.js`, no CDN). `nav.js` adds the tab bar (Next 10, Today, Status, Live, Forecast) and the ⋯
  "More" menu (History, Kite login, and a temporary "Screen check" = `next.html?debug`). `theme.css` holds the shared
  styles (currently `theme.css?v=9`, service worker cache `forecast-v23`).
- **Back end:** GitHub Actions only (see README "What runs when"). Data in branches (README "Where data lives").

## 2. Branch flow and how releases work

- Since 5 Nov 2026 (owner's choice: "Staging branch"): every PR goes into **`dev`**; a release PR **`dev` → `main`**
  puts it live. The owner merges releases; on request Claude has merged feature PRs into `dev` after CI passed.
- `site.yml` publishes on `docs/` changes; `predict.yml` runs also publish (shared `pages-main` concurrency group, so
  one publish can cancel another: that is normal).
- Tests: `tests.yml` on every PR and on pushes to `main` and `dev` (`python -m unittest discover -s tests`, 240 tests on
  10 Nov). Locally, `pip install lightgbm yfinance exchange_calendars` first.

## 3. Kite Connect (Zerodha)

- Plan: Kite Connect, ₹500/month. **Market data needs no static IP.** Order placement does (Zerodha rule from 1 Apr
  2026); the app does not place orders.
- Daily login: `kite.html` → Kite → `request_token` → `kite-login.yml` exchanges it (SHA256 checksum with the API
  secret) → access token stored **Fernet-encrypted** (key from the API secret) in the `kite-session` branch, valid to
  06:00 next day. The page checks the API key and the GitHub token before going to Kite (fixed "Invalid api_key" and
  GitHub 401 problems on 4 Nov).
- Historical API limits: 60 days a request for minute, 100 for 5-minute, 2000 for day; `continuous=1` only for daily
  futures; expired option contracts are not available.
- Code: `scripts/kite.py` (`session()`, `history()`, `quote()`, `instruments()`, `login`, `load`, `check`, `test`),
  `scripts/prices.py` (Kite first, Yahoo fallback; checks into `data-health.json`), `scripts/intraday_data.py`
  (5-minute history; Kite candles replaced Yahoo days from 19 May 2026; `sources.json` per day),
  `scripts/options_live.py` (snapshots every 10 min, 21 strikes x 2 expiries with OI; 5-minute option candles after the
  close; the paper straddle), `scripts/futures_data.py`, `scripts/positions.py` + `keeper.py` (your positions every
  2 minutes, phone alerts only, never stored).

## 4. Timeline of the work (PR numbers)

- **Oct 2026 (#1-#70):** forecasts for NIFTY, gold, silver, crude (Kronos + LightGBM), the 09:15 signal, scoreboard,
  Telegram/ntfy alerts, stop watcher, Live chart with Grok notes, replay, intraday-rule studies, US-event stand-aside,
  days-like-today, 11-year long-signal test, GIFT Nifty recorder, sidebar nav, Next 10 min page (#68-#71), many
  studies (see `STUDIES.md`).
- **1-3 Nov:** real option prices from NSE bhavcopy (#72), weekend improvements (#73), UI polish (#75), Yahoo
  "frozen feed" handling (#76; really the closing auction, see section 7), stale previous close (#77), chart scale
  (#78), improvements (#79).
- **4 Nov:** Kite Connect (#80, #81 key check), robust prices + Kite history repair (#82/#83), live option prices
  (#84), short-option study (#85), position alerts (#86), wider chain + paper straddle (#87), prune fix keeping shared
  files (#88), move-size forecast (#89), Today page (#90), Liquid Glass UI (#91), Kite futures study (#92).
- **5 Nov:** UI fixes (#93 glass, #94 site publishing on docs merges, #96 iOS bar, #97 UI pass, #100 bar lower),
  releases #95/#98/#99; staging branch flow adopted; **paper accounts on real option prices (#101)**; order server +
  Orders page (#102), **removed on request (#104)**, releases #103/#105.
- **6 Nov:** app opens on Next 10 + tab order (#106); a 100lvh tab-bar pin hid the bar on the iPhone (#107), reverted
  with a temporary Screen check (#108/#109); **fix: Live and Next 10 scroll as ordinary pages** so the bar reaches the
  bottom (#110/#111). Root cause: iOS 26.0 home-screen apps end "viewport-sized fixed containers" ~60 pt early
  (Safari 26.1 release note); Today (an ordinary scrolling page) was always fine.
- **9 Nov:** **lean filters study + no 15:15 lean since the closing auction (#112)**, release #113.
- **10 Nov:** NSE holiday (Diwali Balipratipada). Installed the "ponytail" skill on the owner's claude.ai account
  (works in new sessions). This handoff file (#114). Then, in a **new session** (the second one):
  - **#115** live leans record no longer counts the old 15:15 leans: 252 → 245 leans, -₹18,936 → -₹18,160 over the 8
    days 29 Oct - 9 Nov (seven 15:15 leans dropped; each had lost ₹72-152).
  - **#116** short straddle since 2022 (`straddle_recent_study.py`, mode `straddle2022`): FAILS; the same numbers on
    GitHub Actions (run 42773839158).
  - **#117** Next 10: "Day so far: Trending up / Trending down / Choppy" and the 09:15 lean's record on real prices.
  - **UI pass:** Today's paper accounts rows (the gain first, the balance and "up on N of M days" under it); larger
    tap areas for "details ›", "Replay ▸" and the footer links; Kite page and Live page wording brought up to date.

## 5. What has been tested (the honest record)

All walk-forward, pass rules written before each run. Full detail in `STUDIES.md` and the study scripts' docstrings.

- **09:15 signal:** made money 2015-2021, about break-even since 2022 (GIFT Nifty prices the overnight move into the
  open). In options it loses since 2022 (`option_study.py`). In futures (`futures_study.py`, 4 Nov) it FAILS: 11-year
  walk-forward -₹95 a lot a trade with the stop, since 2022 negative; futures open ~0.14% above the index.
- **Next 10 leans (`nextcandle_study.py`):** right 51-53%, lose after option costs every year (most confident: -₹73 a
  lot a trade). 30/60-minute horizons near break-even, still losing.
- **Move size (`movesize_study.py`):** PASSES as a forecast (10.4% better than the usual size, all 10 years); shown on
  Next 10. Does not make the leans pay (-₹87 a trade on big-move candles).
- **Lean filters (`leanfilter_study.py`, 9 Nov):** ★ only -₹72, size ≥ 1.2x usual -₹95, trending day + lean with
  the day -₹99, every lean -₹106 a lot a trade; **all fail in 10 of 10 years**.
- **Real option pricing (9 Nov, 256 pairs of Kite quotes 10 minutes apart):** an ATM option moves **0.569x** NIFTY's
  move on its side and loses ~0.08 points per 10 minutes; the app's "0.5x, no decay" pricing is about right.
- **Short options (`short_option_study.py`, 4 Nov):** none of six variants passes. The 50%-stop short straddle made
  +₹229 a lot a day over 2015-2026 (8 of 12 years, since 2022 +6.9 pts a day) but lost every year 2015-2019; it fails
  the rule on the first half. Now paper-traded live. An ATM straddle *bought* from the open lost in all 12 years.
- **★ leans held longer (`star_hold_study.py`, 10 Nov, before the owner trades ★ leans with real money):** held 10,
  30, 60 minutes or to the close, on real option pricing: -₹72, -₹53, -₹53, -₹112 a lot a trade; 0, 1, 1, 2 of 10 years
  up. ALL FAIL. Right 53% whatever the hold.
- **Short straddle since 2022 (`straddle_recent_study.py`, 10 Nov):** FAILS a harder rule. +₹464 a lot a day over
  1,194 sessions, but 2023 lost (-₹114 a day) and hard costs leave 3 of 5 years up. The bhavcopy model matched the
  paper trade on the 4 Kite days to within ₹360 a day.
- **Other failures:** intraday chase/fade/flip rules, midday recovery, trend-day ride, 1-minute inputs, PCR, FII
  positions, hourly forecasts (see `STUDIES.md`).

## 6. Live numbers so far (Kite real prices, ₹ per lot of 65 after ~₹120 costs)

Paper accounts (`paper_accounts.py`, ₹2,00,000 each from 4 Nov; `options-live/paper/accounts.json`,
`docs/data/paper-accounts.json`):

| Account | 4 Nov | 5 Nov | 6 Nov | 9 Nov | Total | Balance |
|---|---|---|---|---|---|---|
| Every Next 10 lean | -5,714 | -8,407 | +18,165 | -1,527 | +2,517 | 2,02,517 |
| ★ leans only | -1,294 | +488 | +5,258 | +761 | +5,213 | 2,05,213 |
| Paper short straddle (50% stops) | +4,081 | +4,833 | +8,724 | +663 | +18,301 | 2,18,301 |
| 09:15 signal's lean, open to close | -9,425 | -8,401 | -12,266 | -3,130 | -33,222 | 1,66,778 |

Notes: 6 Nov was a steady +2.0% trend day (close 25,030.35); 9 Nov a choppy day (open 25,076, low ~24,850, close
25,044.65). 8 Nov (Sunday) was the Diwali Muhurat session, close 24,986.40, which is why 9 Nov's "yesterday" was
24,986.40. The page's half-delta estimate of the leans was -5,094 (4 Nov), -6,256 (5 Nov), +16,783 (6 Nov),
-5,042 (9 Nov). Leans record on the page since 29 Oct: lost on most days (5 of 6 to 6 Nov).

## 7. Things learned about the data (not bugs)

- **NSE closing auction since 3 Aug 2026:** continuous trading in F&O stocks stops at 15:15; NIFTY stands still until
  the auction sets the close at 15:30. Every 15:15 and 15:20 5-minute bar since is flat; the 15:25 bar jumps to the
  official close. What earlier code called Yahoo's feed "freezing from about 15:10" was this. Since #112 the last lean
  is for 15:05 (`nextcandle.last_full`), and the Next 10 page explains why.
- Holidays and special sessions come from `calendars.py` (exchange_calendars XBOM): 8 Nov 2026 Muhurat (a session),
  10 Nov and 24 Nov 2026 holidays.
- `prune_data.py` must keep shared files (`KEEP`: options-live.json, options-nifty.json, data-health.json,
  paper-accounts.json); it once deleted them (#88).

## 8. iPhone / UI lessons

- Real iPhone (iOS 26.0 home-screen app) differs from the Playwright simulator for bottom-fixed elements. Pages built
  as one screen-sized fixed box (`html, body {height:100%; overflow:hidden}` + `.wrap {position:fixed; inset:0}`)
  ended ~60 pt above the screen's edge; ordinary scrolling pages did not. `theme.css` now makes Live and Next 10
  scroll as ordinary pages when the glass UI is on. Do not pin the bar to `100lvh` (it went below the drawable area).
- The ⋯ menu sits in the header's corner (`gui-more-corner`), inline in `.top` rows, or fixed at the top right.
- Native buttons get Glisse classes directly (`styleNative`), not React copies (they went missing in Safari).
- Layout checker scripts used (in the old session's scratchpad, not in the repo): tab bar position and gap, ⋯ overlap,
  text outside its glass box, at 320/375/390/430 widths. Re-create them with Playwright if needed.

- 10 Nov UI pass, how it was checked: every page screenshotted with Playwright at 393x852 on the latest `site-data`
  files (copied into `docs/data` of a scratch copy), counting text under 11px, tap targets under 40px and anything
  wider than the screen. Small links get a finger-sized tap area from an invisible `::after` (Today's "details ›",
  History's "Replay ▸") or inline padding (footer links), so the layout does not move. In Today's rows a value in a
  `<span>` is greyed by `.row span:first-child`; use another tag for coloured values.

## 9. Things removed, declined or brought back

- **Order placement:** an order server (`server/`) and an Orders page were built on 5 Nov (#102) because Zerodha needs a
  static IP for API orders, then removed on the owner's request (#104). **On 10 Nov the owner asked for it back** to
  trade real money (#119; the code is the same as #102). It runs on a **Hostinger KVM 1 VPS in Mumbai** (id 2147705,
  Ubuntu 26.04, IP 189.72.149.115, whitelisted in Kite by the owner on 10 Nov); the guide is `server/README.md`. It
  runs only the owner's own picks; nothing the app suggests becomes an order. Claude never handles the Kite keys or
  the Orders passcode; the Hostinger connector lets it read and manage the VPS.
- No private repository; the 151-trading-strategies repo is not to be used.

## 10. Open items and ideas

1. **Short straddle since 2022:** tested 10 Nov (`straddle_recent_study.py`, mode `straddle2022`): FAILS. 2023 lost,
   and doubled costs with worse stop fills leave it up in only 3 of 5 years (+0.99 points a day). It stays a paper
   trade; look again when the paper record has about 60 sessions.
2. **Next 10 page:** done 10 Nov: a "Day so far: Trending up / Trending down / Choppy" line (the lean filters study's
   40% rule) and the 09:15 lean's record on real prices. Both are descriptions, not signals.
3. **Remove the temporary "Screen check"** entry from the ⋯ menu (`nav.js` MORE, `?debug` code) once the owner
   confirms the tab bar is right on every page (the fix in #110/#111 is live).
4. Done 10 Nov (#115): the live leans record no longer counts the old 15:15 leans.
5. The routine "NIFTY pre-open starter" fires into the old session; move it to a new session if wanted.

## 11. Everything the owner asked, in order (this session)

Earlier (to 5 Nov, from the session's summaries): fix the UI not updating (price axis squashed); why the status page
always says NOTHING, improve the app; connect Kite without a static IP; secrets added, check and
run everything; Kite login errors (invalid api_key, GitHub token) fixed; check Kite prices; make the codebase robust
with Kite (three PRs, no private repo); fix merge conflicts; improve more: option-selling backtest, position alerts,
wider chain + paper straddle, move-size forecast, Today page, prune fix; backtest 4 Nov; Glisse Liquid Glass UI; use
Kite instead of waiting a month for records; paper-money replay of the leans; gap-up CALL question (advice given:
information only); many UI fixes (misalignment, bottom navbar, ⋯ position, Live chart, text outside boxes, leans
direction, scroll height); "don't make PRs directly update main" → staging branch flow.

From 5 Nov (this part of the session):
- 5 Nov: improve the app and backtest today (→ paper accounts #101); run today's backtest; where to see the paper
  straddle (Today → Options card; Live → panel "Paper trade, no money"; Today → Paper accounts card); place bids
  from a static IP → order server built (#102); "use real money" → steps given; merge all PRs and make a release;
  **remove all the order code** (#104, release #105).
- 6 Nov: "finally made some profit" → review of the day (+₹18,165 on real prices), make Next 10 the home screen, fix the
  bottom navbar (#106/#107 → bar vanished → #108/#109 → #110/#111 fixed); make the release PRs.
- 9 Nov: make sure everything works before the open (jobs started by hand; Kite login confirmed; prev close 24,986.40
  explained); discuss improvements → do 1 (filters) and 2 (real pricing) and make the PR (#112); release after
  backtesting today's data and checking storage (#113; closing-auction finding); run the tests and check after merge.
- 10 Nov: are you ready for today (NSE holiday); install the ponytail skill for the whole account (uploaded on
  claude.ai, enabled; works in new sessions); save the whole conversation to a markdown file (this file + `CLAUDE.md`).
- 10 Nov, new session: read `CLAUDE.md` and this file, improve the app and make a PR (#115); did you backtest and
  check the latest data (checked on the stored live days); would changing the model help (no: every lean model
  tested loses after costs; the Claude model is not the limit); do the short straddle backtest and a new PR (#116);
  use Kite if Yahoo is blocked (not needed: the stored 5-minute history is used; the keys stay in GitHub secrets);
  start the straddle2022 run and improve the app (#117); improve the UI/UX and update these two files. Then: test the
  app on previous Kite data (the paper accounts re-scored from the saved quotes: all 16 day figures match) and how Kite
  can work for Claude (through GitHub Actions; keys stay in GitHub secrets); "I want to place real money": the order
  server brought back (#119); which server to rent (Hostinger KVM 1 in Mumbai, paid by UPI, bought 10 Nov; plain
  Ubuntu, no add-ons); the Hostinger connector added on claude.ai; the guide rewritten for Hostinger. Then: firewall set up through the
  connector; release #120; Kite key check passed; `setup.sh` run by the owner on the VPS (daily loss limit ₹20,000;
  the first passcode was shown in a screenshot and the owner was told to change it); how much to fund Kite; "we will
  pick the ★ leans": the ★ hold study (fails) run before that. 11 Nov: ₹20,000 added to Kite; real money on ★
  leans only, through the server; "check brokerage before buying or selling" and "a dashboard with only the money,
  from the Kite API": Kite's charges API on the Orders page and in the P&L / loss limit, and the Money page. Then:
  Money in the tab bar (a ₹ icon, `ui/src/glass-ui.jsx` rebuilt into `docs/vendor/glass-ui.js?v=3`), Live moved to the
  ⋯ menu; Orders' "Be out by" time box overflowed on the iPhone and pushed the page sideways (fixed with
  `appearance:none` on the time input). 11 Nov morning: a phone alert (ntfy / Telegram, urgent) for each new ★
  lean: side, at-the-money strike, the time made (`live.star_alert`); the ★ rule itself was checked against the tested
  one (top 20% of training confidence, model trained to 9 Nov) and not changed. 11 Nov ~10:15: the first three ★ leans came and
  nothing was bought (the server only ran phone picks); the owner asked "make it place orders automatically, don't
  wait for me": automatic ★ picks behind `AUTO_STAR=1` (`server/orders_server.py` `Auto`), `CLAUDE.md` rule updated. The
  first version polled GitHub's API every 20 s; without a login GitHub allows 60 requests an hour (304s included), so
  from about 12:20 every check was refused and the 12:35 and 12:45 ★ were missed. Now every 75 s (48 an hour) and it
  waits for the reset when refused. raw.githubusercontent.com was not an option: it caches for 5 minutes. Then
  from 13:25 the ★ orders reached Kite but were refused: the VPS sent them from its IPv6 address (2a02:4780:...),
  and only the IPv4 one is whitelisted. Fix: prefer IPv4 (`precedence ::ffff:0:0/96 100` in /etc/gai.conf, now in
  `setup.sh`). The charges lookup also failed (urlencode on a JSON list): fixed; until then the ₹120 estimate was used. 14:39:
  the server's orders reached Kite and were refused: **"NFO is disabled for your account"**; the owner must activate
  the F&O segment on Zerodha Console. Later: the 60-30-10 colour rule (Desert Sand, Olive Drab, Signal Yellow) applied
  to every page; see `CLAUDE.md`. Evening: (1) practice mode `AUTO_STAR=practice`, (2) the ★ report card on Next 10 (★
  right / points per day, and ₹ on real prices from the paper account; since 29 Oct: 41 of 61 right, +594.7 pts, 8 of 9
  days up), (3) the lean made on the VPS (`LocalLeans`): today replayed with the morning model (rebuilt with
  `nextcandle.train(before=11 Nov)`, 101,982 candles as live) matched all 33 published leans and all 14 ★, through the
  server's own code path, and made the 09:35 lean GitHub missed. The model on site-data is retrained every evening on
  that day, so a check must use a model trained before the day. The automatic ★ rules on saved real option candles,
  4-11 Nov: 43 trades, 49% won, +₹15,272 (+₹355 a trade), almost all on the trend days 6 and 11 Nov; the 9-year test
  is still negative. 11 Nov 17:40: rerunning the first day's ~/setup.sh never installed lightgbm (an old copy of
  the steps); `bash /opt/nifty-orders/server/setup.sh` did ("leans made here too"). The `dev` branch had been deleted
  on GitHub after the release merge; recreated from `main` (nothing lost). Evening: the VPS takes over the 10-minute updates
  (`market_run.sh` + `nifty-market` timer; heartbeat `runner.json`; GitHub falls back when it is over 15 minutes old),
  serves the page data at `/data/` (pages prefer it while fresh), and does the morning Kite login (`/api/kite-login`,
  copied to the kite-session branch). Tested here: the market script end to end against a local copy of the data
  branches (pulls, pushes, heartbeat, 33 files served; the price steps need Kite, not reachable from the sandbox), the
  page data choice (fresh: VPS; stale or down: GitHub), the login endpoint and the keeper's heartbeat rule.
- 11 Nov 2026 (later): **Telegram removed** at the owner's request (they use the app, and never set the bot token or
  chat id): `send_telegram` and the channel in `status.py`, the `TELEGRAM_*` keys in the workflows and the VPS setup
  prompts. Phone alerts remain only through ntfy (`NTFY_TOPIC`, optional); without it the alerts are just not sent.
- 12 Nov 2026: **the design kit on every page** (owner: "too much text, group it, icons, better tables"; liked the Next 10
  redesign, then asked for the rest). `docs/kit.css` + `docs/ui.js` (`UI.sec`, `UI.tile`, `UI.pill`, `UI.alert`,
  `UI.ico`; classes prefixed `k-`). Next 10: a short top card, then Today / Your real ★ picks / Report card / Today's
  leans / Track record / About. Today, Status, Money: sections with icons, tiles, new tables. Forecast: its folding
  sections use the kit with a summary each. Live: the panel's parts are sections. Orders: chips and tiles for the
  server, a row per pick with pills. Kite: the help is a folding section. History already used tiles and pills.
  Same numbers and wording everywhere, rearranged. Also 12 Nov: the order server's GitHub copies (VPS market updates,
  the Kite login copy) failed with 403: the owner's fine-grained token needs Contents: Read and write.
- 12 Nov 2026 (evening): **study starrules** (star_rules_study.py; owner asked for the three tests): the server's 10%
  stop, skipping early * leans, the time of day. A and B fail; C "only 14:05-15:05" passes as written but not once a
  stopped trade is priced at the 10-minute close it is seen at (every variant then loses about Rs50 a trade, 1 of 10
  years). Real option candles (40 picks, 5 days) favour a wider stop and the afternoon, too few to act on. No change
  on the server; re-run at about 30 days of options-live candles.
- 13 Nov 2026: **study startarget** (owner: sell when in profit instead of holding 30 minutes). Targets of +10-30% cut
  the big moves and lose more (nine years: -Rs132 to -258 a trade vs -81 for today's rule); trailing / breakeven stops
  change about Rs1 a trade. None passes; the server's rule stays. 13 Nov also: the VPS ran the 10-minute updates all
  day with Kite prices (token fixed with Contents: Read and write); the only * lean was 15:05, after the server's 15:00
  last entry, so no order (correct by design).
- 16 Nov 2026: **Health card** (Status page: 10-minute updates on the VPS, saving to GitHub, Kite login, AI notes, order
  server, data checks, each with a mark and the one thing to do; fresh.js vpsJSON / githubJSON) and **Today vs the
  backtest** (Money page section and Next 10's real-picks section: today's automatic * picks after charges against nine
  years of the same rule, from docs/star-days.json made by scripts/star_days.py). 16 Nov also: 6 * leans, 1 right; the
  xAI key on the VPS is refused ("team has no credits"): credits at console.x.ai or a Groq key.
- 17 Nov 2026: **APP_CAPITAL** on the order server (owner: added Rs20,000 to Kite for another app that shares the
  wallet; this app may use only its Rs17,062.60). The server keeps this app's running total (its real picks' net after
  charges, kept across days in state.json "app") and refuses a pick whose cost goes past capital + total - money in open
  picks. Shown on the Orders and Money pages; the Money page's Kite figures are the whole shared account.
- 17 Nov 2026 (evening): Money page today's numbers from today's own picks (a pick that closed before the per-day
  record showed Rs0.00). **Study starsize**: no size filter or strike passes (25+ points: +Rs28 but 3 of 7 years).
  **AUTO_STRIKE** switch on the server (otm1 / otm2), asked by the owner for cheaper strikes; off unless set.
- 17 Nov 2026 (late): **AUTO_MIN_SIZE** on the server, the owner's choice (real money, no paper track): a * lean is
  bought only when its expected move is at least that many points (LocalLeans now passes the size). Verified on the
  published * leans 4-17 Nov with Kite's real candles: 14 of 48 at 25+ points, +Rs7,369 (6 won), +Rs11,902 of it on
  6 Nov; all 48: +Rs11,227.

- 18 Nov 2026: **Study starstreak** (keep a pick through a run of same-side * leans; skip the 09:25/09:35 leans): none
  passes (better on average, but in only 3-4 of 7 years). Next 10: the report card adds a row for the 25+ point * leans
  the server buys (live.next_record "star_big"), and the chart marks your real picks (Buy / Sold with the result) from
  the order server; the server now records when a pick was sold ("out_at").
- 19 Nov 2026: **NIFTY 50 only** (owner): gold, silver and crude removed from scripts/instruments.json (the forecast
  runs, the Forecast page's chips, the weekly note); predict.yml's prune step drops their data files on the next run.
  Gold and crude stay as *inputs* to the NIFTY models (exo, todaycall), which are unchanged. Money page: "Every trading
  day" shows the days before APP_CAPITAL (from the server's daily Kite totals; the account was this app's alone then) and
  the server puts a result booked before its per-day record on the first day (17 Nov's -Rs248.47 was missing).
- 19 Nov 2026: a real pick (+Rs1,255.86) came on a day whose published * leans were all under 25 points: it came from
  the server's own lean (LocalLeans), which can differ from the published one. Each automatic pick now records the lean
  it was bought on (`lean_info`: expected and usual move, made on the server or GitHub) and the server log says it;
  Next 10 shows the expected move per pick. **Study starrel** (move vs the usual one; the 15:05 lean): none passes.
- 20 Nov 2026: the 09:35 * pick (up, 27.6 points expected) was right but its CALL dipped 12.5% inside the first 5 minutes
  and the 10% stop sold it (-Rs810.23 after charges; held 30 minutes about +Rs1,287). **Study starstop** priced the stop
  inside each 5-minute candle (stored highs and lows): no wider stop passes (better on average, but far worse in wild
  years like 2020; 3-4 of 7 years); the 10% stop stays, the server is unchanged. Next 10's "1 lot" column now says
  "1 lot, 10 min" and marks estimates with ≈ (real prices with •), with a note that real picks (30 minutes, a stop) can
  differ. Day: gap down to 25,368, close 25,800.6; * leans 9 of 10 right on direction; paper * leans +Rs1,937.
- 23 Nov 2026: **ten * leans (25-63 points expected), no pick.** 24 Nov is a holiday, so the weekly options expired on
  23 Nov; the server never buys an option expiring that day, took the 1 Dec contract, and one ATM lot cost
  Rs17,600-18,600, more than this app's money (Rs16,798.70): every pick was refused by the APP_CAPITAL check. The Money
  page said only "0 picks". Owner's choice: **AUTO_STRIKE=otm2** on the VPS (two strikes out of the money: Rs14,700-15,400
  that day). The server now keeps each * lean it did not buy with the reason (`auto_skipped` in the day's state and in
  /api/state: "refused" with the server's message, "small" under AUTO_MIN_SIZE), and the Money page shows them above
  "Today vs the backtest".
  **Study startrend** (skip a * lean that bets against a trending day): the real days say yes (4-23 Nov, the 18 skipped
  picks lost Rs16,804; 23 Nov alone -17,640), nine years say not steadily (better in 3 of 7 years, need 5): does not
  pass; the server is unchanged. On 23 Nov's real candles every * lean bought on its own would have lost: ATM -Rs11,243,
  otm1 -10,788, otm2 -9,800 (20 leans): the day, not the strike, was the problem.
- 25 Nov 2026: five real picks at two strikes out (otm2), before charges: 09:35 +Rs1,596 (held 30 min), 10:15 -1,134,
  10:55 -1,086 and 13:05 -1,076 (each sold by the 10% stop within 4-26 minutes), 11:05 +94: about -Rs1,606. The 10:55
  and 11:05 leans expected only 21 and 24 points: AUTO_MIN_SIZE was not in /etc/nifty-orders.env (set to 25 that evening; 24 Nov it held only
  AUTO_STAR=1, then AUTO_STRIKE=otm2 was added). Kite REJECTED the 12:15, 12:45 and 12:55 * orders ("Insufficient
  funds": margin needed ~Rs33,100-34,400, available Rs32,698), because the owner's other app's trades were using the
  shared Kite account's margin; APP_CAPITAL cannot see that. The server marked them "not entered" but the pages
  showed nothing; a rejected automatic pick now goes into `auto_skipped` with Kite's message (Money's red box).
  13:15 was refused for this app's money (13:05 open), 13:45 by MAX_LOSS_DAY (3000). Merged first (#148), on a wrong
  guess: leans reaching the server after AUTO_MAX_AGE are listed as "late" (kept as a guard). **Study stargrace** (a
  grace before the 10% stop): none passes; the stop is unchanged.
- 26 Nov 2026: first day with APP_CAPITAL 20,000 (reset; the owner added money to Kite) and AUTO_MIN_SIZE 25. NIFTY
  25,873 open, 25,975 high, 25,884 close; five * leans, all "up". Four real picks (two strikes out), all CALLs, none
  stopped: 10:15 +Rs4,131, 14:05 +2,119, 14:25 +1,433, 14:45 -494 (held into the 15:15 exit): +Rs7,189 before charges
  (Kite's m2m). Two picks were open at once (14:05 and 14:25), which the new 20,000 allowed. No Kite rejections. The
  10:35 lean (22.8 points) was skipped by AUTO_MIN_SIZE; on the real candles it would have made about +Rs1,330.
  Fills came 2-7 option points above the 5-minute candle's open (the order goes ~15 s after the candle starts).
  **Study starlate** (no new pick from 14:45): does not pass; the server is unchanged.
- 26 Nov 2026: the owner asked about github.com/Jakeschincariol/day-trader-skill (11 Claude skills for US-stock day
  trading, Yahoo data, Alpaca orders). Not installed: US shares only, Yahoo (blocked in cloud sessions), its own order
  path (orders stay with the order server), unaudited Python. Its one untested idea for us, the opening-range
  breakout, became **study orb**: loses over 12 years (-Rs158 to -218 a trade, up in 0-2 of 12 years) though it made
  money on November 2026's 13 real days. Nothing changes.
- 27 Nov 2026: NIFTY 25,839 open, 25,909 high, 25,607 close (-1.1%). Five * leans, none of 25+ points before 15:00
  (09:45 21.4, 10:35 19.4, 10:55 20.6, 11:15 18.8; 15:05 26.7 is after the last entry): no pick, as AUTO_MIN_SIZE
  25 intends. Bought on their own at two strikes out they would have lost about Rs881 (on Kite's real candles). The
  owner asked why there were stars but Rs0: the Money box says they were under the minimum. Check on the real candles
  (4-27 Nov, every published * lean up to 14:55, otm2, 10% stop, 30 min): 25+ points 52 picks +Rs2,220 (+43 a pick),
  under 25 56 picks +Rs2,031 (+36 a pick): no real difference live; nine years (study starsize) favour 25+. Kept.
- 30 Nov 2026: NIFTY 25,786 open, 25,730 low, 25,987 high, 25,972 close (+1.4% on 27 Nov's 25,607). One real pick:
  the 09:35 * lean (down, 25.3 points) bought the 25750 PUT (two strikes out) at 71.35, sold at 99.60 after 30
  minutes: +Rs1,836 before charges. The premium was low because the day is the eve of the 1 Dec expiry (the server
  buys the next expiry after today). The other * leans (12:55-14:55) were under 25 points and skipped; on the real
  candles at two strikes out they would have made about +Rs649 (27 Nov the skip saved about Rs881). No rejections.
- 1 Dec 2026 (weekly expiry day; the server buys the 8 Dec contract): NIFTY 26,033 open, 26,077 high, 25,864 low,
  25,893 close (-0.3%). Nine * leans, eight "up" on a day that fell; only 12:55 (27.1 points) reached 25 (about -Rs26
  on the real candles at two strikes out). The eight small ones would have lost about Rs1,010 together (the 12:25
  down lean alone +Rs3,452). Kite's connector needed a new sign-in, so the real fills were not checked here.
  **startrend re-run** to 1 Dec: real days strongly for the skip (skipped -Rs19,758 on 20 picks), nine years still
  3 of 7: not passed. Added **AUTO_TREND_SKIP** (off unless the owner sets it): leans now carry the day's trend
  (`er`, `since_open` %, `k`, from nextcandle.lean, matching leanfilter_study.trend_inputs exactly on 1 Dec's rows),
  the server skips a * lean against a trend when the switch is 1 (kind "trend" in auto_skipped, shown on Money).
- 2 Dec 2026: NIFTY 25,801 open, 25,814 high, 25,537 low, 25,670 close (-0.9%). The leans now carry the day's trend
  (er, since_open, k) live, as built on 1 Dec. 21 * leans; two of 25+ points, both bought (two strikes out, 8 Dec
  expiry): 09:35 down, 25550 PUT 153.40 -> 163.10 (+Rs631 before charges); 14:55 down, 25500 PUT 126.85 -> 135.70 at
  the 15:15 exit (+Rs575). The 19 small * leans were skipped; on the real candles they would have lost about Rs3,551
  together. AUTO_TREND_SKIP (off) would have changed nothing today: both big leans went with the trend.
  Live check of the 25-point minimum, 4 Nov-2 Dec (real candles, two strikes out, 10% stop, 30 min): 25+ points 56
  picks +Rs5,408 (+97 a pick, 23 won); under 25 86 picks -Rs1,881 (-22 a pick, 34 won). Kept.
- 2 Dec 2026: **study starmin** (owner: is 25 the ideal minimum?): nine years say 25 is the best value (+Rs21.5 a lot a
  day; every value from 0 to 35 is worse); the 17 live days favour 18-22. 25 stays; re-check with more live days.
- 3 Dec 2026: NIFTY 25,780 open, 25,820 high, 25,481 low, 25,614 close (-0.2%; down 1.1% from the high by 10:30, then
  back). Three real picks (two strikes out, 8 Dec expiry): 09:35 down 25650 PUT 108.65 -> 178.15 (+Rs4,518), 09:45
  down 25600 PUT 120.70 -> 158.95 (+Rs2,486), 10:05 up 25700 CALL 164.75 -> 151.40 (-Rs868): +Rs6,136 before charges.
  The 09:55 up lean (31.1 points) was not bought: two picks were already open (MAX_OPEN 2); on the real candles it
  would have lost about Rs1,229. Both up leans bet against a falling day (er 0.74-0.76, NIFTY -0.60 to -0.65% since the
  open): AUTO_TREND_SKIP (off) would have skipped them, about +Rs868 today. Small * leans skipped: about +Rs1,044 missed.
- 4 Dec 2026: a V-shaped day: NIFTY 25,678 open, down to 25,457 at 10:05 (one 5-minute candle fell 120 points, the
  next rose 220), 25,803 high, 25,742 close. Kite's login (07:40) and prices worked all day. Two real picks (25850
  CALL, 8 Dec expiry): 11:05 up 124.70 -> 137.50 (+Rs832), 14:55 up 108.95 -> 107.05 at the 15:15 exit (-Rs124):
  +Rs709 before charges. The 09:35 down lean (24.9 points, 0.1 under the minimum) was skipped: on Kite's candles its
  25550 PUT (120.05) would have hit the 10% stop at 09:45 (-Rs900) before the 10:00 fall. No * lean bet against a
  trend today (AUTO_TREND_SKIP would have changed nothing). Stored candles came after the 15:50 run; checked on Kite.
- 5 Dec 2026: SEBI's new timings from **7 Dec 2026** (the owner forwarded Zerodha's note): F&O stocks trade until 15:30
  (was 15:15), the closing auction is 15:30-15:40, F&O contracts trade until 15:45 (expiring index contracts until
  15:30; they settle on the 15:00-15:30 VWAP, no longer the auction price). So NIFTY moves in the 15:15 candle again:
  `nextcandle.last_full` gives 15:15 from 7 Dec (CAS_TO; 15:05 only from 3 Aug to 4 Dec), the live record scores
  15:15 leans again from 7 Dec, Next 10 shows them, and the server's own lean runs at 15:15 too. Unchanged: the
  stored 5-minute day (09:15-15:25 bars), the order server's hours (picks until 15:00, out by 15:15, well before any
  intraday square-off). To check on 7 Dec: the 15:15 and 15:20 bars move, and how Kite's 15:25 bar ends.
- 7 Dec 2026, first day of SEBI's new timings: NIFTY 25,727 open, 25,677 low, 25,856 high, 25,846 close (+0.4%, a
  slow climb). The 15:15 and 15:20 5-minute bars moved (15:15-15:25 range 25,828-25,846) and the 15:25 bar was an
  ordinary candle (no jump): the closing auction no longer freezes NIFTY before 15:30. The 15:15 lean came back as
  built (#158): up, right (+8.7 points). A quiet day: the largest expected move of any lean was 20.3 points, only two
  * leans (15:05, 15:15, both small and after 15:00), so no pick (Kite shows no trades at all).
- 8 Dec 2026 (weekly expiry; the server buys the 15 Dec contract): NIFTY 25,885 open, 26,142 high (+1.1% by midday),
  25,874 low, 25,931 close. One real pick: 12:05 down (25.9 points), 25950 PUT 127.50 -> 127.90 after 30 minutes
  (+Rs26 before charges, about -Rs100 after). The 10:25 and 11:05 up leans (20.3 and 18.0 points) were skipped by the
  25-point minimum; on the real candles they would have made about +Rs2,402. Money's zero-pick days (#160) are live.
  Live size check, 4 Nov-8 Dec (22 days, real candles, two strikes out, 10% stop, 30 min, every * lean to 14:55):
  25+ points 63 picks +Rs10,619 (+169 a pick); 18-25 points 59 picks +Rs11,574 (+196); under 18 33 picks -Rs11,762
  (-356). Nine years (study starmin) still favour 25; re-check the 18-25 band when ~30 more live days are stored.
- 9 Dec 2026: NIFTY 25,938 open, 26,042 high, 25,840 low, 25,911 close (-0.1%), a range day. Only two * leans, both
  under 25 points (10:15 down 22.5, 10:45 up 20.5): no pick. On the real candles (two strikes out) they would have made
  +Rs1,921 and -Rs198 (+Rs1,723 together), the 18-25 band again. The Kite connector needed a new sign-in here, so
  "no pick" rests on the minimum, not on Kite's order list.
- 9 Dec 2026 evening: the owner asked to consider the Fed decision (9 Dec, 14:00 ET = 00:30 IST 10 Dec) for the 10 Dec
  session. The 09:15 signal already stands aside after US events (todaycall); the * picks did not. **Study starfed**:
  post-Fed sessions worse on average (-Rs65 a pick vs +Rs53, 41 picks since 2021) but not steadily (3 of 6 years):
  not passed, server unchanged. US CPI comes out on 10 Dec after NSE's close, so it moves 11 Dec.
- 10 Dec 2026 (the session after the Fed's 9 Dec hike to 4.00-4.25%, with two more hikes pencilled in for 2027): the
  owner chose real money from the open (no paper hour). NIFTY 25,891 open, up to 26,008 at 09:30, then down all day to
  25,723 (-0.7%), the low in the last candle; the first hour swung 176 points (25,832-26,008). Only two * leans, both
  under 25 points (14:15 up 21.4, 14:25 down 18.5): no pick (Kite shows only the other app's trades). On the real
  candles they would have made +Rs511 and -Rs815. US CPI comes out tonight, after NSE's close: it moves 11 Dec.
- 11 Dec 2026 (after the US CPI release): NIFTY opened at 25,590 (-0.5% gap down, the day's low at 09:15) and climbed
  all day to 25,954, closing near the high at 25,942 (+0.9%). Two real picks, both CALLs on the 15 Dec expiry: 14:35 up
  (25.5 points) 26000 CALL 101.50 -> 106.50 at 15:05 (+Rs325); 14:55 up (30.6 points) 26050 CALL 97.70 -> 88.60, stopped
  at 15:02 (-Rs592) while NIFTY went on to close at the high: -Rs267 before charges. The early rally had only small *
  leans (the biggest move came 09:15-10:30 with no 25+ lean). Small * leans together about +Rs327 on the real candles.
- 14 Dec 2026 (eve of the 15 Dec weekly expiry): NIFTY 25,989 open (the day's high), down to 25,798 at 12:15, 25,886
  close (-0.2%). One real pick: 09:35 up (27.4 points), the 15 Dec 26000 CALL (one day to expiry) 77.60 -> stopped at
  70.25 after 32 seconds (-Rs478 before charges). Small * leans skipped: about +Rs1,094 on the real candles (12:15 up
  +Rs1,973). Checked whether eve-of-expiry picks should buy next week's option instead (real candles, 13 picks of 25+
  points on such days since 4 Nov): the one-day option made +Rs8,910, next week's +Rs7,651: no case to change.
- 15 Dec 2026 (weekly expiry; the server buys the 22 Dec contract): NIFTY 26,017 open (gap up), 26,050 high at 09:20,
  down to 25,815 at 09:55, back to 25,939 close (+0.2%). Three real picks, all held 30 minutes, none stopped: 09:35
  down 25850 PUT 150.15 -> 189.05 (+Rs2,529), 09:55 up 25900 CALL 191.40 -> 199.20 (+Rs507), 10:15 up 25950 CALL 171.55
  -> 171.80 (+Rs16): +Rs3,052 before charges. The 10:15 lean expected 24.8 points, so the server bought under 25:
  the owner set AUTO_MIN_SIZE=18 on 15 Dec (confirmed), after the 14 Dec 18-25 tally (nine years: 18-25 lost in 7 of 9 years; live 4 Nov-14 Dec: +Rs222 a pick). Review after 2-3 weeks; back to 25 if the 18-25 picks lose on most days.
- 15 Dec 2026 evening: **study starmin3** (owner: 18, 21 or 25?), with the 2-open-picks limit: nine years rank 25 >
  21 > 18 (Rs a day +39.0 / +21.6 / -2.6), the 23 live days rank 18 > 21 > 25 (+Rs36,902 / +23,010 / +15,405). No value
  passes as best; 21 is the only one positive in both. The owner's choice stays the setting (18 since 15 Dec).
- 15 Dec 2026 night: **study starminscan** (owner: let the data choose AUTO_MIN_SIZE): every value 12-34, chosen
  walk-forward. Choosing by data did not beat a fixed value out of sample (+5.1 a day vs fixed 25 +48.1); nine years
  peak at 24 (23-26), the live weeks at 18. The owner keeps 18 until the 29 Dec review (a scheduled check-in).
- 16 Dec 2026: NIFTY 25,791 open (the day's high came at 09:15, 25,880), down all day to 25,652 at the close (-1.1%).
  One real pick: 09:45 up (25.9 points), 22 Dec 25850 CALL 153.65 -> 151.35 after 30 minutes (-Rs150 before charges).
  It bet against a falling start (er 0.50, NIFTY -0.20% since the open, 30 minutes in): AUTO_TREND_SKIP (off) would
  have skipped it. No * lean in the 18-25 band before 15:00, so the switch to AUTO_MIN_SIZE=18 changed nothing today.
- 16 Dec 2026 evening: the owner turned on **AUTO_TREND_SKIP=1** (with AUTO_STAR=1, AUTO_STRIKE=otm2, AUTO_MIN_SIZE=18);
  both were reviewed on 29 Dec (below).
- 16 Dec 2026 (evening, owner: "turn off Grok predictions and backtest RBI days"): Grok's morning read and its close
  guesses are off (`live.GROK_PREDICTIONS = False`, PR #170; it was right 9 of 20 mornings and 51% of 740 close runs);
  its "why it moved" notes stay. Study starrbi (RBI decision days, dates read from rbi.org.in): * picks did better on
  RBI days (+Rs133 a pick, 97 picks, 2021-2026) than on other days (-Rs16); skipping them does not pass. No change.
- 17 Dec 2026 (owner: "implement layer 1 and 2", self-improving on every trade without chasing luck; one pick swings
  about +-Rs1,600 against an edge of ~Rs50, so P&L alone needs thousands of picks):
  Layer 1, the order server's execution log: each automatic pick keeps seconds from the lean's candle to the order,
  seconds to fill, re-prices and the Rs paid over the bid/ask middle in and out (state exec_log, last 200, kept across
  days); /api/state gives a 20-day summary and the server's settings; over 90 s late, 45 s to fill, Rs300 of spread or
  a Kite refusal sends an ntfy alert. Layer 2, the shadow book (scripts/shadow.py -> shadow-nifty.json, run in each
  VPS market run and GitHub's fallback): every * lean since 4 Nov on Kite's option candles under 36 settings (minimum
  18/21/25, trend switch, atm/otm1/otm2, stop 10/15%). Money shows both ("How the picks were carried out", "Other
  settings": yours and one change at a time). Information only: a setting change still needs the backtest and the owner.
  First run, 28 days to 16 Dec: the owner's settings +Rs47,061 (94 picks), at the money +Rs57,823, minimum 25 +Rs31,225.
- 17 Dec 2026: NIFTY opened 25,596 (gap down from 25,652), fell to 25,456 by 09:45, rallied to 25,669 by 14:05, closed
  25,631 (-0.1%). One * lean all day: 09:35 up (36.3 points, against the falling start but at k=1, before the trend
  switch applies): on Kite's candles about +Rs940 two strikes out after charges (Kite connector signed out, real fill
  not checked here). Plain leans right on only 13 of 35 candles, the weakest in two weeks. Stars have been rare in
  December (1-8 a day vs 4-21 in November): calmer days give fewer top-20% calls, not a fault. No change. The first
  shadow-nifty.json was wiped by the forecast job's squash; republished, and that job now keeps it (this PR).
- 18 Dec 2026: NIFTY opened 25,710 (up from 25,631), fell to 25,543 by 09:35, then rose all day to close at the high,
  25,804 (+0.7%). One real pick: the 09:45 * lean down (26.2 points, WITH the falling start, er 0.98) bought by the
  server at 09:45; the 09:45 candle went +67.8 and on Kite's candles the PUT two strikes out hit its 10% stop (about
  -Rs694 after charges; the Kite connector was signed out, so the real fill is not checked here). The trend switch
  could not help (the lean went with the trend so far). Every setting in the shadow book lost on it (atm -970, stop
  15% -981). Plain leans 17 of 35. Change: the evening forecast job rebuilds the shadow book right after it saves the
  day's option candles (the VPS's last run, 15:25, comes before they exist, so each day appeared only next morning).
  The Money page hung on "Loading" at 13:19: the server answered locally in 1 ms, so /api/money (live Kite calls,
  15 s timeout each) or the web layer is the suspect; waiting on the owner's timings.
- 21 Dec 2026: NIFTY opened 25,730, low 25,533, high 25,761, closed 25,542 (falling day). One real pick: the 09:45 *
  lean down (25.7 points, with the trend, er 0.94): the candle went +12.5, about -Rs375 two strikes out on Kite's
  candles (real fill not checked: Kite connector signed out). The trend switch skipped the 10:15 up (18.6, against
  the trend), about +Rs172; 10:25 up was under 18. Plain leans 20 of 35. Owner asked "why are we losing, any unwanted
  changes?": no. Since 25 Nov the only trading-related commits were the optional trend skip (1 Dec), the 15:15 lean
  back (5 Dec, from 7 Dec), Grok predictions off (16 Dec, information only) and the execution log (17 Dec); the model
  and features are unchanged and retrain nightly. Shadow book (owner's 18|1|2|10): November +Rs33,884, December to 21
  Dec +Rs13,048 (6 days up, 7 down, 2 flat); 18 with trend off +15,374 in December, 25 trend on +10,437. December is
  smaller because there are fewer and smaller * leans in calmer markets, and one pick swings about +-Rs1,600; the run of
  small losses (10-21 Dec) is within that. Early picks (09:25-09:55) were fine: December +Rs8,185 over 16. No change.
- 22 Dec 2026: NIFTY opened 25,571, fell to 25,248 by 12:40 (-1.3%), rebounded to close 25,421 (expiry day). Plain
  leans right on 16 of 35. Real fills (Kite): 12:55 down 25200 PE 114.95 -> stopped 103.40 at 13:02 (-Rs751); 13:05
  down same PE 108.40 -> stopped 97.00 at 13:19 (-Rs741); 14:35 up 25500 CE 139.50 -> 139.05 at 15:05 (-Rs29); 14:45 up
  25550 CE 130.50 -> stopped 117.40 at 14:55 (-Rs852). Total -Rs2,372 before charges (shadow estimate -Rs2,633 after
  charges). The two down picks came at the day's low as it turned; the trend switch skipped the 13:45 up (+44 points);
  the 18 minimum added the 12:55 and 13:05 picks (min 21 -Rs1,066, 25 -Rs822). Owner asked again whether unwanted
  changes caused the losses: no (same commits as 21 Dec; nothing since). Since 16 Dec (owner's two switches live) the
  shadow book: 18|1 -Rs2,762, 18|0 -2,831, 21|1 -1,195, 25|1 -951; only 22 Dec differs between the minimums. Study
  stardaystop (stop after 1 or 2 stop-outs a day) did NOT pass. Nine-year model: today's rule is down in 2025 and 2026
  (-Rs266 and -122 a lot a day); the live +Rs44k since 4 Nov came mostly in November.
- 23 Dec 2026: no trades. Kite refused the day's login (made at 06:15 IST on the VPS) from the first run: "TokenException:
  Incorrect api_key or access_token" in GitHub's 08:57 and 09:26 runs, the live feed fell back to Yahoo and no option
  quotes or candles were saved (no shadow-book day for 23 Dec). Likely cause: a login that early is wiped by Zerodha's
  morning reset (log in after about 08:00); not proven. The server could not have bought a pick, but the day's only *
  lean (10:25 up, 20.4 points, against the falling start, er 0.42) was skipped by the trend switch anyway; NIFTY rose
  about 16 points over its 30 minutes after first dipping 25 (near a 10% stop two strikes out): about +-Rs500 either way.
  NIFTY opened 25,410, low 25,313, high 25,517, closed 25,460; plain leans right on 15 of 35. Change: the order server
  checks every 5 minutes on trading days (08:45-15:15) that Kite accepts the login and alerts the phone once a day if
  there is none by 09:05 or Kite refuses it, and once when it works again (Session.check, its own thread).
- 24 Dec 2026: Kite login 08:01, worked all day (feed kite). NIFTY opened 25,490 and fell steadily to close 25,263
  (-0.9%), the low near the close; plain leans right on 22 of 35. Real fills: 13:35 down 25200 PE 69.60 -> 72.00 at
  14:05 (30 minutes, +Rs156); 13:55 down same PE 70.60 -> stopped 63.55 at 14:16 (-Rs458); -Rs302 before charges
  (shadow -Rs517 after charges). The six * leans were all down after 09:45 and right over 30 minutes, but the clear
  winners (10:35, 11:25, 13:25, the last -64 points) were under 18 points of expected move; the two bought were in the
  18-19 band. Minimum 21 or 25: Rs0 today; since 16 Dec owner's 18|1 -Rs3,279, 21|1 -1,195, 25|1 -951. No change made
  (one day; the 29 Dec review judges the minimum).
- 25-26 Dec 2026 (holiday): code review asked by the owner. The order server lost track of orders when Kite refused a
  stop, did not answer, or did not cancel: a pick could be left with no stop, no exit and Rs0 in the loss limit, or be
  sold twice. Never seen in real trading; reproduced on a fake Kite. Fixed (server/README.md, "When Kite does not answer
  or says no"). Stress test, 1,000 random days with 5-50% of Kite calls failing: the old server sold more than it held
  on 82 days and still held an option at the end on 86; the new one on none. No strategy change in the code. Owner's
  setting back to AUTO_MIN_SIZE=25 (18 from 15 Dec; since 16 Dec 18 made -Rs3,279 in the shadow book, 25 -Rs951); the
  trend switch stays on; the 29 Dec review still compares both.
- 26 Dec 2026 (Saturday): the review's smaller points, asked by the owner. The server tries a lean 3 times, 10 s apart
  (one network error lost it before). No passcode lock-out any more: 10 wrong ones refused the right one too, also for
  "Stop everything", and one typo did it in 30 seconds; the passcode has 240 random bits. Pages: every read has a time
  limit (UI.server in ui.js, until() in fresh.js); Money stayed on "Loading..." when GitHub or the server hung
  (reproduced; the likely cause of 18 Dec's blank page, not proven). Next 10 says "your server's minimum" only while
  AUTO_MIN_SIZE is 25. Seen, not changed: the * phone alert names the at-the-money strike, the server buys two out.
- 28 Dec 2026 (Monday, before the open): the owner added Rs40,000 to Kite for this app alone (Kite showed a Rs40,000
  payin): APP_CAPITAL 20,000 -> 60,000. A new APP_CAPITAL used to wipe the running result; now the difference is money
  added ("added" in state.json's "app") and the result, its start date and the days stay. 1 lot a pick, 2 open picks
  and the Rs3,000 daily loss limit are unchanged. The other app's own spending is not controlled from here.
- 28 Dec 2026 (after the close): NIFTY 25,281 open, low 25,164, close 25,351 (+0.28%). No real pick: the four stars were
  under the owner's 25-point minimum (10:35 up 23.1, 12:05 down 20.4, 12:15 down 20.3, 15:15 up 13.2). At 18 the shadow
  book has +Rs808 (1,115 + 49 - 356), at 21 +Rs1,115 (estimates, two strikes out, after Rs120 a pick). Leans 17 of 35.
  With no pick, the #178 order fixes have still not met a real order.
- Found that day: the 08:57 calls' record was scored at 15:45-16:15 on the last traded price and never again, while
  the official close (the auction's) came the next morning, up to 179 points away (30 Nov); and 23 Dec was scored
  against 21 Dec because Yahoo's series had no 22 Dec. todaycall.resolve() now scores finished days again on every run
  and waits when the session before is missing. On the 50 days stored: 17 closes corrected, 4 close calls change
  (9 and 23 Dec to wrong, 14 and 15 Dec to right), still 24 of 50; gap calls 35 of 50. No orders or leans are touched.
- 28-29 Dec 2026: the owner asked how the Next 10 models work and for improvements. Two studies, both fail: **starh30**
  (direction trained on 30 minutes) and **bigstocks** (11 heavy stocks as inputs; history in the stocks-data branch).
  2024 makes about 85% of today's model's nine-year profit and 2025 lost, so differences of a few rupees a day between
  settings mean little. Not tried: futures volume and option positions (5-minute data only since 4 Nov 2026).
- 29 Dec 2026 (after the close): NIFTY 25,401 open, high 25,429, low 25,142, about 25,224 at 15:45 (-0.7%). One real pick,
  09:35 down (27.9 points): bought 97.25 at 09:35:16, sold 87.65 at 09:40:43 on the 10% stop, -Rs684.80 after charges. The
  first real order through the #178 code: one buy, one sell, both filled. Leans 19 of 35.
- **Two-week review of the settings (29 Dec, Kite's real candles, two strikes out, at most 2 open, trend switch on):**
  16-29 Dec 18 -Rs3,665, 21 -1,586, 25 -1,687; since 4 Nov +43,396 / +34,563 / +29,538. The 18-25 point picks alone lost
  Rs1,831 on 11 picks, 3 of 4 days down: by the rule set on 15 Dec, back to 25 (the owner did so on 26 Dec). The trend
  switch skipped nothing of 25+ since 17 Dec, and two of 18-25 that would have made Rs1,060; before that the 25+ ones it
  skips lost Rs19,996 (3 of 24 won), Rs16,191 of the gain from 23 Nov alone. Both settings stay: 25, switch on.
- Found that day, both from this week's own changes: (1) since #181 GitHub's todaycall.py crashed while writing
  today-nifty.json ("wins" a numpy integer once an old trade is scored again), leaving half a file: status.py failed too
  and Next 10 stayed "open" after the close. The VPS had not been updated, so the market hours were fine. Files are now
  written whole or not at all. (2) since #182 GitHub's Tests hung for 6 hours: a process pool forked after LightGBM had
  run. The pools now spawn, Tests stop after 15 minutes. Run `python -m unittest discover -s tests` in ONE process
  before a push: file by file hides this.
- 29 Dec 2026 (evening): `scripts/store.sh push` now refuses a cut-off .json: the branch's last good copy is kept (or the file
  left out) with a warning in the log, on GitHub and on the VPS (`market_run.sh` serves what was published). Tested on the
  real half file of that day. Day's backtest on Kite's candles, all 18 settings (18/21/25 x at the money/1/2 strikes out x
  10/15% stop) lost, the owner's (25, two out, 10%) the least: -Rs736 (real -684.80); a 15% stop -1,044; 18 -1,194; 21 -1,506.
- 30 Dec 2026 (after the close): NIFTY 25,322 open, high 25,496, low 25,027, close about 25,149 (-0.5%). No real pick: all nine
  stars were under 25 points (15.7-24.9; the nearest buyable one 11:05 down 24.7, +Rs1,505 on real candles). Shadow book for the
  day: 25 Rs0, 21 -3,032, 18 -4,038; no setting of the 36 made money. Since 16 Dec: 25 -1,687, 21 -4,618, 18 -7,703.
  Leans 16 of 35; the 08:57 call (up, no confidence) wrong, 24 of 52. Yesterday's fixes held: every data file whole.
- Found that day: a second Kite login (09:59) went through GitHub's job, and the order server reads the kite-session branch
  only when it has no login of its own; with its own one refused (as on 23 Dec) it would have kept it all day. Now, when
  Kite refuses the login, check() looks every minute for one made later on the branch and takes it (Session.newer_login).
- **State on 30 Dec 2026, for a new session.** Server settings: AUTO_STAR=1, AUTO_STRIKE=otm2, AUTO_MIN_SIZE=25,
  AUTO_TREND_SKIP=1, 1 lot, 10% stop, 30 minutes, at most 2 open. The server runs main up to #187. Daily: the 08:22 IST
  pre-open starter, and in the evening the owner asks for a review (`scripts/day_review.py`, then the real orders from
  the Kite connector). The owner merges the PRs and runs setup.sh.
  The three morning rules were tested the same evening (study starmorning): only "VIX opens above its 250-day median"
  passed, narrowly and thanks to 3 days, so it is not used. Offered, not answered: the star alert naming the option the server buys (it names the at-the-money
  strike, the server buys two out); letting winners run. Waiting for more data: futures volume and option positions.
- **iPhone widget** (`widget/`): "Trading Money", a Claude artifact on the owner's account, shows the estimated profit
  from site-data's `shadow-nifty.json` (keys "minimum|trend|strikes|stop"): keep that file's shape. `first-design/` is the
  Next 10 lean version of 26 Dec. The artifact is the live copy and may be changed in other chats: read it first.
- 30 Dec 2026 evening (owner: "add VIX rule to daily paper tracking and make sure we are trading with only real money"):
  the shadow book also works out every setting on days when India VIX opens above its 250-day median (Money, Other
  settings, "VIX above usual"). Paper only; the day's VIX is added by the evening run. The decision rule is fixed in
  shadow.py: at 20 skipped days with a pick from 31 Dec, use it only if those days lost money, also without the worst two.
  Money now says what the order server is doing: "Real orders on", practice mode, or automatic picks off.
- 31 Dec 2026: NIFTY 25,113 open, low 25,045, 25,260 at the close (+0.7%, most of it after 14:00); India VIX opened 13.39
  (usual 14.09). 16 of 35 leans right; two star leans, both under 25 points, so no pick at the owner's settings (21 -Rs619,
  18 -Rs1,483 on Kite's candles; none of the 36 settings made money). The 08:57 call (down) was wrong: 24 of 53. No model
  or setting was changed.
  Found: the evening clean-up (prune_data.py) deleted runner.json, the VPS's heartbeat, and at 09:25 the keeper took the
  08:57 run for a quiet VPS, so since mid November GitHub made the 08:57 and 09:25 updates a second time every day, writing
  over the same files at the same moment (no lost data found, some quotes stored twice). Both fixed; replayed over 34
  sessions: 68 double runs before, 1 after. If the VPS is down at 08:57 the 09:08 watchdog makes the call, and it now
  starts its retry even while the VPS looks alive.
  Also found: NTFY_TOPIC is empty in GitHub's secrets, so the keeper's alerts reach no phone. Status, Health now shows
  whether the order server has it.
- 1 Jan 2027: NIFTY 25,206 open, 25,293 close (flat, -0.1%), a 201-point range. 17 of 35 leans right; no star lean all day,
  so no pick at any of the 36 settings. Checked: not a fault. The replay gave the same 35 leans, and 4.5% of 2026's
  days had none in the walk-forward run. The 08:57 call (gap down, close down) was right: 25 of 54.
  #190 works: runner.json stays on site-data overnight and the 09:25 update ran once (37 quote sets, none twice).
  Found: exchange_calendars 4.13.4 knows NSE holidays only to 2026, and from 1 Jan calendars.py then lost every holiday,
  2026's too, without a word (every weekday a trading day). Fixed: last year's list stays in use, and Status says when
  this year's is missing. 4.13.5 (31 Dec, 17:43 IST) has 2027; setup.sh installs it. Each January: run setup.sh.
  Study stardrop (pause after a Rs15,000 fall from the best running result) did not pass, narrowly; it is kept on the
  branch study-stardrop, not merged. No model, setting or order rule was changed.
