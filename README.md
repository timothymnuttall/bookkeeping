# Farm bookkeeping → accounts

Python pipeline that turns **Bank of Ireland statement PDFs** into classified bank
transactions in **SQLite**, cash-layer **ODS** workbooks, and (Stage 1 scaffolding)
draft **cash journals**. Longer-term goal: Irish Form 11 for a farm sole trader
(thoroughbred breeding / farming), accrual basis.

**Status (2026-08):** cash layer is live (parse → SQLite → ODS). Stage 1 accounts
pack for **2024** is draft-complete (M1–M7 + Losses_CF). YE close and **2025
openings** roll-forward are implemented. Form 11 (M8) later. See
[`docs/HOW_TO_GENERATE_ACCOUNTS.md`](docs/HOW_TO_GENERATE_ACCOUNTS.md) and
[`docs/INPUTS_INVENTORY_2024.md`](docs/INPUTS_INVENTORY_2024.md).

**Runbook:** [`docs/HOW_TO_GENERATE_ACCOUNTS.md`](docs/HOW_TO_GENERATE_ACCOUNTS.md)
— step-by-step CLI to produce cash ODS + `Accounts_YYYY.ods` for accountant review.

---

## Layout

Code lives in `bookkeeping/`. Each accounting year is a **sibling** folder:

```text
accounts/
  bookkeeping/                 ← this repo
  2025/
    collateral/                ← PDFs, YAML, Sprint 1 rule CSVs, stock/BS packs
    output/                    ← generated ODS / review CSVs
  2024/ …                      ← prior years
```

Run the CLI from the **`accounts/`** root so relative paths in
`2025/collateral/bookkeepingColumns.yaml` resolve
(`database_path: ./bookkeeping/database/bookkeeping.sqlite3`).

---

## Quick start

```bash
cd /home/tim/development/accounts   # accounts root, not bookkeeping/

# Default: parse PDFs → sync rules → store year → ODS from SQLite
python3 bookkeeping/main.py \
  --config 2025/collateral/bookkeepingColumns.yaml \
  --year 2025

# Regen ODS from DB only (no PDF parse)
python3 bookkeeping/main.py \
  --config 2025/collateral/bookkeepingColumns.yaml \
  --year 2025 --regen-from-db

# Sync Sprint 1 CSVs into SQLite masters
python3 bookkeeping/main.py \
  --config 2025/collateral/bookkeepingColumns.yaml \
  --year 2025 --sync-rules

# Draft cash journals from bank rows (DRAFT until LOCKED)
python3 bookkeeping/main.py \
  --config 2025/collateral/bookkeepingColumns.yaml \
  --year 2025 --post-journals

# Lock / unlock classifications for a year (after spot-check / accountant feedback)
python3 bookkeeping/main.py \
  --config 2024/collateral/bookkeepingColumns.yaml \
  --year 2024 --lock-year

python3 bookkeeping/main.py \
  --config 2024/collateral/bookkeepingColumns.yaml \
  --year 2024 --unlock-year

# Export accounts pack from SQLite (Milestones + Opening_TB + … + P&L + BS)
python3 bookkeeping/main.py \
  --config 2024/collateral/bookkeepingColumns.yaml \
  --year 2024 --export-accounts

# Post DRAFT YE stock movement journals (farming + HIT)
python3 bookkeeping/main.py \
  --config 2024/collateral/bookkeepingColumns.yaml \
  --year 2024 --post-stock-journals

# Post DRAFT YE FA depreciation (provisional YE 2023 rates)
python3 bookkeeping/main.py \
  --config 2024/collateral/bookkeepingColumns.yaml \
  --year 2024 --post-fa-journals

# Post DRAFT YE BS leads (debtors / accruals / loans)
python3 bookkeeping/main.py \
  --config 2024/collateral/bookkeepingColumns.yaml \
  --year 2024 --post-bs-leads-journals

# YE close P&L/drawings → capital, then roll openings to next year
python3 bookkeeping/main.py \
  --config 2024/collateral/bookkeepingColumns.yaml \
  --year 2024 --post-closing-journals
python3 bookkeeping/main.py \
  --config 2024/collateral/bookkeepingColumns.yaml \
  --year 2024 --roll-forward-openings --to-year 2025
```

Optional: `--debug`, `--review-report`, `--locked-only` (with `--post-journals`),
`--ods-from-memory` (legacy escape hatch).

Provisional imports (not opening TB):

```bash
python3 bookkeeping/import_provisional_2023_tax.py --db bookkeeping/database/bookkeeping.sqlite3
python3 bookkeeping/import_provisional_2023_bs_leads.py --db bookkeeping/database/bookkeeping.sqlite3
```

Tests (from `bookkeeping/`):

```bash
cd bookkeeping
python3 -m unittest discover -s . -p 'test_*.py'
```

---

## What the code does now

| Layer | Behaviour |
| --- | --- |
| **Parse** | PDF → `Transaction` via `Parser` / `StatementPage` / `PageTransactions` |
| **Classify** | Sprint 1 CSVs → `TransactionMapper` (description + classification rules) |
| **Store** | Frozen `Transaction` fields 1:1 in SQLite (`SCHEMA_VERSION` 3) |
| **Cash reports** | `ODSWriter` reads **from SQLite** (source of truth), not from parse memory |
| **Rules sync** | `csv_db_sync.RulesCsvSync` loads year CSVs into masters |
| **Journals** | `accounts.JournalPoster` builds balanced DR/CR cash entries (draft) |
| **Openings** | `opening_balances` table exists but is **empty** until 2024 pack |

Debit/credit are **not** stored on `Transaction` — only on journal lines.

---

## Documentation map

| Doc | Contents |
| --- | --- |
| [docs/CLASS_DIAGRAM.md](docs/CLASS_DIAGRAM.md) | Domain / pipeline classes |
| [docs/FLOW_DIAGRAM.md](docs/FLOW_DIAGRAM.md) | Runtime flows (parse, regen, journals) |
| [docs/DB_SCHEMA.md](docs/DB_SCHEMA.md) | As-built SQLite schema (v3) |
| [docs/TRANSACTION_MODEL_FROZEN.md](docs/TRANSACTION_MODEL_FROZEN.md) | Frozen bank `Transaction` fields |
| [docs/PHASE2_PROGRESS.md](docs/PHASE2_PROGRESS.md) | Living sprint log |
| [docs/STAGE1_ACCOUNTS_PLAN.md](docs/STAGE1_ACCOUNTS_PLAN.md) | Accounts Stage 1 plan + gates |
| [docs/accounts_period_prereqs.md](docs/accounts_period_prereqs.md) | Input readiness checklist |
| [docs/ACCOUNTANT_REVIEW_2024.md](docs/ACCOUNTANT_REVIEW_2024.md) | Workings note for accountant review (2024) |
| [docs/INPUTS_INVENTORY_2024.md](docs/INPUTS_INVENTORY_2024.md) | **2024** inputs (first accounts year) |
| [docs/INPUTS_INVENTORY_2025.md](docs/INPUTS_INVENTORY_2025.md) | 2025 inputs (after 2024 close) |

---

## Key modules

| Module | Role |
| --- | --- |
| `main.py` | CLI orchestration |
| `parser.py` | YAML + PDF orchestration |
| `statement_page.py` / `page_transactions.py` | Page/line extraction |
| `transaction.py` | Frozen bank event model |
| `transaction_mapper.py` | Classification from CSVs |
| `transaction_manager.py` | In-memory collection |
| `sqlite_writer.py` / `sqlite_schema.py` | Persist / load / journals |
| `csv_db_sync.py` | Rule CSV → DB |
| `ods_writer.py` | Cash ODS from year data |
| `accounts/` | Period, mapper, poster, journal models |
| `review_report.py` | Classification summary / review CSV |

Legacy / unused in the main path: `ods_writer_old_ver2.py`, `ods_writer_working.py`,
`page_transactions19112025.py`, `mapping_manager.py`, `config_loader.py`.

---

## Current gate

**2024** draft pack is ready for accountant review (`Accounts_2024.ods`).  
Openings for **2025** are rolled from the draft 2024 close (re-run after journal
changes). Next: tidy suspense/loan coding + sale/CGT; then YE 2025 figures and
generalized stock/FA/BS helpers; Form 11 later.

See [docs/HOW_TO_GENERATE_ACCOUNTS.md](docs/HOW_TO_GENERATE_ACCOUNTS.md),
[docs/INPUTS_INVENTORY_2024.md](docs/INPUTS_INVENTORY_2024.md), and
[docs/accounts_period_prereqs.md](docs/accounts_period_prereqs.md).
