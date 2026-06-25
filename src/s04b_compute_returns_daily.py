"""Stage 4b: reconstruct the analysis from DAILY data, aggregated up (issue #3).

What daily data changes versus the monthly analysis (s04):
  - The IPO (event) month is recoverable. Daily CRSP has a return from the first
    trading day, so we can compound daily->monthly and start the event clock at
    month 0 instead of month 1. We report BHAR/CAR for BOTH windows so the daily
    reconstruction can be checked against the monthly result (months 1-36) and the
    new, fuller window (months 0-36) can be read off.
  - A genuine high-frequency view: daily event-time CAAR over the first
    HFREQ_TRADING_DAYS trading days (the early aftermarket drift at daily
    resolution).
  - Initial returns straight from daily CRSP (first day / first week / first month),
    with an honest comparison to Ritter's first-day return (see the caveat below).

Method mirrors s04 so the two are comparable:
  - Delisting-adjust the daily series (fold dlret in at the delisting date; impute
    -0.30 for performance delists missing dlret), same penny screen (first daily
    |prc| >= $5), same VW/EW market benchmark, same fixed-horizon reinvestment for
    firms that delist before the horizon (proceeds reinvested at the market; AR=0).

CAVEAT on matching Ritter's first-day return: even daily CRSP does not contain the
offer price, and the underpricing pop is largely the overnight offer->open move that
CRSP does not isolate (CRSP's first secondary-market return averages ~0.5% here, not
Ritter's ~17%).
So daily data recovers the IPO *month* and the aftermarket, but NOT the first-day
underpricing -- that still requires offer prices Ritter reports elsewhere. This is
quantified in the output table.

Input : data/interim/dsf.parquet, data/interim/dsi.parquet,
        data/interim/delist.parquet, data/interim/matched_events.parquet
Output: data/processed/firm_bhar_daily.parquet   (one row per IPO)
        data/processed/daily_caar_path.parquet    (daily event-time CAAR path)
        output/attrition_04b_daily.csv
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from . import config as C
from .utils import Attrition, check


def ym(s):
    return s.dt.year * 12 + s.dt.month


def main():
    print("STAGE 4b: daily-data reconstruction (issue #3)")
    att = Attrition("daily")
    ev = pd.read_parquet(C.DATA_INTERIM / "matched_events.parquet")[
        ["permno", "name", "offer_date", "offer_year", "VC"]].copy()
    dsf = pd.read_parquet(C.DATA_INTERIM / "dsf.parquet")
    dsi = pd.read_parquet(C.DATA_INTERIM / "dsi.parquet")[["date", "vwretd", "ewretd"]]
    dl = pd.read_parquet(C.DATA_INTERIM / "delist.parquet")

    att.step("matched events (stage 2)", len(ev))
    dsf = dsf.sort_values(["permno", "date"]).reset_index(drop=True)

    # ---- 1. Delisting-adjust the daily series ----------------------------------
    dl = dl.copy()
    perf = dl["dlstcd"].apply(C.is_perf_delist)
    dl.loc[dl["dlret"].isna() & perf, "dlret"] = C.DLRET_IMPUTE
    dl.loc[dl["dlret"].isna() & ~perf, "dlret"] = 0.0
    dl = dl[dl["dlstcd"] != 100][["permno", "dlstdt", "dlret"]]
    # keep only delists inside the pulled daily window
    off = ev.set_index("permno")["offer_date"]
    dl = dl.merge(off.rename("offer_date"), on="permno", how="inner")
    horizon_end = dl["offer_date"] + pd.DateOffset(months=C.DAILY_PULL_MONTHS)
    dl = dl[(dl["dlstdt"] >= dl["offer_date"]) & (dl["dlstdt"] < horizon_end)]

    dsf["ret_adj"] = dsf["ret"]
    # fold dlret into the daily row dated exactly at dlstdt where present ...
    key = dsf.merge(dl[["permno", "dlstdt", "dlret"]],
                    left_on=["permno", "date"], right_on=["permno", "dlstdt"], how="left")
    has = key["dlret"].notna()
    r = key["ret"]; d = key["dlret"]
    dsf.loc[has & r.notna(), "ret_adj"] = (1 + r[has & r.notna()]) * (1 + d[has & r.notna()]) - 1
    dsf.loc[has & r.isna(), "ret_adj"] = d[has & r.isna()]
    # ... and append a synthetic delisting-day row where the firm has no row on dlstdt
    present = set(zip(dsf["permno"], dsf["date"]))
    miss = dl[~dl.apply(lambda x: (x["permno"], x["dlstdt"]) in present, axis=1)]
    if len(miss):
        add = pd.DataFrame({"permno": miss["permno"].values, "date": miss["dlstdt"].values,
                            "ret_adj": miss["dlret"].values})
        dsf = pd.concat([dsf, add], ignore_index=True).sort_values(["permno", "date"])
    print(f"  delisting: folded {int(has.sum())} rows, appended {len(miss)} synthetic rows")

    # ---- 2. Penny screen on first observed daily price -------------------------
    first_prc = (dsf.dropna(subset=["prc"]).groupby("permno")["prc"]
                 .first().abs().rename("first_prc"))
    ev = ev.merge(first_prc, on="permno", how="left")
    n0 = len(ev)
    ev_ok = ev[ev["first_prc"] >= 5].copy()
    att.step("first daily CRSP price >= $5", len(ev_ok), n0 - len(ev_ok),
             "penny screen (first daily |prc|), mirrors the monthly analysis")

    keep = set(ev_ok["permno"])
    dsf = dsf[dsf["permno"].isin(keep)].copy()
    dsf = dsf.merge(off.rename("offer_date"), on="permno", how="left")
    dsf["m_ym"] = ym(dsf["date"])
    dsf["offer_ym"] = ym(dsf["offer_date"])
    dsf["event_month"] = dsf["m_ym"] - dsf["offer_ym"]
    dsf = dsf[(dsf["event_month"] >= 0) & (dsf["event_month"] <= C.HORIZON_MONTHS)]

    # ---- 3. Monthly market benchmark by compounding daily index ----------------
    dsi = dsi.copy(); dsi["m_ym"] = ym(dsi["date"])
    mkt_m = (dsi.groupby("m_ym")
             .agg(vw_m=("vwretd", lambda x: np.prod(1 + x) - 1),
                  ew_m=("ewretd", lambda x: np.prod(1 + x) - 1)).reset_index())

    # ---- 4. Firm monthly return by compounding daily, in event time ------------
    fm = (dsf.dropna(subset=["ret_adj"])
          .groupby(["permno", "event_month", "offer_ym"])
          .agg(mret=("ret_adj", lambda x: np.prod(1 + x) - 1)).reset_index())
    fm["m_ym"] = fm["offer_ym"] + fm["event_month"]
    fm = fm.merge(mkt_m, on="m_ym", how="left")
    check(fm["vw_m"].notna().mean() > 0.999, "monthly benchmark merged for ~all firm-months")

    # ---- 5. Balanced firm x event-month grid (months 0..36) --------------------
    firms = sorted(keep & set(fm["permno"].unique()))
    H = C.HORIZON_MONTHS
    grid = pd.DataFrame({"permno": np.repeat(firms, H + 1),
                         "event_month": np.tile(np.arange(0, H + 1), len(firms))})
    grid = grid.merge(ev_ok[["permno", "offer_year"]].assign(
        offer_ym=ev_ok["permno"].map(off).pipe(ym)), on="permno", how="left")
    grid["m_ym"] = grid["offer_ym"] + grid["event_month"]
    grid = grid.merge(mkt_m, on="m_ym", how="left")
    grid = grid.merge(fm[["permno", "event_month", "mret"]],
                      on=["permno", "event_month"], how="left")
    check(grid["vw_m"].notna().all(), "benchmark present for every grid month")
    grid["traded"] = grid["mret"].notna()
    grid["firm_leg"] = grid["mret"].where(grid["traded"], grid["vw_m"])
    grid["ar_vw"] = (grid["mret"] - grid["vw_m"]).where(grid["traded"], 0.0)

    def agg(g):
        g = g.sort_values("event_month")
        m0 = g[g["event_month"] >= 0]      # full window incl. IPO month
        m1 = g[g["event_month"] >= 1]      # months 1..36 (comparable to monthly s04)
        tr = g[g["traded"]]
        return pd.Series({
            "n_months_traded": int(g["traded"].sum()),
            "last_event_month": int(tr["event_month"].max() if len(tr) else -1),
            # fixed-horizon, reinvested BHAR
            "bhar_vw_0_36": (1 + m0["firm_leg"]).prod() - (1 + m0["vw_m"]).prod(),
            "bhar_vw_1_36": (1 + m1["firm_leg"]).prod() - (1 + m1["vw_m"]).prod(),
            "bhar_ew_0_36": (1 + m0["firm_leg"]).prod() - (1 + m0["ew_m"]).prod(),
            # additive CAR over the full window (sum of monthly AR)
            "car_vw_0_36": m0["ar_vw"].sum(),
            "car_vw_1_36": m1["ar_vw"].sum(),
            # the IPO-month (event month 0) compounded return, daily-recovered
            "ipo_month_ret": (g.loc[g["event_month"] == 0, "mret"].iloc[0]
                              if (g["event_month"] == 0).any()
                              and g.loc[g["event_month"] == 0, "traded"].iloc[0]
                              else np.nan),
        })

    firm = grid.groupby("permno").apply(agg, include_groups=False).reset_index()
    firm = firm.merge(ev_ok[["permno", "name", "offer_year", "VC", "first_prc"]],
                      on="permno", how="left")
    firm["reached_36"] = firm["last_event_month"] >= H
    att.step("firms with >=1 traded event month", len(firm), None,
             "have at least one daily-aggregated monthly return in months 0..36")

    # ---- 6. Initial returns straight from daily (firm-level) -------------------
    # Trading-day index over days that HAVE a CRSP return (td 0 = first such day).
    # CRSP often leaves the very first calendar trading day's return missing (no
    # prior base price), so we index on the non-null series; otherwise a leading NaN
    # would poison the compounding (np.prod over a NaN is NaN).
    dd = (dsf.dropna(subset=["ret_adj"]).sort_values(["permno", "date"]).copy())
    dd["td"] = dd.groupby("permno").cumcount()        # 0 = first day with a return
    init = []
    for col, label in [(0, "ret_day1"), (4, "ret_week1"), (20, "ret_month1")]:
        s = (dd[dd["td"] <= col].groupby("permno")["ret_adj"]
             .apply(lambda x: np.prod(1 + x) - 1).rename(label))
        init.append(s)
    init = pd.concat(init, axis=1).reset_index()
    firm = firm.merge(init, on="permno", how="left")

    # ---- 7. Daily high-frequency CAAR over the first HFREQ_TRADING_DAYS ---------
    K = C.HFREQ_TRADING_DAYS
    dmkt = dsi[["date", "vwretd"]].rename(columns={"vwretd": "vw_d"})
    hf = dd[dd["td"] < K].merge(dmkt, on="date", how="left")
    hf["ar_d"] = hf["ret_adj"] - hf["vw_d"]
    # balanced firm x trading-day grid so the cross-section is constant (AR=0 after last trade)
    nf = firm["permno"].nunique()
    hgrid = pd.DataFrame({"permno": np.repeat(firm["permno"].values, K),
                          "td": np.tile(np.arange(K), nf)})
    hgrid = hgrid.merge(hf[["permno", "td", "ar_d"]], on=["permno", "td"], how="left")
    hgrid["ar_d"] = hgrid["ar_d"].fillna(0.0)
    hgrid = hgrid.sort_values(["permno", "td"])
    hgrid["car_d"] = hgrid.groupby("permno")["ar_d"].cumsum()
    path = (hgrid.groupby("td")
            .agg(mean_ar=("ar_d", "mean"), mean_caar=("car_d", "mean"),
                 n_firms=("permno", "nunique")).reset_index())

    # ---- Sanity checks ---------------------------------------------------------
    check(firm["n_months_traded"].max() <= H + 1, "no firm exceeds 37 event months (0..36)")
    check(firm["bhar_vw_0_36"].between(-5, 100).all(), "BHAR in wide plausible range")
    check(grid.groupby("event_month")["permno"].nunique().nunique() == 1,
          "balanced cross-section across event months")

    firm.to_parquet(C.DATA_PROCESSED / "firm_bhar_daily.parquet")
    path.to_parquet(C.DATA_PROCESSED / "daily_caar_path.parquet")
    att.save(C.OUTPUT / "attrition_04b_daily.csv")
    print(f"  firms: {len(firm):,} | reached 36m: {int(firm['reached_36'].sum()):,}")
    print(f"  mean BHAR months 1-36 (vw): {firm['bhar_vw_1_36'].mean():.4f}  "
          f"(monthly s04 headline = -0.197)")
    print(f"  mean BHAR months 0-36 (vw, incl. IPO month): {firm['bhar_vw_0_36'].mean():.4f}")
    print(f"  mean IPO-month return (event month 0): {firm['ipo_month_ret'].mean():.4f}")
    print(f"  daily first-day ret: mean {firm['ret_day1'].mean():.4f} "
          f"median {firm['ret_day1'].median():.4f}")


if __name__ == "__main__":
    main()
