"""Central configuration. The ONLY place with environment-specific paths/params.

No other module should hardcode absolute paths or analysis parameters.
"""
from __future__ import annotations
import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths (all relative to the repo root so there are no hardcoded absolute paths)
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
DATA_RAW = ROOT / "data" / "raw"
DATA_INTERIM = ROOT / "data" / "interim"
DATA_PROCESSED = ROOT / "data" / "processed"
OUTPUT = ROOT / "output"
for _d in (DATA_RAW, DATA_INTERIM, DATA_PROCESSED, OUTPUT):
    _d.mkdir(parents=True, exist_ok=True)

# Ritter source file (collaborator downloads this; see README)
RITTER_FILE = DATA_RAW / "IPO-age.xlsx"
RITTER_SHEET = "1975-2025"
RITTER_URL = "https://site.warrington.ufl.edu/ritter/files/IPO-age.xlsx"

# Ritter's published monthly IPO series (counts + average first-day returns).
# Used by s07 to validate our constructed measures against Ritter's own.
RITTER_IPOALL_FILE = DATA_RAW / "IPOALL.xlsx"
RITTER_IPOALL_SHEET = "IPOALL"
RITTER_IPOALL_URL = "https://site.warrington.ufl.edu/ritter/files/IPOALL.xlsx"

# Ritter's 1975-1984 firm-level IPO database ("IPO2609"), the only public Ritter file
# that carries per-firm OFFER PRICES. Used by s08 to recover true first-day returns.
# Prices are stored as scaled integers: op (offer price) = value/1e3, pr1 (first
# aftermarket price) = value/1e5; perm = CRSP permno (999 if not CRSP-listed).
RITTER_IPO2609_FILE = DATA_RAW / "IPO2609.xls"
RITTER_IPO2609_SHEET = "ipo2609"
RITTER_IPO2609_URL = "https://site.warrington.ufl.edu/ritter/files/2016/01/IPO2609.xls"
IPO2609_OP_SCALE = 1e3       # op  format 7.3  -> dollars = op / 1e3
IPO2609_PR1_SCALE = 1e5      # pr1 format 9.5  -> dollars = pr1 / 1e5

# ---------------------------------------------------------------------------
# WRDS connection — credentials come from a .pgpass file, never from code.
# Point libpq at the repo-local .pgpass via PGPASSFILE, or rely on ~/.pgpass.
# ---------------------------------------------------------------------------
PGPASS = os.environ.get("PGPASSFILE", str(ROOT / ".pgpass"))


def wrds_connect():
    """Return a psycopg2 connection using the .pgpass file (no creds in code)."""
    import psycopg2
    with open(PGPASS) as f:
        # format: host:port:dbname:user:password
        host, port, dbname, user, pw = f.read().strip().split(":")
    return psycopg2.connect(host=host, port=port, dbname=dbname,
                            user=user, password=pw, connect_timeout=120)


# ---------------------------------------------------------------------------
# Analysis parameters (see DECISIONS.md for the rationale behind each)
# ---------------------------------------------------------------------------
# Sample period for the long-run BHAR analysis. End at 2021 so every cohort has
# a full 36-month post-IPO window given CRSP monthly data through 2024-12.
SAMPLE_START_YEAR = 1975
SAMPLE_END_YEAR = 2021

HORIZON_MONTHS = 36          # 3-year aftermarket horizon (Loughran-Ritter)
EVENT_MONTH_START = 1        # accumulate from the month AFTER the IPO month
                             # (excludes the first-day pop / underpricing)

# Share-code filter: 10/11 = U.S. ordinary common shares (drop ADRs, REITs,
# closed-end funds, units, foreign).
SHRCD_KEEP = (10, 11)

# Performance-related delisting handling (Shumway 1997 / Shumway-Warther 1999):
# if the delisting return is missing for a performance-related delist, impute.
DLRET_IMPUTE = -0.30
# CRSP delisting codes treated as performance-related (200=mergers are NOT):
# 500 and 520-584 are the standard "dropped / liquidation / price too low" set.
def is_perf_delist(dlstcd: int) -> bool:
    return dlstcd == 500 or (520 <= dlstcd <= 584)

CRSP_MONTHLY_MAX = "2024-12-31"  # logged from the live instance, asserted in code

# ---------------------------------------------------------------------------
# Daily-data reconstruction (issue #3). We pull CRSP DAILY returns and aggregate
# them up to monthly. Unlike the monthly file, daily CRSP carries a return from
# the first trading day, so the IPO (event) month is recoverable -- the analysis
# can start at event month 0 instead of month 1.
# ---------------------------------------------------------------------------
DAILY_PULL_MONTHS = 40       # per-firm daily window: offer .. offer+40 months
                             # (>36 so the 36th event month is fully covered)
HFREQ_TRADING_DAYS = 63      # high-frequency CAAR horizon (~3 months of trading days)
DAILY_PULL_BATCH = 1500      # permnos per WRDS query (bounded VALUES-join)
CRSP_DAILY_MAX = "2024-12-31"

# ---------------------------------------------------------------------------
# SEC EDGAR 424B prospectus crawl (stage 10) -- recover IPO offer prices for the
# 1996+ era (the gap Ritter's IPO2609 (<=1984) and Capital IQ leave). EDGAR's
# electronic filing coverage effectively begins in 1996.
# ---------------------------------------------------------------------------
EDGAR_START_YEAR = 1996
EDGAR_DIR = DATA_INTERIM / "edgar"           # on-disk cache (git-ignored)
# SEC fair-access policy requires a descriptive User-Agent with a contact address.
EDGAR_UA = "ipo-bump research (paulgp@gmail.com)"
EDGAR_SLEEP = 0.12                           # seconds between requests (<10/s SEC cap)
EDGAR_DOC_BYTES = 800_000                    # Range-fetch only the cover (cuts bandwidth)
EDGAR_DATE_WINDOW = 14                       # 424B must be within N days of the offer date
# Accept a parsed offer price only if CRSP first-day close / offer is in this band
# (screens parse errors -- e.g. grabbing an underwriting discount instead of the price).
EDGAR_FDR_LO, EDGAR_FDR_HI = -0.85, 4.0
