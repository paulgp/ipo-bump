"""Stage 0: fetch Ritter's IPO-age file if not already present.

A collaborator can also download it manually from RITTER_URL into data/raw/.
"""
from __future__ import annotations
import urllib.request
from . import config as C


def main():
    if C.RITTER_FILE.exists():
        print(f"  Ritter file already present: {C.RITTER_FILE}")
        return
    print(f"  downloading {C.RITTER_URL} -> {C.RITTER_FILE}")
    req = urllib.request.Request(C.RITTER_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(C.RITTER_FILE, "wb") as f:
        f.write(r.read())
    print(f"  saved {C.RITTER_FILE.stat().st_size} bytes")


if __name__ == "__main__":
    main()
