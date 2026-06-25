# Validating our IPO return measures against Ritter's published series

_Answers issue #1. Source: Jay Ritter's `IPOALL.xlsx` (monthly IPO counts and average **first-day** returns) vs the measures this repo builds from CRSP._

## 1. Event universe (counts)

- Our final analysis sample is **10,101** IPOs (1975-2021); Ritter's restrictive **net** count is **9,199** and his **gross** count is **15,905**. Our screen (U.S. common stock, first price >= $5) sits between the two, as expected — looser than 'net' (we keep some names his net definition drops) but far tighter than 'gross' (we drop SPACs, units, closed-end funds, ADRs, REITs).
- The **year-by-year** counts track Ritter's closely: correlation of our annual sample size with Ritter's net count = **0.961**, with his gross count = **0.955**. This confirms we picked up the right IPO events.

## 2. First-day (initial) return — the CRSP limitation

- In the IPO month, **95.7%** of our firms have a CRSP closing price but only **0.1%** have a CRSP monthly *return*: CRSP does not compute a return for the first partial month (no prior month-end base price, and the offer price is not used). The first CRSP return we observe is event month 1 for **90.2%** of firms.
- Therefore **Ritter's first-day return is structurally absent from CRSP monthly data** — the offer-to-first-close 'pop' simply is not in `ret`. This is the "CRSP issue" the request anticipated, and it is exactly why the long-run BHAR/CAR analysis (s04-s06) excludes the IPO month and starts at month 1.
- The nearest measure we *can* build, the average event-month-1 (first full aftermarket month) return, averages **1.6%** versus Ritter's first-day average of **17.3%** — i.e. CRSP recovers essentially none of the underpricing. The two series are only weakly related in the time series (annual correlation **0.380**): a little of the hot-market signal leaks into month 1 (e.g. 1999, 2020) but the level is hugely attenuated.

## 3. Verdict

- **Counts: validated.** Our event universe matches Ritter's almost one-for-one in its time profile (corr 0.96) and is sensibly bracketed by his net/gross definitions.
- **First-day returns: not reproducible from CRSP monthly data, by construction** — and we never claimed them. Our paper measures *long-run aftermarket* abnormal returns (months 1-36), a different object from Ritter's first-day underpricing. The validation confirms the two are cleanly separated: the underpricing pop is outside our window, so it neither inflates nor contaminates the -19.7% 3-year BHAR headline.

## Annual detail

|   year |   Ritter first-day % |   Ritter net N | Ritter gross N   |   Our matched N |   Our final N |   Our month-1 % |
|-------:|---------------------:|---------------:|:-----------------|----------------:|--------------:|----------------:|
|   1975 |                 -1.1 |             11 | 14               |              12 |            12 |            -0.1 |
|   1976 |                  3.3 |             25 | 35               |              29 |            27 |            -3.7 |
|   1977 |                 17   |             14 | 35               |              21 |            17 |            -0.5 |
|   1978 |                 23.7 |             18 | 50               |              23 |            20 |            -5   |
|   1979 |                 25.7 |             36 | 81               |              50 |            41 |             4   |
|   1980 |                 46.6 |             73 | 238              |              72 |            66 |             6.2 |
|   1981 |                 16.1 |            197 | 450              |             192 |           187 |             0.4 |
|   1982 |                 19.6 |             81 | 222              |              80 |            77 |             8.5 |
|   1983 |                 20.8 |            451 | 883              |             641 |           527 |             3.4 |
|   1984 |                 11.6 |            178 | 552              |             305 |           211 |            -0.5 |
|   1985 |                 10.9 |            186 | 507              |             302 |           231 |             3.3 |
|   1986 |                  6.2 |            392 | 953              |             612 |           496 |             1.1 |
|   1987 |                  5.7 |            284 | 630              |             448 |           325 |            -3.6 |
|   1988 |                  5.6 |            102 | 227              |             190 |           129 |             0.9 |
|   1989 |                  8.2 |            110 | 204              |             180 |           125 |            -0.3 |
|   1990 |                 10.8 |            110 | 172              |             157 |           119 |            -0.7 |
|   1991 |                 11.9 |            287 | 367              |             349 |           305 |             6.9 |
|   1992 |                 10.3 |            411 | 509              |             467 |           412 |             1.7 |
|   1993 |                 12.7 |            509 | 627              |             586 |           541 |             3.6 |
|   1994 |                  9.8 |            403 | 568              |             495 |           427 |             0.4 |
|   1995 |                 21.2 |            457 | 566              |             514 |           474 |             5.2 |
|   1996 |                 17.2 |            675 | 845              |             743 |           693 |             2.8 |
|   1997 |                 14.1 |            473 | 612              |             493 |           450 |             0.4 |
|   1998 |                 21.8 |            283 | 392              |             299 |           281 |             1   |
|   1999 |                 71   |            476 | 544              |             471 |           465 |             9.5 |
|   2000 |                 56.3 |            381 | 424              |             349 |           344 |            -2.8 |
|   2001 |                 13.3 |             80 | 132              |              75 |            73 |            -3.2 |
|   2002 |                  8   |             66 | 160              |              67 |            62 |            -0.9 |
|   2003 |                 11.7 |             63 | 132              |              68 |            65 |             2.9 |
|   2004 |                 12.3 |            174 | 303              |             179 |           173 |             2.7 |
|   2005 |                 10.2 |            161 | 280              |             166 |           160 |             3.6 |
|   2006 |                 12.1 |            157 | 255              |             164 |           158 |            -1.5 |
|   2007 |                 14   |            159 | 249              |             194 |           189 |            -1.9 |
|   2008 |                  6.4 |             21 | 54               |              27 |            25 |            -2   |
|   2009 |                  9.9 |             41 | 76               |              44 |            43 |             2.9 |
|   2010 |                  8.9 |             96 | 197              |              98 |            89 |             2   |
|   2011 |                 13.3 |             81 | 180              |              86 |            81 |            -0.6 |
|   2012 |                 17.7 |             94 | 179              |             101 |            96 |             5.8 |
|   2013 |                 21   |            158 | 252              |             160 |           159 |             6.2 |
|   2014 |                 15.6 |            206 | 305              |             208 |           204 |             1   |
|   2015 |                 19.2 |            118 | 182              |             124 |           121 |            -0.7 |
|   2016 |                 14.6 |             75 | 113              |              82 |            80 |             4.6 |
|   2017 |                 12.9 |            106 | 202              |             129 |           124 |             1.2 |
|   2018 |                 18.6 |            134 | 239              |             161 |           155 |             2.7 |
|   2019 |                 23.5 |            112 | 226              |             155 |           150 |             1.4 |
|   2020 |                 41.6 |            165 | 464              |             291 |           287 |             4   |
|   2021 |                 32   |            309 | 1,018            |             624 |           605 |             2.3 |
