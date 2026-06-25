"""Stage 3b: pull CRSP *daily* returns and the daily market index (issue #3).

Why daily: the monthly file has no return for the IPO's first (partial) month --
in #1 we found 95.7% of IPOs have a CRSP price but only 0.1% a CRSP return in the
offer month. The daily file carries a return from the first trading day for ~all
IPOs, so aggregating daily->monthly recovers the IPO month and enables a higher-
frequency (daily event-time) view of the early aftermarket.

To avoid pulling decades of daily history for long-lived firms, each permno's pull
is bounded server-side to [offer_date - 5d, offer_date + DAILY_PULL_MONTHS] via a
VALUES-join, issued in batches.

Input : data/interim/matched_events.parquet
Output: data/interim/dsf.parquet  (daily stock returns, event-windowed)
        data/interim/dsi.parquet  (daily market index, full period)
"""
from __future__ import annotations
import pandas as pd
from . import config as C
from .utils import check


def _pull_batch(conn, batch: pd.DataFrame) -> pd.DataFrame:
    # VALUES list of (permno, offer_date); bound each firm's daily rows to its window.
    vals = ",".join(
        f"({int(r.permno)},DATE '{r.offer_date.date()}')" for r in batch.itertuples())
    sql = f"""
        SELECT d.permno, d.date, d.ret, d.retx, d.prc, d.openprc
        FROM crsp.dsf d
        JOIN (VALUES {vals}) AS e(permno, off) ON d.permno = e.permno
        WHERE d.date >= e.off - interval '5 days'
          AND d.date <  e.off + interval '{C.DAILY_PULL_MONTHS} months'
    """
    return pd.read_sql(sql, conn, parse_dates=["date"])


def main():
    print("STAGE 3b: pull CRSP DAILY returns + daily market index (issue #3)")
    ev = pd.read_parquet(C.DATA_INTERIM / "matched_events.parquet")[
        ["permno", "offer_date"]].drop_duplicates("permno")
    conn = C.wrds_connect()

    # ---- daily stock file, batched & event-windowed ----------------------------
    parts = []
    n = len(ev)
    for i in range(0, n, C.DAILY_PULL_BATCH):
        batch = ev.iloc[i:i + C.DAILY_PULL_BATCH]
        df = _pull_batch(conn, batch)
        parts.append(df)
        print(f"  batch {i//C.DAILY_PULL_BATCH + 1}: permnos {i}-{min(i+C.DAILY_PULL_BATCH, n)} "
              f"-> {len(df):,} daily rows")
    dsf = pd.concat(parts, ignore_index=True)

    # ---- daily market index (small; full period) -------------------------------
    dsi = pd.read_sql(
        "SELECT date, vwretd, vwretx, ewretd, ewretx, sprtrn "
        "FROM crsp.dsi WHERE date >= %(d)s",
        conn, params={"d": "1975-01-01"}, parse_dates=["date"])
    conn.close()

    # CRSP daily ret/retx can come back as strings with missing codes; coerce.
    for col in ["ret", "retx"]:
        dsf[col] = pd.to_numeric(dsf[col], errors="coerce")

    check(dsf["date"].max() <= pd.Timestamp(C.CRSP_DAILY_MAX),
          f"daily max date <= {C.CRSP_DAILY_MAX} (no future data)")
    check(dsi["vwretd"].between(-0.3, 0.3).all(), "daily market returns in [-30%,30%]")
    check(dsf["permno"].nunique() <= ev["permno"].nunique(), "no extra permnos pulled")

    dsf.to_parquet(C.DATA_INTERIM / "dsf.parquet")
    dsi.to_parquet(C.DATA_INTERIM / "dsi.parquet")
    print(f"  saved dsf ({len(dsf):,} rows, {dsf['permno'].nunique():,} permnos) "
          f"and dsi ({len(dsi):,} rows) to data/interim/")


if __name__ == "__main__":
    main()
