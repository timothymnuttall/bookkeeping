# Bookkeeping SQLite Database Design

> **As-built schema:** see [`DB_SCHEMA.md`](DB_SCHEMA.md) (schema version 3).
> This file is the earlier design proposal and may diverge from the live DB.

## Purpose

This document defines the proposed SQLite database design for Phase II of the bookkeeping and accounting application.

The database is intended to become the persistent source of truth for categorised transactions while preserving the existing bookkeeping workflow until SQLite-backed reporting is proven equivalent.

## Core tables

### `transactions`

One row for each incoming or outgoing bank transaction.

```sql
CREATE TABLE transactions (
    id                  INTEGER PRIMARY KEY,
    transaction_reference TEXT UNIQUE,

    transaction_date    TEXT NOT NULL,
    amount_cents        INTEGER NOT NULL,
    direction           TEXT NOT NULL
                        CHECK (direction IN ('IN', 'OUT')),

    raw_description     TEXT NOT NULL,
    normalised_description TEXT,
    meaningful_description TEXT,

    counterparty_id     INTEGER,
    category_id         INTEGER,
    ledger_account_id   INTEGER,
    transaction_type_id INTEGER,

    capital_or_revenue  TEXT
                        CHECK (
                            capital_or_revenue IN
                            ('CAPITAL', 'REVENUE', 'UNKNOWN')
                        ),

    business_percentage INTEGER DEFAULT 100,

    review_status       TEXT NOT NULL DEFAULT 'UNREVIEWED',
    review_required     INTEGER NOT NULL DEFAULT 0,
    review_reason       TEXT,
    notes               TEXT,

    source_document_id  INTEGER,
    source_page         INTEGER,
    source_row_reference TEXT,

    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);
```

Store money as integer cents where practical:

```text
€425.30 → 42530
```

The original bank description should never be overwritten.

---

### `source_documents`

Stores information about each imported bank statement.

```sql
CREATE TABLE source_documents (
    id                INTEGER PRIMARY KEY,
    filename          TEXT NOT NULL,
    file_hash         TEXT NOT NULL UNIQUE,
    document_type     TEXT NOT NULL DEFAULT 'BANK_STATEMENT',
    bank_name         TEXT,
    account_reference TEXT,
    statement_start   TEXT,
    statement_end     TEXT,
    imported_at       TEXT NOT NULL,
    parser_version    TEXT,
    notes             TEXT
);
```

A transaction can link back to its source PDF and page. The file hash helps prevent duplicate imports.

---

### `counterparties`

Stores suppliers, customers and other organisations.

```sql
CREATE TABLE counterparties (
    id                INTEGER PRIMARY KEY,
    name              TEXT NOT NULL,
    counterparty_type TEXT,
    tax_reference     TEXT,
    phone             TEXT,
    email             TEXT,
    active            INTEGER NOT NULL DEFAULT 1,
    notes             TEXT
);
```

Example:

```text
Counterparty: ABC Veterinary Clinic
Meaning: Veterinary services
```

These should remain separate concepts.

---

### `bookkeeping_categories`

Retains the categories used by the existing bookkeeping application.

```sql
CREATE TABLE bookkeeping_categories (
    id          INTEGER PRIMARY KEY,
    code        TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL UNIQUE,
    description TEXT,
    active      INTEGER NOT NULL DEFAULT 1
);
```

Example categories:

| Code | Name |
|---|---|
| VET | Veterinary |
| FEED | Horse Feed |
| FARRIER | Farrier |
| MOTOR | Motor |
| PHONE | Phone/Internet |
| BANK_CHARGE | Bank Charges |
| DRAWINGS | Drawings |
| SUNDRY | Sundry |

---

### `transaction_types`

Defines what kind of financial event occurred.

```sql
CREATE TABLE transaction_types (
    id                  INTEGER PRIMARY KEY,
    code                TEXT NOT NULL UNIQUE,
    name                TEXT NOT NULL,
    affects_profit_loss INTEGER NOT NULL,
    description         TEXT
);
```

Example values:

| Code | Name | Affects P&L |
|---|---|---:|
| INCOME | Trading income | 1 |
| EXPENSE | Trading expense | 1 |
| CAPITAL_PURCHASE | Capital purchase | 0 |
| CAPITAL_SALE | Capital asset sale | 0 |
| LOAN_RECEIVED | Loan received | 0 |
| LOAN_REPAYMENT | Loan capital repayment | 0 |
| INTEREST | Loan or bank interest | 1 |
| DRAWINGS | Drawings | 0 |
| CAPITAL_INTRODUCED | Capital introduced | 0 |
| TRANSFER | Account transfer | 0 |
| TAX_PAYMENT | Tax payment | 0 |
| UNKNOWN | Not yet classified | 0 |

---

## Formal accounting tables

### `ledger_accounts`

Contains the chart of accounts used by Phase II.

```sql
CREATE TABLE ledger_accounts (
    id                  INTEGER PRIMARY KEY,
    account_code        TEXT NOT NULL UNIQUE,
    account_name        TEXT NOT NULL,
    account_type        TEXT NOT NULL,
    normal_balance      TEXT NOT NULL,
    parent_account_id   INTEGER,
    active              INTEGER NOT NULL DEFAULT 1,
    requires_tax_review INTEGER NOT NULL DEFAULT 0,
    notes               TEXT,

    FOREIGN KEY (parent_account_id)
        REFERENCES ledger_accounts(id)
);
```

Example accounts:

| Code | Account |
|---|---|
| 1000 | Bank |
| 1200 | Horse stock |
| 1500 | Plant and machinery |
| 2000 | Trade creditors |
| 2200 | Bank loans |
| 3000 | Owner's capital |
| 3200 | Drawings |
| 4000 | Horse sales |
| 5010 | Horse feed |
| 5020 | Veterinary |
| 5030 | Farrier |
| 6200 | Motor expenses |
| 6600 | Bank interest and charges |

---

### `category_ledger_mappings`

Maps current bookkeeping categories onto formal ledger accounts.

```sql
CREATE TABLE category_ledger_mappings (
    id                  INTEGER PRIMARY KEY,
    category_id         INTEGER NOT NULL,
    transaction_type_id INTEGER,
    ledger_account_id   INTEGER NOT NULL,
    priority            INTEGER NOT NULL DEFAULT 100,
    active              INTEGER NOT NULL DEFAULT 1,
    review_required     INTEGER NOT NULL DEFAULT 0
);
```

Examples:

```text
Veterinary + Expense → 5020 Veterinary
Diesel + Expense → 6200 Motor expenses
Drawings + Drawings → 3200 Drawings
Tractor + Capital Purchase → 1500 Plant and machinery
```

---

## Grouping and business events

### `transaction_groups`

Represents one broader business event involving multiple transactions.

```sql
CREATE TABLE transaction_groups (
    id              INTEGER PRIMARY KEY,
    group_reference TEXT UNIQUE,
    group_type      TEXT,
    description     TEXT NOT NULL,
    event_date      TEXT,
    status          TEXT NOT NULL DEFAULT 'OPEN',
    notes           TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
```

Example:

```text
Group: GRP-2025-0017
Description: Purchase of 2025 filly at Goffs
```

Related transactions might include purchase price, commission, veterinary inspection, transport and insurance.

---

### `transaction_group_members`

A many-to-many relationship between transactions and transaction groups.

```sql
CREATE TABLE transaction_group_members (
    transaction_group_id  INTEGER NOT NULL,
    transaction_id        INTEGER NOT NULL,
    role                  TEXT,
    allocated_amount_cents INTEGER,

    PRIMARY KEY (
        transaction_group_id,
        transaction_id
    )
);
```

This allows one invoice, such as transport, to relate to several horses or events.

---

## Links to horses, assets and loans

### `transaction_entity_links`

```sql
CREATE TABLE transaction_entity_links (
    id                    INTEGER PRIMARY KEY,
    transaction_id        INTEGER NOT NULL,
    entity_type           TEXT NOT NULL,
    entity_reference      TEXT NOT NULL,
    relationship_type     TEXT,
    allocated_amount_cents INTEGER,
    notes                 TEXT
);
```

This supports:

```text
One transaction → several horses
One horse → several transactions
One loan repayment → one loan
One machinery payment → one fixed asset
```

---

## Mapping and audit tables

### `description_mapping_rules`

Replaces or supplements the existing CSV mapping.

```sql
CREATE TABLE description_mapping_rules (
    id                     INTEGER PRIMARY KEY,
    pattern                TEXT NOT NULL,
    match_type             TEXT NOT NULL,
    meaningful_description TEXT NOT NULL,
    counterparty_id        INTEGER,
    category_id            INTEGER,
    transaction_type_id    INTEGER,
    ledger_account_id      INTEGER,
    priority               INTEGER NOT NULL DEFAULT 100,
    active                 INTEGER NOT NULL DEFAULT 1,
    review_required        INTEGER NOT NULL DEFAULT 0,
    created_at             TEXT NOT NULL,
    updated_at             TEXT NOT NULL
);
```

Example:

```text
Pattern: pos abc vets <>
Meaning: Veterinary
Counterparty: ABC Veterinary Clinic
Category: VET
Transaction type: EXPENSE
Ledger account: 5020
```

---

### `transaction_classification_history`

Maintains an audit trail of classification changes.

```sql
CREATE TABLE transaction_classification_history (
    id                   INTEGER PRIMARY KEY,
    transaction_id       INTEGER NOT NULL,
    previous_category_id INTEGER,
    new_category_id      INTEGER,
    previous_ledger_id   INTEGER,
    new_ledger_id        INTEGER,
    previous_type_id     INTEGER,
    new_type_id          INTEGER,
    changed_at           TEXT NOT NULL,
    changed_by           TEXT NOT NULL,
    reason               TEXT
);
```

This records who changed a classification, when, and why.

---

### `transaction_notes`

Optional table for multiple review notes.

```sql
CREATE TABLE transaction_notes (
    id             INTEGER PRIMARY KEY,
    transaction_id INTEGER NOT NULL,
    note_type      TEXT,
    note_text      TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    created_by     TEXT
);
```

---

## Reconciliation tables

### `bank_accounts`

```sql
CREATE TABLE bank_accounts (
    id                INTEGER PRIMARY KEY,
    account_name      TEXT NOT NULL,
    bank_name         TEXT,
    account_reference TEXT,
    currency_code     TEXT NOT NULL DEFAULT 'EUR',
    active            INTEGER NOT NULL DEFAULT 1
);
```

---

### `bank_reconciliations`

```sql
CREATE TABLE bank_reconciliations (
    id                      INTEGER PRIMARY KEY,
    bank_account_id         INTEGER NOT NULL,
    period_end              TEXT NOT NULL,
    statement_balance_cents INTEGER NOT NULL,
    ledger_balance_cents    INTEGER,
    difference_cents        INTEGER,
    status                  TEXT NOT NULL DEFAULT 'DRAFT',
    completed_at            TEXT,
    completed_by            TEXT,

    UNIQUE (bank_account_id, period_end)
);
```

---

## Recommended minimum viable schema

Start with:

```text
1. source_documents
2. bank_accounts
3. transactions
4. counterparties
5. bookkeeping_categories
6. transaction_types
7. ledger_accounts
8. description_mapping_rules
9. transaction_classification_history
```

Then add:

```text
10. transaction_groups
11. transaction_group_members
12. transaction_entity_links
```

when linking transactions to horses, fixed assets and loans.

---

## Relationship overview

```text
bank_accounts
      │
      ├── source_documents
      │         │
      │         └── transactions
      │                    │
      │                    ├── counterparty
      │                    ├── bookkeeping category
      │                    ├── transaction type
      │                    ├── ledger account
      │                    ├── classification history
      │                    ├── transaction groups
      │                    └── horses/assets/loans
      │
      └── bank reconciliations
```

---

## Important design principles

### Preserve imported source data

These values should be treated as immutable after import:

```text
transaction date
amount
direction
raw description
source document
source page
```

Corrections should be recorded separately or through an audit trail.

### Do not use bank description as a unique identifier

Duplicate detection should consider combinations such as:

```text
source document
page
transaction sequence
date
amount
direction
raw description
```

The source PDF hash also helps prevent duplicate imports.

### Separate automatic from approved classification

A transaction can move through:

```text
UNREVIEWED
    ↓
AUTO_CLASSIFIED
    ↓
REVIEWED
    ↓
LOCKED
```

The accounting engine should ultimately rely on reviewed or locked classifications.

### Preserve the existing bookkeeping workflow during migration

The existing path remains:

```text
PDF statements
    ↓
Parser
    ↓
StatementPage
    ↓
PageTransactions
    ↓
TransactionMapper
    ↓
TransactionManager
    ↓
ODSWriter
    ↓
incoming.ods / outgoing.ods
```

SQLite is initially added in parallel:

```text
                        ┌────────────→ TransactionManager → ODSWriter
PDF → Parser → Transactions
                        └────────────→ SQLite
```

Migration principle:

> Add first, compare second, replace third.

---

## SQLite configuration

Enable foreign-key enforcement:

```sql
PRAGMA foreign_keys = ON;
```

Recommended write-ahead logging:

```sql
PRAGMA journal_mode = WAL;
```

---

## Schema versioning

```sql
CREATE TABLE schema_versions (
    version     INTEGER PRIMARY KEY,
    applied_at  TEXT NOT NULL,
    description TEXT
);
```

This supports future schema evolution.

---

## UUIDs versus integer IDs

For this project, UUIDs are probably unnecessary initially.

Use:

```sql
id INTEGER PRIMARY KEY
```

for internal relationships.

Optionally add a human-readable reference:

```sql
transaction_reference TEXT UNIQUE
```

For example:

```text
TX-2025-000001
TX-2025-000002
TX-2025-000003
```

UUIDs can be introduced later if the system needs multi-database synchronisation.

---

## Immediate development direction

Before implementing the full SQLite schema, stabilise the expanded `Transaction` model.

Existing fields should remain backward compatible:

```text
date
description
type
value
raw_description
normalizedDesc
mapped_to_column
balance
```

Phase II additions can include:

```text
counterparty
bookkeeping_category
transaction_type
ledger_account
capital_or_revenue
business_percentage
review_status
review_required
review_reason
notes
source_document
source_page
```

The existing `ODSWriter` can ignore the new fields until SQLite eventually replaces `TransactionManager` as the reporting source.

---

## Target architecture

```text
PDF
        ↓
Parser
        ↓
Transaction objects
        ↓
Classifier
        ↓
SQLite database
        ↓
        ├── Bookkeeping ODS reports
        ├── Trial balance
        ├── Profit and loss
        ├── Balance sheet
        ├── Stock schedules
        ├── Fixed asset schedules
        └── Form 11 preparation
```

SQLite eventually becomes the persistent source of truth, while the existing bookkeeping application continues to operate unchanged during migration.
