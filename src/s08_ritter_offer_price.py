"""Stage 8: recover TRUE first-day (initial) returns using Ritter's offer prices.

Issues #1/#3 established that neither CRSP monthly nor CRSP daily data contains the
IPO offer price, so the offer->first-close underpricing "pop" is invisible to CRSP.
The missing ingredient is the offer price. Ritter's 1975-1984 firm-level database
("IPO2609") is the only public Ritter file that carries per-firm offer prices, so for
that decade we can finally reconstruct the first-day return and check it.

Two first-day-return measures are built and compared:
  - ritter_fdr   = pr1/op - 1            (Ritter's own: first aftermarket price / offer)
  - true_fdr     = crsp_first_close/op - 1   (Ritter offer price spliced onto OUR CRSP
                                              first-day close -- proves the splice works)
and both are set against the CRSP-only first-day return (s04b `ret_day1`), which lacks
the offer price and so captures almost none of the underpricing.

Coverage is 1975-1984 only (that is all Ritter posts with offer prices); for later
cohorts see stage 9 (Capital IQ).

Input : data/raw/IPO2609.xls, data/interim/dsf.parquet,
        data/processed/firm_bhar_daily.parquet
Output: output/offer_price_table.csv, output/offer_price_table.md,
        output/ipo_offer_price_figure.png
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from . import config as C
from .utils import check


def load_ipo2609() -> pd.DataFrame:
    """Ritter's 1975-84 firm-level file with per-firm offer prices (scaled integers)."""
    d = pd.read_excel(C.RITTER_IPO2609_FILE, sheet_name=C.RITTER_IPO2609_SHEET)
    d = d.rename(columns={"op": "op_raw", "pr1": "pr1_raw", "perm": "permno"})
    d["offer_price"] = pd.to_numeric(d["op_raw"], errors="coerce") / C.IPO2609_OP_SCALE
    d["pr1_usd"] = pd.to_numeric(d["pr1_raw"], errors="coerce") / C.IPO2609_PR1_SCALE
    d["permno"] = pd.to_numeric(d["permno"], errors="coerce")
    # 999 = sentinel for "not CRSP-listed" / missing; require sane prices too
    ok = (d["permno"] != 999) & (d["op_raw"] != 999) & (d["offer_price"] > 0) & (d["pr1_usd"] > 0)
    d = d[ok].copy()
    d["ritter_fdr"] = d["pr1_usd"] / d["offer_price"] - 1
    return d[["permno", "offer_price", "pr1_usd", "ritter_fdr"]]


def crsp_first_close() -> pd.Series:
    """First observed daily closing price per permno (CRSP |prc| on the first trade day)."""
    dsf = pd.read_parquet(C.DATA_INTERIM / "dsf.parquet")[["permno", "date", "prc"]]
    dsf = dsf.dropna(subset=["prc"]).sort_values(["permno", "date"])
    return dsf.groupby("permno")["prc"].first().abs().rename("crsp_first_close")


def main():
    print("STAGE 8: recover true first-day returns via Ritter offer prices (1975-84)")
    rit = load_ipo2609()
    fc = crsp_first_close()
    fd = pd.read_parquet(C.DATA_PROCESSED / "firm_bhar_daily.parquet")[
        ["permno", "name", "offer_year", "ret_day1"]]

    m = rit.merge(fc, on="permno", how="inner").merge(fd, on="permno", how="inner")
    m["true_fdr"] = m["crsp_first_close"] / m["offer_price"] - 1
    n = len(m)
    print(f"  merged IPO2609 offer prices to our CRSP sample: {n} firms "
          f"({int(m['offer_year'].between(1975, 1984).sum())} in 1975-84)")
    check(n > 800, "merged a substantial 1975-84 firm-level sample")

    # splice validity: Ritter's first aftermarket price vs our CRSP first-day close
    price_corr = m[["pr1_usd", "crsp_first_close"]].corr().iloc[0, 1]
    ratio_med = (m["crsp_first_close"] / m["pr1_usd"]).median()
    check(price_corr > 0.95, "Ritter pr1 ~ CRSP first close (splice is valid)")

    def stats(x):
        x = x.dropna()
        return dict(mean=x.mean(), median=x.median(), pct_pos=(x > 0).mean(), n=len(x))

    s_rit = stats(m["ritter_fdr"])
    s_true = stats(m["true_fdr"])
    s_crsp = stats(m["ret_day1"])
    corr_rt = m[["ritter_fdr", "true_fdr"]].corr().iloc[0, 1]
    corr_rc = m[["ritter_fdr", "ret_day1"]].corr().iloc[0, 1]

    print(f"  splice check: corr(pr1, CRSP first close) = {price_corr:.3f}, "
          f"median ratio = {ratio_med:.3f}")
    print(f"  first-day return: Ritter {s_rit['mean']:.1%} | "
          f"true(splice) {s_true['mean']:.1%} | CRSP-only {s_crsp['mean']:.1%}")
    print(f"  corr(ritter, true)={corr_rt:.3f}  corr(ritter, CRSP-only)={corr_rc:.3f}")

    # ---- table ----
    tab = pd.DataFrame([
        {"measure": "Ritter first-day (pr1/op-1)", **s_rit},
        {"measure": "True first-day (CRSP close / Ritter offer)", **s_true},
        {"measure": "CRSP-only first-day (s04b ret_day1)", **s_crsp},
    ])
    tab.to_csv(C.OUTPUT / "offer_price_table.csv", index=False)

    tf = tab.copy()
    for c in ["mean", "median", "pct_pos"]:
        tf[c] = tf[c].map(lambda v: f"{v:.1%}")
    md = [
        "# Recovering true IPO first-day returns with Ritter's offer prices (1975-84)\n",
        "_Wires in Ritter's `IPO2609.xls`, the only public Ritter file with per-firm offer "
        "prices. The offer price is the one ingredient CRSP lacks (issues #1/#3); with it, "
        "the first-day underpricing is recoverable for the 1975-84 cohort._\n",
        f"- **Merged {n:,} firms** (offer price + CRSP first-day close + our daily sample).",
        f"- **The splice is valid:** Ritter's first aftermarket price `pr1` matches our CRSP "
        f"first-day close almost exactly (corr **{price_corr:.3f}**, median ratio "
        f"{ratio_med:.3f}). So Ritter's offer price can be attached directly to the CRSP "
        "close we already pull.",
        f"- **The offer price was the missing ingredient.** Splicing it on recovers a "
        f"first-day return of **{s_true['mean']:.1%}** (median {s_true['median']:.1%}), "
        f"matching Ritter's own **{s_rit['mean']:.1%}** (corr {corr_rt:.2f}) — versus the "
        f"CRSP-only measure's **{s_crsp['mean']:.1%}**, which sees almost none of the pop "
        f"(corr with Ritter just {corr_rc:.2f}). The underpricing lives in the offer->open "
        "move, outside CRSP.\n",
        tf.to_markdown(index=False),
        "\n**Scope.** 1975-1984 only — the single decade Ritter posts with offer prices. "
        "For later cohorts, stage 9 uses Capital IQ. There is no public Ritter offer-price "
        "file for 1985+ (that is his proprietary, SDC-derived database).\n",
        "![offer-price first-day returns](ipo_offer_price_figure.png)\n",
    ]
    (C.OUTPUT / "offer_price_table.md").write_text("\n".join(md) + "\n")
    print("  wrote output/offer_price_table.{csv,md}")

    # ---- figure ----
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    # left: scatter Ritter vs spliced true first-day return
    lim = 1.5
    ax1.scatter(m["ritter_fdr"].clip(-1, lim), m["true_fdr"].clip(-1, lim),
                s=10, alpha=0.3, color="C0")
    ax1.plot([-1, lim], [-1, lim], color="C3", lw=1, ls="--", label="45°")
    ax1.set_xlim(-1, lim); ax1.set_ylim(-1, lim)
    ax1.set_xlabel("Ritter first-day return (pr1/op − 1)")
    ax1.set_ylabel("True first-day return\n(CRSP close / Ritter offer − 1)")
    ax1.set_title(f"Offer price spliced onto CRSP close (corr {corr_rt:.2f})")
    ax1.legend(frameon=False)
    # right: mean first-day return by measure
    labels = ["Ritter\n(pr1/op)", "True\n(splice)", "CRSP-only\n(ret_day1)"]
    vals = [s_rit["mean"] * 100, s_true["mean"] * 100, s_crsp["mean"] * 100]
    bars = ax2.bar(labels, vals, color=["C0", "C2", "C3"])
    ax2.axhline(0, color="0.5", lw=0.8)
    ax2.set_ylabel("mean first-day return (%)")
    ax2.set_title("CRSP alone misses the underpricing;\nRitter's offer price recovers it")
    for b, v in zip(bars, vals):
        ax2.text(b.get_x() + b.get_width() / 2, v + 0.2, f"{v:.1f}%",
                 ha="center", va="bottom", fontsize=10, fontweight="bold")
    fig.suptitle("True first-day returns via Ritter offer prices, 1975-84 (issue follow-up)",
                 fontsize=13)
    fig.tight_layout()
    fig.savefig(C.OUTPUT / "ipo_offer_price_figure.png", dpi=130)
    print("  wrote output/ipo_offer_price_figure.png")


if __name__ == "__main__":
    main()
