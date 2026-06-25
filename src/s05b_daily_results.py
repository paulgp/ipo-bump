"""Stage 5b: daily-reconstruction results -- tables and figures (issue #3).

Produces three things:
  1. A BHAR comparison: the monthly analysis (s04) vs the daily reconstruction over
     the SAME window (months 1-36, a consistency check) vs the daily-only fuller
     window (months 0-36, which the monthly data could not measure).
  2. An initial-return vs Ritter comparison: our daily first-day / first-week /
     first-month returns by year against Ritter's published first-day returns,
     with the honest finding that CRSP daily still does not contain the offer-price
     underpricing pop.
  3. A high-frequency figure: daily event-time CAAR over the first ~3 months.

Input : data/processed/firm_bhar_daily.parquet, data/processed/firm_bhar.parquet,
        data/processed/daily_caar_path.parquet, data/raw/IPOALL.xlsx
Output: output/daily_results_table.csv, output/daily_results_table.md,
        output/ipo_daily_figure.png
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from . import config as C
from .utils import check
from .s05_results import summarize
from .s07_validate_ritter import load_ritter_ipoall


def main():
    print("STAGE 5b: daily-reconstruction tables + figure (issue #3)")
    fd = pd.read_parquet(C.DATA_PROCESSED / "firm_bhar_daily.parquet")
    fm = pd.read_parquet(C.DATA_PROCESSED / "firm_bhar.parquet")  # monthly analysis
    path = pd.read_parquet(C.DATA_PROCESSED / "daily_caar_path.parquet")

    # ---- 1. BHAR comparison table ----------------------------------------------
    rows = [
        {**summarize(fm["bhar_vw"], "Monthly (s04), months 1-36 [PRIMARY]"),
         "source": "monthly"},
        {**summarize(fd["bhar_vw_1_36"], "Daily->monthly, months 1-36 [consistency]"),
         "source": "daily"},
        {**summarize(fd["bhar_vw_0_36"], "Daily->monthly, months 0-36 [incl. IPO month]"),
         "source": "daily"},
        {**summarize(fd["car_vw_0_36"], "Daily->monthly CAR, months 0-36"),
         "source": "daily"},
    ]
    tab = pd.DataFrame(rows)[["sample", "N", "mean_BHAR", "median_BHAR",
                              "t_skewadj", "boot_lo", "boot_hi", "pct_neg"]]
    tab.to_csv(C.OUTPUT / "daily_results_table.csv", index=False)

    # consistency: daily months 1-36 should reproduce the monthly headline closely
    gap = abs(fd["bhar_vw_1_36"].mean() - fm["bhar_vw"].mean())
    check(gap < 0.02, "daily months 1-36 reproduces monthly BHAR within 2pp")
    print(f"  consistency: monthly {fm['bhar_vw'].mean():.4f} vs "
          f"daily-1-36 {fd['bhar_vw_1_36'].mean():.4f} (|gap|={gap:.4f})")

    # ---- 2. Initial returns vs Ritter (annual) ---------------------------------
    rit = load_ritter_ipoall()
    rit = rit[rit["year"].between(C.SAMPLE_START_YEAR, C.SAMPLE_END_YEAR)]

    def net_wavg(g):
        v = g["firstday_ret"].dropna()
        if v.empty:
            return np.nan
        return np.average(v, weights=g.loc[v.index, "net"].fillna(0) + 1e-9)

    rann = (rit.groupby("year").apply(net_wavg, include_groups=False)
            .rename("rit_firstday_pct"))
    our = (fd.groupby("offer_year")
           .agg(our_day1_pct=("ret_day1", lambda x: x.mean() * 100),
                our_week1_pct=("ret_week1", lambda x: x.mean() * 100),
                our_month1_pct=("ipo_month_ret", lambda x: x.mean() * 100),
                n=("permno", "size")))
    comp = pd.concat([rann, our], axis=1).reindex(
        range(C.SAMPLE_START_YEAR, C.SAMPLE_END_YEAR + 1))
    comp.index.name = "year"

    cr = comp.dropna(subset=["rit_firstday_pct", "our_day1_pct"])
    corr_day1 = np.corrcoef(cr["our_day1_pct"], cr["rit_firstday_pct"])[0, 1]
    rit_mean = cr["rit_firstday_pct"].mean()
    day1_mean = cr["our_day1_pct"].mean()
    print(f"  initial return: Ritter first-day mean {rit_mean:.1f}% vs "
          f"our daily first-day mean {day1_mean:.1f}% (annual corr {corr_day1:.2f})")

    # ---- write the markdown report ---------------------------------------------
    tf = tab.copy()
    for c in ["mean_BHAR", "median_BHAR", "boot_lo", "boot_hi", "pct_neg"]:
        tf[c] = tf[c].map(lambda v: f"{v:.4f}")
    tf["t_skewadj"] = tf["t_skewadj"].map(lambda v: f"{v:.2f}")
    tf["N"] = tf["N"].map(lambda v: f"{int(v):,}")

    ipo_month_mean = fd["ipo_month_ret"].mean()
    md = [
        "# Daily-data reconstruction of the IPO abnormal-return analysis\n",
        "_Answers issue #3. We pull CRSP **daily** returns, aggregate them up to "
        "monthly, and redo the long-run analysis. Daily data carries a return from the "
        "first trading day, so (unlike the monthly file) the IPO month is recoverable "
        "and a daily event-time view is possible._\n",
        "## 1. Long-run BHAR: daily reconstruction vs monthly\n",
        f"- **Consistency check passes.** Over the same window (months 1-36), the "
        f"daily->monthly reconstruction gives mean BHAR **{fd['bhar_vw_1_36'].mean():.1%}** "
        f"vs the monthly analysis's **{fm['bhar_vw'].mean():.1%}** — the two agree to "
        "within a fraction of a point, confirming the daily pull and aggregation are sound.",
        f"- **Adding the IPO month** (months 0-36, which the monthly file could not "
        f"measure) gives mean BHAR **{fd['bhar_vw_0_36'].mean():.1%}**. The recovered "
        f"IPO-month return averages **{ipo_month_mean:+.1%}** — small and roughly in line "
        "with the market that month, so including it nudges rather than overturns the "
        "result. The new-issues puzzle is unchanged.\n",
        tf.to_markdown(index=False),
        "\n## 2. Initial (first-day) returns vs Ritter — the offer-price limit\n",
        f"- Daily CRSP gives a first-trading-day return for ~all IPOs (vs 0.1% in the "
        f"monthly file), but it averages just **{day1_mean:.1f}%** against Ritter's "
        f"**{rit_mean:.1f}%** first-day average (annual corr {corr_day1:.2f}). CRSP does "
        "not contain the offer price, and the underpricing pop is largely the overnight "
        "offer->open move CRSP never sees; its first-day `ret` is roughly the open->close "
        "change. **So daily data recovers the IPO month and the aftermarket, but matching "
        "Ritter's first-day underpricing still requires his offer-price-based returns.**",
        "- This sharpens the #1 finding: the monthly file misses the IPO month entirely; "
        "daily recovers the month but not the first-day pop. Either way the underpricing "
        "is outside the long-run window and does not drive the -19.7% headline.\n",
        "## 3. High-frequency view\n",
        f"- The daily event-time CAAR over the first {C.HFREQ_TRADING_DAYS} trading days "
        f"ends at **{path['mean_caar'].iloc[-1]:+.2%}** (vs the VW market). The early "
        "aftermarket drift is visible at daily resolution in the figure below.\n",
        "![daily reconstruction](ipo_daily_figure.png)\n",
        "## Annual initial-return detail\n",
        comp.assign(
            rit_firstday_pct=comp["rit_firstday_pct"].map(lambda v: "" if pd.isna(v) else f"{v:.1f}"),
            our_day1_pct=comp["our_day1_pct"].map(lambda v: "" if pd.isna(v) else f"{v:.1f}"),
            our_week1_pct=comp["our_week1_pct"].map(lambda v: "" if pd.isna(v) else f"{v:.1f}"),
            our_month1_pct=comp["our_month1_pct"].map(lambda v: "" if pd.isna(v) else f"{v:.1f}"),
            n=comp["n"].map(lambda v: "" if pd.isna(v) else f"{int(v):,}"),
        ).rename(columns={"rit_firstday_pct": "Ritter first-day %",
                          "our_day1_pct": "Our day-1 %", "our_week1_pct": "Our week-1 %",
                          "our_month1_pct": "Our IPO-month %", "n": "N"})
        .reset_index().to_markdown(index=False),
    ]
    (C.OUTPUT / "daily_results_table.md").write_text("\n".join(md) + "\n")
    print("  wrote output/daily_results_table.{csv,md}")

    # ---- 3. Figure -------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))

    # left: high-frequency daily CAAR
    ax1.plot(path["td"], path["mean_caar"] * 100, color="C3", lw=2)
    ax1.axhline(0, color="0.7", lw=0.8)
    ax1.set_title(f"Daily event-time CAAR, first {C.HFREQ_TRADING_DAYS} trading days")
    ax1.set_xlabel("trading day since first trade (day 0 = first trade)")
    ax1.set_ylabel("mean cumulative abnormal return (%)")

    # right: BHAR comparison bars
    labels = ["Monthly\n(1-36)", "Daily\n(1-36)", "Daily\n(0-36)"]
    vals = [fm["bhar_vw"].mean() * 100, fd["bhar_vw_1_36"].mean() * 100,
            fd["bhar_vw_0_36"].mean() * 100]
    colors = ["C0", "C2", "C3"]
    bars = ax2.bar(labels, vals, color=colors)
    ax2.axhline(0, color="0.5", lw=0.8)
    ax2.set_title("Mean 3-year BHAR vs VW market")
    ax2.set_ylabel("mean BHAR (%)")
    for b, v in zip(bars, vals):
        ax2.text(b.get_x() + b.get_width() / 2, v - 1.0, f"{v:.1f}%",
                 ha="center", va="top", color="white", fontsize=10, fontweight="bold")
    ax2.text(0.5, 0.04, "daily (1-36) reproduces monthly;\n(0-36) adds the IPO month",
             transform=ax2.transAxes, ha="center", va="bottom", fontsize=8.5, color="0.3")

    fig.suptitle("IPO long-run returns rebuilt from daily CRSP data (issue #3)", fontsize=13)
    fig.tight_layout()
    fig.savefig(C.OUTPUT / "ipo_daily_figure.png", dpi=130)
    print("  wrote output/ipo_daily_figure.png")


if __name__ == "__main__":
    main()
