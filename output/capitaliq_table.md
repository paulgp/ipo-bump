# First-day (initial) returns from Capital IQ (post-1984)

_Extends the offer-price first-day-return measure beyond Ritter's 1975-84 file (stage 8) using Capital IQ's `eqtypuboffr1dayretpct`, linked to our CRSP sample via permno→gvkey→CIQ companyid._

- **Linked 4,588 of our IPOs** to a CIQ first-day return; 35 implausible values screened out (CIQ's field has a clean median but a junk tail — we report the median and a winsorized mean, never the raw mean).
- **Validates against Ritter.** Annual median CIQ first-day return tracks Ritter's published IPOALL first-day series, corr **0.33** (1985-2021).
- **CRSP alone still misses it.** For the same firms, the CRSP-only first-day return has median 0.0% and correlates only 0.01 with CIQ — the offer→open pop remains outside CRSP, as in stages 8 and #3.

## Cleaned first-day returns by era

| era       | n     | median   | wins_mean   |
|:----------|:------|:---------|:------------|
| 1985-1999 | 1,370 | 12.5%    | 28.7%       |
| 2000-2009 | 1,232 | 8.7%     | 21.4%       |
| 2010-2021 | 1,947 | 4.2%     | 16.4%       |
| 1985-2021 | 4,549 | 8.3%     | 21.5%       |

**Caveats.** CIQ coverage is thin before ~2000 and never complete, so this is a modern-era complement, not a full-sample offer-price database. The cleanest full solution remains SDC New Issues (not licensed on this WRDS instance) or parsing SEC 424B prospectuses for 1996+.

![Capital IQ first-day returns](ipo_capitaliq_figure.png)

