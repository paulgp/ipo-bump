# LOG.md — running narrative a coauthor could follow

## Stage 0 — Environment & schema discovery (2026-06-25)
- Confirmed WRDS connectivity via psycopg2 using the repo-local `.pgpass`
  (host `wrds-pgdata.wharton.upenn.edu:9737`, db `wrds`, user `psg24`). Connection OK.
- Installed the `wrds` package (3.5.0) but the pipeline talks to Postgres directly via
  psycopg2 so there are no interactive-login surprises in batch runs.
- **Enumerated CRSP schemas from `pg_namespace`** before using any table name. This instance
  exposes BOTH legacy SIZ tables (`dsf/msf`, `dsenames/msenames`, `dsedelist/msedelist`,
  `msi`) AND the newer CIZ `_v2` tables (`dsf_v2`, `stocknames_v2`, `stkdelists`, ...).
  → Decision D0: use legacy SIZ tables (see DECISIONS.md).
- Verified legacy column layouts live:
  - `crsp.msf`: permno, permco, cusip, date, prc, ret, retx, shrout, ...
  - `crsp.msenames`: permno, permco, namedt, nameendt, shrcd, exchcd, siccd, ncusip, ticker,
    comnam, cusip, ...
  - `crsp.msedelist`: permno, dlstdt, dlstcd, dlret, dlretx, ...
  - `crsp.msi`: date, vwretd, vwretx, ewretd, ewretx, sprtrn, ...
- **CRSP monthly coverage: 1925-12-31 .. 2024-12-31.** Drives the 2021 sample cutoff.

## Stage 1 — Ritter event sample
- Downloaded `IPO-age.xlsx` and `IPOALL.xlsx` from Ritter's site. `IPO-age.xlsx`
  (sheet `1975-2025`) is the firm-level event list with permnos; `IPOALL.xlsx` is only
  aggregate monthly first-day returns and is not used as the event sample.
- Raw `IPO-age` rows: 16,030 (offer dates 1975-01-30 .. 2025-12-23). 14,998 carry a numeric
  CRSP Perm (93.6%). The file lacks offer price (see DECISIONS D1 caveat).

(Subsequent stages appended below as scripts run.)
