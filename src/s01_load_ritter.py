"""Stage 1: load and clean Ritter's IPO-age event sample.

Input : data/raw/IPO-age.xlsx  (sheet 1975-2025)
Output: data/interim/ritter_events.parquet
        output/attrition_01_ritter.csv
"""
from __future__ import annotations
import pandas as pd
import numpy as np
from . import config as C
from .utils import Attrition, check


def main():
    print("STAGE 1: load Ritter event sample")
    att = Attrition("ritter")
    df = pd.read_excel(C.RITTER_FILE, sheet_name=C.RITTER_SHEET)
    df = df[[c for c in df.columns if not str(c).startswith("Unnamed")]]
    n0 = att.step("raw rows in IPO-age", len(df))

    # Standardize column names
    df = df.rename(columns={
        "offer date": "offer_date_raw",
        "IPO name": "name",
        "Ticker": "ticker",
        "CUSIP": "cusip8",
        "ADR (2=ADR)": "adr_flag",
        "Post-issue shares": "post_shares",
        "CRSP Perm": "permno_ritter",
        "Founding": "founding",
    })

    # Parse offer date (stored YYYYMMDD as int/float/string)
    od = pd.to_numeric(df["offer_date_raw"], errors="coerce")
    df["offer_date"] = pd.to_datetime(od.astype("Int64").astype(str),
                                      format="%Y%m%d", errors="coerce")
    df = df[df["offer_date"].notna()].copy()
    att.step("valid offer date", len(df), n0 - len(df), "unparseable offer date dropped")
    df["offer_year"] = df["offer_date"].dt.year

    # CRSP permno supplied by Ritter
    df["permno_ritter"] = pd.to_numeric(df["permno_ritter"], errors="coerce")
    n1 = len(df)
    df = df[df["permno_ritter"] > 0].copy()
    att.step("has CRSP permno", len(df), n1 - len(df),
             "Ritter has no CRSP permno (private/withdrawn/unmatched by Ritter)")
    df["permno"] = df["permno_ritter"].astype(int)

    # Drop ADRs (flag == 2 per the column header "ADR (2=ADR)")
    n2 = len(df)
    df = df[pd.to_numeric(df["adr_flag"], errors="coerce") != 2].copy()
    att.step("drop ADRs", len(df), n2 - len(df), "ADR flag == 2")

    # Restrict to the long-run sample period (full 36m window vs CRSP through 2024-12)
    n3 = len(df)
    df = df[(df["offer_year"] >= C.SAMPLE_START_YEAR) &
            (df["offer_year"] <= C.SAMPLE_END_YEAR)].copy()
    att.step(f"offer year {C.SAMPLE_START_YEAR}-{C.SAMPLE_END_YEAR}", len(df),
             n3 - len(df), f"need {C.HORIZON_MONTHS}m post-IPO; CRSP monthly ends 2024-12")

    # Normalize CUSIP to 8 chars (zero-pad; Ritter stores leading-zero CUSIPs as numbers)
    df["cusip8"] = (df["cusip8"].astype(str).str.replace(r"\.0$", "", regex=True)
                    .str.strip().str.zfill(8))
    df.loc[df["cusip8"].str.len() != 8, "cusip8"] = np.nan

    # Duplicate permnos: a permno should map to one IPO. Keep earliest offer date.
    dup = df["permno"].duplicated(keep=False).sum()
    if dup:
        df = df.sort_values("offer_date").drop_duplicates("permno", keep="first")
    att.step("unique permno (keep earliest)", len(df), dup,
             f"{dup} rows shared a permno; kept earliest offer date")

    # Sanity checks
    check(df["offer_date"].dt.year.between(C.SAMPLE_START_YEAR, C.SAMPLE_END_YEAR).all(),
          "all offer years within sample window")
    check(df["permno"].is_unique, "permno is unique in event sample")
    check(df["permno"].gt(0).all(), "all permnos positive")

    keep = ["permno", "permno_ritter", "name", "ticker", "cusip8", "offer_date",
            "offer_year", "adr_flag", "VC", "founding", "post_shares"]
    keep = [c for c in keep if c in df.columns]
    out = df[keep].reset_index(drop=True)
    # Coerce free-text/identifier cols to clean strings (Excel leaves bools/floats mixed in)
    for c in ["name", "ticker", "cusip8", "founding"]:
        if c in out.columns:
            out[c] = out[c].astype(str)
    if "VC" in out.columns:
        out["VC"] = pd.to_numeric(out["VC"], errors="coerce")
    if "post_shares" in out.columns:
        out["post_shares"] = pd.to_numeric(out["post_shares"], errors="coerce")
    out.to_parquet(C.DATA_INTERIM / "ritter_events.parquet")
    att.save(C.OUTPUT / "attrition_01_ritter.csv")
    print(f"  wrote {len(out)} events -> data/interim/ritter_events.parquet")


if __name__ == "__main__":
    main()
