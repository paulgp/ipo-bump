"""Stage 6: cumulative abnormal return (CAR) analysis.

Companion to the BHAR analysis (s04/s05). Where BHAR compounds returns
multiplicatively, CAR *sums* monthly abnormal returns:
    CAR_i(h) = sum_{t=1..h} (r_it - r_bench,t).

We use the balanced firm x event-month grid from s04, where the monthly abnormal
return is 0 after a firm delists (proceeds reinvested at the benchmark). That makes
the cumulative average abnormal return (CAAR) a clean fixed-horizon statistic with a
constant cross-section at every horizon -- no survivorship upturn in the tail.

Inference: cross-sectional t-test at each horizon, t = CAAR(h) / [sd_i(CAR_i(h))/sqrt(N)].
Caveat: IPOs cluster in calendar time, so cross-sectional correlation can make these
t-stats somewhat overstated; treat them as indicative (the BHAR bootstrap is the more
conservative test).

Input : data/processed/eventtime_grid.parquet, data/processed/firm_bhar.parquet
Output: output/car_table.csv, output/car_table.md, output/ipo_car_figure.png
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from . import config as C
from .utils import check


def main():
    print("STAGE 6: cumulative abnormal return (CAR) analysis")
    grid = pd.read_parquet(C.DATA_PROCESSED / "eventtime_grid.parquet")
    firm = pd.read_parquet(C.DATA_PROCESSED / "firm_bhar.parquet")[
        ["permno", "offer_year", "bhar_vw"]]

    n_firms = grid["permno"].nunique()
    check(len(grid) == n_firms * C.HORIZON_MONTHS, "grid is balanced (N x 36)")

    # Per-firm cumulative abnormal return path (sum of monthly AR)
    grid = grid.sort_values(["permno", "event_month"])
    grid["car_vw"] = grid.groupby("permno")["ar_vw"].cumsum()
    grid["car_ew"] = grid.groupby("permno")["ar_ew"].cumsum()

    # CAAR path with cross-sectional inference at every horizon
    def caar(col):
        g = grid.groupby("event_month")[col]
        m = g.mean(); s = g.std(ddof=1); n = g.size()
        se = s / np.sqrt(n)
        return pd.DataFrame({"mean": m, "se": se, "t": m / se,
                             "lo": m - 1.96 * se, "hi": m + 1.96 * se,
                             "pct_neg": grid.groupby("event_month")[col]
                             .apply(lambda x: (x < 0).mean())})
    path_vw = caar("car_vw")
    path_ew = caar("car_ew")

    check(grid.groupby("event_month")["permno"].nunique().nunique() == 1,
          "constant cross-section across horizons (no survivor attrition)")

    # Summary table at key horizons
    horizons = [1, 3, 6, 12, 24, 36]
    rows = []
    for h in horizons:
        rv, re = path_vw.loc[h], path_ew.loc[h]
        rows.append({"horizon_months": h, "N": n_firms,
                     "CAAR_vw": rv["mean"], "t_vw": rv["t"], "pct_neg_vw": rv["pct_neg"],
                     "CAAR_ew": re["mean"], "t_ew": re["t"]})
    tab = pd.DataFrame(rows)

    # By-decade 36-month CAR
    car36 = grid[grid["event_month"] == C.HORIZON_MONTHS][["permno", "car_vw"]]
    car36 = car36.merge(firm[["permno", "offer_year"]], on="permno")
    car36["decade"] = (car36["offer_year"] // 10) * 10
    coh = (car36.groupby("decade")
           .agg(N=("car_vw", "size"), mean_CAR=("car_vw", "mean"),
                median_CAR=("car_vw", "median")).reset_index())

    # CAR vs BHAR comparison (same firms, 36-month horizon)
    cmp = car36.merge(firm[["permno", "bhar_vw"]], on="permno")
    corr = cmp["car_vw"].corr(cmp["bhar_vw"])

    # sanity
    check(abs(tab.loc[tab.horizon_months == 36, "CAAR_vw"].iloc[0]
              - car36["car_vw"].mean()) < 1e-9, "36m CAAR matches by-firm mean")

    # ---- write table ----
    tab.to_csv(C.OUTPUT / "car_table.csv", index=False)
    tf = tab.copy()
    for c in ["CAAR_vw", "pct_neg_vw", "CAAR_ew"]:
        tf[c] = tf[c].map(lambda v: f"{v:.4f}")
    for c in ["t_vw", "t_ew"]:
        tf[c] = tf[c].map(lambda v: f"{v:.2f}")
    md = ["# IPO Cumulative Abnormal Returns (CAR) — Results\n",
          f"Event sample: Ritter IPOs, U.S. common stock {C.SAMPLE_START_YEAR}-"
          f"{C.SAMPLE_END_YEAR}, N = {n_firms:,}. Abnormal return = monthly stock return "
          "minus CRSP market return; CAR sums these over event months (IPO month excluded).\n",
          "## Headline (CAR, additive)",
          f"- **Mean 36-month CAAR vs VW market = {tab.loc[5,'CAAR_vw']:.1%}** "
          f"(cross-sectional t = {tab.loc[5,'t_vw']:.2f}; "
          f"{tab.loc[5,'pct_neg_vw']:.1%} of IPOs have negative 3-year CAR).",
          f"- vs EW market = {tab.loc[5,'CAAR_ew']:.1%} (t = {tab.loc[5,'t_ew']:.2f}).",
          f"- Correlation of firm-level 36-month CAR with BHAR = {corr:.3f}; CAR is less "
          "negative than BHAR because additive cumulation does not compound the losses of "
          "the typical (declining) IPO.\n",
          "## CAAR by horizon\n", tf.to_markdown(index=False),
          "\n## 36-month CAR by decade\n",
          coh.assign(mean_CAR=coh["mean_CAR"].map("{:.1%}".format),
                     median_CAR=coh["median_CAR"].map("{:.1%}".format))
             .to_markdown(index=False)]
    (C.OUTPUT / "car_table.md").write_text("\n".join(md) + "\n")

    # ---- figure ----
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    em = path_vw.index.values
    ax1.plot(em, path_vw["mean"], color="C3", lw=2, label="CAAR vs VW market")
    ax1.fill_between(em, path_vw["lo"], path_vw["hi"], color="C3", alpha=0.18,
                     label="95% CI (cross-sectional)")
    ax1.plot(em, path_ew["mean"], color="C0", lw=1.5, ls="--", label="CAAR vs EW market")
    ax1.axhline(0, color="k", lw=0.8)
    ax1.set_xlabel("Event month since IPO")
    ax1.set_ylabel("Cumulative average abnormal return (CAAR)")
    ax1.set_title("A. CAAR path (fixed horizon, balanced cross-section)")
    ax1.legend(loc="lower left")

    x = np.arange(len(coh))
    ax2.bar(x - 0.2, coh["mean_CAR"], width=0.4, label="mean", color="C3")
    ax2.bar(x + 0.2, coh["median_CAR"], width=0.4, label="median", color="C1")
    ax2.axhline(0, color="k", lw=0.8)
    ax2.set_xticks(x); ax2.set_xticklabels([f"{d}s\n(n={n})"
                     for d, n in zip(coh["decade"], coh["N"])])
    ax2.set_ylabel("36-month CAR vs VW market")
    ax2.set_title("B. 36-month CAR by IPO decade")
    ax2.legend()
    fig.suptitle(f"IPO long-run performance — CAR: mean 36-month CAAR = "
                 f"{tab.loc[5,'CAAR_vw']:.1%} (N={n_firms:,}, "
                 f"{C.SAMPLE_START_YEAR}-{C.SAMPLE_END_YEAR})",
                 fontsize=13, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(C.OUTPUT / "ipo_car_figure.png", dpi=150)

    print("  wrote output/car_table.{csv,md} and output/ipo_car_figure.png")
    print("\n" + tf.to_string(index=False))
    print(f"\n  corr(CAR_36, BHAR_36) = {corr:.3f}")


if __name__ == "__main__":
    main()
