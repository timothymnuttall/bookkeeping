# Phase II Progress Log

Living document of changes made while moving bookkeeping toward accounts-production / Form 11.
Update this file as each sprint step lands.

**Branch:** `sprint1-transaction-model` (from `root`)  
**Repo:** `/home/tim/development/accounts/bookkeeping`  
**Last updated:** 2026-08-17

---

## Continuity principle

Default reporting path (cut over 2026-08-10):

`PDF → parse → SQLite → ODSWriter`

Escape hatch: `--ods-from-memory` writes ODS from the parse without reading the DB.  
Regen without PDFs: `--regen-from-db`.

---

## Target architecture (reminder)

```text
PDF
  → Parser
  → Transaction objects
  → Classifier
  → SQLite (source of truth — schema v2 MVP)
  → ODS Bookkeeping Report
  → Accounting Module
  → Form 11
```

Business model first; database second. No debit/credit on `Transaction` (journals later).

---

## Sprint 1 status

| Step | Status | Summary |
| --- | --- | --- |
| 1. Extend `Transaction` | Done | Accounting fields + legacy shims + unit tests |
| 2. Three CSV mapping files | Done | description / classification / counterparties + mapper wiring |
| 3–4. Classifier + review flags | Done | `classify()` fills Transaction; confidence / review status |
| 5. Freeze Transaction model | **Done** | [`docs/TRANSACTION_MODEL_FROZEN.md`](TRANSACTION_MODEL_FROZEN.md) |
| SQLite MVP | **Done** | Schema v2 store + load; ODS cut over to read from SQLite |

---

## Change log

### 2026-08-07 — Sprint 1 Step 1: Transaction model

**Files**
- [`transaction.py`](../transaction.py) — rewritten as accounting-oriented model
- [`test_transaction.py`](../test_transaction.py) — new construction / compatibility tests

**Canonical fields added**
- Immutable-ish import: `transaction_uuid`, `amount`, `direction` (`IN`/`OUT`), `raw_description`, `normalised_description`, `source_document`, `source_page`
- Bookkeeping: `meaningful_description`, `bookkeeping_category`, `counterparty`
- Accounting: `transaction_type`, `ledger_account`, `capital_or_revenue`, `business_percentage`, `review_status`, `review_reason`, `notes`, `confidence`
- Later: `review_required` (added in Step 3)

**Compatibility (ODS path unchanged)**
- Legacy kwargs/attrs still work: `description`, `type`, `value`, `normalizedDesc`, `mapped_to_column`
- Existing getters: `get_value()`, `get_type()`, `get_description()`, `get_mapped_column()`, etc.

**Tests:** 8 construction tests (later grew with other steps).

---

### 2026-08-07 — Sprint 1 Step 2: CSV mapping trio

**New files (repo root)**
- [`description_rules.csv`](../description_rules.csv) — pattern → meaning + counterparty (+ match_type, priority, review_required)
- [`classification_rules.csv`](../classification_rules.csv) — meaning → bookkeeping_category (old ODS column), transaction_type, ledger_account, business_percentage, review_required
- [`counterparties.csv`](../counterparties.csv) — supplier/customer master

**Migrated from**
- `map_raw_to_meaning.csv`
- `map_meaning_to_column.csv`

**Legacy files kept** for configs that still point at them.

**Files**
- [`transaction_mapper.py`](../transaction_mapper.py) — prefers Sprint 1 CSVs when found next to configured legacy paths; else legacy fallback
- [`test_transaction_mapper.py`](../test_transaction_mapper.py)

**API**
- `map_description(raw) → (meaning, column)` — preserved for ODS
- `classify(raw) → ClassificationResult` — richer fields for accounting

**Note:** Ledger codes / types in `classification_rules.csv` include stubs flagged `review_required=true` where judgement is needed. Counterparty names seeded from clear patterns; refine with real statements.

---

### 2026-08-07 — Sprint 1 Steps 3–4: Wire classifier into parse path

**Files**
- [`page_transactions.py`](../page_transactions.py) — uses `mapper.classify()`; populates new Transaction fields; sets `mapped_to_column` from bookkeeping_category for ODS
- [`statement_page.py`](../statement_page.py) — passes `source_page` into `PageTransactions`
- [`transaction.py`](../transaction.py) — added `review_required`
- [`test_page_transactions.py`](../test_page_transactions.py)

**Review behaviour**
| Situation | `review_status` | `confidence` | `review_required` |
| --- | --- | --- | --- |
| Clear rule match | `AUTO_CLASSIFIED` | 100 | false |
| Match needing judgement | `AUTO_CLASSIFIED` | 40 | true |
| No rule match | `UNREVIEWED` | None | true |

**ODS continuity:** `get_mapped_column()` / `mapped_to_column` still drive spreadsheet columns.

**Tests:** 14 unit tests passing (`test_transaction`, `test_transaction_mapper`, `test_page_transactions`).

---

### 2026-08-07 — Deploy Sprint 1 CSVs into year collateral

Initially copied identical trio into each year (wrong approach — year maps differ).

**Corrected:** generate per year from that year’s legacy maps via
[`generate_sprint1_csvs.py`](../generate_sprint1_csvs.py):

```bash
python3 generate_sprint1_csvs.py --all-years /home/tim/development/accounts
# or one year:
python3 generate_sprint1_csvs.py /home/tim/development/accounts/2025/collateral
```

Each `YYYY/collateral/` now has its own `description_rules.csv` /
`classification_rules.csv` / `counterparties.csv` derived from that year’s
`map_raw_to_meaning.csv` and `map_meaning_to_column.csv`. Re-run after editing
legacy maps. Refine counterparties / ledger stubs in the year files as needed.

---

### 2026-08-07 — Fix: invalid priority when loading Sprint 1 CSVs

**Bug:** `ValueError: invalid literal for int() ... 'false'` in `TransactionMapper._load_sprint1_csvs`.

**Cause:** Some legacy `map_raw_to_meaning.csv` rows are malformed (missing columns / `subsring` typo). Regeneration wrote `false` or `subsring` into the `priority` column.

**Fix:**
- Harden [`generate_sprint1_csvs.py`](../generate_sprint1_csvs.py) — repair shifted columns, skip rows with missing meaning, coerce priority safely
- Harden [`transaction_mapper.py`](../transaction_mapper.py) — safe int parse with warning; never crash on bad priority
- Regenerated all year `collateral/` Sprint 1 CSVs

**Note:** Your debug log showed config `2021/collateral/bookkeepingColumns.yaml` but map paths pointing at `2024/collateral/…`. That is separate from this bug; worth aligning year paths in YAML when convenient.

---

### 2026-08-07 — Review report (pre-freeze)

After a successful year run with Sprint 1 CSVs:

- [`review_report.py`](../review_report.py) — classification summary + review CSV export
- [`main.py`](../main.py) — always prints classification summary; `--review-report` writes `review_items_<year>.csv` to the year output dir

```bash
python3 main.py --config ../2025/collateral/bookkeepingColumns.yaml --year 2025 --review-report
```

Use the CSV to tighten that year’s `description_rules.csv` / `classification_rules.csv`, then re-run `generate_sprint1_csvs.py` only if editing legacy maps (or edit Sprint 1 CSVs directly).

---

### 2026-08-08 — Fillable review report → apply into Sprint 1 rules

Workflow locked:

1. `python3 main.py --config ../YYYY/collateral/bookkeepingColumns.yaml --year YYYY --review-report`
2. Edit `YYYY/output/review_items_YYYY.csv`:
   - set **`apply=yes`** on rows to promote
   - correct **`pattern`**, **`meaningful_description`**, **`counterparty`**, **`counterparty_type`**, **`bookkeeping_category`**, **`transaction_type`**, **`ledger_account`**, **`business_percentage`**, **`rule_review_required`**
3. `python3 apply_review_to_rules.py --review ../YYYY/output/review_items_YYYY.csv --collateral ../YYYY/collateral`
4. Re-run step 1 — those items should leave the review queue (or shrink it)

Files:
- [`review_report.py`](../review_report.py) — fillable CSV shape
- [`apply_review_to_rules.py`](../apply_review_to_rules.py) — upserts description / classification / counterparties
- [`test_apply_review_to_rules.py`](../test_apply_review_to_rules.py)

Example loan repayment row to fill:
`apply=yes`, pattern=`to a/c 82627228 so`, meaning=`agri loan`, counterparty=`Bank of Ireland`, type=`BANK`, category=`bank int`, transaction_type=`LOAN_REPAYMENT`, ledger=`2200`

**Field value reference:** [`docs/SPRINT1_FIELD_VALUES.md`](SPRINT1_FIELD_VALUES.md)

---

### 2026-08-08 — Counterparty types: EMPLOYER, AGENT

- `EMPLOYER` — salary / wages paid to you (not farm expense)
- `AGENT` — auction houses e.g. Goffs (fees = EXPENSE, sale proceeds = INCOME; one counterparty)
- Documented in [`docs/SPRINT1_FIELD_VALUES.md`](SPRINT1_FIELD_VALUES.md); review-report suggestions updated

---

### 2026-08-08 — Employment ledger + transaction type

- Ledger **`4300`** Employment / PAYE income (non-trading; not Form 11 line 128 sales)
- Transaction type **`EMPLOYMENT_INCOME`** (does not set `capital_or_revenue=REVENUE`)
- `generate_sprint1_csvs.py` stub for meaning `salary` → `EMPLOYMENT_INCOME` / `4300` (re-run generator or edit year `classification_rules.csv` directly)
- Owner “pay yourself” remains `DRAWINGS` / `3200`; staff wages remain `6000`

---

### 2026-08-08 — Investments: ledger 1400 + INVESTMENT_SALE / PURCHASE

- Ledger **`1400`** Investments (shares / listed securities)
- Transaction types **`INVESTMENT_SALE`** and **`INVESTMENT_PURCHASE`** (CGT / capital; not trading `INCOME`)
- `CAPITAL_SALE` reserved for fixed assets; share disposals use `INVESTMENT_SALE`
- `capital_or_revenue` mapping treats investment buy/sell as `CAPITAL`
- Documented in [`docs/SPRINT1_FIELD_VALUES.md`](SPRINT1_FIELD_VALUES.md)

---

### 2026-08-09 — 2025 review triage + missing classification rows

Reviewed `2025/output/review_items_2025.csv` (852 rows): mostly `AUTO_CLASSIFIED` with `review_required` still true on rules, not true unknowns (only 11 `UNREVIEWED`).

Added missing `2025/collateral/classification_rules.csv` meanings:
`doctor`, `estate agent`, `expenses`, `horse breaking`, `horse transport`, `hose equipment`, `horse equipment`, `money transfer`, `persoanl`, `shed clearance`.

Fixed description typos: `persoanl` → `personal`, `hose equipment` → `horse equipment`.

**Next for Tim:** set `review_required=false` on classification (and description) rules you’re happy with; add rules for the 11 unmatched; re-run `--review-report`.

---

### 2026-08-09 — Incomings Salary column fix

ODS incomings matches `bookkeeping_category` to header names.  
`employment_income` did not match `Salary`, so salary/eir bonus landed in **Other Income**.

Updated `2025/collateral/classification_rules.csv` meanings `salary`, `eir`, `eir salary` → `bookkeeping_category=Salary`.

---

### 2026-08-10 — Payments-in misclassified as outgoings

Bank of Ireland statements put credits in **Payments - in**. `extract_text` collapses columns, and a hard-coded rule treated every `365 online` narrative as an outflow.

**Fixes:**
- `statement_page.py` derives IN/OUT from word X positions (Payments-out vs Payments-in vs Balance).
- Removed the blanket `365 online` → outflow rule in `page_transactions.py`.
- `365 online 24237344` description rule: `personal` → `loan repayment`; money **in** with `LOAN_REPAYMENT` becomes `LOAN_RECEIVED` / **Other Income**.

Note: the credit Tim flagged is on **28 Nov 2025** (350.00 Payments-in), not 28 Dec — same narrative appears both as out and in on different dates.

---

### 2026-08-10 — Sprint 1 Step 5: Freeze + SQLite MVP schema

**Freeze**
- [`docs/TRANSACTION_MODEL_FROZEN.md`](TRANSACTION_MODEL_FROZEN.md) — locked field list
- [`transaction.py`](../transaction.py) — marked FROZEN in module docstring

**SQLite (schema version 2)**
- [`sqlite_schema.py`](../sqlite_schema.py) — MVP nine tables + seeds
- [`sqlite_writer.py`](../sqlite_writer.py) — 1:1 upsert by `transaction_uuid`; money as `amount_cents`
- [`test_sqlite_writer.py`](../test_sqlite_writer.py)

Legacy Phase-1 `transactions` table (no uuid) is renamed to `transactions_v1_legacy` on upgrade.

---

### 2026-08-10 — ODS cutover to SQLite

Default CLI path is now:

```text
PDF → parse → SQLite upsert → load from SQLite → ODSWriter
```

- [`sqlite_writer.py`](../sqlite_writer.py) — `load_year`, `load_year_as_manager`, `row_to_transaction`
- [`ods_writer.py`](../ods_writer.py) — `write_year()`; reports still use TransactionManager API fed from DB
- [`main.py`](../main.py) — default cutover; `--regen-from-db`; `--ods-from-memory` escape hatch

```bash
# Parse, store, ODS from DB
python3 main.py --config ../2025/collateral/bookkeepingColumns.yaml --year 2025

# ODS only from existing DB
python3 main.py --config ../2025/collateral/bookkeepingColumns.yaml --year 2025 --regen-from-db
```

`database_path` in the year YAML is required for the default and regen paths.

---

### 2026-08-10 — Fix: re-run duplicated SQLite transactions

Upsert keyed on parse-time random `transaction_uuid`, so each re-run inserted a full new copy (~2× rows).

**Fix:** content-addressed stable UUIDs (`date|amount|direction|raw|source|page|occurrence`) assigned in `write_year`; orphan rows for that year are deleted after upsert. `source_document` (PDF name) now passed from `Parser` → `StatementPage`.

Re-run the normal year command once to collapse existing duplicates.

---

### 2026-08-10 — Incomings ODS sorted by date

`ODSWriter.write_incomings` now sorts inflows chronologically before writing (single-sheet workbook was following parse/DB insert order).

---

### 2026-08-10 — CSV → SQLite rules sync

[`csv_db_sync.py`](../csv_db_sync.py) loads year Sprint 1 CSVs into SQLite:

- `counterparties.csv` → `counterparties`
- `classification_rules.csv` → categories + ensure types/ledgers
- `description_rules.csv` → `description_mapping_rules` (full replace; FKs joined via classification)

Wired into default `main.py` path and `--regen-from-db`. Standalone:

```bash
python3 main.py --config ../2025/collateral/bookkeepingColumns.yaml --year 2025 --sync-rules
# or
python3 csv_db_sync.py --db database/bookkeeping.sqlite3 --collateral ../2025/collateral
```

`--skip-rules-sync` disables automatic sync.

---

### 2026-08-11 — Plan review before Stage 1 accounts

Paused Stage 1 P&L/BS coding. Re-inventoried year inputs under `accounts/`:

- Opening stock artefact present: `2024/output/Closing Stock Schedule 31.12.2024.ods`
- Opening TB / 2024 signed accounts, FA register, closing stock 2025: **not found**
- SQLite 2025 cash: 852 txns, **02 Jan–31 Dec 2025** (full year; earlier Apr–Oct note was a string-sort bug), none `LOCKED`

Docs added/updated: `INPUTS_INVENTORY_2025.md`, `accounts_period_prereqs.md`, `STAGE1_ACCOUNTS_PLAN.md`.

**Decision:** scaffold journals/COA allowed; file-ready TB/P&L/BS blocked until openings (+ FA) Ready or waived. Stock open/close artefact now **Ready** (`2025/collateral/Closing Stock Schedule 31.12.2025.ods`, sheets 2024/2025).

---

### 2026-08-11 — Stock register uploaded (opening + closing)

Canonical file: `../2025/collateral/Closing Stock Schedule 31.12.2025.ods` (sheets 2016–2025).  
Prereqs input **3** → **Ready**. Inventory and Stage 1 gate updated.

---

### 2026-08-13 — Stock BS total column locked

Opening/closing stock from `Closing Stock Schedule 31.12.2025.ods`: **BS total = lower of cost and NRV** (Tim).  
Training / activity notes on the schedule are **narrative only** — ignore for value; do not derive a separate HIT stock line from them.

---

### 2026-08-17 — Documentation pass (close / roll-forward / runbook)

Refreshed runbook and cross-links: `HOW_TO_GENERATE_ACCOUNTS.md`, accountant review,
inputs inventories 2024/2025, prereqs, Stage 1 plan, flow + class diagrams, README.
Reflects YE close + 2025 openings as implemented (DRAFT).

### 2026-08-17 — YE close + roll-forward openings

`--post-closing-journals` clears income/COS/expense (+ drawings) into capital (`ye-close:…`).  
`--roll-forward-openings --to-year 2025` loads balanced `opening_balances` for 2025 from the post-close BS  
(working DB: DR=CR **€538,698.24**, capital **€437,008.50**).  
Export P&L still uses pre-close TB so the farm result remains visible.  
Runbook: [`HOW_TO_GENERATE_ACCOUNTS.md`](HOW_TO_GENERATE_ACCOUNTS.md).

```bash
python3 -m bookkeeping.main --config ./2024/collateral/bookkeepingColumns.yaml \
  --year 2024 --post-closing-journals
python3 -m bookkeeping.main --config ./2024/collateral/bookkeepingColumns.yaml \
  --year 2024 --roll-forward-openings --to-year 2025
```

### 2026-08-17 — Docs: runbook + YE TB persistence note

[`HOW_TO_GENERATE_ACCOUNTS.md`](HOW_TO_GENERATE_ACCOUNTS.md): full CLI runbook for cash + accounts pack.  
Clarifies: closing TB is **computed** (not a SQLite table); 2025 openings come from roll-forward after YE close.

### 2026-08-16 — Losses_CF working note tab

`Accounts_2024.ods` tab **Losses_CF**: prior tax farming losses C/F + draft current-year farm P&L → indicative total (positive loss €). Also lists CA C/F and employment for context. Not a Form 11.

### 2026-08-16 — M7 Draft P&L / Balance Sheet

`Accounts_2024.ods` gains **Profit_and_Loss** and **Balance_Sheet** tabs from Draft_TB.  
Farm P&L excludes employment **4300** (shown under Financed By, like YE 2022 Salary).  
`--export-accounts` refreshes both; Milestones M7 marked done (draft).  
Known draft notes: suspense 9999, debit balances on 2000/2200/2300, investments 1400 credit.

```bash
cd /home/tim/development/accounts
python3 -m bookkeeping.main --config ./2024/collateral/bookkeepingColumns.yaml \
  --year 2024 --export-accounts
```

### 2026-08-16 — M6 Draft trial balance

`Accounts_2024.ods` gains **Draft_TB**: opening DR/CR + period journal movements → closing DR/CR per account.  
Built by `SQLiteWriter.build_draft_trial_balance` / `accounts/trial_balance.py`.  
`--export-accounts` writes the tab; Milestones M6 marked done (draft).

```bash
cd /home/tim/development/accounts
python3 -m bookkeeping.main --config ./2024/collateral/bookkeepingColumns.yaml \
  --year 2024 --export-accounts
```

### 2026-08-16 — M5 BS leads (debtors / accruals / loans)

Agreed YE 2024 closes: debtors **€17,700** (Neary); creditors/accruals **€0**; business loans **€0** (solicitor completion).  
`--post-bs-leads-journals` posts DRAFT `ye-bs:…` entries; `Accounts_2024.ods` gains **BS_leads** tab.

Also: Neary €1,000 (+ €500) reclass to debtors; Boland €47,348.09 → property completion surplus / capital 3000.

### 2026-08-15 — M4 FA register + provisional depreciation

- Additions from bank `CAPITAL_PURCHASE` (already in cash journals): equipment **€33,925.80**, motor **€6,118.99**.
- `--post-fa-journals` posts DRAFT dep only (sources `ye-fa:…`, `review_required`): equipment **€208**, motor **€563**, buildings **€0** (YE 2023 provisional rates).
- `Accounts_2024.ods` tab **FA_register**; Milestones M4 marked done (provisional).

### 2026-08-15 — M3 YE stock journals + schedule footer fix

- Stock reader takes **largest positive** amount in trailing blank footer block (total above YoY delta). Live schedule: 2023 **€138,727**, 2024 **€99,707**.
- `--post-stock-journals` posts DRAFT YE movements (sources `ye-stock:…`); cash `--post-journals` no longer deletes them.
- 2024 figures: farming **138,727 → 99,707** (−39,020); HIT **25,000 → 22,841.20** (−2,158.80) via ledger **5100**.
- `Accounts_2024.ods` gains **Stock_YE** tab; Milestones M3 marked done (draft).

```bash
python3 bookkeeping/main.py --config 2024/collateral/bookkeepingColumns.yaml \
  --year 2024 --post-stock-journals
python3 bookkeeping/main.py --config 2024/collateral/bookkeepingColumns.yaml \
  --year 2024 --export-accounts
```

### 2026-08-15 — Accounts ODS export (`--export-accounts`)

CLI dumps SQLite `opening_balances` to `YYYY/output/Accounts_{year}.ods`:
- tab **Milestones** (M1–M8 checklist)
- tab **Opening_TB** (YE 2023 TB as 1 Jan openings)

```bash
cd /home/tim/development/accounts
python3 bookkeeping/main.py \
  --config 2024/collateral/bookkeepingColumns.yaml \
  --year 2024 --export-accounts
```

Also: `SQLiteWriter.load_opening_balances`, `accounts/accounts_ods.py`, `test_accounts_ods.py`.  
Cash incomings/outgoings remain the M1 view; this workbook is the accounts-layer view.

### 2026-08-14 — `--lock-year` / `--unlock-year` CLI

`main.py --lock-year` sets `review_status=LOCKED` for all SQLite txns in `--year`.  
`--unlock-year` sets those LOCKED rows back to **REVIEWED** (for accountant corrections).  
Full PDF re-parse still overwrites status; use `--regen-from-db` to refresh ODS without unlocking.

---

### 2026-08-14 — Sale of fencing classification

`sale of fencing` (Niall O'Neill, €400 IN 05 Sep 2024): rule was `customers` with blank ledger.  
Set to **Other Income / INCOME / 4200**. Synced rules; patched txn; 2024 now has **0** rows missing ledger.

---

### 2026-08-13 — Entity address corrected

Working entity for accounts docs: **Timothy Nuttall, Beacon Stud, Kilcappagh, Cloneygowan, Co. Offaly** (sole trader, thoroughbred breeding and farming). Updated `ACCOUNTANT_REVIEW_2024.md` and `accounts_period_prereqs.md`.

---

### 2026-08-13 — 2024 openings from YE 2023 Trial Balance

Source: `2024/collateral/Trial Balance Year Ended 31.12.2023.xlsx`.  
Tim confirmed horse farming opening stock = **TB €138,727** (not schedule €83,060).

Replaced suspense-plug openings with full BS closings (17 lines, DR=CR €459,422.75): bank, prize bonds, loans, accruals, FA cost + accum. dep., stock farming + HIT, capital €280,202.05. No 9999 plug.

```bash
python3 bookkeeping/import_opening_balances_2024.py --db bookkeeping/database/bookkeeping.sqlite3
```

---

### 2026-08-13 — Provisional 2024 opening balances seeded

Superseded by YE 2023 TB import above (was leads + stock €83,060 + suspense plug).

---

### 2026-08-13 — Unmatched credits were labelled Drawings

`TransactionMapper.classify()` defaults unmatched rows to category **Drawings**. ODS incomings still used `direction=IN`, so `incomings.ods` looked right, but the review CSV showed Drawings (e.g. `CHQM CR …` €356.48 on 25 Jan 2024).

Fix in `page_transactions.py`: unmatched **inflows** default to **Other Income**; unmatched outflows stay Drawings. Still `UNREVIEWED` until a description rule is added.

---

### 2026-08-13 — Pivot: build 2024 accounts first

First accounts-production year is **2024** (not 2025). Completing 2024 produces openings for 2025.

Inventory: [`INPUTS_INVENTORY_2024.md`](INPUTS_INVENTORY_2024.md). Prereqs / Stage 1 plan updated.

**Update:** openings now from YE 2023 TB (see entry above) — bank/loans/capital no longer blocked. Remaining for file-ready 2024: YE 2024 debtors/creditors/loan closes (or waivers), cash LOCKED, YE journals / stock movement / reports.

---

### 2026-08-13 — Docs: class diagram + changelog for openings

Updated [`CLASS_DIAGRAM.md`](CLASS_DIAGRAM.md) for `OpeningBalanceLine`, `accounts/openings.py`, `accounts/stock_schedule.py`, `import_opening_balances_2024.py`, and `SQLiteWriter.replace_opening_balances`.

Added accountant-facing workings note: [`ACCOUNTANT_REVIEW_2024.md`](ACCOUNTANT_REVIEW_2024.md).

---

### 2026-08-11 — Architecture docs while waiting on 2024 pack

Refreshed [`README.md`](../README.md) and added:

- [`CLASS_DIAGRAM.md`](CLASS_DIAGRAM.md)
- [`FLOW_DIAGRAM.md`](FLOW_DIAGRAM.md)
- [`DB_SCHEMA.md`](DB_SCHEMA.md) (as-built v3; points older design doc at it)

No code changes. Next accounts Slice B waits on 2024 signed accounts / opening TB.

---

### 2026-08-11 — 2023 tax submission (provisional, not opening TB)

Uploaded: `2025/collateral/Income Tax Submission 2023.xlsx.ods`.  
This is Form 11 / tax comps, **not** a balance sheet or trial balance — cannot seed `opening_balances` TB.

Imported into `provisional_inputs` via `import_provisional_2023_tax.py`: tax loss C/F, CA C/F, FA cost clues. Replace when real 2023/2024 accounts arrive.

---

### 2026-08-11 — 2023 BS lead schedules (provisional, not opening TB)

Uploaded: `2025/collateral/Balance Sheet Lead Schedules.xlsx.ods` (sheets: Fixed Assets, FA Additions & Disposals, Farming Stock, Horses in Training Stock, Debtors, Creditors).

YE **2023** closings imported to `provisional_inputs` via `import_provisional_2023_bs_leads.py` (examples: land NBV €209,463.25; farming stock €135,821; HIT €25,000; debtors €356.48; creditors €1,557). **Not** written to `opening_balances` — incomplete (no cash/loans/capital) and wrong year for 1 Jan 2025.

Prereqs input **2** / FA → **Partial**. File-ready TB still **NO-GO** until 2024 signed accounts (or full openings).

---

New package [`accounts/`](../accounts/): `AccountingPeriod`, `BookkeepingToLedgerMapper`, `JournalPoster`.  
SQLite **schema v3**: `accounting_periods`, `journal_entries`, `journal_lines`, empty `opening_balances`.  
CLI: `--post-journals` (draft from bank txns; `--locked-only` optional).

```bash
python3 main.py --config ../2025/collateral/bookkeepingColumns.yaml --year 2025 --post-journals
```

Does **not** produce a file-ready TB/P&L/BS (2024 openings / full FA roll-forward still missing).

---

## Not done yet (planned)

- [x] Freeze Transaction field list after real PDF year run / spot-checks
- [x] SQLite schema as 1:1 store of frozen Transaction (MVP nine tables)
- [x] Cut over ODSWriter to read from SQLite (continuity gate)
- [x] Seed/sync description_mapping_rules + counterparties from year CSVs
- [x] Plan review before Stage 1 (inputs inventory + gating) — 2026-08-11
- [x] Accounts Stage 1 scaffolding: AccountingPeriod, COA seeds, journals from bank txns (draft)
- [x] Full-year 2025 SQLite ingest (Jan–Dec; 852 txns) — still need LOCKED review
- [ ] Opening TB from 2024 final accounts (blocking for balanced TB/P&L/BS)
- [ ] FA roll-forward 2024→2025 (YE 2023 FA lead now provisional) / YE 2025 debtors & creditors packs
- [ ] File-ready TB, P&L, balance sheet
- [ ] Tax adjustments → Form 11 extract

### Stage 1 go / no-go (2026-08-11)

| Slice | Decision |
| --- | --- |
| Scaffold journals / COA / period | **GO** (draft only; TB may not balance) |
| File-ready P&L / BS / Form 11 | **NO-GO** until opening TB + stock (+ FA) Ready or waived |

Inventory: [`INPUTS_INVENTORY_2025.md`](INPUTS_INVENTORY_2025.md) · Prereqs: [`accounts_period_prereqs.md`](accounts_period_prereqs.md) · Stage 1 plan: [`STAGE1_ACCOUNTS_PLAN.md`](STAGE1_ACCOUNTS_PLAN.md)

---

## How to run / verify

### Year folder layout (actual deployment)

Code lives in `bookkeeping/`. Each accounting year is a sibling folder:

```text
accounts/
  bookkeeping/                 ← application code (this repo)
  2021/ … 2025/
    collateral/                ← inputs for that year
      bookkeepingColumns.yaml
      map_raw_to_meaning.csv
      map_meaning_to_column.csv
      *.pdf
      description_rules.csv    ← Sprint 1 (must live here to be used)
      classification_rules.csv
      counterparties.csv
    output/                    ← ODS (and later reports)
```

Typical run:

```bash
cd /home/tim/development/accounts/bookkeeping
git checkout sprint1-transaction-model
python3 main.py --config ../2025/collateral/bookkeepingColumns.yaml --year 2025
# ODS regen without PDF:
# python3 main.py --config ../2025/collateral/bookkeepingColumns.yaml --year 2025 --regen-from-db
```

**Important:** `TransactionMapper` auto-loads the Sprint 1 CSV trio from the **same directory as the legacy map paths** in that year’s YAML (`YYYY/collateral/`).  
Generate (or regenerate) them from **that year’s** maps — do not blindly copy one shared set:

```bash
python3 generate_sprint1_csvs.py --all-years /home/tim/development/accounts
```

### Unit tests (code repo)

```bash
cd /home/tim/development/accounts/bookkeeping
python3 -m unittest test_transaction test_transaction_mapper test_page_transactions test_sqlite_writer -v
```

---

## Download

This file lives at:

`docs/PHASE2_PROGRESS.md`

In Cursor / VS Code: open it → right-click → download, or copy from the repo.  
Or from a terminal:

```bash
cp /home/tim/development/accounts/bookkeeping/docs/PHASE2_PROGRESS.md ~/Downloads/
```
