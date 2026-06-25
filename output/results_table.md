# IPO 3-Year Abnormal Returns — Results

Event sample: Jay Ritter IPO-age, U.S. common-stock IPOs 1975-2021. N = 10,101 IPOs.

Horizon: event months 1-36 (IPO month excluded). Benchmark: CRSP value-weighted market. Delisting returns incorporated.

## Headline
- **Mean 3-year BHAR vs VW market = -19.7%** (skewness-adj t = -7.18; bootstrap 95% CI [-23.2%, -16.1%]).
- Median 3-year BHAR = -55.7%; 70.5% of IPOs underperform the market.
- Mean 3-year buy-and-hold: IPOs 22.6% vs market 42.3% → **wealth relative = 0.862**.

## Results table

| sample                                    |     N |   mean_BHAR |   median_BHAR |   t_conv |   t_skewadj |   boot_lo |   boot_hi |   pct_neg |
|:------------------------------------------|------:|------------:|--------------:|---------:|------------:|----------:|----------:|----------:|
| BHAR vs VW market (PRIMARY, fixed 36m)    | 10101 |     -0.1966 |       -0.5571 |   -10.92 |       -7.18 |   -0.2319 |   -0.1614 |    0.7053 |
| └ winsorized 1/99%                        | 10101 |     -0.2512 |       -0.5571 |   -19.92 |      -16.96 |   -0.2767 |   -0.2268 |    0.7053 |
| BHAR vs EW market (robustness)            | 10101 |     -0.0958 |       -0.4917 |    -5.32 |       -4.41 |   -0.1312 |   -0.0601 |    0.6722 |
| BHAR vs VW, realized horizon (robustness) | 10101 |     -0.1909 |       -0.5558 |   -10.69 |       -7.03 |   -0.2257 |   -0.1561 |    0.7053 |
| CAR vs VW market (sum of monthly AR)      | 10101 |     -0.1776 |       -0.0915 |   -14.92 |      -14.89 |   -0.2018 |   -0.1537 |    0.5428 |
| BHAR vs VW, survivors to 36m only         |  7953 |     -0.1779 |       -0.5806 |    -8.41 |       -5.94 |   -0.2198 |   -0.1355 |    0.7209 |
| BHAR vs VW, VC-backed                     |  3159 |     -0.1576 |       -0.6393 |    -4.39 |       -3.56 |   -0.2228 |   -0.0846 |    0.7411 |
| BHAR vs VW, non-VC                        |  6942 |     -0.2143 |       -0.4948 |   -10.46 |       -5.62 |   -0.2526 |   -0.1734 |    0.689  |

## By decade (primary BHAR vs VW)

|   decade |    N | mean_BHAR   | median_BHAR   |
|---------:|-----:|:------------|:--------------|
|     1970 |  117 | 93.6%       | 18.5%         |
|     1980 | 2374 | -19.4%      | -54.5%        |
|     1990 | 4167 | -25.3%      | -69.3%        |
|     2000 | 1292 | -4.9%       | -31.3%        |
|     2010 | 1259 | -6.9%       | -43.9%        |
|     2020 |  892 | -48.6%      | -56.0%        |
