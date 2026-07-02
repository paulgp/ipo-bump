# Unified IPO first-day (initial) return series

_Stitches the offer-price first-day returns from stages 8-10 into one per-IPO series, choosing the best source per firm: Ritter IPO2609 (1975-84) > SEC 424B (1996+) > Capital IQ (fallback). The offer-price-based return is kept separate from the CRSP-only first-day return so downstream code sees both plus the provenance._

- **6,122 of 10,231** analysis-sample IPOs (60%) get a true offer-price-based first-day return.
- Source mix: ritter_ipo2609 1,163, sec_424b 4,316, capital_iq 643.
- **Cross-source agreement** where two sources overlap: SEC 424B vs Capital IQ corr 0.70 (n=3808).
- **Validates against Ritter:** the unified annual mean first-day return tracks Ritter's published IPOALL series with corr **0.65**.
- **Gap:** 1985-1995 stays sparse (before EDGAR e-filing, after Ritter's file); only Capital IQ reaches into it.
- **Note on the median:** our sample keeps SPACs (they pass the shrcd 10/11 + $5 screen), and SPACs IPO at ~$10 and trade flat, so ~0% first-day returns pull the post-2010 median down. Ritter's published first-day series excludes SPACs, so expect our median to sit below his in the SPAC-heavy years (the mean and the annual co-movement are unaffected).

## Coverage & first-day returns by era

| era       | n_ipos   | n_covered   | coverage   | median_fdr   | mean_fdr   |
|:----------|:---------|:------------|:-----------|:-------------|:-----------|
| 1975-1984 | 1,194    | 1,163       | 97%        | 2.6%         | 9.7%       |
| 1985-1995 | 3,647    | 62          | 2%         | 12.3%        | 21.2%      |
| 1996-2009 | 3,230    | 2,808       | 87%        | 12.2%        | 34.6%      |
| 2010-2021 | 2,160    | 2,089       | 97%        | 3.6%         | 14.7%      |
| 1975-2021 | 10,231   | 6,122       | 60%        | 6.9%         | 22.9%      |

**Downstream:** `data/processed/firstday_returns.parquet` has one row per analysis IPO with `first_day_ret` (offer-price-based, may be NaN), `source`, `offer_price`, and `crsp_only_day1` (the CRSP-only first-day return for every firm).

![unified first-day returns](ipo_firstday_unified_figure.png)

