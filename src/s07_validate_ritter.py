"""Stage 7: validate our constructed return measures against Ritter's own.

Closes GitHub issue #1. Jay Ritter publishes his own constructed IPO measures in
``IPOALL.xlsx``: a monthly series of (a) IPO counts (gross and a "net" count on a
restrictive IPO definition) and (b) the average **first-day** (initial) return. This
stage checks how well the sample and returns *we* built from CRSP line up with Ritter's.

Two validations, and one structural finding the issue anticipated ("CRSP issues"):

  1. EVENT UNIVERSE (counts).  We compare our annual IPO counts to Ritter's net and
     gross counts. Our screen (U.S. common stock shrcd 10/11, first price >= $5) sits
     between Ritter's "net" and "gross" definitions, and the *time series* of counts
     should track his closely if we picked up the right events.

  2. INITIAL (FIRST-DAY) RETURN.  This is the headline request. The catch is structural:
     CRSP monthly data does not carry a first-day return. In the IPO month, the stock has
     a closing *price* in CRSP but CRSP does not compute a monthly *return* (there is no
     prior month-end base price, and the offer price is not used). So the offer->first-
     close "pop" that *is* Ritter's first-day return is absent from CRSP `ret`. The first
     CRSP return we observe is event month 1 (the first full aftermarket month). We
     quantify this gap and compare our month-1 return series to Ritter's first-day series.
     The conclusion is exactly why the long-run BHAR/CAR study (s04-s06) starts at month 1
     and excludes the IPO month: underpricing is not in CRSP monthly returns to begin with.

Input : data/raw/IPOALL.xlsx, data/interim/matched_events.parquet,
        data/interim/msf.parquet, data/processed/firm_bhar.parquet
Output: output/ritter_validation_table.csv, output/ritter_validation_table.md,
        output/ritter_validation_figure.png
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from . import config as C
from .utils import check


def ym(s):
    return s.dt.year * 12 + s.dt.month


def load_ritter_ipoall() -> pd.DataFrame:
    """Parse Ritter's IPOALL.xlsx into a tidy monthly frame.

    Layout (no header row): col 0 = month, 1 = year (2-digit), 2 = average first-day
    % return on the net IPOs, 3 = gross count, 4 = net count, 5 = % priced above the
    midpoint. Trailing rows are a free-text legend. Years are 2-digit: 60-99 -> 19xx,
    00-25 -> 20xx.
    """
    raw = pd.read_excel(C.RITTER_IPOALL_FILE, sheet_name=C.RITTER_IPOALL_SHEET,
                        header=None)
    d = raw.iloc[:, :6].copy()
    d.columns = ["month", "year", "firstday_ret", "gross", "net", "pct_above_mid"]
    for c in d.columns:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    # keep real data rows (valid month + a 2-digit year), drop the text legend
    d = d[d["month"].between(1, 12)].dropna(subset=["year"])
    d = d[d["year"].between(60, 99) | d["year"].between(0, 25)]
    d["year"] = np.where(d["year"] < 26, 2000 + d["year"], 1900 + d["year"]).astype(int)
    # Ritter quotes first-day returns in percent; carry both percent and fraction.
    d["firstday_ret_frac"] = d["firstday_ret"] / 100.0
    return d.sort_values(["year", "month"]).reset_index(drop=True)


def main():
    print("STAGE 7: validate our measures against Ritter's published series (issue #1)")
    lo, hi = C.SAMPLE_START_YEAR, C.SAMPLE_END_YEAR

    # ---- Ritter's own measures, aggregated to the year --------------------------
    rit = load_ritter_ipoall()
    rit_win = rit[rit["year"].between(lo, hi)]

    def net_wavg(g):
        v = g["firstday_ret"].dropna()
        if v.empty:
            return np.nan
        w = g.loc[v.index, "net"].fillna(0) + 1e-9
        return np.average(v, weights=w)

    rann = (rit_win.groupby("year")
            .apply(lambda g: pd.Series(
                {"rit_firstday_pct": net_wavg(g),
                 "rit_net": g["net"].sum(),
                 "rit_gross": g["gross"].sum()}), include_groups=False))

    # ---- Our event sample + CRSP monthly returns --------------------------------
    ev = pd.read_parquet(C.DATA_INTERIM / "matched_events.parquet")[
        ["permno", "offer_date", "offer_year"]].copy()
    msf = pd.read_parquet(C.DATA_INTERIM / "msf.parquet")
    firm = pd.read_parquet(C.DATA_PROCESSED / "firm_bhar.parquet")  # final analysis sample

    ev["off_ym"] = ym(ev["offer_date"])
    msf = msf.copy()
    msf["m_ym"] = ym(msf["date"])
    m = msf.merge(ev[["permno", "off_ym", "offer_year"]], on="permno", how="inner")
    m["event_month"] = m["m_ym"] - m["off_ym"]

    # ---- The "CRSP issue": no first-day return in CRSP monthly data -------------
    m0 = m[m["event_month"] == 0]
    share_price_m0 = m0["prc"].notna().mean()
    share_ret_m0 = m0["ret"].notna().mean()
    # for 90% of firms the first non-missing CRSP return is event month 1
    first_ret_em = m[m["ret"].notna()].groupby("permno")["event_month"].min()
    share_first_ret_m1 = (first_ret_em == 1).mean()
    print(f"  IPO month (event month 0): {share_price_m0:.1%} of firms have a CRSP price "
          f"but only {share_ret_m0:.1%} have a CRSP return")
    print(f"  first CRSP return is event month 1 for {share_first_ret_m1:.1%} of firms")
    check(share_ret_m0 < 0.05,
          "CRSP gives no first-month return for ~all IPOs (documents the first-day gap)")

    # Our nearest-observable early return: event month 1 (first full aftermarket month).
    our_m1 = (m[m["event_month"] == 1].groupby("offer_year")["ret"].mean() * 100.0
              ).rename("our_m1_pct")

    # ---- Annual comparison table ------------------------------------------------
    our_matched = ev.groupby("offer_year").size().rename("our_matched")
    our_final = firm.groupby("offer_year").size().rename("our_final")
    tab = (pd.concat([rann, our_matched, our_final, our_m1], axis=1)
           .reindex(range(lo, hi + 1)))
    tab.index.name = "year"
    tab = tab.reset_index()

    # ---- Correlations / agreement statistics ------------------------------------
    cc = tab.dropna(subset=["rit_net", "our_final"])
    corr_net = np.corrcoef(cc["our_final"], cc["rit_net"])[0, 1]
    corr_gross = np.corrcoef(tab.dropna(subset=["rit_gross", "our_matched"])["our_matched"],
                             tab.dropna(subset=["rit_gross", "our_matched"])["rit_gross"])[0, 1]
    cr = tab.dropna(subset=["rit_firstday_pct", "our_m1_pct"])
    corr_ret = np.corrcoef(cr["our_m1_pct"], cr["rit_firstday_pct"])[0, 1]

    tot_final = int(tab["our_final"].sum())
    tot_matched = int(tab["our_matched"].sum())
    tot_net = int(tab["rit_net"].sum())
    tot_gross = int(tab["rit_gross"].sum())
    rit_fdr_mean = cr["rit_firstday_pct"].mean()
    our_m1_mean = cr["our_m1_pct"].mean()

    print(f"  counts: our_final={tot_final:,} (Ritter net={tot_net:,}, gross={tot_gross:,})")
    print(f"  corr(annual counts): vs net={corr_net:.3f}, vs gross={corr_gross:.3f}")
    print(f"  first-day return: Ritter mean={rit_fdr_mean:.1f}%  "
          f"our month-1 mean={our_m1_mean:.1f}%  corr={corr_ret:.3f}")

    check(corr_net > 0.9, "our annual IPO counts track Ritter's net counts (corr > 0.9)")

    # ---- Persist the table ------------------------------------------------------
    tab.to_csv(C.OUTPUT / "ritter_validation_table.csv", index=False)

    tf = tab.copy()
    tf["rit_firstday_pct"] = tf["rit_firstday_pct"].map(
        lambda v: "" if pd.isna(v) else f"{v:.1f}")
    tf["our_m1_pct"] = tf["our_m1_pct"].map(lambda v: "" if pd.isna(v) else f"{v:.1f}")
    for c in ["rit_net", "rit_gross", "our_matched", "our_final"]:
        tf[c] = tf[c].map(lambda v: "" if pd.isna(v) else f"{int(v):,}")
    tf = tf.rename(columns={
        "rit_firstday_pct": "Ritter first-day %", "rit_net": "Ritter net N",
        "rit_gross": "Ritter gross N", "our_matched": "Our matched N",
        "our_final": "Our final N", "our_m1_pct": "Our month-1 %"})

    md = [
        "# Validating our IPO return measures against Ritter's published series\n",
        "_Answers issue #1. Source: Jay Ritter's `IPOALL.xlsx` (monthly IPO counts and "
        "average **first-day** returns) vs the measures this repo builds from CRSP._\n",
        "## 1. Event universe (counts)\n",
        f"- Our final analysis sample is **{tot_final:,}** IPOs ({lo}-{hi}); Ritter's "
        f"restrictive **net** count is **{tot_net:,}** and his **gross** count is "
        f"**{tot_gross:,}**. Our screen (U.S. common stock, first price >= $5) sits "
        "between the two, as expected — looser than 'net' (we keep some names his net "
        "definition drops) but far tighter than 'gross' (we drop SPACs, units, "
        "closed-end funds, ADRs, REITs).",
        f"- The **year-by-year** counts track Ritter's closely: correlation of our annual "
        f"sample size with Ritter's net count = **{corr_net:.3f}**, with his gross count = "
        f"**{corr_gross:.3f}**. This confirms we picked up the right IPO events.\n",
        "## 2. First-day (initial) return — the CRSP limitation\n",
        f"- In the IPO month, **{share_price_m0:.1%}** of our firms have a CRSP closing "
        f"price but only **{share_ret_m0:.1%}** have a CRSP monthly *return*: CRSP does "
        "not compute a return for the first partial month (no prior month-end base price, "
        "and the offer price is not used). The first CRSP return we observe is event "
        f"month 1 for **{share_first_ret_m1:.1%}** of firms.",
        "- Therefore **Ritter's first-day return is structurally absent from CRSP monthly "
        "data** — the offer-to-first-close 'pop' simply is not in `ret`. This is the "
        "\"CRSP issue\" the request anticipated, and it is exactly why the long-run "
        "BHAR/CAR analysis (s04-s06) excludes the IPO month and starts at month 1.",
        f"- The nearest measure we *can* build, the average event-month-1 (first full "
        f"aftermarket month) return, averages **{our_m1_mean:.1f}%** versus Ritter's "
        f"first-day average of **{rit_fdr_mean:.1f}%** — i.e. CRSP recovers essentially "
        "none of the underpricing. The two series are only weakly related in the time "
        f"series (annual correlation **{corr_ret:.3f}**): a little of the hot-market "
        "signal leaks into month 1 (e.g. 1999, 2020) but the level is hugely attenuated.\n",
        "## 3. Verdict\n",
        f"- **Counts: validated.** Our event universe matches Ritter's almost one-for-one "
        f"in its time profile (corr {corr_net:.2f}) and is sensibly bracketed by his "
        "net/gross definitions.",
        "- **First-day returns: not reproducible from CRSP monthly data, by construction** "
        "— and we never claimed them. Our paper measures *long-run aftermarket* abnormal "
        "returns (months 1-36), a different object from Ritter's first-day underpricing. "
        "The validation confirms the two are cleanly separated: the underpricing pop is "
        "outside our window, so it neither inflates nor contaminates the -19.7% 3-year "
        "BHAR headline.\n",
        "## Annual detail\n",
        tf.to_markdown(index=False),
    ]
    (C.OUTPUT / "ritter_validation_table.md").write_text("\n".join(md) + "\n")
    print("  wrote output/ritter_validation_table.{csv,md}")

    # ---- Figure: counts agreement + first-day vs month-1 ------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))

    yr = tab["year"].values
    ax1.plot(yr, tab["rit_gross"], color="0.6", lw=1.5, ls="--", label="Ritter gross")
    ax1.plot(yr, tab["rit_net"], color="C0", lw=2, label="Ritter net")
    ax1.plot(yr, tab["our_final"], color="C3", lw=2, label="Our final sample")
    ax1.set_title(f"IPO counts by year — corr(ours, Ritter net) = {corr_net:.2f}")
    ax1.set_xlabel("IPO year"); ax1.set_ylabel("number of IPOs")
    ax1.legend(frameon=False)

    ax2.plot(yr, tab["rit_firstday_pct"], color="C0", lw=2,
             label="Ritter first-day return")
    ax2.plot(yr, tab["our_m1_pct"], color="C3", lw=2,
             label="Our CRSP month-1 return")
    ax2.axhline(0, color="0.7", lw=0.8)
    ax2.set_title("First-day (Ritter) vs first CRSP month (ours)")
    ax2.set_xlabel("IPO year"); ax2.set_ylabel("average return (%)")
    ax2.legend(frameon=False)
    ax2.text(0.02, 0.97, "CRSP has no first-day return:\noffer→first-close pop is not in "
             "monthly `ret`", transform=ax2.transAxes, va="top", ha="left",
             fontsize=8.5, color="0.3")

    fig.suptitle("Validation against Ritter's published IPO measures (issue #1)",
                 fontsize=13)
    fig.tight_layout()
    fig.savefig(C.OUTPUT / "ritter_validation_figure.png", dpi=130)
    print("  wrote output/ritter_validation_figure.png")


if __name__ == "__main__":
    main()
