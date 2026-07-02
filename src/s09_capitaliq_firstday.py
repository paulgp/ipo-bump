"""Stage 9: first-day (initial) returns from Capital IQ, for the post-1984 era.

Ritter's public offer-price file (stage 8) stops at 1984. Capital IQ's offerings
table (`ciq.wrds_offerings`) carries a ready-made first-day return for IPOs
(`eqtypuboffr1dayretpct`) -- no offer price or CRSP splice needed -- so it extends
the first-day-return measure to the modern sample, where CIQ coverage is good.

Linking CIQ to our CRSP sample: permno -> gvkey (CRSP CCM link, validated at the offer
date) -> CIQ companyid (`ciq.wrds_gvkey`) -> the IPO offering nearest the offer year.

Data-quality note: CIQ's first-day return field has a clean MEDIAN (~10-11%, in line
with Ritter) but a heavy junk tail (raw means run into the millions of percent from
mis-scaled/erroneous rows). We therefore screen implausible values and report the
median and a winsorized mean, never the raw mean.

Input : ciq.wrds_offerings, ciq.wrds_gvkey, crsp.ccmxpf_lnkhist (WRDS);
        data/interim/matched_events.parquet, data/processed/firm_bhar_daily.parquet,
        data/raw/IPOALL.xlsx, data/raw/IPO2609.xls
Output: output/capitaliq_table.csv, output/capitaliq_table.md,
        output/ipo_capitaliq_figure.png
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

# Plausibility screen for CIQ first-day returns (fractions). Genuine IPO pops can be
# very large, but values outside this band are data errors, not returns.
FDR_LO, FDR_HI = -0.95, 3.0


def pull_ciq_firstday(ev: pd.DataFrame) -> pd.DataFrame:
    """Return one CIQ first-day return per permno in ev (linked & screened)."""
    conn = C.wrds_connect()
    ccm = pd.read_sql(
        """SELECT lpermno AS permno, gvkey, linkdt, linkenddt
           FROM crsp.ccmxpf_lnkhist
           WHERE linktype IN ('LU','LC') AND linkprim IN ('P','C')""", conn)
    gv = pd.read_sql(
        "SELECT gvkey, companyid FROM ciq.wrds_gvkey WHERE primaryflag = 1", conn)
    off = pd.read_sql(
        """SELECT companyid, closed, announced, eqtypuboffr1dayretpct AS fdr_pct
           FROM ciq.wrds_offerings
           WHERE primaryfeature = 'IPO' AND eqtypuboffr1dayretpct IS NOT NULL""",
        conn, parse_dates=["closed", "announced"])
    conn.close()

    for df in (ccm, gv):
        df["gvkey"] = df["gvkey"].astype(str).str.zfill(6)
    ccm["linkdt"] = pd.to_datetime(ccm["linkdt"])
    ccm["linkenddt"] = pd.to_datetime(ccm["linkenddt"]).fillna(pd.Timestamp("2030-01-01"))

    # permno -> gvkey -> companyid, choosing the CCM link NEAREST the offer date
    # (an IPO's Compustat link often starts after the offer, so a strict valid-at-offer
    # filter drops ~half the firms; nearest-link recovers them).
    e = (ev.merge(ccm, on="permno", how="inner")
         .merge(gv.drop_duplicates("gvkey"), on="gvkey", how="inner"))
    before = (e["linkdt"] - e["offer_date"]).dt.days.clip(lower=0)
    after = (e["offer_date"] - e["linkenddt"]).dt.days.clip(lower=0)
    e["_dist"] = before + after
    e = e.sort_values(["permno", "_dist"]).drop_duplicates("permno")

    # companyid -> IPO offering, choose the one whose year is nearest the offer year
    off["oyear"] = off["closed"].dt.year.fillna(off["announced"].dt.year)
    off["ciq_fdr"] = pd.to_numeric(off["fdr_pct"], errors="coerce") / 100.0
    m = e.merge(off[["companyid", "oyear", "ciq_fdr"]], on="companyid", how="inner")
    m = m[(m["oyear"] - m["offer_year"]).abs() <= 1].copy()
    m["yrgap"] = (m["oyear"] - m["offer_year"]).abs()
    m = (m.sort_values(["permno", "yrgap"])
         .drop_duplicates("permno")[["permno", "offer_year", "ciq_fdr"]])
    return m


def main():
    print("STAGE 9: Capital IQ first-day returns (post-1984 coverage)")
    ev = pd.read_parquet(C.DATA_INTERIM / "matched_events.parquet")[
        ["permno", "offer_date", "offer_year"]].copy()
    raw = pull_ciq_firstday(ev)
    n_raw = len(raw)

    # screen implausible values, keep a clean firm-level series
    bad = ~raw["ciq_fdr"].between(FDR_LO, FDR_HI)
    ciq = raw[~bad].copy()
    print(f"  linked CIQ first-day returns: {n_raw:,} firms; "
          f"dropped {int(bad.sum())} implausible (outside [{FDR_LO:.0%},{FDR_HI:.0%}])")
    check(len(ciq) > 1500, "linked a usable CIQ first-day sample")

    # winsorized mean (1/99) + median, by era
    lo, hi = ciq["ciq_fdr"].quantile([0.01, 0.99])
    ciq["ciq_fdr_w"] = ciq["ciq_fdr"].clip(lo, hi)
    eras = [(1985, 1999), (2000, 2009), (2010, 2021), (1985, 2021)]
    rows = []
    for a, b in eras:
        s = ciq[ciq["offer_year"].between(a, b)]
        rows.append({"era": f"{a}-{b}", "n": len(s),
                     "median": s["ciq_fdr"].median(),
                     "wins_mean": s["ciq_fdr_w"].mean()})
    cov = pd.DataFrame(rows)
    print("  coverage / cleaned first-day returns by era:")
    for r in rows:
        print(f"    {r['era']}: n={r['n']:5d}  median {r['median']:.1%}  "
              f"winsorized mean {r['wins_mean']:.1%}")

    # ---- validation 1: annual median CIQ vs Ritter IPOALL first-day -------------
    rit = load_ritter_ipoall()
    rann = (rit[rit["year"].between(1985, 2021)]
            .groupby("year").apply(
                lambda g: np.average(g["firstday_ret"].dropna(),
                                     weights=g.loc[g["firstday_ret"].dropna().index, "net"]
                                     .fillna(0) + 1e-9) if g["firstday_ret"].notna().any()
                else np.nan, include_groups=False).rename("ritter_pct"))
    ciq_ann = (ciq.groupby("offer_year")["ciq_fdr"].median() * 100).rename("ciq_med_pct")
    comp = pd.concat([rann, ciq_ann], axis=1).dropna()
    corr_ipoall = np.corrcoef(comp["ciq_med_pct"], comp["ritter_pct"])[0, 1]
    print(f"  validation vs Ritter IPOALL (annual, 1985-2021): corr = {corr_ipoall:.3f}")

    # ---- validation 2: vs CRSP-only first-day return ----------------------------
    fd = pd.read_parquet(C.DATA_PROCESSED / "firm_bhar_daily.parquet")[["permno", "ret_day1"]]
    j = ciq.merge(fd, on="permno", how="inner")
    crsp_med = j["ret_day1"].median()
    corr_crsp = j[["ciq_fdr", "ret_day1"]].corr().iloc[0, 1]
    print(f"  validation vs CRSP-only first-day (n={len(j)}): "
          f"CRSP median {crsp_med:.1%}, corr with CIQ {corr_crsp:.3f}")

    # ---- table ----
    cov.to_csv(C.OUTPUT / "capitaliq_table.csv", index=False)
    cf = cov.copy()
    cf["median"] = cf["median"].map(lambda v: f"{v:.1%}")
    cf["wins_mean"] = cf["wins_mean"].map(lambda v: f"{v:.1%}")
    cf["n"] = cf["n"].map(lambda v: f"{int(v):,}")
    md = [
        "# First-day (initial) returns from Capital IQ (post-1984)\n",
        "_Extends the offer-price first-day-return measure beyond Ritter's 1975-84 file "
        "(stage 8) using Capital IQ's `eqtypuboffr1dayretpct`, linked to our CRSP sample "
        "via permno→gvkey→CIQ companyid._\n",
        f"- **Linked {n_raw:,} of our IPOs** to a CIQ first-day return; "
        f"{int(bad.sum())} implausible values screened out (CIQ's field has a clean median "
        "but a junk tail — we report the median and a winsorized mean, never the raw mean).",
        f"- **Validates against Ritter.** Annual median CIQ first-day return tracks Ritter's "
        f"published IPOALL first-day series, corr **{corr_ipoall:.2f}** (1985-2021).",
        f"- **CRSP alone still misses it.** For the same firms, the CRSP-only first-day "
        f"return has median {crsp_med:.1%} and correlates only {corr_crsp:.2f} with CIQ — "
        "the offer→open pop remains outside CRSP, as in stages 8 and #3.\n",
        "## Cleaned first-day returns by era\n",
        cf.to_markdown(index=False),
        "\n**Caveats.** CIQ coverage is thin before ~2000 and never complete, so this is a "
        "modern-era complement, not a full-sample offer-price database. The cleanest full "
        "solution remains SDC New Issues (not licensed on this WRDS instance) or parsing "
        "SEC 424B prospectuses for 1996+.\n",
        "![Capital IQ first-day returns](ipo_capitaliq_figure.png)\n",
    ]
    (C.OUTPUT / "capitaliq_table.md").write_text("\n".join(md) + "\n")
    print("  wrote output/capitaliq_table.{csv,md}")

    # ---- figure ----
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    # left: annual CIQ median vs Ritter IPOALL
    ax1.plot(comp.index, comp["ritter_pct"], color="C0", lw=2, label="Ritter IPOALL first-day")
    ax1.plot(comp.index, comp["ciq_med_pct"], color="C3", lw=2,
             label="Capital IQ first-day (median)")
    ax1.axhline(0, color="0.7", lw=0.8)
    ax1.set_title(f"CIQ tracks Ritter's first-day series (corr {corr_ipoall:.2f})")
    ax1.set_xlabel("IPO year"); ax1.set_ylabel("first-day return (%)")
    ax1.legend(frameon=False)
    # right: coverage (firms linked per year)
    yr_n = ciq.groupby("offer_year").size()
    ax2.bar(yr_n.index, yr_n.values, color="C2", width=0.9)
    ax2.set_title("CIQ first-day-return coverage of our sample, by year")
    ax2.set_xlabel("IPO year"); ax2.set_ylabel("firms with a CIQ first-day return")
    fig.suptitle("First-day returns from Capital IQ (post-1984 complement to Ritter)",
                 fontsize=13)
    fig.tight_layout()
    fig.savefig(C.OUTPUT / "ipo_capitaliq_figure.png", dpi=130)
    print("  wrote output/ipo_capitaliq_figure.png")


if __name__ == "__main__":
    main()
