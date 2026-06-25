"""Stage 5: inference, results table, and figure.

Input : data/processed/firm_bhar.parquet, data/processed/eventtime_car.parquet
Output: output/results_table.csv, output/results_table.md, output/ipo_bhar_figure.png
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from . import config as C
from .utils import check


def skew_adj_t(x):
    """Lyon-Barber-Tsai (1999) skewness-adjusted t-statistic."""
    x = np.asarray(x, float)
    n = len(x)
    mu = x.mean(); sd = x.std(ddof=1)
    S = mu / sd
    g = (np.mean((x - mu) ** 3)) / sd ** 3  # skewness coefficient
    return np.sqrt(n) * (S + (g / 3) * S ** 2 + g / (6 * n))


def boot_ci(x, B=2000, seed=12345):
    rng = np.random.default_rng(seed)
    x = np.asarray(x, float)
    idx = rng.integers(0, len(x), size=(B, len(x)))
    means = x[idx].mean(axis=1)
    return np.percentile(means, [2.5, 97.5])


def summarize(x, label):
    x = np.asarray(x, float)
    n = len(x)
    mu = x.mean()
    t = mu / (x.std(ddof=1) / np.sqrt(n))
    lo, hi = boot_ci(x)
    return {"sample": label, "N": n, "mean_BHAR": mu, "median_BHAR": np.median(x),
            "t_conv": t, "t_skewadj": skew_adj_t(x),
            "boot_lo": lo, "boot_hi": hi, "pct_neg": np.mean(x < 0)}


def main():
    print("STAGE 5: inference, table, figure")
    f = pd.read_parquet(C.DATA_PROCESSED / "firm_bhar.parquet")
    path = pd.read_parquet(C.DATA_PROCESSED / "eventtime_car.parquet")

    # winsorize the primary BHAR at 1/99 for a robustness row
    lo, hi = f["bhar_vw"].quantile([0.01, 0.99])
    f["bhar_vw_w"] = f["bhar_vw"].clip(lo, hi)

    rows = []
    rows.append(summarize(f["bhar_vw"], "BHAR vs VW market (PRIMARY, fixed 36m)"))
    rows.append(summarize(f["bhar_vw_w"], "  └ winsorized 1/99%"))
    rows.append(summarize(f["bhar_ew"], "BHAR vs EW market (robustness)"))
    rows.append(summarize(f["bhar_vw_realized"], "BHAR vs VW, realized horizon (robustness)"))
    rows.append(summarize(f["car_vw"], "CAR vs VW market (sum of monthly AR)"))
    rows.append(summarize(f.loc[f["reached_36"], "bhar_vw"],
                          "BHAR vs VW, survivors to 36m only"))
    rows.append(summarize(f.loc[f["VC"] == 1, "bhar_vw"], "BHAR vs VW, VC-backed"))
    rows.append(summarize(f.loc[f["VC"] != 1, "bhar_vw"], "BHAR vs VW, non-VC"))

    tab = pd.DataFrame(rows)

    # Wealth relative for the primary sample (Ritter's preferred summary)
    wr = (1 + f["bhr_firm"].mean()) / (1 + f["bhr_vw"].mean())
    mean_bhr_firm = f["bhr_firm"].mean()
    mean_bhr_mkt = f["bhr_vw"].mean()

    # decade cohort breakdown of the primary measure
    f["decade"] = (f["offer_year"] // 10) * 10
    coh = (f.groupby("decade")
           .agg(N=("bhar_vw", "size"), mean_BHAR=("bhar_vw", "mean"),
                median_BHAR=("bhar_vw", "median"))
           .reset_index())

    # ---- sanity ----
    check(abs(tab.loc[0, "mean_BHAR"] - f["bhar_vw"].mean()) < 1e-9, "table mean matches data")
    check(tab.loc[0, "N"] == len(f), "primary N equals firm count")

    # ---- write table ----
    tab_fmt = tab.copy()
    for c in ["mean_BHAR", "median_BHAR", "boot_lo", "boot_hi", "pct_neg"]:
        tab_fmt[c] = tab_fmt[c].map(lambda v: f"{v:.4f}")
    for c in ["t_conv", "t_skewadj"]:
        tab_fmt[c] = tab_fmt[c].map(lambda v: f"{v:.2f}")
    tab.to_csv(C.OUTPUT / "results_table.csv", index=False)

    md = ["# IPO 3-Year Abnormal Returns — Results\n",
          f"Event sample: Jay Ritter IPO-age, U.S. common-stock IPOs "
          f"{C.SAMPLE_START_YEAR}-{C.SAMPLE_END_YEAR}. N = {len(f):,} IPOs.\n",
          "Horizon: event months 1-36 (IPO month excluded). Benchmark: CRSP "
          "value-weighted market. Delisting returns incorporated.\n",
          "## Headline",
          f"- **Mean 3-year BHAR vs VW market = {tab.loc[0,'mean_BHAR']:.1%}** "
          f"(skewness-adj t = {tab.loc[0,'t_skewadj']:.2f}; "
          f"bootstrap 95% CI [{tab.loc[0,'boot_lo']:.1%}, {tab.loc[0,'boot_hi']:.1%}]).",
          f"- Median 3-year BHAR = {tab.loc[0,'median_BHAR']:.1%}; "
          f"{tab.loc[0,'pct_neg']:.1%} of IPOs underperform the market.",
          f"- Mean 3-year buy-and-hold: IPOs {mean_bhr_firm:.1%} vs market "
          f"{mean_bhr_mkt:.1%} → **wealth relative = {wr:.3f}**.\n",
          "## Results table\n",
          tab_fmt.to_markdown(index=False), "\n## By decade (primary BHAR vs VW)\n",
          coh.assign(mean_BHAR=coh["mean_BHAR"].map("{:.1%}".format),
                     median_BHAR=coh["median_BHAR"].map("{:.1%}".format))
             .to_markdown(index=False)]
    (C.OUTPUT / "results_table.md").write_text("\n".join(md) + "\n")

    # ---- figure ----
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    # Panel A: event-time cumulative average abnormal return
    ax1.plot(path["event_month"], path["mean_car"], color="C3", lw=2,
             label="vs VW market")
    ax1.plot(path["event_month"], path["mean_car_ew"], color="C0", lw=1.5, ls="--",
             label="vs EW market")
    ax1.axhline(0, color="k", lw=0.8)
    ax1.set_xlabel("Event month since IPO")
    ax1.set_ylabel("Cumulative average abnormal return")
    ax1.set_title("A. Average abnormal return path after IPO")
    ax1.legend(loc="lower left")
    axn = ax1.twinx()
    axn.plot(path["event_month"], path["n_firms"], color="grey", lw=0.8, alpha=0.5)
    axn.set_ylabel("# firms with data (grey)", color="grey")

    # Panel B: mean & median BHAR by decade cohort
    x = np.arange(len(coh))
    ax2.bar(x - 0.2, coh["mean_BHAR"], width=0.4, label="mean", color="C3")
    ax2.bar(x + 0.2, coh["median_BHAR"], width=0.4, label="median", color="C1")
    ax2.axhline(0, color="k", lw=0.8)
    ax2.set_xticks(x); ax2.set_xticklabels([f"{d}s\n(n={n})"
                     for d, n in zip(coh["decade"], coh["N"])])
    ax2.set_ylabel("3-year BHAR vs VW market")
    ax2.set_title("B. 3-year BHAR by IPO decade")
    ax2.legend()
    fig.suptitle(f"IPO long-run performance: mean 3-year BHAR = {tab.loc[0,'mean_BHAR']:.1%} "
                 f"(N={len(f):,}, {C.SAMPLE_START_YEAR}-{C.SAMPLE_END_YEAR})",
                 fontsize=13, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(C.OUTPUT / "ipo_bhar_figure.png", dpi=150)
    print("  wrote output/results_table.{csv,md} and output/ipo_bhar_figure.png")
    print("\n" + tab_fmt.to_string(index=False))
    print(f"\n  wealth relative = {wr:.3f}  (IPO BHR {mean_bhr_firm:.1%} vs mkt {mean_bhr_mkt:.1%})")


if __name__ == "__main__":
    main()
