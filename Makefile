# Reproduce the IPO long-run abnormal-return analysis end to end.
# Usage:  make all            (runs everything; needs WRDS .pgpass + deps)
#         make deps           (install Python dependencies)
# Override the credentials file with:  make all PGPASSFILE=/path/to/.pgpass
PGPASSFILE ?= $(CURDIR)/.pgpass
export PGPASSFILE
PY = python3

.PHONY: all deps clean
all:
	$(PY) -m src.s00_download_ritter
	$(PY) -m src.s01_load_ritter
	$(PY) -m src.s02_match_crsp
	$(PY) -m src.s03_pull_crsp
	$(PY) -m src.s03b_pull_crsp_daily
	$(PY) -m src.s04_compute_returns
	$(PY) -m src.s04b_compute_returns_daily
	$(PY) -m src.s05_results
	$(PY) -m src.s05b_daily_results
	$(PY) -m src.s06_car_analysis
	$(PY) -m src.s07_validate_ritter
	$(PY) -m src.s08_ritter_offer_price
	$(PY) -m src.s09_capitaliq_firstday
	$(PY) -m src.s10_edgar_offer_price
	$(PY) -m src.s11_unified_firstday
	@echo "DONE -> output/results_table.md (BHAR), output/car_table.md (CAR), output/daily_results_table.md (issue #3), output/ritter_validation_table.md (issue #1), first-day returns: output/offer_price_table.md + output/capitaliq_table.md + output/edgar_table.md + output/unified_firstday_table.md, output/*.png"

deps:
	pip install -r requirements.txt

clean:
	rm -f data/interim/*.parquet data/processed/*.parquet
	@echo "cleaned interim/processed data (raw and outputs kept)"
