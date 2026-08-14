# Transaction model — FROZEN (Sprint 1 Step 5)

**Status:** Frozen as of 2026-08-10  
**Source of truth in code:** [`transaction.py`](../transaction.py)  
**Allowed value lists:** [`SPRINT1_FIELD_VALUES.md`](SPRINT1_FIELD_VALUES.md)

Further field additions need an explicit decision and a progress-log entry. Do not drive schema from ad-hoc SQLite columns.

---

## Canonical fields (persist / hand off to accounts)

| Field | Type | Notes |
| --- | --- | --- |
| `transaction_uuid` | str | Stable id; generated at parse |
| `date` | str | Bank date, e.g. `28 Nov 2025` (DB: `transaction_date`) |
| `amount` | float | Absolute euros (DB: `amount_cents` integer) |
| `direction` | `IN` \| `OUT` | From statement columns / hints |
| `raw_description` | str | Immutable bank narrative |
| `normalised_description` | str | Cleaned for matching |
| `meaningful_description` | str | Bookkeeping meaning |
| `bookkeeping_category` | str | ODS-oriented category / column name |
| `counterparty` | str | Name (master detail in `counterparties`) |
| `transaction_type` | str | See field-values doc |
| `ledger_account` | str | Chart code, e.g. `5020` |
| `capital_or_revenue` | `CAPITAL` \| `REVENUE` \| `UNKNOWN` | Derived from type when parsing |
| `business_percentage` | int 0–100 | |
| `review_status` | `UNREVIEWED` \| `AUTO_CLASSIFIED` \| `REVIEWED` \| `LOCKED` | |
| `review_required` | bool | |
| `review_reason` | str | |
| `notes` | str | |
| `source_document` | str | PDF path/name |
| `source_page` | int \| None | |
| `confidence` | int 0–100 \| None | |
| `balance` | float \| None | Statement balance if captured (DB: `balance_cents`) |

Derived on the object (may be stored denormalised): `day`, `month`, `year`, `date_value`.

---

## Compatibility shims (not separate DB concepts)

| Shim | Maps to |
| --- | --- |
| `value` | `amount` |
| `type` (`inflow`/`outflow`) | `direction` |
| `description` | `meaningful_description` |
| `normalizedDesc` | `normalised_description` |
| `mapped_to_column` | usually same as `bookkeeping_category` (ODS until report cutover) |

No debit/credit on `Transaction` — journals only in the accounts layer.

---

## Explicitly out of scope (later tables)

- `transaction_group` / multi-event grouping  
- Entity links (horse, asset, loan)  
- Double-entry journal lines  

---

## SQLite mapping rule

After freeze, SQLite `transactions` is a **faithful store** of these fields (`amount` → cents). Lookup tables hold masters; FKs are optional enrichment, not a second meaning of the row.
