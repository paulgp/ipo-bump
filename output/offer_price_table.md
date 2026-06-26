# Recovering true IPO first-day returns with Ritter's offer prices (1975-84)

_Wires in Ritter's `IPO2609.xls`, the only public Ritter file with per-firm offer prices. The offer price is the one ingredient CRSP lacks (issues #1/#3); with it, the first-day underpricing is recoverable for the 1975-84 cohort._

- **Merged 1,163 firms** (offer price + CRSP first-day close + our daily sample).
- **The splice is valid:** Ritter's first aftermarket price `pr1` matches our CRSP first-day close almost exactly (corr **0.995**, median ratio 1.012). So Ritter's offer price can be attached directly to the CRSP close we already pull.
- **The offer price was the missing ingredient.** Splicing it on recovers a first-day return of **9.7%** (median 2.6%), matching Ritter's own **8.3%** (corr 0.96) — versus the CRSP-only measure's **0.4%**, which sees almost none of the pop (corr with Ritter just 0.12). The underpricing lives in the offer->open move, outside CRSP.

| measure                                    | mean   | median   | pct_pos   |    n |
|:-------------------------------------------|:-------|:---------|:----------|-----:|
| Ritter first-day (pr1/op-1)                | 8.3%   | 1.4%     | 53.1%     | 1163 |
| True first-day (CRSP close / Ritter offer) | 9.7%   | 2.6%     | 77.6%     | 1163 |
| CRSP-only first-day (s04b ret_day1)        | 0.4%   | 0.0%     | 39.5%     | 1163 |

**Scope.** 1975-1984 only — the single decade Ritter posts with offer prices. For later cohorts, stage 9 uses Capital IQ. There is no public Ritter offer-price file for 1985+ (that is his proprietary, SDC-derived database).

![offer-price first-day returns](ipo_offer_price_figure.png)

