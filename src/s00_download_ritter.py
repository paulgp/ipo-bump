"""Stage 0: fetch Ritter's source files if not already present.

Downloads two files from Jay Ritter's site:
  - IPO-age.xlsx : the event list (offer dates, CRSP permnos) used to build the sample.
  - IPOALL.xlsx  : Ritter's published monthly IPO counts and average first-day returns,
                   used in stage 7 to validate our constructed measures against his.

A collaborator can also download either manually into data/raw/.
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


if __name__ == "__main__":
    main()
