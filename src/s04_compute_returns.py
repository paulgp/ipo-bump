"""Stage 4: event-time alignment, delisting-adjusted returns, BHAR & CAR.

Method (see DECISIONS.md D3-D7):
  - Combine delisting returns into the monthly series: (1+ret)(1+dlret)-1 in the
    delisting month; impute dlret=-0.30 for performance-related delists missing dlret.
  - Event month = calendar-month offset from offer month. Use event months 1..36
    (IPO month 0 excluded so the first-day pop is not in 'aftermarket' returns).
  - Benchmark = CRSP value-weighted market (vwretd), compounded over the SAME months
    each firm actually has returns. BHAR = BHR_firm - BHR_bench ; CAR = sum(AR).
  - Penny screen: first observed CRSP price (|prc|) >= $5.

Input : matched_events.parquet, msf.parquet, delist.parquet, msi.parquet
Output: data/processed/firm_bhar.parquet      (one row per IPO)
        data/processed/eventtime_car.parquet  (mean AR/CAR by event month, for figure)
        output/attrition_04_returns.csv
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from . import config as C
from .utils import Attrition, check


def ym(s):
    return s.dt.year * 12 + s.dt.month


def main():
    print("STAGE 4: event-time returns, BHAR & CAR")
    att = Attrition("returns")
    ev = pd.read_parquet(C.DATA_INTERIM / "matched_events.parquet")[
        ["permno", "name", "offer_date", "offer_year", "VC"]]
    msf = pd.read_parquet(C.DATA_INTERIM / "msf.parquet")
    dl = pd.read_parquet(C.DATA_INTERIM / "delist.parquet")
    msi = pd.read_parquet(C.DATA_INTERIM / "msi.parquet")[["date", "vwretd", "ewretd"]]

    att.step("matched events (stage 2)", len(ev))

    # ---- 1. Delisting-adjusted monthly return ----------------------------------
    dl = dl.copy()
    dl["dl_ym"] = ym(dl["dlstdt"])
    perf = dl["dlstcd"].apply(C.is_perf_delist)
    # impute only when dlret missing
    dl.loc[dl["dlret"].isna() & perf, "dlret"] = C.DLRET_IMPUTE
    dl.loc[dl["dlret"].isna() & ~perf, "dlret"] = 0.0  # non-perf, unknown -> no extra loss
    dl_keep = dl[dl["dlstcd"] != 100][["permno", "dl_ym", "dlret", "dlstcd"]]

    msf = msf.copy()
    msf["m_ym"] = ym(msf["date"])
    msf = msf.merge(dl_keep, left_on=["permno", "m_ym"], right_on=["permno", "dl_ym"],
                    how="left")

    # combined return in the delisting month; elsewhere just ret
    r = msf["ret"]
    d = msf["dlret"]
    has_dl = d.notna()
    msf["ret_adj"] = r
    # (1+ret)(1+dlret)-1 where both present; dlret alone where ret missing
    both = has_dl & r.notna()
    msf.loc[both, "ret_adj"] = (1 + r[both]) * (1 + d[both]) - 1
    only_dl = has_dl & r.isna()
    msf.loc[only_dl, "ret_adj"] = d[only_dl]

    # Append synthetic delisting-month rows for firms whose msf has NO row in the
    # delisting month (firm stopped trading before the delist month-end).
    present = set(zip(msf["permno"], msf["m_ym"]))
    missing = dl_keep[~dl_keep.apply(lambda x: (x["permno"], x["dl_ym"]) in present, axis=1)]
    if len(missing):
        # place at a representative month-end date for that ym (for merge to msi later)
        addrows = missing.rename(columns={"dl_ym": "m_ym"}).copy()
        addrows["ret_adj"] = addrows["dlret"]
        yr = (addrows["m_ym"] - 1) // 12
        mo = addrows["m_ym"] - yr * 12
        addrows["date"] = pd.to_datetime(dict(year=yr, month=mo, day=1)) + pd.offsets.MonthEnd(0)
        msf = pd.concat([msf, addrows[["permno", "date", "m_ym", "ret_adj"]]],
                        ignore_index=True)
    print(f"  appended {len(missing)} synthetic delisting-month rows")

    # ---- 2. Penny screen on first observed price -------------------------------
    msf = msf.sort_values(["permno", "date"])
    first_prc = (msf.dropna(subset=["prc"])
                 .groupby("permno")["prc"].first().abs().rename("first_prc"))
    ev = ev.merge(first_prc, on="permno", how="left")
    n = len(ev)
    ev_ok = ev[ev["first_prc"] >= 5].copy()
    att.step("first CRSP price >= $5", len(ev_ok), n - len(ev_ok),
             "penny-stock screen (proxy for offer price >= $5; first |prc|)")
    # firms with no price at all
    noprc = ev["first_prc"].isna().sum()
    print(f"  (firms with no CRSP price observed at all: {noprc})")

    # ---- 3. Event-time alignment -----------------------------------------------
    keep_permnos = set(ev_ok["permno"])
    msf = msf[msf["permno"].isin(keep_permnos)]
    off = ev_ok.set_index("permno")["offer_date"]
    msf = msf.merge(off.rename("offer_date"), on="permno", how="left")
    msf["event_month"] = msf["m_ym"] - ym(msf["offer_date"])
    win = msf[(msf["event_month"] >= C.EVENT_MONTH_START) &
              (msf["event_month"] <= C.HORIZON_MONTHS)].copy()

    # attach benchmark by calendar month-end
    msi = msi.copy(); msi["m_ym"] = ym(msi["date"])
    win = win.merge(msi[["m_ym", "vwretd", "ewretd"]], on="m_ym", how="left")
    check(win["vwretd"].notna().mean() > 0.999, "benchmark merged for ~all firm-months")
    win = win.dropna(subset=["ret_adj"])  # need a firm return to compare
    win["ar"] = win["ret_adj"] - win["vwretd"]            # abnormal return (market-adj)
    win["ar_ew"] = win["ret_adj"] - win["ewretd"]

    # ---- 4. Firm-level BHAR / CAR ----------------------------------------------
    # Two treatments of firms that delist before month 36 (see DECISIONS D6):
    #   (A) PRIMARY, fixed 36-month horizon: reinvest delisting proceeds in the VW
    #       market for the remaining months (Loughran-Ritter). Build a balanced
    #       firm x event-month(1..36) grid; firm leg = ret_adj where present, else
    #       the market return (reinvested); benchmark leg = market every month.
    #   (B) ROBUSTNESS, realized horizon: compound only the months the firm trades.
    firms_list = sorted(keep_permnos & set(win["permno"].unique()))
    grid = pd.DataFrame({"permno": np.repeat(firms_list, C.HORIZON_MONTHS),
                         "event_month": np.tile(np.arange(1, C.HORIZON_MONTHS + 1),
                                                len(firms_list))})
    grid = grid.merge(off.rename("offer_date"), on="permno", how="left")
    grid["m_ym"] = ym(grid["offer_date"]) + grid["event_month"]
    grid = grid.merge(msi[["m_ym", "vwretd", "ewretd"]], on="m_ym", how="left")
    grid = grid.merge(win[["permno", "event_month", "ret_adj"]],
                      on=["permno", "event_month"], how="left")
    check(grid["vwretd"].notna().all(), "benchmark present for every grid month")
    grid["traded"] = grid["ret_adj"].notna()
    # firm leg: actual return while trading, market return after delisting (reinvest)
    grid["firm_leg"] = grid["ret_adj"].where(grid["traded"], grid["vwretd"])
    # fixed-horizon monthly abnormal return for the CAR analysis: while the firm trades
    # AR = ret - benchmark; after delisting (proceeds reinvested at the benchmark) AR = 0,
    # so every firm contributes at every horizon without a survivorship upturn.
    grid["ar_vw"] = (grid["ret_adj"] - grid["vwretd"]).where(grid["traded"], 0.0)
    grid["ar_ew"] = (grid["ret_adj"] - grid["ewretd"]).where(grid["traded"], 0.0)

    def agg(g):
        bhr_fix = (1 + g["firm_leg"]).prod() - 1            # fixed 36m, reinvested
        bhr_vw = (1 + g["vwretd"]).prod() - 1
        bhr_ew = (1 + g["ewretd"]).prod() - 1
        tr = g[g["traded"]]
        bhr_real = (1 + tr["ret_adj"]).prod() - 1           # realized horizon
        bhr_vw_real = (1 + tr["vwretd"]).prod() - 1
        return pd.Series({
            "n_months": int(g["traded"].sum()),
            "last_event_month": int(g.loc[g["traded"], "event_month"].max()
                                    if g["traded"].any() else 0),
            "bhr_firm": bhr_fix,
            "bhr_vw": bhr_vw,
            "bhar_vw": bhr_fix - bhr_vw,                     # PRIMARY
            "bhar_ew": bhr_fix - bhr_ew,
            "bhar_vw_realized": bhr_real - bhr_vw_real,      # robustness
            "car_vw": (tr["ret_adj"] - tr["vwretd"]).sum(),
        })
    firm = grid.groupby("permno").apply(agg, include_groups=False).reset_index()
    firm = firm.merge(ev_ok[["permno", "name", "offer_year", "VC", "first_prc"]],
                      on="permno", how="left")
    att.step("firms with >=1 aftermarket month", len(firm), None,
             "have at least one return in event months 1..36")

    firm["reached_36"] = firm["last_event_month"] >= C.HORIZON_MONTHS

    # Sanity
    check(firm["n_months"].max() <= C.HORIZON_MONTHS, "no firm exceeds 36 event months")
    # economically correct bounds: a firm cannot lose >100%; BHAR floored by -1-BHR_bench
    check(firm["bhr_firm"].ge(-1.0001).all(), "no firm return below -100%")
    check(firm["bhar_vw"].between(-5, 100).all(), "BHAR within wide plausible range")
    check((firm["last_event_month"] <= C.HORIZON_MONTHS).all(), "no look-ahead past 36m")

    firm.to_parquet(C.DATA_PROCESSED / "firm_bhar.parquet")

    # Save the balanced firm x event-month abnormal-return grid for the CAR analysis (s06)
    grid[["permno", "event_month", "ar_vw", "ar_ew", "traded"]].to_parquet(
        C.DATA_PROCESSED / "eventtime_grid.parquet")

    # ---- 5. Event-time mean CAR path (for the figure) --------------------------
    # cumulative AR within firm, then average across firms present at each event month
    win = win.sort_values(["permno", "event_month"])
    win["car_cum"] = win.groupby("permno")["ar"].cumsum()
    win["car_cum_ew"] = win.groupby("permno")["ar_ew"].cumsum()
    path = (win.groupby("event_month")
            .agg(mean_ar=("ar", "mean"),
                 mean_car=("car_cum", "mean"),
                 mean_car_ew=("car_cum_ew", "mean"),
                 n_firms=("permno", "nunique"))
            .reset_index())
    path.to_parquet(C.DATA_PROCESSED / "eventtime_car.parquet")

    att.save(C.OUTPUT / "attrition_04_returns.csv")
    print(f"  firms: {len(firm)} | reached 36m: {firm['reached_36'].sum()} "
          f"| mean BHAR(vw): {firm['bhar_vw'].mean():.4f} "
          f"| median: {firm['bhar_vw'].median():.4f}")


if __name__ == "__main__":
    main()
