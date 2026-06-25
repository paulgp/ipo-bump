# Daily-data reconstruction of the IPO abnormal-return analysis

_Answers issue #3. We pull CRSP **daily** returns, aggregate them up to monthly, and redo the long-run analysis. Daily data carries a return from the first trading day, so (unlike the monthly file) the IPO month is recoverable and a daily event-time view is possible._

## 1. Long-run BHAR: daily reconstruction vs monthly

- **Consistency check passes.** Over the same window (months 1-36), the daily->monthly reconstruction gives mean BHAR **-20.0%** vs the monthly analysis's **-19.7%** — the two agree to within a fraction of a point, confirming the daily pull and aggregation are sound.
- **Adding the IPO month** (months 0-36, which the monthly file could not measure) gives mean BHAR **-20.5%**. The recovered IPO-month return averages **+1.5%** — small and roughly in line with the market that month, so including it nudges rather than overturns the result. The new-issues puzzle is unchanged.

| sample                                        | N      |   mean_BHAR |   median_BHAR |   t_skewadj |   boot_lo |   boot_hi |   pct_neg |
|:----------------------------------------------|:-------|------------:|--------------:|------------:|----------:|----------:|----------:|
| Monthly (s04), months 1-36 [PRIMARY]          | 10,101 |     -0.1966 |       -0.5571 |       -7.18 |   -0.2319 |   -0.1614 |    0.7053 |
| Daily->monthly, months 1-36 [consistency]     | 10,231 |     -0.1995 |       -0.5671 |       -6.94 |   -0.2342 |   -0.1634 |    0.7085 |
| Daily->monthly, months 0-36 [incl. IPO month] | 10,231 |     -0.2049 |       -0.576  |       -7.8  |   -0.24   |   -0.1704 |    0.7102 |
| Daily->monthly CAR, months 0-36               | 10,231 |     -0.1751 |       -0.0967 |      -14.25 |   -0.2002 |   -0.1513 |    0.5464 |

## 2. Initial (first-day) returns vs Ritter — the offer-price limit

- Daily CRSP gives a first-trading-day return for ~all IPOs (vs 0.1% in the monthly file), but it averages just **0.5%** against Ritter's **17.3%** first-day average (annual corr 0.33). CRSP does not contain the offer price, and the underpricing pop is largely the overnight offer->open move CRSP never sees: CRSP records only the first *secondary-market* return (open-to-close-type), not the offer-to-open jump. **So daily data recovers the IPO month and the aftermarket, but matching Ritter's first-day underpricing still requires his offer-price-based returns.**
- This sharpens the #1 finding: the monthly file misses the IPO month entirely; daily recovers the month but not the first-day pop. Either way the underpricing is outside the long-run window and does not drive the -19.7% headline.

## 3. High-frequency view

- The daily event-time CAAR over the first 63 trading days ends at **+2.55%** (vs the VW market). The early aftermarket drift is visible at daily resolution in the figure below.

![daily reconstruction](ipo_daily_figure.png)

## Annual initial-return detail

|   year |   Ritter first-day % |   Our day-1 % |   Our week-1 % |   Our IPO-month % |   N |
|-------:|---------------------:|--------------:|---------------:|------------------:|----:|
|   1975 |                 -1.1 |          -1   |           -1.2 |               0   |  12 |
|   1976 |                  3.3 |           0   |           -2.6 |              -3.7 |  27 |
|   1977 |                 17   |           0.7 |           -0.7 |               0.2 |  16 |
|   1978 |                 23.7 |           0.1 |           -2.8 |               0.2 |  20 |
|   1979 |                 25.7 |           0.5 |           -0.3 |               0.9 |  40 |
|   1980 |                 46.6 |           0.2 |            0   |               0.7 |  68 |
|   1981 |                 16.1 |           0.2 |            0.3 |               0.2 | 188 |
|   1982 |                 19.6 |           0.7 |            2   |               2.9 |  77 |
|   1983 |                 20.8 |           0.5 |            0.4 |               1   | 534 |
|   1984 |                 11.6 |           0.2 |            0.4 |               0   | 212 |
|   1985 |                 10.9 |           0.4 |            1.2 |               1.6 | 231 |
|   1986 |                  6.2 |           0.4 |            0.4 |               0.7 | 505 |
|   1987 |                  5.7 |           0.3 |            0.1 |              -1.7 | 337 |
|   1988 |                  5.6 |           0.2 |            0.2 |               0   | 132 |
|   1989 |                  8.2 |          -0   |            0.2 |               0.6 | 128 |
|   1990 |                 10.8 |           0.1 |           -1.4 |              -0.9 | 122 |
|   1991 |                 11.9 |           0.1 |            0.4 |               1.4 | 310 |
|   1992 |                 10.3 |           0.7 |            0.1 |               0.5 | 415 |
|   1993 |                 12.7 |           0.1 |           -0.5 |               1   | 542 |
|   1994 |                  9.8 |           0.2 |           -0.5 |              -0.3 | 442 |
|   1995 |                 21.2 |           0   |            0.1 |               2   | 483 |
|   1996 |                 17.2 |           0.2 |            0.1 |               1.2 | 710 |
|   1997 |                 14.1 |           0.3 |           -0.3 |              -0.5 | 463 |
|   1998 |                 21.8 |           0.5 |           -0.7 |              -0.2 | 288 |
|   1999 |                 71   |           0.3 |            0.9 |              10   | 467 |
|   2000 |                 56.3 |           1   |           -1.1 |               5.1 | 346 |
|   2001 |                 13.3 |          -0   |           -1.5 |               1.6 |  73 |
|   2002 |                  8   |          -0   |           -1.7 |              -0.4 |  65 |
|   2003 |                 11.7 |           0   |           -0   |               1.8 |  66 |
|   2004 |                 12.3 |           0.3 |            1.6 |               2.3 | 174 |
|   2005 |                 10.2 |           0.4 |            0.4 |               0.2 | 161 |
|   2006 |                 12.1 |           0.3 |            1   |               1.5 | 159 |
|   2007 |                 14   |           0.9 |            1.3 |               0.8 | 188 |
|   2008 |                  6.4 |          -0.2 |           -0.7 |              -1   |  27 |
|   2009 |                  9.9 |           0.3 |           -0.9 |              -0.9 |  43 |
|   2010 |                  8.9 |           0.4 |           -0.3 |               0.6 |  91 |
|   2011 |                 13.3 |           0.2 |            0.3 |               0.8 |  81 |
|   2012 |                 17.7 |           1.1 |            0.8 |               1.9 |  97 |
|   2013 |                 21   |           3.9 |            0.5 |               2.7 | 159 |
|   2014 |                 15.6 |           0.9 |            1.3 |               3.7 | 206 |
|   2015 |                 19.2 |           1   |            4.6 |               3.4 | 121 |
|   2016 |                 14.6 |           1.2 |            7   |               3.4 |  79 |
|   2017 |                 12.9 |          -0.5 |            1.8 |               4.8 | 126 |
|   2018 |                 18.6 |           0.4 |            0.9 |               1.2 | 154 |
|   2019 |                 23.5 |           0.2 |            4.4 |               6.2 | 150 |
|   2020 |                 41.6 |           3   |            1.7 |               4.2 | 289 |
|   2021 |                 32   |           0.8 |           -0.8 |              -1.8 | 607 |
