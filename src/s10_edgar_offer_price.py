"""Stage 10: recover IPO offer prices by parsing SEC 424B prospectuses (1996+).

Ritter's public offer prices stop at 1984 (stage 8) and Capital IQ covers only a
slice of the modern sample (stage 9). The authoritative, free source for the rest is
the IPO prospectus itself: the final Rule 424(b) prospectus (form 424B4/424B1) carries
the offer price on its cover. EDGAR's electronic coverage begins ~1996, which is
exactly the gap.

Pipeline per firm:
  permno -> gvkey (CRSP CCM) -> CIK (Compustat)  [done in s10_build_cik_map]
  CIK -> EDGAR submissions -> the 424B nearest the offer date -> cover text -> offer price
  first-day return = CRSP first-day close / offer price - 1

Robustness / politeness:
  - Submissions are read from `filings.recent` AND the older shards in `filings.files`
    (prolific filers push their IPO 424B out of the recent block).
  - Prospectus docs are Range-fetched (first ~800 KB = the cover) to cut bandwidth.
  - Everything is cached under data/interim/edgar/ so re-runs are cheap and resumable.
  - One descriptive User-Agent, <10 req/s (SEC fair-access policy).
  - A parsed price is kept only if CRSP_close/offer lands in a plausible band
    (screens parse errors such as grabbing an underwriting discount).

Input : WRDS (ccm + comp.company), data/interim/matched_events.parquet,
        data/interim/dsf.parquet, data/processed/firm_bhar_daily.parquet,
        data/raw/IPOALL.xlsx
Output: data/processed/edgar_offer_prices.parquet (one row per parsed IPO),
        output/edgar_table.csv, output/edgar_table.md, output/ipo_edgar_figure.png
"""
from __future__ import annotations
import json
import re
import time
import urllib.request
import datetime as dt
import numpy as np
import pandas as pd
from . import config as C
from .utils import check
from .s07_validate_ritter import load_ritter_ipoall

_LAST = [0.0]  # last-request timestamp for rate limiting


def _throttle():
    wait = C.EDGAR_SLEEP - (time.time() - _LAST[0])
    if wait > 0:
        time.sleep(wait)
    _LAST[0] = time.time()


def _fetch(url: str, byte_limit: int | None = None) -> bytes:
    """GET with the SEC User-Agent, optional Range, retries, and rate limiting."""
    headers = {"User-Agent": C.EDGAR_UA, "Accept-Encoding": "gzip, deflate"}
    if byte_limit:
        headers["Range"] = f"bytes=0-{byte_limit}"
    import urllib.error
    for attempt in range(4):
        _throttle()
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=40) as r:
                raw = r.read()
            import gzip
            if raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            return raw
        except urllib.error.HTTPError as e:
            # 404/403 are permanent -> don't waste retries; 429/5xx are transient.
            if e.code in (403, 404) or attempt == 3:
                raise
            time.sleep(1.5 * (attempt + 1))
        except Exception:
            if attempt == 3:
                raise
            time.sleep(1.5 * (attempt + 1))


def _cached(path, url, byte_limit=None):
    """Return file text from cache, else fetch + store."""
    if path.exists():
        return path.read_text("utf-8", "replace")
    txt = _fetch(url, byte_limit).decode("utf-8", "replace")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(txt, "utf-8")
    return txt


def build_cik_map() -> pd.DataFrame:
    """permno -> CIK (via CCM gvkey link to Compustat), valid at the offer date."""
    ev = pd.read_parquet(C.DATA_INTERIM / "matched_events.parquet")[
        ["permno", "offer_date", "offer_year", "name"]]
    ev = ev[ev["offer_year"] >= C.EDGAR_START_YEAR].copy()
    conn = C.wrds_connect()
    ccm = pd.read_sql(
        """SELECT lpermno AS permno, gvkey, linkdt, linkenddt FROM crsp.ccmxpf_lnkhist
           WHERE linktype IN ('LU','LC') AND linkprim IN ('P','C')""", conn)
    comp = pd.read_sql("SELECT gvkey, cik FROM comp.company WHERE cik IS NOT NULL", conn)
    conn.close()
    ccm["gvkey"] = ccm["gvkey"].astype(str).str.zfill(6)
    comp["gvkey"] = comp["gvkey"].astype(str).str.zfill(6)
    ccm["linkdt"] = pd.to_datetime(ccm["linkdt"])
    ccm["linkenddt"] = pd.to_datetime(ccm["linkenddt"]).fillna(pd.Timestamp("2030-01-01"))
    # Pick the CCM link NEAREST the offer date (distance 0 if the offer falls inside the
    # link window). An IPO's Compustat link often starts at the first fiscal year-end,
    # i.e. after the offer date, so a strict "valid at the offer date" filter would drop
    # ~half the IPOs; nearest-link recovers them while keeping the right gvkey.
    e = ev.merge(ccm, on="permno", how="inner").merge(comp, on="gvkey", how="inner")
    before = (e["linkdt"] - e["offer_date"]).dt.days.clip(lower=0)
    after = (e["offer_date"] - e["linkenddt"]).dt.days.clip(lower=0)
    e["_dist"] = before + after
    e = e.sort_values(["permno", "_dist"]).drop_duplicates("permno")
    e["cik"] = pd.to_numeric(e["cik"], errors="coerce").astype("Int64")
    return e.dropna(subset=["cik"]).drop_duplicates("permno")[
        ["permno", "offer_date", "offer_year", "name", "cik"]]


def _all_424b(cik: int) -> list[tuple]:
    """All 424B filings for a CIK as (form, filingDate, accession, primaryDocument),
    reading both the recent block and any older shards."""
    sub_dir = C.EDGAR_DIR / "sub"
    j = json.loads(_cached(sub_dir / f"CIK{cik:010d}.json",
                           f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
    out = []

    def _harvest(block):
        forms = block.get("form", [])
        for i in range(len(forms)):
            if forms[i].startswith("424B"):
                out.append((forms[i], block["filingDate"][i],
                            block["accessionNumber"][i], block["primaryDocument"][i]))

    _harvest(j["filings"]["recent"])
    for shard in j["filings"].get("files", []):
        sj = json.loads(_cached(sub_dir / shard["name"],
                                f"https://data.sec.gov/submissions/{shard['name']}"))
        _harvest(sj)
    return out


# Ordered: explicit price-row labels first (prose and the fixed-width underwriting
# tables used in 1990s ASCII prospectuses, e.g. "Price to Public ..... $ 15.00"),
# then a generic "Per Share ... $X" table fallback. First plausible match wins.
_PATS = [
    r"price to (?:the )?public[^$]{0,80}?\$\s*([0-9]{1,3}\.[0-9]{2})",
    r"public offering price (?:of |is )?\$\s*([0-9]{1,3}\.[0-9]{2})",
    r"initial public offering price (?:of |is )?\$\s*([0-9]{1,3}\.[0-9]{2})",
    r"\$\s*([0-9]{1,3}\.[0-9]{2})\s+per\s+share",
    r"public offering price[^$]{0,80}?\$\s*([0-9]{1,3}\.[0-9]{2})",
    r"initial public offering price[^$]{0,80}?\$\s*([0-9]{1,3}\.[0-9]{2})",
    r"per\s+share[^$]{0,80}?\$\s*([0-9]{1,3}\.[0-9]{2})",
]


def parse_offer_price(html: str):
    txt = re.sub(r"<[^>]+>", " ", html)
    txt = txt.replace("&nbsp;", " ").replace("&#160;", " ").replace("&#36;", "$")
    txt = re.sub(r"\s+", " ", txt)[:25000]      # cover page only
    for p in _PATS:
        m = re.search(p, txt, re.I)
        if m:
            v = float(m.group(1))
            if 1.0 <= v <= 999:
                return v
    return None


def offer_price_for(cik: int, offer: dt.date):
    rows = _all_424b(cik)
    if not rows:
        return None, None, None
    # prefer the IPO prospectus forms, nearest the offer date
    rows.sort(key=lambda r: (0 if r[0] in ("424B4", "424B1") else 1,
                             abs((dt.date.fromisoformat(r[1]) - offer).days)))
    form, fdate, acc, doc = rows[0]
    if abs((dt.date.fromisoformat(fdate) - offer).days) > C.EDGAR_DATE_WINDOW:
        return None, form, fdate
    accnd = acc.replace("-", "")
    data = f"https://www.sec.gov/Archives/edgar/data/{cik}"
    # primaryDocument is often empty for pre-2001 filings -> use the full submission text
    # file, which lives at the CIK level under the DASHED accession (not the no-dash folder).
    url = f"{data}/{accnd}/{doc}" if doc else f"{data}/{acc}.txt"
    html = _cached(C.EDGAR_DIR / "doc" / f"{acc}.txt", url, byte_limit=C.EDGAR_DOC_BYTES)
    return parse_offer_price(html), form, fdate


def crsp_first_close() -> pd.Series:
    dsf = pd.read_parquet(C.DATA_INTERIM / "dsf.parquet")[["permno", "date", "prc"]]
    dsf = dsf.dropna(subset=["prc"]).sort_values(["permno", "date"])
    return dsf.groupby("permno")["prc"].first().abs().rename("crsp_first_close")


def main():
    print("STAGE 10: recover IPO offer prices from SEC 424B prospectuses (1996+)")
    C.EDGAR_DIR.mkdir(parents=True, exist_ok=True)
    firms = build_cik_map()
    n = len(firms)
    print(f"  IPOs >= {C.EDGAR_START_YEAR} with a CIK: {n:,}")
    check(n > 1000, "mapped a substantial 1996+ sample to CIKs")

    recs = []
    for k, r in enumerate(firms.itertuples(), 1):
        try:
            op, form, fdate = offer_price_for(int(r.cik), r.offer_date.date())
        except Exception:
            op, form, fdate = None, None, None
        recs.append({"permno": r.permno, "offer_year": r.offer_year, "name": r.name,
                     "cik": int(r.cik), "form": form, "filing_date": fdate,
                     "offer_price": op})
        if k % 250 == 0:
            got = sum(1 for x in recs if x["offer_price"])
            print(f"    {k}/{n} processed, {got} offer prices parsed")
    out = pd.DataFrame(recs)

    # first-day return + plausibility screen against the CRSP close we already hold
    out = out.merge(crsp_first_close(), on="permno", how="left")
    out["edgar_fdr"] = out["crsp_first_close"] / out["offer_price"] - 1
    plausible = out["edgar_fdr"].between(C.EDGAR_FDR_LO, C.EDGAR_FDR_HI)
    out["kept"] = out["offer_price"].notna() & plausible
    n_parsed = int(out["offer_price"].notna().sum())
    n_kept = int(out["kept"].sum())
    print(f"  parsed {n_parsed}/{n} ({n_parsed/n:.0%}); kept {n_kept} after plausibility screen")
    out.to_parquet(C.DATA_PROCESSED / "edgar_offer_prices.parquet")

    kept = out[out["kept"]].copy()

    # ---- validation 1: annual first-day return vs Ritter IPOALL -----------------
    rit = load_ritter_ipoall()
    rann = (rit[rit["year"].between(C.EDGAR_START_YEAR, C.SAMPLE_END_YEAR)]
            .groupby("year").apply(
                lambda g: np.average(g["firstday_ret"].dropna(),
                                     weights=g.loc[g["firstday_ret"].dropna().index, "net"]
                                     .fillna(0) + 1e-9) if g["firstday_ret"].notna().any()
                else np.nan, include_groups=False).rename("ritter_pct"))
    eann = kept.groupby("offer_year").agg(
        edgar_mean=("edgar_fdr", lambda x: x.mean() * 100),
        edgar_med=("edgar_fdr", lambda x: x.median() * 100),
        n=("permno", "size"))
    comp = pd.concat([rann, eann], axis=1).dropna(subset=["ritter_pct", "edgar_mean"])
    corr_mean = np.corrcoef(comp["edgar_mean"], comp["ritter_pct"])[0, 1]
    print(f"  validation vs Ritter IPOALL (annual mean first-day): corr = {corr_mean:.3f}")

    # ---- validation 2: vs CRSP-only first-day return ----------------------------
    fd = pd.read_parquet(C.DATA_PROCESSED / "firm_bhar_daily.parquet")[["permno", "ret_day1"]]
    j = kept.merge(fd, on="permno", how="inner")
    corr_crsp = j[["edgar_fdr", "ret_day1"]].corr().iloc[0, 1]

    # ---- coverage / summary by era ----------------------------------------------
    rows = []
    for a, b in [(1996, 1999), (2000, 2009), (2010, 2021), (1996, 2021)]:
        f_all = firms[firms["offer_year"].between(a, b)]
        f_kept = kept[kept["offer_year"].between(a, b)]
        rows.append({"era": f"{a}-{b}", "n_ipos": len(f_all), "n_offer_prices": len(f_kept),
                     "coverage": len(f_kept) / max(len(f_all), 1),
                     "mean_fdr": f_kept["edgar_fdr"].mean(),
                     "median_fdr": f_kept["edgar_fdr"].median()})
    cov = pd.DataFrame(rows)
    cov.to_csv(C.OUTPUT / "edgar_table.csv", index=False)
    print("  coverage / first-day returns by era:")
    for r in rows:
        print(f"    {r['era']}: {r['n_offer_prices']}/{r['n_ipos']} "
              f"({r['coverage']:.0%})  mean {r['mean_fdr']:.1%}  median {r['median_fdr']:.1%}")

    # ---- markdown ---------------------------------------------------------------
    cf = cov.copy()
    cf["coverage"] = cf["coverage"].map(lambda v: f"{v:.0%}")
    for c in ["mean_fdr", "median_fdr"]:
        cf[c] = cf[c].map(lambda v: f"{v:.1%}")
    for c in ["n_ipos", "n_offer_prices"]:
        cf[c] = cf[c].map(lambda v: f"{int(v):,}")
    md = [
        "# IPO offer prices from SEC 424B prospectuses (1996+)\n",
        "_Closes the post-1984 offer-price gap (stages 8-9) with the authoritative source: "
        "the final Rule 424(b) prospectus. We parse the offer price off the cover and splice "
        "it onto the CRSP first-day close to get a true first-day (initial) return._\n",
        f"- **Parsed an offer price for {n_parsed:,} of {n:,}** 1996-2021 IPOs with a CIK "
        f"({n_parsed/n:.0%}); **{n_kept:,} kept** after a plausibility screen against the "
        "CRSP first-day close.",
        f"- **Validates against Ritter:** the annual mean first-day return tracks Ritter's "
        f"published IPOALL series with correlation **{corr_mean:.2f}**.",
        f"- **CRSP alone still can't see it:** for the same firms the CRSP-only first-day "
        f"return correlates only **{corr_crsp:.2f}** with the EDGAR-offer-based return — the "
        "underpricing is the offer->open move, outside CRSP, exactly as in #1/#3.\n",
        "## Coverage & first-day returns by era\n",
        cf.to_markdown(index=False),
        "\n**Notes.** EDGAR electronic coverage starts ~1996, so this complements (not "
        "replaces) Ritter's 1975-84 offer prices. Offer prices are parsed from the 424B "
        "cover; a small share of filings put the price only in the underwriting table or use "
        "non-standard layouts and are skipped. Raw filings are cached under "
        "`data/interim/edgar/` so re-runs are fast.\n",
        "![EDGAR first-day returns](ipo_edgar_figure.png)\n",
    ]
    (C.OUTPUT / "edgar_table.md").write_text("\n".join(md) + "\n")
    print("  wrote output/edgar_table.{csv,md}")

    # ---- figure -----------------------------------------------------------------
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(comp.index, comp["ritter_pct"], color="C0", lw=2, label="Ritter IPOALL first-day")
    ax1.plot(comp.index, comp["edgar_mean"], color="C3", lw=2,
             label="EDGAR offer → CRSP close (mean)")
    ax1.axhline(0, color="0.7", lw=0.8)
    ax1.set_title(f"EDGAR first-day returns track Ritter (corr {corr_mean:.2f})")
    ax1.set_xlabel("IPO year"); ax1.set_ylabel("mean first-day return (%)")
    ax1.legend(frameon=False)
    yr_n = kept.groupby("offer_year").size()
    ax2.bar(yr_n.index, yr_n.values, color="C2", width=0.9)
    ax2.set_title("Offer prices recovered from EDGAR, by year")
    ax2.set_xlabel("IPO year"); ax2.set_ylabel("firms with a parsed offer price")
    fig.suptitle("IPO offer prices from SEC 424B prospectuses (issue follow-up)", fontsize=13)
    fig.tight_layout()
    fig.savefig(C.OUTPUT / "ipo_edgar_figure.png", dpi=130)
    print("  wrote output/ipo_edgar_figure.png")


if __name__ == "__main__":
    main()
