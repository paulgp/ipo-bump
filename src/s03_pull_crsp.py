"""Stage 3: pull CRSP monthly returns, delisting returns, and the market index.

Pulls only what the event study needs, for the matched permnos.
Input : data/interim/matched_events.parquet
Output: data/interim/msf.parquet, data/interim/delist.parquet, data/interim/msi.parquet
"""
from __future__ import annotations
import pandas as pd
from . import config as C
from .utils import check


def main():
    print("STAGE 3: pull CRSP monthly returns / delisting / market index")
    ev = pd.read_parquet(C.DATA_INTERIM / "matched_events.parquet")
    permnos = tuple(int(p) for p in ev["permno"].unique())
    conn = C.wrds_connect()

    # Monthly stock file: returns (incl. dividends), price, shares
    msf = pd.read_sql(
        """SELECT permno, date, ret, retx, prc, shrout
           FROM crsp.msf WHERE permno IN %(p)s AND date >= %(d)s""",
        conn, params={"p": permnos, "d": "1975-01-01"}, parse_dates=["date"])
    print(f"  msf rows: {len(msf)}")

    # Delisting file
    dl = pd.read_sql(
        """SELECT permno, dlstdt, dlstcd, dlret, dlretx
           FROM crsp.msedelist WHERE permno IN %(p)s""",
        conn, params={"p": permnos}, parse_dates=["dlstdt"])
    print(f"  delist rows: {len(dl)}")

    # CRSP market index (value- and equal-weighted, with distributions)
    msi = pd.read_sql(
        """SELECT date, vwretd, vwretx, ewretd, ewretx, sprtrn
           FROM crsp.msi WHERE date >= %(d)s""",
        conn, params={"d": "1975-01-01"}, parse_dates=["date"])
    print(f"  msi rows: {len(msi)}")
    conn.close()

    # ret/retx come back as strings sometimes (CRSP missing codes like 'B','C'); coerce.
    for col in ["ret", "retx"]:
        msf[col] = pd.to_numeric(msf[col], errors="coerce")
    for col in ["dlret", "dlretx"]:
        dl[col] = pd.to_numeric(dl[col], errors="coerce")

    # Sanity checks
    check(msf["date"].max() <= pd.Timestamp(C.CRSP_MONTHLY_MAX),
          f"msf max date <= {C.CRSP_MONTHLY_MAX} (no future data)")
    check(msi["vwretd"].between(-0.5, 0.5).all(), "monthly market returns in [-50%,50%]")
    check(msf["permno"].nunique() <= len(permnos), "no extra permnos pulled")

    msf.to_parquet(C.DATA_INTERIM / "msf.parquet")
    dl.to_parquet(C.DATA_INTERIM / "delist.parquet")
    msi.to_parquet(C.DATA_INTERIM / "msi.parquet")
    print(f"  saved msf/delist/msi to data/interim/  "
          f"(permnos with returns: {msf['permno'].nunique()})")


if __name__ == "__main__":
    main()
