"""Stage 2: validate Ritter permnos against CRSP and apply share-code filter.

For each Ritter permno we pull all crsp.msenames history, pick the name record in
effect at (or nearest to) the offer date, and:
  - confirm the permno exists in CRSP
  - record shrcd/exchcd and Ritter-CUSIP vs CRSP-ncusip agreement (match-quality)
  - keep only U.S. common shares (shrcd in 10,11)

Input : data/interim/ritter_events.parquet
Output: data/interim/matched_events.parquet
        output/attrition_02_match.csv ; output/match_report.txt
"""
from __future__ import annotations
import pandas as pd
import numpy as np
from . import config as C
from .utils import Attrition, check


def main():
    print("STAGE 2: match/validate against CRSP msenames")
    att = Attrition("match")
    ev = pd.read_parquet(C.DATA_INTERIM / "ritter_events.parquet")
    n0 = att.step("events from stage 1", len(ev))

    permnos = tuple(int(p) for p in ev["permno"].unique())
    conn = C.wrds_connect()
    names = pd.read_sql(
        """SELECT permno, namedt, nameendt, shrcd, exchcd, siccd, ncusip, ticker AS crsp_ticker,
                  comnam, permco
           FROM crsp.msenames WHERE permno IN %(p)s""",
        conn, params={"p": permnos}, parse_dates=["namedt", "nameendt"])
    conn.close()
    print(f"  pulled {len(names)} msenames rows for {names['permno'].nunique()} permnos")

    # permnos present in CRSP at all
    present = set(names["permno"].unique())
    ev["in_crsp"] = ev["permno"].isin(present)
    n1 = len(ev)
    ev = ev[ev["in_crsp"]].copy()
    att.step("permno present in CRSP", len(ev), n1 - len(ev),
             "Ritter permno not found in crsp.msenames")

    # Pick the name record covering the offer date; else the first record on/after it;
    # else the last record before it (handles offer date a few days before CRSP start).
    ev = ev.merge(names, on="permno", how="left")
    cover = (ev["namedt"] <= ev["offer_date"]) & (ev["offer_date"] <= ev["nameendt"])
    ev["pref"] = np.where(cover, 0,
                  np.where(ev["namedt"] >= ev["offer_date"], 1, 2))
    ev["gap"] = (ev["namedt"] - ev["offer_date"]).abs().dt.days
    ev = (ev.sort_values(["permno", "pref", "gap"])
            .drop_duplicates("permno", keep="first"))
    att.step("one name record per permno", len(ev), None,
             "chose record covering offer date (else nearest)")

    # CUSIP agreement (match quality diagnostic, not a filter)
    ev["ncusip"] = ev["ncusip"].astype(str).str.strip()
    ev["cusip_match"] = (ev["cusip8"].str[:8] == ev["ncusip"].str[:8])
    ev["cusip6_match"] = (ev["cusip8"].str[:6] == ev["ncusip"].str[:6])

    # Share-code filter: keep U.S. common (10/11)
    n2 = len(ev)
    dropped_shrcd = ev.loc[~ev["shrcd"].isin(C.SHRCD_KEEP), "shrcd"].value_counts().to_dict()
    print(f"  shrcd dropped distribution: {dropped_shrcd}")
    ev = ev[ev["shrcd"].isin(C.SHRCD_KEEP)].copy()
    att.step("shrcd in {10,11}", len(ev), n2 - len(ev),
             "drop ADR/REIT/units/CEF/foreign (non-common share codes)")

    # Sanity
    check(ev["permno"].is_unique, "permno unique after match")
    check(ev["shrcd"].isin(C.SHRCD_KEEP).all(), "all shrcd in keep set")

    out = ev.drop(columns=["pref", "gap", "in_crsp"]).reset_index(drop=True)
    out.to_parquet(C.DATA_INTERIM / "matched_events.parquet")
    att.save(C.OUTPUT / "attrition_02_match.csv")

    # Match-quality report.
    # NOTE: Ritter's CUSIP field is sparse (~100% filled in the 1970s, ~52% in the
    # 1980s, <15% later), so the match key is permno, not CUSIP. CUSIP agreement is a
    # *validation* diagnostic and must be computed CONDITIONAL on Ritter having a CUSIP.
    has_cu = out["cusip8"].str.len() == 8
    rep = []
    rep.append(f"Events entering match (stage 1)        : {n0}")
    rep.append(f"Permno present in CRSP                 : {n1}")
    rep.append(f"After shrcd in {{10,11}} (final sample)  : {len(out)}")
    rep.append(f"Match key                             : permno (supplied by Ritter, "
               f"validated to exist in CRSP)")
    rep.append(f"Ritter rows carrying a CUSIP          : {has_cu.sum()} "
               f"({has_cu.mean():.1%}) -- CUSIP is sparse, used only to validate")
    rep.append(f"  6-char issuer-CUSIP agreement | CUSIP present : "
               f"{out.loc[has_cu,'cusip6_match'].mean():.3%}")
    rep.append(f"  8-char CUSIP agreement       | CUSIP present : "
               f"{out.loc[has_cu,'cusip_match'].mean():.3%}  "
               f"(8-char differs mainly in the 2-digit issue number)")
    rep.append(f"Exchange (exchcd) distribution        : "
               f"{out['exchcd'].value_counts().to_dict()}")
    rep.append(f"Share code (shrcd) distribution       : "
               f"{out['shrcd'].value_counts().to_dict()}")
    txt = "\n".join(rep)
    (C.OUTPUT / "match_report.txt").write_text(txt + "\n")
    print(txt)
    print(f"  wrote {len(out)} matched events -> data/interim/matched_events.parquet")


if __name__ == "__main__":
    main()
