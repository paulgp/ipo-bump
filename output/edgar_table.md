# IPO offer prices from SEC 424B prospectuses (1996+)

_Closes the post-1984 offer-price gap (stages 8-9) with the authoritative source: the final Rule 424(b) prospectus. We parse the offer price off the cover and splice it onto the CRSP first-day close to get a true first-day (initial) return._

- **Parsed an offer price for 4,572 of 5,444** 1996-2021 IPOs with a CIK (84%); **4,429 kept** after a plausibility screen against the CRSP first-day close.
- **Validates against Ritter:** the annual mean first-day return tracks Ritter's published IPOALL series with correlation **0.80**.
- **CRSP alone still can't see it:** for the same firms the CRSP-only first-day return correlates only **-0.01** with the EDGAR-offer-based return — the underpricing is the offer->open move, outside CRSP, exactly as in #1/#3.

## Coverage & first-day returns by era

| era       | n_ipos   | n_offer_prices   | coverage   | mean_fdr   | median_fdr   |
|:----------|:---------|:-----------------|:-----------|:-----------|:-------------|
| 1996-1999 | 1,933    | 1,339            | 69%        | 39.8%      | 12.5%        |
| 2000-2009 | 1,309    | 1,070            | 82%        | 24.8%      | 9.0%         |
| 2010-2021 | 2,202    | 2,020            | 92%        | 13.6%      | 2.3%         |
| 1996-2021 | 5,444    | 4,429            | 81%        | 24.3%      | 7.8%         |

**Notes.** EDGAR electronic coverage starts ~1996, so this complements (not replaces) Ritter's 1975-84 offer prices. Offer prices are parsed from the 424B cover; a small share of filings put the price only in the underwriting table or use non-standard layouts and are skipped. Raw filings are cached under `data/interim/edgar/` so re-runs are fast.

![EDGAR first-day returns](ipo_edgar_figure.png)

