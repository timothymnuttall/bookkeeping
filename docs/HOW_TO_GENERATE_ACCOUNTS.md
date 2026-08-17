# How to generate accounts (bookkeeping CLI)

**Audience:** Tim (and later the accountant) generating a review pack from bank PDFs + SQLite.  
**Run all commands from** `/home/tim/development/accounts` (the `accounts/` root), not from `bookkeeping/`.  
**Python:** use an environment with `pdfplumber` and `odfpy` (e.g. `/home/tim/pdfenv/bin/python3` if system `python3` lacks them).

```bash
cd /home/tim/development/accounts
# optional alias
PY=/home/tim/pdfenv/bin/python3   # or: PY=python3
```

Config path is always the year folder’s YAML, e.g. `./2024/collateral/bookkeepingColumns.yaml`.

---

## What you get

| Layer | Output | Purpose |
| --- | --- | --- |
| **Cash** | `YYYY/output/bookkeeping_incomings_*.ods`, `bookkeeping_outgoings_*.ods` | Bank book for review |
| **Review list** | `YYYY/output/review_items_YYYY.csv` | Rows needing classification attention |
| **Journals** | SQLite `journal_entries` / `journal_lines` | Double-entry behind the accounts |
| **Accounts pack** | `YYYY/output/Accounts_YYYY.ods` | Milestones, Opening_TB, Stock_YE, FA_register, BS_leads, Draft_TB, Profit_and_Loss, Balance_Sheet, Losses_CF |

Milestones **M1–M7** are the accounts-pack path. **M8 Form 11** is later.

---

## Prerequisites (before a full pack)

1. Bank PDFs + Sprint 1 rule CSVs in `YYYY/collateral/`.
2. YAML `bookkeepingColumns.yaml` pointing at the shared SQLite DB (`./bookkeeping/database/bookkeeping.sqlite3`).
3. For a **balanced accounts pack**:
   - Opening trial balance loaded for that year (`opening_balances`).
   - YE stock / FA / BS-lead figures agreed (or provisional and labelled DRAFT).
4. Do **not** invent YE debtors, creditors, loans, or stock — lock figures first, then post.

---

## Pipeline overview

```text
PDF bank statements
        ↓  main.py (default)
SQLite transactions (+ rule sync)
        ↓  --regen-from-db / default ODS write
Cash incomings/outgoings ODS
        ↓  --post-journals
Cash journals
        ↓  --post-stock / --post-fa / --post-bs-leads  (YE adjustments)
YE journals (sources ye-…)
        ↓  --export-accounts
Accounts_YYYY.ods  (TB → P&L → BS → Losses_CF)
```

Order matters: **cash journals before YE journals before export**. Re-running `--post-journals` keeps `ye-%` journals; it only rebuilds cash journals.

---

## A. Full runbook — 2024 (current working year)

Use this to regenerate everything the accountant can review for **2024**.

### A0. One-time / rare imports

Only when source files change:

```bash
# Opening TB from YE 2023 Trial Balance → opening_balances for 2024
$PY bookkeeping/import_opening_balances_2024.py \
  --db bookkeeping/database/bookkeeping.sqlite3

# Tax loss / CA C/F notes (feeds Losses_CF tab; not the opening TB)
$PY bookkeeping/import_provisional_2023_tax.py \
  --db bookkeeping/database/bookkeeping.sqlite3

# Optional: YE 2023 BS lead clues into provisional_inputs (not openings)
$PY bookkeeping/import_provisional_2023_bs_leads.py \
  --db bookkeeping/database/bookkeeping.sqlite3
```

### A1. Cash book (M1)

```bash
CFG=./2024/collateral/bookkeepingColumns.yaml

# Parse PDFs → sync rules → store 2024 txns → write cash ODS
$PY -m bookkeeping.main --config "$CFG" --year 2024

# Or refresh cash ODS only (no re-parse)
$PY -m bookkeeping.main --config "$CFG" --year 2024 --regen-from-db

# Classification issues CSV
$PY -m bookkeeping.main --config "$CFG" --year 2024 --review-report

# Rules only (after editing description/classification CSVs)
$PY -m bookkeeping.main --config "$CFG" --year 2024 --sync-rules
```

**Check:** `2024/output/bookkeeping_incomings_*.ods`, `bookkeeping_outgoings_*.ods`.

### A2. Draft cash journals

```bash
$PY -m bookkeeping.main --config "$CFG" --year 2024 --post-journals
```

Optional after spot-check:

```bash
$PY -m bookkeeping.main --config "$CFG" --year 2024 --lock-year
# later corrections:
$PY -m bookkeeping.main --config "$CFG" --year 2024 --unlock-year
```

With locks, you can restrict posting: `--post-journals --locked-only`.

### A3. Year-end adjustment journals (M3–M5)

Figures are currently **hardcoded for 2024** (`YE_2024_STOCK`, `YE_2024_FA_BASE`, `YE_2024_BS_LEADS`).

```bash
$PY -m bookkeeping.main --config "$CFG" --year 2024 --post-stock-journals
$PY -m bookkeeping.main --config "$CFG" --year 2024 --post-fa-journals
$PY -m bookkeeping.main --config "$CFG" --year 2024 --post-bs-leads-journals
```

All of these post **DRAFT** journals with sources like `ye-stock:…`, `ye-fa:…`, `ye-bs:…`.

### A4. Accounts pack for the accountant (M6–M7 + Losses_CF)

```bash
$PY -m bookkeeping.main --config "$CFG" --year 2024 --export-accounts
```

**Open:** `2024/output/Accounts_2024.ods`

| Tab | Contents |
| --- | --- |
| Milestones | M1–M8 checklist |
| Opening_TB | 1 Jan openings |
| Stock_YE | Farming + HIT open/close/movement |
| FA_register | Cost / accum / provisional dep |
| BS_leads | Debtors / accruals / loans YE |
| Draft_TB | Opening + period → closing by account |
| Profit_and_Loss | Farm trading P&L (excl. employment 4300) |
| Balance_Sheet | Assets / liabilities / capital bridge |
| Losses_CF | Tax loss C/F + current-year farm loss (working note) |

Re-run **only** `--export-accounts` after coding/journal changes if openings and YE journals are already posted.

### A4b. Where the trial balances live (SQLite)

| Balance | Stored in SQLite? | How you get it |
| --- | --- | --- |
| **1 Jan 2024 openings** | Yes — table `opening_balances` for period 2024 | `import_opening_balances_2024.py` (once); shown on Opening_TB |
| **2024 journals** | Yes — `journal_entries` / `journal_lines` | `--post-journals` + YE post flags |
| **31 Dec 2024 closing TB** | **No dedicated table** — computed from openings + journals | Draft_TB via `--export-accounts` / `build_draft_trial_balance` |
| **1 Jan 2025 openings** | **Not yet** (0 rows) | After 2024 sign-off: roll closing BS (P&L closed into capital) into `opening_balances` for 2025 — helper not built yet |

Do **not** copy Draft_TB wholesale into 2025 openings while P&L accounts are still open on the TB.

### A5. Minimal “refresh pack” (day-to-day)

If bank data and YE journals are already good:

```bash
CFG=./2024/collateral/bookkeepingColumns.yaml
$PY -m bookkeeping.main --config "$CFG" --year 2024 --post-journals
$PY -m bookkeeping.main --config "$CFG" --year 2024 --export-accounts
```

(YE `ye-%` journals are preserved across `--post-journals`.)

---

## B. 2025 — what you can run today

Cash layer is year-generic. Accounts YE helpers are **not** yet generalized.

### B1. Cash + journals (OK now)

```bash
CFG=./2025/collateral/bookkeepingColumns.yaml

$PY -m bookkeeping.main --config "$CFG" --year 2025
$PY -m bookkeeping.main --config "$CFG" --year 2025 --review-report
$PY -m bookkeeping.main --config "$CFG" --year 2025 --regen-from-db
$PY -m bookkeeping.main --config "$CFG" --year 2025 --post-journals
# optional: --lock-year after review
```

### B2. Full accounts pack (not ready yet)

Blocked until:

1. **2024 closing TB** accepted → import as **1 Jan 2025 openings**.
2. YE 2025 stock / FA / BS-lead figures locked (stock schedule artefact already exists under `2025/collateral/Closing Stock Schedule 31.12.2025.ods`).
3. Code generalized: `--post-stock-journals`, `--post-fa-journals`, `--post-bs-leads-journals` currently refuse anything except `--year 2024`.

Then the intended sequence mirrors A2–A4 with `--year 2025` and `CFG=./2025/collateral/…`.

`--export-accounts --year 2025` will refuse or be empty without openings.

---

## C. Flag cheat sheet

| Flag | Does |
| --- | --- |
| *(default)* | Parse PDFs → sync rules → SQLite → cash ODS |
| `--regen-from-db` | Cash ODS from SQLite only |
| `--sync-rules` | Sprint 1 CSVs → SQLite masters |
| `--review-report` | Write `review_items_YYYY.csv` |
| `--post-journals` | Build/replace cash journals for the year |
| `--locked-only` | With `--post-journals`, only LOCKED txns |
| `--lock-year` / `--unlock-year` | Classification lock |
| `--post-stock-journals` | YE stock movements (**2024 only** today) |
| `--post-fa-journals` | YE depreciation (**2024 only** today) |
| `--post-bs-leads-journals` | YE debtors/accruals/loans (**2024 only** today) |
| `--export-accounts` | Write `Accounts_YYYY.ods` |
| `--debug` | Verbose logs |

---

## D. What to send the accountant (2024)

1. `2024/output/Accounts_2024.ods` — primary accounts-layer pack  
2. `2024/output/bookkeeping_incomings_*.ods` + `bookkeeping_outgoings_*.ods` — cash detail  
3. Optional: `2024/output/review_items_2024.csv`  
4. Working note: [`docs/ACCOUNTANT_REVIEW_2024.md`](ACCOUNTANT_REVIEW_2024.md)

Label everything **DRAFT** until sign-off. Known open items (suspense, loan coding, farm sale/CGT) are listed on Milestones / BS draft notes / accountant review doc.

---

## E. Related docs

| Doc | Role |
| --- | --- |
| [`ACCOUNTANT_REVIEW_2024.md`](ACCOUNTANT_REVIEW_2024.md) | Locked decisions + figures for review |
| [`PHASE2_PROGRESS.md`](PHASE2_PROGRESS.md) | Living build log |
| [`INPUTS_INVENTORY_2024.md`](INPUTS_INVENTORY_2024.md) / [`INPUTS_INVENTORY_2025.md`](INPUTS_INVENTORY_2025.md) | Go/no-go inputs |
| [`STAGE1_ACCOUNTS_PLAN.md`](STAGE1_ACCOUNTS_PLAN.md) | Architecture |
| [`../README.md`](../README.md) | Quick command list |

---

*Last updated: 2026-08-16 — reflects M1–M7 draft pack + Losses_CF for 2024.*
