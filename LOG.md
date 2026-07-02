# LOG.md — running narrative a coauthor could follow

## Stage 0 — Environment & schema discovery (2026-06-25)
- Confirmed WRDS connectivity via psycopg2 using the repo-local `.pgpass`
  (host `wrds-pgdata.wharton.upenn.edu:9737`, db `wrds`, user `psg24`). Connection OK.
- Installed the `wrds` package (3.5.0) but the pipeline talks to Postgres directly via
  psycopg2 so there are no interactive-login surprises in batch runs.
- **Enumerated CRSP schemas from `pg_namespace`** before using any table name. This instance
  exposes BOTH legacy SIZ tables (`dsf/msf`, `dsenames/msenames`, `dsedelist/msedelist`,
  `msi`) AND the newer CIZ `_v2` tables (`dsf_v2`, `stocknames_v2`, `stkdelists`, ...).
  → Decision D0: use legacy SIZ tables (see DECISIONS.md).
- Verified legacy column layouts live:
  - `crsp.msf`: permno, permco, cusip, date, prc, ret, retx, shrout, ...
  - `crsp.msenames`: permno, permco, namedt, nameendt, shrcd, exchcd, siccd, ncusip, ticker,
    comnam, cusip, ...
  - `crsp.msedelist`: permno, dlstdt, dlstcd, dlret, dlretx, ...
  - `crsp.msi`: date, vwretd, vwretx, ewretd, ewretx, sprtrn, ...
- **CRSP monthly coverage: 1925-12-31 .. 2024-12-31.** Drives the 2021 sample cutoff.

## Stage 1 — Ritter event sample
- Downloaded `IPO-age.xlsx` and `IPOALL.xlsx` from Ritter's site. `IPO-age.xlsx`
  (sheet `1975-2025`) is the firm-level event list with permnos; `IPOALL.xlsx` is only
  aggregate monthly first-day returns and is not used as the event sample.
- Raw `IPO-age` rows: 16,030 (offer dates 1975-01-30 .. 2025-12-23). 14,998 carry a numeric
  CRSP Perm (93.6%). The file lacks offer price (see DECISIONS D1 caveat).

## Stage 1 (cont.) — cleaned event sample
- After parsing offer dates, requiring a Ritter-supplied permno, dropping ADRs (flag=2),
  restricting to offer years 1975-2021, and de-duplicating permnos (keep earliest offer):
  **14,084 events** -> `data/interim/ritter_events.parquet`. Full attrition in
  `output/attrition_01_ritter.csv`.

## Stage 2 — Ritter→CRSP validation & share-code filter
- Pulled `crsp.msenames` for the 14,084 permnos (43,046 name rows). 4 permnos were not in
  CRSP. For each permno picked the name record covering the offer date (else nearest).
- **Match key is permno** (Ritter supplies it). CUSIP is only a validation diagnostic and is
  sparse in Ritter (filled ~100% in the 1970s, ~52% in the 1980s, <15% later). Conditional
  on Ritter carrying a CUSIP, **6-char issuer-CUSIP agreement = 95.6%** (8-char 77.9%; the
  8-char gap is the 2-digit issue number, which differs harmlessly). This confirms the
  permnos are right.
- Applied `shrcd ∈ {10,11}`: dropped 2,797 securities — foreign common (12), closed-end
  funds (14/44), REITs (18/48), units (70-75) — exactly the Loughran-Ritter exclusions.
  **Final matched sample: 11,283** -> `matched_events.parquet`. See `output/match_report.txt`.

## Stage 3 — CRSP extract
- Pulled `crsp.msf` (1,259,667 monthly rows), `crsp.msedelist` (11,283 rows; one per
  permno, of which 1,930 are code 100 = still active), and `crsp.msi` (600 market-index
  months). `ret`/`dlret` coerced to numeric (CRSP missing-codes -> NaN). Stored in
  `data/interim/`.

## Stage 4 — returns, event time, BHAR/CAR
- Delisting returns combined into the monthly series as (1+ret)(1+dlret)-1 in the delist
  month. Performance-related delists (codes 500, 520-584) missing `dlret` imputed at -0.30
  (21 firms); other missing `dlret` set to 0 (8 firms). 0 synthetic delist rows needed (CRSP
  already carries the delisting-month partial return).
- Penny screen on first observed |prc| ≥ $5 dropped 1,161; all firms had a CRSP price.
- Event time = calendar-month offset from offer month; kept months 1-36 (month 0 excluded).
  Benchmark merged by calendar month-end. Primary BHAR uses a fixed 36-month horizon,
  reinvesting delisting proceeds in the VW market; realized-horizon BHAR kept as robustness.
- **Final estimation sample: 10,101 IPOs** (7,953 trade the full 36 months). Mean 3-year
  BHAR vs VW market = **-19.7%**, median **-55.7%**. Attrition: `output/attrition_04_returns.csv`.

## Stage 5 — inference, table, figure
- Mean 3-year BHAR vs VW = **-19.7%**, conventional t = -10.9, skewness-adjusted t
  (Lyon-Barber-Tsai) = -7.2, bootstrap 95% CI [-23.2%, -16.1%]. 70.5% of IPOs underperform.
  Wealth relative = 0.862 (IPO 3-yr BHR 22.6% vs market 42.3%).
- Robustness all negative: EW benchmark -9.6%, realized-horizon -19.1%, survivors-only
  -17.8%, winsorized -25.1%, CAR -17.8%. VC-backed (-15.8%) underperform less than non-VC
  (-21.4%), consistent with Brav-Gompers (1997).
- Outputs: `output/results_table.{csv,md}`, `output/ipo_bhar_figure.png`.
- NOTE for the figure's Panel A: the event-time CAR path averages across firms *present* at
  each month, so the upturn after ~month 31 is a survivorship artifact (weak firms have
  delisted). The headline BHAR is not subject to this (it uses each firm's full path /
  reinvestment).

## Stage 6 — cumulative abnormal return (CAR) analysis
- Added a dedicated CAR companion to the BHAR analysis. s04 now also saves the balanced
  firm×event-month abnormal-return grid (`data/processed/eventtime_grid.parquet`), with the
  monthly AR set to 0 after delisting (proceeds reinvested at the benchmark). s06 cumulates
  it into per-firm CAR paths and averages to a CAAR with cross-sectional inference.
- **Mean 36-month CAAR vs VW market = −17.8%** (cross-sectional t = −14.9; 54.3% of IPOs
  negative); vs EW market −12.9%. The CAAR path is small/positive in months 1–3 (+1.1%,
  t=5.6 — a brief post-IPO drift) then declines steadily; the balanced cross-section means
  the path has no survivorship upturn in the tail.
- CAAR (−17.8%) is less negative than mean BHAR (−19.7%) because additive cumulation does
  not compound the typical IPO's losses; firm-level corr(CAR₃₆, BHAR₃₆) = 0.61.
- Outputs: `output/car_table.{csv,md}`, `output/ipo_car_figure.png`. Both abnormal-return
  measures agree on the sign and rough magnitude of the long-run underperformance.

## Stage 7 — validate constructed measures against Ritter (issue #1)
- Validates what we built against Ritter's own published series in `IPOALL.xlsx` (monthly
  IPO counts + average first-day returns). s00 now also auto-downloads `IPOALL.xlsx`.
- **Counts: validated.** Our final sample (10,101) is bracketed by Ritter's net (9,199) and
  gross (15,905) counts, and the year-by-year counts track his: corr 0.96 vs net, 0.96 vs
  gross. Confirms the event universe is right.
- **First-day returns: structurally unrecoverable from CRSP monthly data.** In the IPO
  month, 95.7% of firms have a CRSP price but only 0.1% have a CRSP monthly return — CRSP
  does not compute the first partial-month return (no prior base price; offer price unused),
  so Ritter's offer→first-close pop is simply not in `ret`. Our nearest measure (event
  month 1) averages 1.6% vs Ritter's 17.3% first-day (annual corr 0.38). This is the "CRSP
  issue" the request anticipated and exactly why the long-run study starts at month 1; the
  underpricing pop is outside our window and does not touch the −19.7% headline.
- Outputs: `output/ritter_validation_table.{csv,md}`, `output/ritter_validation_figure.png`.

## Stages 3b/4b/5b — daily-data reconstruction (issue #3)
- Motivated by #1 (monthly file has no IPO-month return). Pull CRSP **daily** returns
  (`crsp.dsf`) bounded per-firm to [offer−5d, offer+40mo] via a batched VALUES-join
  (~8.5M rows, 11.3k permnos) plus the daily index (`crsp.dsi`); aggregate daily→monthly
  and rebuild BHAR/CAR.
- **Consistency check passes:** daily→monthly over months 1–36 gives mean BHAR −20.0% vs
  the monthly analysis's −19.7% (|gap| 0.3pp) — the daily pull/aggregation is sound.
- **IPO month recovered:** months 0–36 mean BHAR = −20.5% (IPO-month return averages +1.5%).
  The result is unchanged; the puzzle is robust to including the first month.
- **High-frequency:** daily event-time CAAR rises to +2.6% over the first 63 trading days
  (early post-IPO drift), consistent with the slightly positive monthly CAAR in months 1–3.
- **First-day underpricing still not recoverable from CRSP**, even daily: CRSP has no offer
  price and the pop is mostly the overnight offer→open move. CRSP's first secondary-market
  return averages 0.5% vs Ritter's 17.3% (annual corr 0.33). Matching Ritter's first-day
  return needs his offer-price data.
- Gotcha fixed during build: CRSP often leaves the very first calendar trading day's return
  missing (no prior base price), so the trading-day index for initial returns must be built
  on the **non-null** return series — otherwise a leading NaN poisons `np.prod` and the
  first-day/-week/-month returns come back almost entirely missing.
- Outputs: `output/daily_results_table.{csv,md}`, `output/ipo_daily_figure.png`,
  `output/attrition_04b_daily.csv`; processed `firm_bhar_daily.parquet`, `daily_caar_path.parquet`.

## Stages 8/9 — first-day returns via offer prices (follow-up to #1/#3)
- #1/#3 pinned the gap on the missing **offer price**. Stage 8 brings it in from Ritter's
  `IPO2609.xls` (his only public file with per-firm offer prices, 1975-84). The offer price
  splices cleanly onto our CRSP first-day close (Ritter `pr1` vs CRSP close corr 0.995), and
  the recovered first-day return is 9.7% (median 2.7%) over 1,163 firms — matching Ritter's
  own 8.3% (corr 0.96) — vs the CRSP-only 0.4% (corr 0.12). Confirms the pop is the
  offer→open move, outside CRSP.
- Stage 9 extends past 1984 with Capital IQ (`ciq.wrds_offerings.eqtypuboffr1dayretpct`),
  linked permno→gvkey (CCM)→CIQ companyid. ~2,200 firms (mostly 1996+). Annual median tracks
  Ritter IPOALL (corr 0.50). The CIQ field has a clean median (~12%) but a junk tail (raw
  means in the millions of %), so we screen |fdr|>300%/<-95% and report median + winsorized
  mean, never the raw mean. CRSP-only first-day for the same firms ≈0% (corr 0.01).
- s00 now also downloads IPO2609.xls. No public Ritter offer-price file exists for 1985+
  (proprietary SDC-derived DB); SDC New Issues isn't licensed on this WRDS instance; the open
  alternative is parsing SEC 424B filings (1996+).
- Outputs: `output/offer_price_table.{csv,md}` + `ipo_offer_price_figure.png` (stage 8);
  `output/capitaliq_table.{csv,md}` + `ipo_capitaliq_figure.png` (stage 9).

## Stage 10 — IPO offer prices from SEC 424B prospectuses (1996+)
- Closes the post-1984 offer-price gap with the authoritative free source: the final Rule
  424(b) prospectus, whose cover carries the offer price. Map permno→gvkey (CCM)→CIK
  (Compustat; 96% coverage for 1996+), pull EDGAR submissions, take the 424B nearest the
  offer date, parse the offer price, and splice it onto the CRSP first-day close.
- Engineering: read both `filings.recent` and the older `filings.files` shards (prolific
  filers push their IPO 424B out of recent); Range-fetch only the first ~800 KB (the cover);
  cache every request under `data/interim/edgar/` (re-runs are cheap/resumable); one
  descriptive User-Agent and <10 req/s per SEC fair-access; plausibility-screen the parsed
  price against the CRSP close to drop parse errors.
- Result: parsed offer prices for 4,572/5,444 (84%) 1996-2021 IPOs with a CIK; 4,429 kept
  after the plausibility screen (81% overall, 92% for 2010-2021). The annual mean first-day
  return tracks Ritter IPOALL with corr 0.80 — vs Capital IQ 0.50 and CRSP-only ~0. Three
  fixes: the pre-2001 full-submission .txt fallback URL (dashed accession at the CIK level,
  not the no-dash folder); the 1990s fixed-width "Price to Public ... $X" table parser; and
  the permno->CIK link now uses the CCM link NEAREST the offer date (an IPO's Compustat link
  usually starts at its first fiscal year-end, so requiring it valid AT the offer date
  dropped ~half the firms: CIK coverage 46% -> 98%, kept offer prices 2,110 -> 4,429).

## Stage 11 — unified first-day return series (stitch stages 8-10)
- One per-IPO offer-price-based first-day return, best-source-per-firm: Ritter IPO2609
  (1975-84) > SEC 424B (1996+) > Capital IQ (fallback), kept separate from the CRSP-only
  first-day return with a `source` provenance column. Output:
  `data/processed/firstday_returns.parquet`.
- Coverage: 6,122/10,231 (60%) analysis IPOs — 97% of 1975-84, 87% of 1996-2009, 97% of
  2010-21; the 60% overall is dragged down only by the structural 1985-95 gap (2%).
- Independent cross-check: SEC 424B (offer->close) vs Capital IQ (reported) agree at corr
  0.70 on 3,808 overlapping firms — strong evidence the relaxed CIK linkage is correct.
- Composition note: our sample keeps SPACs (shrcd 10/11, >=$5), which IPO at ~$10 and trade
  flat (~0% first-day), so the post-2010 MEDIAN sits below Ritter's SPAC-excluding series;
  the mean and annual co-movement (unified vs IPOALL corr 0.65) are unaffected.
- Outputs: `output/unified_firstday_table.{csv,md}`, `output/ipo_firstday_unified_figure.png`.
- Still open: 1985-1995 (before EDGAR e-coverage, after Ritter IPO2609) — needs licensed SDC
  or hand-keyed data.
- Outputs: `data/processed/edgar_offer_prices.parquet`, `output/edgar_table.{csv,md}`,
  `output/ipo_edgar_figure.png`.

## Open questions / things I'd check with more time
- Style (size×B/M) matched-firm benchmark instead of the market (needs Compustat). Likely
  makes underperformance somewhat larger. This is the top reviewer item.
- Sensitivity of the result to the -30% delisting imputation (affects only 21 firms, so
  small) and to the penny screen.
- Calendar-time portfolio (Fama-French / Carhart alpha) as an alternative that weights each
  month equally and is robust to cross-sectional correlation.
