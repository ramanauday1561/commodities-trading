# Studies

Every change to the app's calls is tested first, on history only, with the pass rule written down before the run. This file keeps the results of the finished one-off studies. Their scripts were removed on 29 Oct 2026 to keep the project small; the code comments in `scripts/` that name them (for example "streak_study") refer to the notes below.

To get a removed script back, run `git show cf6df74:scripts/<name>.py > scripts/<name>.py` and add its mode back to `scripts/experiment.py`.

## Still in the project (re-run these before changing a call)

| Script | Experiment mode | What it tests |
|---|---|---|
| `long_signal_study.py` | `longsignal` | The 09:15 signal on ~11 years of overnight history (the main check for any change to it) |
| `history_study.py` | `history` | The 09:15 trade on 5-minute candles: exits, India VIX at the open, event days |
| `preopen_study.py` | `preopen`, `results`, `earnings` | Pre-open inputs, results days |
| `open_study.py` | `open` | Calls traded from the open or 10:15, expiry days |
| `accuracy_study.py` | `accuracy`, `improve`, `extreme`, `strategy`, `commodity` | Where direction calls are reliable (shared helpers for the others) |
| `vix_study.py` | `vix` | India VIX as an input or filter |
| `intraday_rules_study.py` | `intrarules` | Chase / fade / flip intraday rules on 11 years of 5-minute candles |
| `nextcandle_study.py` | `nextcandle` | The next 10-minute candle (also used by the Next 10 min page) |
| `minute_study.py` | `minute` | 1-minute details as inputs for the next 30 / 60 minutes (30 Oct 2026: fails; 53.5% right, still losing after costs in 7 of 10 years) |
| `option_study.py` | `options` (data: `optdata`) | Real NIFTY option prices (30 Oct 2026): the 11-year 09:15 signal loses in options since 2022 (live version +Rs2,093 a lot on 52 trades, not independent); an ATM straddle from the open lost in all 12 years (-Rs674 a lot a day); NIFTY moved 0.84 of what VIX implied; one ATM CALL from the open every day -Rs449 a lot, a PUT -Rs228 |

## Finished studies (scripts removed)

| Study | Date | Question | Outcome |
|---|---|---|---|
| roll_study | 20 Oct | Futures roll adjustment; crude in the NIFTY calls | Roll adjustment adopted (`rolls.py`); crude dropped from the 09:15 signal |
| hourly_study | 21 Oct | Forecasts from 1-hour candles | Lost money after costs; not used |
| review_study | 21 Oct | Gap surprise, failed gaps, banks after results | Not used |
| oct23_study | 23 Oct | ADRs on their own results days, 06:33 cutoff, high oil | Not used |
| results_size_study | 25 Oct | How many heavyweight stocks count as results days | 11 kept (`results_calendar.py`) |
| streak_study | 26 Oct | The last few days' run as an input | 3-day move (`ret3`) adopted in the 09:15 signal |
| exit_study | 26 Oct | Stops and targets for the 09:15 trade | None beat holding; the 0.5% stop is kept as risk control |
| fii_study | 26 Oct | Foreign investors' futures positions | Not adopted (not among the live inputs) |
| pcr_probe, pcr_study | 26 Oct | NIFTY put-call ratio | Data found; earned less in total; not used |
| midday_study | 28 Oct | The 28 Oct "midday recovery" CALL as a rule | Failed (44% won) |
| kaggle_search, dukascopy_probe | 28 Oct | Years of hourly overnight prices | The overnight history came from Dukascopy (`overnight_data.py`), not Kaggle |
| gift_probe, gift_study | 29 Oct | GIFT / SGX Nifty for the 09:15 trade | Explained 78% of the gap in 2017-2023, but no free history since July 2023; now recorded daily (`gift_record.py`) to re-test later |
| trendday_study | 29 Oct | Ride a strong morning to 15:15 | Failed (51% won, about break-even before option decay) |

## Notes from each removed script

### dukascopy_probe

```
Experiment mode "dukaprobe" (28 Oct 2026): can a GitHub runner get years of free hourly history for the 09:15 signal's
overnight inputs? Yahoo keeps only 2 years of hourly candles, so the signal is tested on ~65 trades. Dukascopy's public
datafeed has 1-minute candles for index CFDs, currencies and commodities, one LZMA file per day; this checks which of
our inputs it has and how far back, on a few sample days. Nothing is saved.
```

### exit_study

```
Experiment mode "exits" (26 Oct 2026): stop-loss and take-profit rules for the from-open trade.

The live trade is held from the 09:15 open to the close. Tested on the same walk-forward from-open signal, with
NIFTY's 1-hour candles (high / low) for the path through the day:
  stop X%       exit when NIFTY moves X% against the trade (0.3, 0.5, 0.75, 1.0)
  target Y%     exit when it moves Y% in favour (0.5, 0.75, 1.0, 1.5)
  stop + target (0.5 / 1.0, 0.75 / 1.5, 0.5 / 0.75)
  wider         trading the top 50% most confident days instead of the top 20%, with a 0.5% or 0.75% stop (can a stop
                make the weaker days worth trading?)
Exits fill at the stop / target level; when one candle touches both, the stop is assumed first (the cautious reading).
A stop can be skipped over by a fast move, so stop results are a little optimistic. Costs ~0.03% per trade as before.
Rule fixed before the run: more per trade than the live hold-to-close by at least 0.02% in both halves, and a higher
total. With 13 variants tried, anything that only just passes is likely luck.
```

### fii_study

```
Experiment mode "fii" (26 Oct 2026): do foreign investors' positions help the from-open signal?

26 Oct 2026: reports credited the rally partly to foreign investors (FIIs) buying ~Rs 888 crore of shares on Friday.
NSE publishes no free history of the daily FII / DII cash flows (only the latest day), but it does publish, every day,
each participant group's open positions in index futures and options (fao_participant_oi_<DDMMYYYY>.csv, the
"participant-wise open interest", back to 2016). Tested here, from the previous session's file (known before the open):
  fii_long    FIIs' share of long index-futures positions, long / (long + short): its change on the previous session
              and its level against the past 60 sessions, as two extra inputs
  agree       trade only when the change in fii_long agrees with the side (rising = bullish)
  client      the same two inputs for retail clients (often the other side of FIIs)
Rule fixed before the run (as vix_study): more per trade than the live signal in both halves and in total, and for
the filter, the skipped trades must lose.
```

### gift_probe

```
Experiment mode "giftprobe" (29 Oct 2026): where can years of GIFT Nifty (SGX Nifty before July 2023) prices come
from? GIFT Nifty trades on NSE IX in Gandhinagar almost round the clock (06:30-15:40 and 16:35-02:45 IST), so it
prices the overnight markets before NIFTY opens; the 11-year test (long_signal_study.py) suggests that is why the
from-open signal's edge faded after 2021. Checks Kaggle, Dukascopy, NSE IX and SGX's public historical files; prints
what each has. Nothing is saved.
```

### gift_study

```
Experiment mode "gift" (29 Oct 2026): does GIFT Nifty (SGX Nifty before July 2023) help the trade from the open?

The 11-year test (long_signal_study.py) found the from-open signal's edge gone since 2022, probably because GIFT Nifty
now trades almost round the clock and the 09:15 open already prices the overnight markets. GIFT Nifty's own history
is not free, but Dukascopy's India 50 CFD (INDIDXUSD, overnight_data.py key "india") follows it and trades while NSE
is closed. Hourly, from 2015; the last candle known before 09:10 IST ends at 08:30 IST.
Inputs from it, for day D (NSE's 15:30 IST close on the day before = "prev"):
  gift_gap      India 50 at 08:30 IST vs at prev 15:30: the gap GIFT points to
  gift_night    prev 15:30 -> 06:30 IST (the US session and the night)
  gift_morning  06:30 -> 08:30 IST (Asia's open, before NSE's)
  gap_surprise  NIFTY's actual 09:15 gap minus gift_gap: what the opening auction added or took away
Checks (walk-forward, traded like the live signal: top-20% days, standing aside after results and US news, 0.5% stop
on 5-minute candles, 0.03% costs; LONG = long_signal_study.LONG):
  1. does it trade at night, and how much of the 09:15 gap does gift_gap explain (before / since July 2023)
  2. LONG vs LONG + the GIFT inputs, over all years and since July 2023
  3. the gap surprise alone: trade against it (the open overshot) or with it, when it is 0.15% or more
Rules fixed before the run: the GIFT inputs help if LONG + GIFT earns more per trade than LONG in both halves, more in
total, and makes money since July 2023 (the GIFT era). The surprise rule needs 30+ trades, half won, both halves up.
Data found (29 Oct 2026): no free GIFT Nifty history (Kaggle, NSE IX's site and SGX's tick files have none usable).
Dukascopy's India 50 CFD followed SGX Nifty and stopped when SGX Nifty moved to GIFT City: hourly prices from Dec 2017
to Jun 2023 only (one flat candle a month after that). So the GIFT-era part of the rule cannot be checked.
Result (run 40755746709, 1,373 sessions, Dec 2017 - Jun 2023):
  1. it traded 9 night hours a day (median) and explained 78% of the variation of NIFTY's 09:15 gap (R^2 0.782), against
     62% for our overnight markets: the open does take in what SGX / GIFT Nifty priced overnight
  2. LONG 186 trades, 38% won, +0.068% a trade (+0.115% / +0.022% by half); LONG + GIFT 149 trades, 46% won, +0.173%
     (+0.284% / +0.064%): better in both halves, but both lost money in 2022 and the first half of 2023 (-1.2%, -1.9%)
  3. fading the opening surprise (NIFTY opened 0.15%+ away from where SGX Nifty pointed, trade back towards it):
     648 trades, 46% won, +0.089% (+0.138% / +0.041%), up in 5 of 7 years; fails "half won". Following it lost.
  Fading the plain gap (no SGX price; NIFTY 5-minute history, 2015-2026, 0.5% stop, checked by hand the same day):
     0.15%+ gaps 2,008 trades, 46% won, +0.051%; since Jul 2023 +0.016% and losing in the later half. Not used.
Nothing changes in the app: GIFT Nifty helped in 2018-2021 but no free history exists for the years since, so it
cannot be tested where it matters. Recording a daily GIFT Nifty quote from now on would let it be tested later.
```

### hourly_study

```
Experiment mode "hourly" (21 Oct 2026): can NIFTY's 1-hour candles forecast the next hour, or the rest of the day?

Before building hourly forecasts (2-3 days of work and hourly runs), test whether they would beat "no change".
Hourly bars: ~2 years from Yahoo. At every hourly bar end in the session (10:15 ... 15:15 IST) two targets:
  next_hour     close of the next bar vs now
  rest_of_day   the day's close vs now
Inputs known at that moment: last bar's move, last two bars, move since the open, move since yesterday's close (the gap
included), where the price sits in today's range, the opening gap, yesterday's move, hour of day.
Models, walk-forward by day (each day's model trained only on earlier days, from day 60): ridge (like the live NIFTY
calls) and LightGBM (refit every 20 days); rules: momentum (follow the last bar) and reversal (fade it).
Scored on direction (vs the share of up moves) and on what a trade earns after ~0.03% costs, on all snapshots and on
the 20% most confident ones (cut-off from earlier days), in each half of the test period and by hour.
```

### kaggle_search

```
Experiment mode "kagglesearch" (28 Oct 2026): public Kaggle datasets with years of intraday (hourly or finer) prices
for the 09:15 signal's overnight inputs: US index futures (ES / NQ), Nikkei, KOSPI, Hang Seng, the Indian ADRs (HDB,
IBN, INFY) and USD/INR. Searches Kaggle's public API without a key and lists what it finds; nothing is downloaded.
```

### midday_study

```
Experiment mode "midday" (28 Oct 2026): the "midday recovery" CALL the user traded on 28 Oct, as a fixed rule.

On 28 Oct NIFTY fell 1.1% by 10:15 and was back near yesterday's close by 13:00. A quick look at 11 years of 5-minute
candles at 13:00 that day (so the idea came from looking at the data, not before it) found 121 such days on which
NIFTY rose from 13:00 to the close 61% of the time. The user bought the 22700 CE at 13:17; it fell to near the stop and
was sold at 14:06 for -Rs676. Fixed before this run, on the stored history (intraday_data.py, 2,855 days from 2015):
  recovery CALL   the day's low before 13:00 at least 0.6% below yesterday's close, and NIFTY at 13:00 (the 12:55
                  candle's close) no more than 0.25% below it: buy at 13:00, stop 0.3% below the entry (checked on each
                  candle's low), out at 15:15 (the 15:10 candle's close). This is the trade made on 28 Oct.
  variants        no stop; a 0.5% stop; "back within 0.25%" on both sides (not above +0.25%); the mirror PUT (high at
                  least 0.6% above yesterday's close, back to no more than +0.25%); both together.
Costs 0.03% a trade (futures; an option costs more and decays). Results are NIFTY's move.
Pass rule (the intraday rule studies' rule): at least 20 trades, at least half of them won, and earning after costs in
both halves of the days. Several variants are tried, so a narrow pass would be luck.
Result (28 Oct 2026, 2,854 days, 12 Jan 2015 - 27 Oct 2026): nothing passed.
  recovery CALL (the 28 Oct trade): 121 trades, 44% won, +0.059% a trade after futures costs (+0.019% / +0.085% by
    half), 7 of 12 years up. It fails the "half won" rule: the 0.3% stop is hit on about half the days, including on days
    that end higher (28 Oct came within 6 points of it). About 13 NIFTY points a trade, less than an option's costs.
  no stop 55% won but the first half lost (-0.074%); 0.5% stop also lost in the first half; "back within 0.25%" 87 trades,
  43% won, first half lost; the mirror PUT lost (38% won); both sides 40% won, +0.016%. Not used in the app.
```

### oct23_study

```
Experiment mode "oct23" (23 Oct 2026): three ideas from 23 Oct, tested before any change.

At 06:33 the pre-open call said "down, very strong"; by 08:57 it was "slightly up, no view", mainly because Infosys's
ADR rose 3.8% ahead of Infosys's own results that evening. NIFTY opened +0.24% and fell about 1% from the open.
  A. ADRs on their own company's results: a run-up or reaction in HDFC Bank / ICICI / Infosys around their own results
     is about that stock, not the market. Variants: drop the ADR input on those sessions, or keep only its move in
     excess of the Nasdaq (nq) move.
  B. Earlier cutoff: the same models with overnight inputs up to 06:33 IST instead of 09:10 IST.
  C. High oil: are the calls worse after Brent rose sharply over the past week, and does a 5-day Brent input help?
Every variant: walk-forward (each day's model from earlier days only), close call, gap call and from-open signal,
scored on all days, the top-20% most confident (cut-off from earlier days), after ~0.03% costs, and in both halves.
```

### pcr_probe

```
Experiment mode "pcrprobe" (26 Oct 2026): can a GitHub runner download NSE's daily F&O bhavcopy, the free official
file with every contract's open interest, and compute NIFTY's put-call ratio (open interest of NIFTY index puts over
calls) from it? If so, years of end-of-day PCR can be rebuilt for a backtest.
Two formats: the old one up to 5 Jul 2024 (fo<DDMONYYYY>bhav.csv.zip) and the UDiFF one from 8 Jul 2024.
```

### pcr_study

```
Experiment mode "pcr" (26 Oct 2026): does NIFTY's put-call ratio help the from-open signal?

PCR = open interest of NIFTY index puts / calls at the previous session's close, from NSE's daily F&O bhavcopy
(pcr_probe), so it is known before the 09:15 open. Tested on the from-open signal (top-20% most confident days,
walk-forward, ~0.03% costs):
  input           PCR change on the previous session and its level against the past 60 sessions as two extra inputs
  skip_high_pcr   stand aside when PCR is high (z > 1 against the past 60 sessions)
  skip_low_pcr    stand aside when PCR is low (z < -1)
  skip_pcr_jump   stand aside after PCR moved more than 15% in a session
  agree_bull      trade only when the PCR change agrees with the side, reading a rising PCR as bullish (put writing)
  agree_bear      the same, reading a rising PCR as bearish (put buying)
Rule fixed before the run (as vix_study): more per trade than the live signal in both halves and in total, at least
20 trades, and for a filter the trades it skips lose money. Six variants were tried, so a narrow pass is luck.
```

### results_size_study

```
Experiment mode "resultsize" (25 Oct 2026): how many NIFTY stocks should count as "heavyweight results"?

The from-open signal stands aside on the session after one of the heaviest stocks reports (results_calendar.HEAVY, 11
names). Tested here: the 5, 11, 20 or all 50 heaviest. For each list, the same walk-forward from-open signal (top-20%
most confident days, cut-off from earlier days, ~0.03% costs) trades only on sessions with no result from that list
since the previous session. Reported: the trades kept and what they earned (all, and in both halves), what the skipped
trades would have earned (skipping is only worth it if those lose), how often NIFTY moved more than 1% on flagged vs
other sessions, and which tickers Yahoo could serve dates for.
Rule fixed before the run: switch from 11 only to a list whose kept trades earn more per trade than 11's in both
halves, with a higher total and skipped trades that lose money; otherwise keep 11.
Result (25 Oct 2026, 2023-10-26 to 2026-10-23, 81 trades without any skip): 11 kept. See results_calendar's docstring.
```

### review_study

```
Experiment mode "review" (21 Oct 2026): patterns behind 19 and 21 Oct, tested before any change.

On both days NIFTY opened higher than the overnight markets implied, then sold off all day (19 Oct: +0.02% open,
-1.11% close; 21 Oct: +0.55% open vs a +0.10% gap call, then below yesterday's close by noon). Heavyweight bank results
had just come out (HDFC Bank's ADR -3.3% overnight on 21 Oct), and a very large IPO (Jio Platforms) opened on 21 Oct.
Questions, each scored on ~2 years of hourly data, walk-forward, after ~0.03% costs and in both halves:
  A. gap surprise: when NIFTY opens further than the pre-open gap call said, does the excess fade by the close?
     (trade at the 09:15 open against the surprise; needs a call just after the open)
  B. failed gap: a gap up that is below the open by 10:15 (or a gap down above it) -> follow the failure 10:15 -> close
  C. banks after results: the HDFC Bank / ICICI ADR move on the sessions after their results, as an input to the close
     call and the from-open signal (interaction term), vs the live inputs
```

### roll_study

```
Experiment mode "rolls" (20 Oct 2026): what the futures roll adjustment (rolls.py) changes, and the NIFTY crude input.

crude / gold / silver: LightGBM on Yahoo's raw continuous history vs the roll-adjusted one, on the live backtest days
(same days as predict.py), plus the next-day forecast each one gives against the price trading now.
nifty: the close call, the from-open signal and the gap call with and without the crude input (Yahoo's hourly CL=F also
jumps at every roll, e.g. 18 Sep and 15 Oct 2026, and its weight in the calls is close to zero).
```

### streak_study

```
Experiment mode "streak" (26 Oct 2026): does the last few days' run help the from-open signal?

26 Oct 2026: NIFTY had lost 2.36% over four sessions, opened lower on Infosys and rallied 1.6% from the low ("bargain
buying after a four-day fall"). The signal only knows the previous day's move (prev_day). Tested, with closes known
before the open: the 3-day and 5-day move to the previous close, and the number of down (or up) closes in a row
(negative for down), as extra inputs to the from-open signal (top-20% most confident days, walk-forward, ~0.03% costs).
Also reported: the average open-to-close move after 3+ down closes in a row vs other days.
Rule fixed before the run (as vix_study): more per trade than the live signal in both halves and in total.
```

### trendday_study

```
Experiment mode "trendday" (29 Oct 2026): can a strong morning be ridden to 15:15 with a CALL (or a PUT)?

Asked after 29 Oct 2026: NIFTY opened flat (22,690.65), was +0.5% by 10:15 with India VIX easing and Bank NIFTY along,
and closed +1.05%. "Follow the move" made Rs12,425 that day but has lost in every year since 2015, so this tests the
narrow version that day suggests, on the stored 5-minute history (intraday_data.py: NIFTY, Bank NIFTY, India VIX).
Rule, fixed before the run:
  at 10:15 (the close of the 10:10 candle) NIFTY is 0.4% or more above its 09:15 open, Bank NIFTY is too, and India VIX
  is below yesterday's close -> buy at 10:15 and hold to 15:15 (the close of the 15:10 candle). The mirror (0.4% or more
  below, Bank NIFTY too, VIX above yesterday) is a PUT. Run with no stop, and with the 0.5% stop the app uses
  (checked on 5-minute highs and lows from 10:15).
Money: NIFTY % after 0.03% costs (as the 09:15 signal is tested), and an at-the-money option as in
  nextcandle_study.py: half the NIFTY move minus about 1.85 option points (Rs120 a lot) a round trip. Five hours of
  time decay is not included, so the option figures are better than real.
Passes only if, for the rule as written (0.4%, both sides): 100+ trades, half or more won, and it earns after costs in
  both halves of the years, in 7 or more of the 12 years, and since July 2023 (the GIFT Nifty era).
  0.3% and 0.6% and each side alone are printed beside it, to see how fragile it is, not to pick the best.
Result (29 Oct 2026, run in the session on the intraday-data branch: 2,857 sessions, Jan 2015 - 29 Oct 2026): fails.
  On 29 Oct it fired (10:15: NIFTY +0.42% from the open, Bank NIFTY +0.62%, VIX -2.2%): CALL +0.64% to 15:15.
  Over 11 years, no stop: 381 trades, 51% won, -0.001% a trade (about -Rs28 a lot before time decay), 6 of 12 years up,
    -0.015% since July 2023. CALL only +0.11% since July 2023 but on 29 trades, -0.09% in the first half.
  With the 0.5% stop: 45% won (fails "half won"), +0.02% a trade, about +1.2 option points (+Rs80 a lot) before time
    decay, 7 of 12 years, +0.037% since July 2023. Five hours of decay on an at-the-money weekly option is several
    points, more than that edge.
  0.3% and 0.6% land in the same place (+0.02% to +0.07% a trade); nothing is far enough from zero to pay for an option.
  So 29 Oct was a day the rule wins, not a rule: strong mornings carry on to 15:15 about as often as they fade.
```

Experiment mode "kitecompare" (4 Nov 2026, kite_compare.py): Kite Connect vs Yahoo for NIFTY 50, Bank NIFTY and India
VIX. On the candles both have, closes agree to 0.001% on average (5-minute, 15-minute, hourly over 730 days, daily over
5 years; VIX 0.02%). Yahoo had 110 frozen 5-minute NIFTY bars in 60 days (open = high = low = close before the close)
that Kite has as real candles, and Kite had bars Yahoo lacked (4 five-minute in 60 days, 33 hourly in two years).
Adopted: prices.py takes Kite first after the morning login, Yahoo otherwise.

Experiment mode "kiterepair" (4 Nov 2026, intraday_data.repair): Kite's 5-minute candles since 19 May 2026 in the
stored history. Added 51 days nobody had (19 May - 30 Jul) and replaced 65 Yahoo days, removing 119 frozen NIFTY bars
(118 Bank NIFTY; VIX had none). The Yahoo-era copy is on the intraday-data-yahoo-backup branch. The next-candle study
on the repaired history (2,910 days, 2015 - 3 Nov 2026): top-20% leans right 53.0%, -1.14 points (-Rs74 a lot) a trade
after costs, 0 of 10 years up: the same verdict as before (-Rs73). The leans stay information only.

Experiment mode "shortopt" (4 Nov 2026, short_option_study.py): SELLING NIFTY options from the open on real premiums
(NSE bhavcopy, 2,906 sessions 2015 - 3 Nov 2026, one lot of 65, 1.85 points a leg of costs; stops from each leg's
daily high). Rule fixed before the run: earns over all days, both halves, since 2022, in 9 of 12 years, and the worst
day within 25% of the margin. None of six variants passes. The short ATM straddle (nearest expiry) made +Rs232 a lot
a day overall but lost every year 2015-2019 and made money every year since 2020 (+Rs209 to +Rs893 a day); worst day
-Rs66,771 (4 Jun 2024). With a 50% stop per leg: +Rs229 a day, 8 of 12 years, worst day -Rs21,312. The gain is
mostly on expiry days. Iron flies with 1% wings lost (-Rs386 a day). Next: paper-trade the 50%-stop straddle on the
live option prices the app now records, before anything else.

Experiment mode "movesize" (5 Nov 2026, movesize_study.py): the SIZE of the next 10-minute move (2,911 days, test
years 2017-2026). Rule A (the forecast's error beats the time-of-day and last-three-candles baselines by 3%+ overall and
in 8 of 10 years; its top 10% moves 1.5x+ its bottom 10% every year) PASSES: 10.4% better, all 10 years, 2.7-4.3x. Now
shown beside each lean on the Next 10 min page. Rule B (the leans, on the candles it ranks in its top 20%, win 55%+ and
earn after option costs in both halves and 6 of 10 years) FAILS: 51.2% right, -Rs87 a lot a trade, 0 of 10 years.

Experiment mode "movesizekite" (5 Nov 2026): the size forecast on the 117 sessions with Kite's own candles (19 May -
4 Nov 2026), each month predicted by a model fitted on everything before it: error 9.47 points against 11.05 for the
usual size (14.3% better), better in 7 of 7 months and on 86 of 117 days.

Experiment mode "futures" (5 Nov 2026, futures_study.py): the 09:15 signal in NIFTY futures, on Kite's continuous daily
futures (2011 - 4 Nov 2026), 0.04% costs, the live 0.5% stop. The 11-year walk-forward's 190 trades: +0.022% a trade
(-Rs95 a lot), halves +0.123% / -0.079%, since 2022 -0.172%, 5 of 12 years up: FAILS. The futures open about 0.14%
above the index, so the index numbers the app showed (+0.094%) flattered the trade. Live version (56 trades, not
independent): +0.097% a trade, 3 of 3 years. Nothing changes.

Paper straddle backfill (5 Nov 2026, options_live.backfill): 4 Nov 2026 from the saved 5-minute option candles: the
23,750 CALL stopped (149.35 -> +50%), the PUT 228.75 -> 85.60: +Rs4,081 a lot. The record starts there.

Experiment mode "leanfilters" (9 Nov 2026, leanfilter_study.py): (2) how an at-the-money option really moves, from
256 pairs of Kite quotes 10 minutes apart (4-9 Nov 2026): 0.569x NIFTY's move on its side and -0.08 option points per
10 minutes besides (the app assumed 0.5 and 0; R2 0.925), so the app's pricing was about right. (1) Three filters on the
Next 10 leans, 2017-2026 walk-forward, rule fixed before the run (earn after costs overall, both halves, since 2022 and
7 of 10 years, 300+ trades): * only -Rs72 a lot a trade (53.0% right), expected size >= 1.2x usual -Rs95, with a
trending day (move since the open >= 40% of the distance travelled, lean on its side) -Rs99; every lean -Rs106. All
FAIL, in every one of the 10 years. Nothing changes; the paper accounts keep counting.

NSE's closing auction (noticed 9 Nov 2026): since 3 Aug 2026 continuous trading in F&O stocks stops at 15:15 and an
auction sets the close at 15:30, so NIFTY stands still from 15:15 (every stored 15:15 and 15:20 bar since is flat; the
15:25 bar jumps to the close; what earlier notes called Yahoo's feed "freezing from about 15:10" was this). The 15:15
lean was a sure loss of costs; from now on the last lean on those days is for 15:05 (nextcandle.last_full). On real
option prices the 15:15 lean lost Rs541 over 4-9 Nov (3 of 4 days).

Experiment mode "straddle2022" (10 Nov 2026, straddle_recent_study.py): the paper-traded 50%-stop short straddle on
2022 - 9 Nov 2026 only (1,194 sessions, bhavcopy premiums), with a harder rule fixed before the run; the window was
chosen after seeing that it earned there, so a pass would not have proved an edge. Rule: up in every year, both
halves, on non-expiry days alone, with doubled costs and 5-point stop slippage (overall and 4 of 5 years), 60% of
months, worst day within 25% of the margin and drawdown within a year's earnings. FAILS on two: 2023 lost (-Rs114 a
day; 2022 +343, 2024 +684, 2025 +481, 2026 +1,003), and hard costs leave +0.99 points a day with only 3 of 5 years up.
Passed the rest: +Rs464 a lot a day overall, non-expiry days +5.12 points, 40 of 59 months up, worst day -Rs19,323,
drawdown -Rs64,940. On the four Kite days the bhavcopy model was within Rs360 a day of the paper trade; a seller 5
minutes late differed by Rs1,600 to Rs8,800 a day either way. Nothing changes: it stays a paper trade.

Experiment mode "starhold" (10 Nov 2026, star_hold_study.py, asked before trading * leans with real money): the *
leans (walk-forward from 2017, as the page makes them) bought as at-the-money options and held 10, 30 or 60 minutes or
to the day's close, priced from Kite's saved quotes (0.569x NIFTY's move, -0.08 points a 10 minutes), rule fixed
before the run (earn overall, both halves, since 2022, 7 of 10 years). ALL FAIL: 10 minutes -Rs72 a lot a trade (0 of
10 years, the lean filters' number again), 30 minutes -Rs53 (1 of 10), 60 minutes -Rs53 (1 of 10), to the close -Rs112
(2 of 10). Right 53% whatever the hold. Nothing changes.

Experiment mode "starrules" (12 Nov 2026, star_rules_study.py, asked by the owner after the 12 Nov 09:35 * pick was
stopped out): the automatic * picks' (A) stop width, (B) skipping the 09:25-09:55 * leans, (C) skipping 12:05-13:55 or
keeping only 14:05-15:05; on Kite's real 5-minute option candles (40 picks, 4-11 Nov) and nine years of walk-forward *
leans held 30 minutes, rules fixed before the run. A FAILS (wider stops better on the 40 real picks, +Rs20,113 to
+Rs21,172 vs +Rs13,334, but never better than 10% in any of the 10 years of the nine-year layer). B FAILS (4 of 10 years). C:
skipping midday FAILS; only 14:05-15:05 PASSES as written (Rs138 vs Rs112 a trade, 8 of 10 years), but the nine-year
layer books a stopped trade at exactly the stop although it only sees 10-minute closes; priced at the close where the
stop is seen, every variant loses about Rs46-55 a trade (1 of 10 years up) and 14:05-15:05 is better in only 6 of 10
years. Nothing changes on the order server; re-run with about 30 days of real option candles.

Experiment mode "startarget" (13 Nov 2026, star_target_study.py, asked by the owner: take profit instead of holding 30
minutes): the automatic * picks with a profit target (+10/15/20/30%), a 10% trailing stop or a breakeven stop after
+10%, vs today's rule (10% stop, 30 minutes); on Kite's real option candles (40 picks, 5 days) and nine years (stops
booked at the 10-minute close they are seen at). NONE PASSES: every target loses more over nine years (-Rs132 to -258
a trade vs -81, worse in 9-10 of 10 years) and on the real candles; the trailing and breakeven stops are within about
Rs1 a trade of today's rule over nine years and disagree with the real days. Today's rule stays.

Experiment mode "starsize" (17 Nov 2026, star_size_study.py, asked by the owner): * leans only when the expected
10-minute move is 20 / 25 / 30+ points, at the money or one strike out of the money, server rule, nine years and real
candles. NONE PASSES: 25+ points turns the average slightly positive (+Rs28 ATM, +Rs17 OTM1) but only 3 of 7 years are
up and the halves disagree; OTM1 behaves like ATM and is only ~Rs1,700 a lot cheaper (two picks still do not fit in
Rs17,062.60).

Experiment mode "starstreak" (18 Nov 2026, star_streak_study.py, asked by the owner after three * leans in a row): the
server's rule with AUTO_MIN_SIZE 25 and one pick at a time, vs EXTEND (a new same-side 25+ * lean keeps the open pick
30 more minutes), SKIP_EARLY (no pick from the 09:25 and 09:35 leans) and BOTH; Rs a lot a day, nine years, stops booked
at the 10-minute close. NONE PASSES: all three are better on average (+Rs9, +16, +23 a day) and since 2022, but only in
3-4 of the 7 years with picks (2024 carries it), and none earns (up in 3 of 10 years). Live days 4-18 Nov: today's
rule -Rs7,040 (14 picks), SKIP_EARLY +Rs2,132 (the four 09:35 picks lost Rs9,173).

Experiment mode "starrel" (19 Nov 2026, star_rel_study.py, asked by the owner): buy a * lean when its expected move is
1.0 / 1.2 / 1.4 times the usual move at that time of day instead of 25+ points, or also the 15:05 lean (LATE). NONE
PASSES: the ratio filters buy 3-6 times as many leans and lose Rs68-188 a day over nine years (worse than 25 points in
8-10 of 10 years), though R1.0 / R1.2 looked better on the 12 live days; LATE loses Rs6 a day more. The fixed 25 points
stays the best of the filters tested (still not earning: -Rs3 a day, 3 of 10 years up).

Experiment mode "starstop" (20 Nov 2026, star_stop_study.py, asked by the owner after the 20 Nov 09:35 pick: a right
lean whose CALL dipped 12.5% inside the first 5 minutes, was stopped at 10% (-Rs810) and then ran +34%): the automatic
* picks' stop (10% / 15% / 20% / 25% / none) with the stop priced INSIDE each 5-minute candle (the stored highs and lows),
which study starrules could not do; server rule (25+ points, ATM, 30 minutes). Real option candles (19 picks, 4-20 Nov):
10% +Rs4,498, 15% +4,989, 20% +3,293, 25% +4,445, none +5,256. Nine years (1,524 trades, 2020-2026): 10% +Rs6 a trade,
15% +49, 20% +65, 25% +66, none +62, but wider stops lose far more in wild years (2020: 10% -730, none -2,099) and beat
10% in only 3-4 of 7 years. NONE PASSES; the 10% stop stays.

Experiment mode "startrend" (23 Nov 2026, star_trend_study.py, asked by the owner after 23 Nov, a gap up that fell
1.7% all day while 17 of 21 big * leans said "up"): skip a * lean that bets against a trending day (30+ minutes in,
NIFTY's move since the open at least 40% of the distance travelled, the lean on the other side). Real option candles
(39 picks, 4-23 Nov): the skipped 18 lost Rs16,804, the kept 21 made Rs10,059 (23 Nov: skipped -17,640). Nine years
(1,539 trades): kept +Rs47 a trade vs all +37, skipped -63, both halves and since 2022 better, but in only 3 of 7 years
(need 5; 2023 carries it), and with 20 Nov's premium (0.705%) it was 6 of 7: not steady. DOES NOT PASS; the server
is unchanged. Worth re-running when more live days are stored.

Experiment mode "stargrace" (25 Nov 2026, star_grace_study.py, asked by the owner after 25 Nov, when three of five real
picks were sold by the 10% stop within minutes): give each * pick a grace before its 10% stop starts (G5: no stop in the
first 5-minute candle; G5c25: 25% in the first candle; G10c25: 25% in the first two). Real option candles (48 leans of
25+ points, 4-25 Nov): G5 and G5c25 slightly worse than 10%, G10c25 better (+Rs1,000 at the money, +230 two strikes
out). Nine years (1,554 trades): all better on average (+11 to +43 a trade) but worse in the first half and better in
only 2-3 of 7 years (2020 much worse). NONE PASSES; the 10% stop from the start stays.

Experiment mode "starlate" (26 Nov 2026, star_late_study.py, asked by the owner after 26 Nov, when the 14:45 pick held
into the 15:15 exit lost Rs494): no new * pick from the 14:45 lean on. Real option candles (4-26 Nov): the 5 late picks
made +Rs632 in total (one +3,403). Nine years (1,561 trades): the late leans lose Rs31 a trade and the kept ones are
better by Rs14 a trade, but not in the first half and in only 4 of 7 years. DOES NOT PASS; entries stay until 14:55.

Experiment mode "orb" (26 Nov 2026, orb_study.py, asked by the owner after reading a US day-trading skill set): an
opening-range breakout on NIFTY (range = the first 15 minutes; buy a CALL / PUT on the first 5-minute close outside
it; stop at the range middle; target 1R, or no target; out at 15:15), priced as an at-the-money option. Twelve years
(2,889 trades): 1R -Rs218 a trade (up in 0 of 12 years), stop only -Rs158 (2 of 12). Kite's real option candles (13
trades, 5-26 Nov 2026): +Rs8,692 and +Rs37,851, a run of trending days. NEITHER PASSES; nothing changes.

Study "startrend" re-run on 1 Dec 2026 (live days 4 Nov-1 Dec): real option candles, 54 picks: the 20 against-the-trend
leans lost Rs19,758 (3 won), the 34 kept made +Rs24,615. Nine years (1,564 trades): kept +Rs43 a trade vs all +34,
halves +0.3 / +20.3, since 2022 +9.9, but better in only 3 of 7 years (need 5). STILL DOES NOT PASS. Added to the
server as the owner's optional switch AUTO_TREND_SKIP (off unless set), like AUTO_MIN_SIZE.

Experiment mode "starmin" (2 Dec 2026, star_min_study.py, asked by the owner: is 25 the ideal AUTO_MIN_SIZE?): 0 / 15 /
18 / 20 / 22 / 25 / 28 / 30 / 35 points, stop inside each candle, Rs a lot a day. Nine years: 25 is the best (+Rs21.5 a
day); lower values lose more since 2022 and in 8 of 9-10 years, higher ones are worse on average. Real candles (17 days):
18-22 did best (18: +Rs15,289 vs 25: +Rs5,408), a small sample against nine years. NONE PASSES; 25 stays.

Experiment mode "starfed" (9 Dec 2026, star_fed_study.py, asked by the owner before the 10 Dec session after the Fed
decision): no * pick on the session after a Fed decision (DAY) or in its first hour (MORNING). 2021-2026, 47 such
sessions: the server's * picks made -Rs65 a pick there (41 picks) vs +Rs53 on other days; the first hour -Rs521 a pick
but only 8 picks. Better on average, but in only 3 of 6 years (2026's post-Fed picks made +Rs7,405). NEITHER PASSES.

Experiment mode "starmin3" (15 Dec 2026, star_min3_study.py, asked by the owner after switching AUTO_MIN_SIZE to 18):
18 vs 21 vs 25 with the server's limit of 2 open picks. Nine years, Rs a lot a day: 18 -2.6, 21 +21.6, 25 +39.0 (18
worst in 7 of 9 years; 25 vs 21 not steady, 5 of 8). Real candles, 23 days: 18 +Rs36,902, 21 +Rs23,010, 25 +Rs15,405.
NO VALUE IS CLEARLY BEST: the layers rank them in opposite order; 21 is the only value positive in both.

Experiment mode "starminscan" (15 Dec 2026, star_minscan_study.py, asked by the owner: "can the data give the value?"):
every AUTO_MIN_SIZE from 12 to 34, with 2 open picks; the value chosen walk-forward (best on earlier years, smoothed
+-2). Out of sample 2019-2026, Rs a lot a day: choosing by data +5.1, fixed 18 -1.6, fixed 25 +48.1 (since 2022: +8.6,
-37.9, +83.7). DOES NOT PASS. All nine years peak at 24 (23-26 plateau); the 23 live days peak at 18.

Experiment mode "starrbi" (16 Dec 2026, star_rbi_study.py, asked by the owner): no * pick on an RBI policy decision
day (DAY), around the 10:00 statement (ANNOUNCE, 09:55-10:45 leans) or in the morning to 10:45 (MORNING), against the
server's rule with 18+ points. 2021-2026, 37 decision days (official dates from rbi.org.in): the * picks made +Rs133 a
pick there (97 picks) vs -Rs16 on other days. Skipping would have cost money in 4 of 6 years. NONE PASSES.

Experiment mode "stardaystop" (22 Dec 2026, star_daystop_study.py, asked by the owner after three of four real picks
were stopped out on 22 Dec): stop buying for the day after the first (STOP1) or second (STOP2) stop-out, against the
owner's rule (18+, trend skip, two strikes out, 10% stop, at most 2 open). Nine years, Rs a lot a day: today +20.8,
STOP1 -13.8, STOP2 +5.3 (both worse on average and since 2022). Kite's real candles, 4 Nov - 22 Dec: today +Rs44,299,
STOP1 +Rs21,516, STOP2 +Rs38,756. They would have saved Rs1,066-1,882 on 22 Dec but cost more on other days: the later
picks often win the morning's losses back. NONE PASSES.

Experiment mode "starh30" (28 Dec 2026, star_h30_study.py, asked by the owner): the direction model trained on the next
30 minutes (as long as a pick is held) instead of the next 10, by the owner's settings (25+ points, trend skip, 10%
stop, at most 2 open), each model the average of 5 training seeds. Rs a lot a day 2017-2026: today's +44.3, 30-minute
+34.7; since 2022 +86.9 vs +53.1; better in 4 of 7 years (need 5). Right 52.8% vs 51.6% of the picks, yet it earns
less. Kite's real candles since 4 Nov: +Rs18,482-27,565 vs +Rs3,690-10,284 by seed. DOES NOT PASS. Also seen: 2024 makes
most of today's model's nine-year result (+376.7 a day; 2025 -127.3).

Experiment mode "bigstocks" (29 Dec 2026, big_stocks_study.py, asked by the owner): 11 inputs from NIFTY's 11 heaviest
stocks (5-minute candles with volume from Kite since Feb 2015, mode "kitestocks", stocks-data branch): their moves
against NIFTY's, how many rise, their volume. Owner's settings, average of 5 seeds, Rs a lot a day 2017-2026: today's
+44.3, with the stocks +49.3 (90% range of the difference -17.0 to +28.3), better in 3 of 7 years (need 5). The size
model's error is 0.3% smaller (need 2%). All leans right 51.3% both ways. Real option candles since 4 Nov: +Rs20,326 vs
today's +Rs22,697. The same picks in NIFTY futures lose either way (-Rs33 vs -Rs79 a day). NEITHER RULE PASSES.

Experiment mode "starmorning" (30 Dec 2026, star_morning_study.py, asked by the owner): three morning rules in place of a
fixed 25 points. Owner's settings, average of 5 seeds, Rs a lot a day 2017-2026 (since 2022): fixed 25 +37.9 (+74.1);
only days when India VIX opens above its 250-day median +50.7 (+90.6); only days with a wider first 20 minutes than usual
+36.4 (+66.8); a minimum of 0.10% of NIFTY -28.4 (-19.3). THE VIX RULE PASSES, narrowly (5 of 7 years, need 5; 90% range of
the gain -5.6 to +32.9); the other two do not. Checked afterwards: 3 skipped days make most of the gain (+2.5 a day
without them), a median of 60, 125 or 500 days gives +2.2, +2.9, -1.6, and on Kite's real candles since 4 Nov it made no
difference (+Rs22,938 vs +23,252). Not used on the server.

## A limit on the app's total fall (1 Jan 2027, `star_drop_study.py`): does not pass, narrowly

The server has a limit a day but none over weeks. Tested: once the running result is Rs15,000 under its best, no picks for
60 sessions, then a fresh start. 2,464 days to 31 Dec 2026, 5 seeds, Rs120 a pick, the bid-ask gap not included:

| | Worst fall | Total since 2017 |
|---|---|---|
| Today's settings, no limit | Rs89,663 | Rs94,688 |
| **Rs15,000, pause 60** | **Rs44,040** | **Rs113,073** |
| Rs15,000, pause 20 | Rs69,012 | Rs91,460 |
| Rs15,000, pause 120 | Rs44,153 | Rs89,396 |
| Rs10,000, pause 60 (shown only) | Rs36,488 | Rs61,064 |
| Rs25,000, pause 60 (shown only) | Rs65,170 | Rs111,108 |

The main version holds in 5 of 5 seeds, but with a 20-session pause the worst fall is 23% smaller, not the 25% the rule
asks. Every version cut the worst fall; the higher total at 60 sessions depends on the length of the pause, so it is
not a reason to use it. Not added to the server. Also seen: about Rs87,000 of the nine-year total came from 2024 alone.
