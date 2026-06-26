"""Stage 0: fetch Ritter's source files if not already present.

Downloads two files from Jay Ritter's site:
  - IPO-age.xlsx : the event list (offer dates, CRSP permnos) used to build the sample.
  - IPOALL.xlsx  : Ritter's published monthly IPO counts and average first-day returns,
                   used in stage 7 to validate our constructed measures against his.
  - IPO2609.xls  : Ritter's 1975-1984 firm-level database with per-firm OFFER PRICES,
                   used in stage 8 to recover true first-day (initial) returns.

A collaborator can also download any of these manually into data/raw/.
"""
from __future__ import annotations
import urllib.request
from . import config as C


def _fetch(url: str, dest) -> None:
    if dest.exists():
        print(f"  already present: {dest}")
        return
    print(f"  downloading {url} -> {dest}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
        f.write(r.read())
    print(f"  saved {dest.stat().st_size} bytes")


def main():
    _fetch(C.RITTER_URL, C.RITTER_FILE)
    _fetch(C.RITTER_IPOALL_URL, C.RITTER_IPOALL_FILE)
    _fetch(C.RITTER_IPO2609_URL, C.RITTER_IPO2609_FILE)  # offer prices, 1975-84 (s08)


if __name__ == "__main__":
    main()
