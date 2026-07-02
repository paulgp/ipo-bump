"""Stage 11: unify the offer-price first-day returns into one per-IPO series.

Stages 8-10 each recover a true (offer-price-based) first-day return from a different
source. This stage stitches them into a single firm-level table for downstream use,
choosing the best source per IPO by this priority:

  1. ritter_ipo2609  -- Ritter's hand-collected 1975-84 prospectus offer prices (gold
                        standard for that decade; from his 1991 JF database)
  2. sec_424b        -- offer price parsed from the SEC 424B prospectus (1996+)
  3. capital_iq      -- Capital IQ's reported first-day return (fills gaps / overlaps)

The output keeps the offer-price-based first-day return separate from the CRSP-only
first-day return (s04b `ret_day1`, which misses the offer->open pop) so downstream code
can see both and the provenance of each value.

Input : data/processed/firm_bhar_daily.parquet, data/processed/edgar_offer_prices.parquet,
        data/raw/IPO2609.xls, data/interim/dsf.parquet, data/interim/matched_events.parquet,
        data/raw/IPOALL.xlsx, WRDS (for the Capital IQ pull)
Output: data/processed/firstday_returns.parquet (one row per analysis-sample IPO),
        output/unified_firstday_table.csv, output/unified_firstday_table.md,
        output/ipo_firstday_unified_figure.png
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from . import config as C
from .utils import check
from .s07_validate_ritter import load_ritter_ipoall
from .s08_ritter_offer_price import load_ipo2609, crsp_first_close
from .s09_capitaliq_firstday import pull_ciq_firstday, FDR_LO, FDR_HI

SOURCES = ["ritter_ipo2609", "sec_424b", "capital_iq"]
PRIO = {s: i + 1 for i, s in enumerate(SOURCES)}


def main():
    print("STAGE 11: unify offer-price first-day returns (stages 8-10)")
    base = pd.read_parquet(C.DATA_PROCESSED / "firm_bhar_daily.parquet")[
        ["permno", "name", "offer_year", "VC", "ret_day1"]].copy()
    ev = pd.read_parquet(C.DATA_INTERIM / "matched_events.parquet")[
        ["permno", "offer_date", "offer_year"]]

    # ---- source 1: Ritter IPO2609 (1975-84) ------------------------------------
    rit = load_ipo2609().merge(crsp_first_close(), on="permno", how="inner")
    rit["fdr"] = rit["crsp_first_close"] / rit["offer_price"] - 1
    s_rit = rit[["permno", "offer_price", "fdr"]].assign(source="ritter_ipo2609")

    # ---- source 2: SEC 424B (1996+) --------------------------------------------
    ed = pd.read_parquet(C.DATA_PROCESSED / "edgar_offer_prices.parquet")
    ed = ed[ed["kept"]].rename(columns={"edgar_fdr": "fdr"})
    s_ed = ed[["permno", "offer_price", "fdr"]].assign(source="sec_424b")

    # ---- source 3: Capital IQ (fallback) ---------------------------------------
    ciq = pull_ciq_firstday(ev)
    ciq = ciq[ciq["ciq_fdr"].between(FDR_LO, FDR_HI)].rename(columns={"ciq_fdr": "fdr"})
    s_ciq = ciq[["permno", "fdr"]].assign(offer_price=np.nan, source="capital_iq")

    allsrc = pd.concat([s_rit, s_ed, s_ciq], ignore_index=True)
    allsrc = allsrc[allsrc["permno"].isin(set(base["permno"]))].copy()
    allsrc["prio"] = allsrc["source"].map(PRIO)

    # ---- cross-source consistency where two sources cover the same firm --------
    wide = allsrc.pivot_table(index="permno", columns="source", values="fdr", aggfunc="first")
    def overlap_corr(a, b):
        if a in wide and b in wide:
            o = wide[[a, b]].dropna()
            return (len(o), o.iloc[:, 0].corr(o.iloc[:, 1]) if len(o) > 10 else np.nan)
        return (0, np.nan)
    n_ec, corr_ec = overlap_corr("sec_424b", "capital_iq")
    n_rc, corr_rc = overlap_corr("ritter_ipo2609", "capital_iq")
    print(f"  cross-source overlap: SEC424B vs CIQ n={n_ec} corr={corr_ec:.3f}; "
          f"Ritter vs CIQ n={n_rc} corr={corr_rc:.3f}")

    # ---- choose best source per IPO --------------------------------------------
    best = (allsrc.sort_values(["permno", "prio"])
            .drop_duplicates("permno", keep="first")[["permno", "fdr", "offer_price", "source"]])
    uni = base.merge(best, on="permno", how="left").rename(
        columns={"fdr": "first_day_ret", "ret_day1": "crsp_only_day1"})
    uni["has_offer_price_fdr"] = uni["first_day_ret"].notna()
    uni.to_parquet(C.DATA_PROCESSED / "firstday_returns.parquet")

    n_base = len(uni)
    n_cov = int(uni["has_offer_price_fdr"].sum())
    print(f"  unified: {n_cov:,}/{n_base:,} analysis IPOs have an offer-price first-day "
          f"return ({n_cov/n_base:.0%})")
    check(n_cov > 2500, "unified offer-price coverage is substantial")

    # ---- coverage by source and era --------------------------------------------
    by_src = uni.loc[uni["has_offer_price_fdr"], "source"].value_counts().reindex(
        SOURCES).fillna(0).astype(int)
    eras = [(1975, 1984), (1985, 1995), (1996, 2009), (2010, 2021), (1975, 2021)]
    rows = []
    for a, b in eras:
        m = uni[uni["offer_year"].between(a, b)]
        cov = m["has_offer_price_fdr"]
        rows.append({"era": f"{a}-{b}", "n_ipos": len(m), "n_covered": int(cov.sum()),
                     "coverage": cov.mean() if len(m) else np.nan,
                     "median_fdr": m.loc[cov, "first_day_ret"].median(),
                     "mean_fdr": m.loc[cov, "first_day_ret"].mean()})
    cov_tab = pd.DataFrame(rows)

    # ---- validation: annual mean unified vs Ritter IPOALL ----------------------
    rit_all = load_ritter_ipoall()
    rann = (rit_all[rit_all["year"].between(1975, 2021)]
            .groupby("year").apply(
                lambda g: np.average(g["firstday_ret"].dropna(),
                                     weights=g.loc[g["firstday_ret"].dropna().index, "net"]
                                     .fillna(0) + 1e-9) if g["firstday_ret"].notna().any()
                else np.nan, include_groups=False).rename("ritter_pct"))
    uann = (uni[uni["has_offer_price_fdr"]].groupby("offer_year")["first_day_ret"]
            .mean().mul(100).rename("unified_pct"))
    comp = pd.concat([rann, uann], axis=1).dropna()
    corr_all = np.corrcoef(comp["unified_pct"], comp["ritter_pct"])[0, 1]
    print(f"  validation: unified annual mean vs Ritter IPOALL corr = {corr_all:.3f}")

    # ---- write table -----------------------------------------------------------
    cov_tab.to_csv(C.OUTPUT / "unified_firstday_table.csv", index=False)
    cf = cov_tab.copy()
    cf["coverage"] = cf["coverage"].map(lambda v: "" if pd.isna(v) else f"{v:.0%}")
    for c in ["median_fdr", "mean_fdr"]:
        cf[c] = cf[c].map(lambda v: "" if pd.isna(v) else f"{v:.1%}")
    for c in ["n_ipos", "n_covered"]:
        cf[c] = cf[c].map(lambda v: f"{int(v):,}")
    md = [
        "# Unified IPO first-day (initial) return series\n",
        "_Stitches the offer-price first-day returns from stages 8-10 into one per-IPO "
        "series, choosing the best source per firm: Ritter IPO2609 (1975-84) > SEC 424B "
        "(1996+) > Capital IQ (fallback). The offer-price-based return is kept separate from "
        "the CRSP-only first-day return so downstream code sees both plus the provenance._\n",
        f"- **{n_cov:,} of {n_base:,}** analysis-sample IPOs ({n_cov/n_base:.0%}) get a true "
        "offer-price-based first-day return.",
        "- Source mix: "
        + ", ".join(f"{s} {by_src[s]:,}" for s in SOURCES) + ".",
        f"- **Cross-source agreement** where two sources overlap: SEC 424B vs Capital IQ "
        f"corr {corr_ec:.2f} (n={n_ec})"
        + (f"; Ritter vs Capital IQ corr {corr_rc:.2f} (n={n_rc})." if n_rc > 10 else "."),
        f"- **Validates against Ritter:** the unified annual mean first-day return tracks "
        f"Ritter's published IPOALL series with corr **{corr_all:.2f}**.",
        f"- **Gap:** 1985-1995 stays sparse (before EDGAR e-filing, after Ritter's file); "
        "only Capital IQ reaches into it.",
        "- **Note on the median:** our sample keeps SPACs (they pass the shrcd 10/11 + $5 "
        "screen), and SPACs IPO at ~$10 and trade flat, so ~0% first-day returns pull the "
        "post-2010 median down. Ritter's published first-day series excludes SPACs, so "
        "expect our median to sit below his in the SPAC-heavy years (the mean and the "
        "annual co-movement are unaffected).\n",
        "## Coverage & first-day returns by era\n",
        cf.to_markdown(index=False),
        "\n**Downstream:** `data/processed/firstday_returns.parquet` has one row per "
        "analysis IPO with `first_day_ret` (offer-price-based, may be NaN), `source`, "
        "`offer_price`, and `crsp_only_day1` (the CRSP-only first-day return for every firm).\n",
        "![unified first-day returns](ipo_firstday_unified_figure.png)\n",
    ]
    (C.OUTPUT / "unified_firstday_table.md").write_text("\n".join(md) + "\n")
    print("  wrote output/unified_firstday_table.{csv,md}")

    # ---- figure ----------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    # left: coverage by year, stacked by source
    cby = (uni[uni["has_offer_price_fdr"]]
           .pivot_table(index="offer_year", columns="source", values="permno",
                        aggfunc="count").reindex(columns=SOURCES).fillna(0))
    colors = {"ritter_ipo2609": "C0", "sec_424b": "C2", "capital_iq": "C1"}
    bottom = np.zeros(len(cby))
    for s in SOURCES:
        ax1.bar(cby.index, cby[s], bottom=bottom, color=colors[s], label=s, width=0.9)
        bottom += cby[s].values
    ax1.set_title("Offer-price first-day returns by year, by source")
    ax1.set_xlabel("IPO year"); ax1.set_ylabel("firms covered")
    ax1.legend(frameon=False, fontsize=8)
    # right: unified annual mean vs Ritter IPOALL
    ax2.plot(comp.index, comp["ritter_pct"], color="C0", lw=2, label="Ritter IPOALL first-day")
    ax2.plot(comp.index, comp["unified_pct"], color="C3", lw=2, label="Unified (offer-price)")
    ax2.axhline(0, color="0.7", lw=0.8)
    ax2.set_title(f"Unified first-day return tracks Ritter (corr {corr_all:.2f})")
    ax2.set_xlabel("IPO year"); ax2.set_ylabel("mean first-day return (%)")
    ax2.legend(frameon=False)
    fig.suptitle("Unified IPO first-day return series (stages 8-10 combined)", fontsize=13)
    fig.tight_layout()
    fig.savefig(C.OUTPUT / "ipo_firstday_unified_figure.png", dpi=130)
    print("  wrote output/ipo_firstday_unified_figure.png")


if __name__ == "__main__":
    main()
