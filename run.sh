#!/usr/bin/env bash
# Single entry point: reproduces the table and figure from scratch.
# Requires: a WRDS account reachable via a .pgpass file, and Python deps
# (pip install -r requirements.txt). The Ritter file is auto-downloaded.
#
# Point libpq at your .pgpass (host:port:dbname:user:password). Defaults to the
# repo-local ./.pgpass if PGPASSFILE is unset.
set -euo pipefail
cd "$(dirname "$0")"
export PGPASSFILE="${PGPASSFILE:-$(pwd)/.pgpass}"

echo "== Stage 0: fetch Ritter data =="      ; python3 -m src.s00_download_ritter
echo "== Stage 1: load Ritter events =="     ; python3 -m src.s01_load_ritter
echo "== Stage 2: match to CRSP =="          ; python3 -m src.s02_match_crsp
echo "== Stage 3: pull CRSP returns =="      ; python3 -m src.s03_pull_crsp
echo "== Stage 3b: pull CRSP daily =="        ; python3 -m src.s03b_pull_crsp_daily
echo "== Stage 4: compute BHAR/CAR =="       ; python3 -m src.s04_compute_returns
echo "== Stage 4b: daily reconstruction =="   ; python3 -m src.s04b_compute_returns_daily
echo "== Stage 5: BHAR table + figure =="     ; python3 -m src.s05_results
echo "== Stage 5b: daily results =="          ; python3 -m src.s05b_daily_results
echo "== Stage 6: CAR analysis =="            ; python3 -m src.s06_car_analysis
echo "== Stage 7: validate vs Ritter =="      ; python3 -m src.s07_validate_ritter
echo "== Stage 8: Ritter offer-price first-day =="; python3 -m src.s08_ritter_offer_price
echo "== Stage 9: Capital IQ first-day =="     ; python3 -m src.s09_capitaliq_firstday
echo "== Stage 10: SEC 424B offer prices =="   ; python3 -m src.s10_edgar_offer_price
echo "== Stage 11: unified first-day series ==" ; python3 -m src.s11_unified_firstday
echo "== DONE. See output/results_table.md (BHAR), output/car_table.md (CAR), output/daily_results_table.md (issue #3), output/ritter_validation_table.md (issue #1), first-day returns: output/offer_price_table.md + output/capitaliq_table.md + output/edgar_table.md + output/unified_firstday_table.md, and the figures =="
