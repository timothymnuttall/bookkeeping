# SQLite schema (as-built)

**Schema version:** `3` (`sqlite_schema.SCHEMA_VERSION`)  
**Database file:** `bookkeeping/database/bookkeeping.sqlite3`  
**Source of DDL:** [`sqlite_schema.py`](../sqlite_schema.py)

This is the **implemented** schema. The older proposal in
[`bookkeeping_sqlite_database_design.md`](bookkeeping_sqlite_database_design.md)
is historical design discussion; prefer this file for what is in the DB today.

---

## Entity relationship overview

```mermaid
erDiagram
    source_documents ||--o{ transactions : "source_document_id"
    bank_accounts ||--o{ transactions : "bank_account_id"
    counterparties ||--o{ transactions : "counterparty_id"
    bookkeeping_categories ||--o{ transactions : "category_id"
    transaction_types ||--o{ transactions : "transaction_type_id"
    ledger_accounts ||--o{ transactions : "ledger_account_id"
    counterparties ||--o{ description_mapping_rules : "counterparty_id"
    bookkeeping_categories ||--o{ description_mapping_rules : "category_id"
    transaction_types ||--o{ description_mapping_rules : "transaction_type_id"
    ledger_accounts ||--o{ description_mapping_rules : "ledger_account_id"
    transactions ||--o{ transaction_classification_history : "transaction_id"

    accounting_periods ||--o{ journal_entries : "period_id"
    accounting_periods ||--o{ opening_balances : "period_id"
    journal_entries ||--|{ journal_lines : "journal_entry_id"

    source_documents {
        TEXT document_uuid UK
        TEXT filename
        TEXT file_hash UK
    }
    transactions {
        TEXT transaction_uuid UK
        TEXT transaction_date
        INTEGER year
        INTEGER amount_cents
        TEXT direction
        TEXT review_status
    }
    accounting_periods {
        TEXT label UK
        TEXT start_date
        TEXT end_date
        INTEGER tax_year
        TEXT accounting_basis
    }
    journal_entries {
        TEXT entry_uuid UK
        TEXT source_transaction_uuid UK
        TEXT status
    }
    journal_lines {
        TEXT account_code
        INTEGER debit_cents
        INTEGER credit_cents
    }
    opening_balances {
        TEXT account_code
        INTEGER debit_cents
        INTEGER credit_cents
    }
```

---

## Core cash / classification tables (v2+)

| Table | Purpose |
| --- | --- |
| `schema_versions` | Applied schema version markers |
| `source_documents` | Imported PDF identity + hash |
| `bank_accounts` | Bank account master (optional FK) |
| `counterparties` | Payee / payer master |
| `bookkeeping_categories` | ODS column / cash categories |
| `transaction_types` | INCOME, EXPENSE, DRAWINGS, … (+ `affects_profit_loss`) |
| `ledger_accounts` | Chart of accounts seeds (codes 1000…) |
| `description_mapping_rules` | Pattern → meaning / counterparty / type / ledger |
| `transactions` | **1:1 store of frozen `Transaction`** (+ optional FKs) |
| `transaction_classification_history` | Audit of classification field changes |

### `transactions` (faithful bank store)

Important columns:

| Column | Notes |
| --- | --- |
| `transaction_uuid` | Stable content-addressed id (re-runs upsert, no dupes) |
| `amount_cents` / `direction` | Canonical money; no DR/CR here |
| `review_status` | `UNREVIEWED` \| `AUTO_CLASSIFIED` \| `REVIEWED` \| `LOCKED` |
| Denormalised text fields | `bookkeeping_category`, `counterparty`, `transaction_type`, `ledger_account` mirror the frozen model |
| Optional FKs | Resolved when masters exist |

Amounts are stored in **integer cents**. Dates are text in bank format
(`DD Mon YYYY`); `year` / `month` / `day` are derived helpers.

---

## Stage 1 accounts tables (v3)

| Table | Purpose | Status |
| --- | --- | --- |
| `accounting_periods` | Calendar / tax period (default: calendar year, accrual, draft) | In use |
| `journal_entries` | Header; one per bank txn (`source_transaction_uuid` unique) | Draft cash journals |
| `journal_lines` | Balanced DR/CR lines (`account_code`, cents) | Draft cash journals |
| `opening_balances` | Opening TB per period / account | **Empty** until 2024 pack |

Journal entry `status`: `DRAFT` \| `POSTED` \| `VOID`.

---

## Additive: `provisional_inputs`

Created by import scripts (not in core DDL). Holds replaceable working notes
from 2023 tax comps and BS lead schedules — **not** an opening TB.

| Column | Role |
| --- | --- |
| `input_kind` | e.g. `TAX_LOSS_CF`, `FA_NBV`, `STOCK_YE`, `BS_GAP` |
| `reference` | Stable key within kind |
| `amount_cents` | Optional |
| `source_document` | Filename |
| `source_year` | e.g. 2023 |
| `provisional` | Always 1 until superseded |

Importers:

- `import_provisional_2023_tax.py`
- `import_provisional_2023_bs_leads.py`

---

## Seed chart of accounts (excerpt)

From `LEDGER_ACCOUNT_SEEDS` in `sqlite_schema.py`:

| Code | Name | Type |
| --- | --- | --- |
| 1000 | Bank | ASSET |
| 1100 | Trade debtors | ASSET |
| 1200 | Livestock / bloodstock | ASSET |
| 1500 | Plant and machinery | ASSET |
| 1510 | Motor vehicles | ASSET |
| 2000 | Trade creditors | LIABILITY |
| 2200 | Bank loans | LIABILITY |
| 3000 | Owner capital | CAPITAL |
| 3200 | Drawings | CAPITAL |
| 4000 / 4200 / 4300 | Trading / other / employment income | INCOME |
| 5010–5030 | Feed / vet / farrier | COST_OF_SALES |
| 9999 | Suspense / review | ASSET |

Rules sync and bank classification may add further ledger codes as needed.

---

## How schema is applied

`SQLiteWriter` applies `DDL` on connect and additive `DDL_V3` when version ≥ 3.
Bump `SCHEMA_VERSION` only when adding migrations; keep bank `Transaction`
storage 1:1 with the frozen model.
