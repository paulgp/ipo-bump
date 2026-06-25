# DECISIONS.md — methodological log

Every choice below is deliberate. Format: **Choice / Alternatives rejected / Rationale /
Confidence**. Anything I am unsure about is flagged ⚠️.

---

## D0. CRSP schema: legacy SIZ tables, not CIZ `_v2`
- **Choice:** Use the legacy CRSP "SIZ" monthly stock tables: `crsp.msf` (returns/prices),
  `crsp.msenames` (identifiers/share codes), `crsp.msedelist` (delisting), `crsp.msi`
  (market index). Confirmed live on this WRDS instance (logged in LOG.md).
- **Alternatives rejected:** CIZ v2 tables (`crsp.dsf_v2`, `crsp.stocknames_v2`,
  `crsp.stkdelists`) are also present. Rejected because (a) the entire IPO long-run
  literature (Ritter 1991; Loughran-Ritter 1995) and Ritter's own permnos are built on the
  legacy SIZ universe with `shrcd/exchcd/ncusip`; (b) CIZ changes delisting-return
  conventions, which would move the headline number for non-methodological reasons.
- **Confidence:** High. Both schemas were enumerated from `information_schema` before any
  table name was used.

## D1. Event sample: Ritter `IPO-age.xlsx` (1975–2025 sheet)
- **Choice:** Use Ritter's founding-date / "IPO-age" file as the event list. It carries
  offer date, name, ticker, 8-char CUSIP, an ADR flag, VC/founding flags, and — crucially —
  **CRSP Perm (permno)** for each IPO.
- **Alternatives rejected:** `IPOALL.xlsx` is only aggregate monthly first-day returns (no
  firm-level identifiers), so it cannot be an event sample. SDC/Dealogic not available.
- **⚠️ Caveat:** This file does **not** contain offer price. The task mentioned offer
  prices, but they are absent from this particular Ritter file. Offer price is not required
  for *aftermarket* abnormal returns (the question asked), only for underpricing. I apply
  the penny-stock screen on the first CRSP price instead and flag this.
- **Confidence:** High for identifiers; offer-price absence noted.

## D2. Ritter→CRSP match: on permno supplied by Ritter, validated against CRSP
- **Choice:** Match on the `CRSP Perm` Ritter provides, then **validate** each permno exists
  in `crsp.msenames` and that Ritter's 8-char CUSIP matches CRSP `ncusip` for that permno.
  Report the match rate and a CUSIP-agreement rate.
- **Alternatives rejected:** Ticker matching (tickers are reused/recycled — explicitly
  warned against in the task). CUSIP-only matching (would re-derive what Ritter already did
  and lose his hand-checking). Matching on permco (too coarse — multiple securities).
- **Rationale:** Permno is the CRSP security key; Ritter already did the careful name/date
  matching. Validating against CRSP catches stale/withdrawn permnos.
- **Confidence:** High.

## D3. Abnormal-return measure: BHAR primary, CAR as robustness
- **Choice:** Headline = **3-year buy-and-hold abnormal return (BHAR)**:
  `BHAR_i = Π(1+r_it) − Π(1+r_bench,t)` over event months 1..36. Also report cumulative
  abnormal return (CAR = Σ(r_it − r_bench,t)) for the event-time figure.
- **Alternatives rejected:** Market-model / CAPM abnormal returns require a pre-event
  estimation window to fit beta — **impossible for an IPO** (no pre-IPO trading). That alone
  rules out the estimation-window approach for this question. Calendar-time portfolio
  (Jensen alpha) is a valid alternative inference method but answers "does a portfolio of
  recent IPOs earn alpha" rather than "what did the average IPO earn" — reported as a
  possible extension, not the headline.
- **Rationale:** BHAR is what a real investor earns and is Loughran-Ritter's measure. CAR is
  known to be a biased estimate of long-horizon performance (Barber-Lyon 1997), so it is
  shown only as the event-time path, not the headline.
- **Confidence:** High on BHAR as primary; aware BHAR has its own skewness/inference issues
  (addressed via bootstrapped/skewness-aware t-stats where feasible).

## D4. Benchmark: CRSP value-weighted market index (primary); equal-weighted (robustness)
- **Choice:** Subtract the CRSP value-weighted market return (`msi.vwretd`, incl.
  distributions) compounded over the **same calendar months** as each IPO.
- **Alternatives rejected / ⚠️:** A size-and-book-to-market matched **control firm** (the
  purest Loughran-Ritter benchmark) requires Compustat book equity and a non-IPO matching
  universe; deferred to keep the pipeline reproducible from CRSP alone. **This is the single
  choice most likely to change the result:** style-matching typically reveals *more*
  underperformance than market-adjusting, because IPOs are tilted to small, high-growth
  firms that already underperform. Equal-weighted market is reported as a robustness check
  and brackets the estimate.
- **Confidence:** Medium. Market-adjusted is defensible and transparent; style-matching is
  the known refinement and is flagged as the top reviewer item.

## D5. Event window: months +1 to +36, IPO month excluded
- **Choice:** Align in event time by calendar-month offset from the offer month. Event month
  0 = month containing the offer date (dropped). Accumulate returns over event months 1..36.
- **Alternatives rejected:** Including month 0 would fold the first-day underpricing pop into
  "aftermarket" performance, conflating two distinct phenomena. Starting from the offer-day
  *close* (daily) is finer but heavier and unnecessary at a 3-year horizon; monthly is the
  long-run standard.
- **Rationale:** Cleanly separates underpricing from long-run drift; no look-ahead.
- **Confidence:** High.

## D6. Delisting returns: incorporated; performance-delists imputed at −30%
- **Choice:** For each firm-month use `(1+ret)(1+dlret)−1` in the delisting month. If `dlret`
  is missing **and** the delist code is performance-related (500, 520–584), impute
  `dlret = −0.30` (Shumway 1997). The buy-and-hold compounds to the earlier of month 36, the
  delisting month, or end of data — the firm then exits (no reinvestment assumption).
- **Alternatives rejected:** Ignoring delisting returns → survivorship bias that inflates
  IPO returns (many IPOs die within 3 years). Reinvesting delisting proceeds in the market
  to "fill" to month 36 is an alternative; rejected to keep horizons honest to each firm's
  actual life.
- **Rationale:** Standard, conservative, avoids the best-known bias in this literature.
- **Confidence:** High on incorporating dlret; Medium on the −30% imputation magnitude
  (sensitivity worth checking). ⚠️

## D7. Sample filters
- **Choice:** Keep `shrcd ∈ {10,11}` (U.S. common), drop Ritter ADR flag = 2, require offer
  year 1975–2021 (full 36-month window vs. data through 2024-12), require the permno to be
  live in CRSP within a few months of the offer date, and apply a first-CRSP-price ≥ $5
  penny screen (proxy for the usual offer-price ≥ $5 screen).
- **Alternatives rejected:** No filters (would include units/REITs/penny stocks Ritter and
  Loughran-Ritter exclude). Hard offer-price screen (offer price not in this file).
- **Confidence:** Medium-High. Every filter is logged in the attrition table so its effect
  is visible.

## D3b. CAR analysis added alongside BHAR (stage 6)
- **Choice:** Add a dedicated cumulative-abnormal-return analysis: `CAR_i(h) = Σ_{t≤h}
  (r_it − r_bench,t)`, reported as the cross-sectional mean (CAAR) at horizons 1–36 months
  with a 95% CI, by-decade, and vs the EW market. Computed on the **same balanced
  fixed-horizon grid** as the primary BHAR, where the monthly abnormal return is set to 0
  after a firm delists (proceeds reinvested at the benchmark). This keeps the cross-section
  constant (N = 10,101) at every horizon, so the CAAR path has **no survivorship upturn** —
  unlike a survivor-averaged event-time path.
- **Alternatives rejected:** survivor-averaged CAAR (the tail rises mechanically as weak
  firms delist — shown in the BHAR figure Panel A, which is why CAR gets its own clean
  version); market-model CARs (no IPO estimation window, see D3).
- **Why CAR differs from BHAR:** additive cumulation does not compound losses, so CAAR
  (−17.8% at 36m) is less negative than mean BHAR (−19.7%); firm-level corr ≈ 0.61. CAR is
  the better-behaved (less skewed) statistic, BHAR is the investor-experience statistic —
  reporting both is the point.
- **Inference caveat:** cross-sectional t-stats assume independence; IPOs cluster in
  calendar time so these are indicative, and the BHAR bootstrap is the more conservative test.
- **Confidence:** High.

## D8. Inference
- **Choice:** Report the cross-sectional mean BHAR with a conventional t-stat and, because
  BHAR is right-skewed, a **bootstrap** of the mean and the skewness-adjusted t-stat
  (Lyon-Barber-Tsai 1999). Also report the median (robust to skew).
- **Alternatives rejected:** Plain t-test alone (understates skewness problems).
- **Confidence:** High.
