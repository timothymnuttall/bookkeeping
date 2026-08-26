#!/usr/bin/env python3
"""
sqlite_schema.py
----------------
MVP SQLite schema (nine tables) aligned to the frozen Transaction model.

Schema version 2 replaces the Phase-1 flat archive table.
"""

from __future__ import annotations

SCHEMA_VERSION = 3

# Seed rows for transaction_types (affects_profit_loss: 1/0)
TRANSACTION_TYPE_SEEDS = [
    ("INCOME", "Trading income", 1),
    ("EMPLOYMENT_INCOME", "Employment / PAYE income", 0),
    ("EXPENSE", "Trading expense", 1),
    ("INTEREST", "Loan or bank interest", 1),
    ("BANK_CHARGE", "Bank charges / fees", 1),
    ("CAPITAL_PURCHASE", "Capital purchase", 0),
    ("CAPITAL_SALE", "Capital asset sale", 0),
    ("INVESTMENT_SALE", "Sale of shares / investments", 0),
    ("INVESTMENT_PURCHASE", "Purchase of shares / investments", 0),
    ("LOAN_RECEIVED", "Loan received", 0),
    ("LOAN_REPAYMENT", "Loan capital repayment", 0),
    ("DRAWINGS", "Drawings", 0),
    ("CAPITAL_INTRODUCED", "Capital introduced", 0),
    ("TRANSFER", "Account transfer", 0),
    ("INTERNAL_TRANSFER", "Internal transfer", 0),
    ("TAX_PAYMENT", "Tax payment", 0),
    ("UNKNOWN", "Not yet classified", 0),
]

# Minimal chart seeds (code, name, type, normal_balance)
LEDGER_ACCOUNT_SEEDS = [
    ("1000", "Bank", "ASSET", "DEBIT"),
    ("1010", "Cash", "ASSET", "DEBIT"),
    ("1100", "Trade debtors", "ASSET", "DEBIT"),
    ("1200", "Livestock / bloodstock", "ASSET", "DEBIT"),
    ("1210", "Horses in training stock", "ASSET", "DEBIT"),
    ("1400", "Investments", "ASSET", "DEBIT"),
    ("1500", "Plant and machinery", "ASSET", "DEBIT"),
    ("1509", "Accumulated depreciation - equipment", "ASSET", "CREDIT"),
    ("1510", "Motor vehicles", "ASSET", "DEBIT"),
    ("1519", "Accumulated depreciation - motor", "ASSET", "CREDIT"),
    ("1520", "Freehold land and residence", "ASSET", "DEBIT"),
    ("1530", "Farm buildings", "ASSET", "DEBIT"),
    ("1539", "Accumulated depreciation - farm buildings", "ASSET", "CREDIT"),
    ("2000", "Trade creditors", "LIABILITY", "CREDIT"),
    ("2010", "Accruals", "LIABILITY", "CREDIT"),
    ("2200", "Bank loans", "LIABILITY", "CREDIT"),
    ("2210", "BOI term loan (land)", "LIABILITY", "CREDIT"),
    ("2220", "BOI mortgage (house)", "LIABILITY", "CREDIT"),
    ("2230", "Credit Union loan", "LIABILITY", "CREDIT"),
    ("2300", "Tax / CGT payable", "LIABILITY", "CREDIT"),
    ("3000", "Owner capital", "CAPITAL", "CREDIT"),
    ("3200", "Drawings", "CAPITAL", "DEBIT"),
    ("4000", "Horse sales", "INCOME", "CREDIT"),
    ("4200", "Other trading income", "INCOME", "CREDIT"),
    ("4300", "Employment income", "INCOME", "CREDIT"),
    ("5010", "Horse feed", "COST_OF_SALES", "DEBIT"),
    ("5020", "Veterinary", "COST_OF_SALES", "DEBIT"),
    ("5030", "Farrier", "COST_OF_SALES", "DEBIT"),
    ("5100", "Stock movement (open/close adjustment)", "COST_OF_SALES", "DEBIT"),
    ("5210", "Depreciation - equipment", "EXPENSE", "DEBIT"),
    ("5220", "Depreciation - motor vehicles", "EXPENSE", "DEBIT"),
    ("5230", "Depreciation - farm buildings", "EXPENSE", "DEBIT"),
    ("6000", "Wages (staff)", "EXPENSE", "DEBIT"),
    ("6100", "Professional fees", "EXPENSE", "DEBIT"),
    ("6200", "Motor expenses", "EXPENSE", "DEBIT"),
    ("6300", "Repairs and maintenance", "EXPENSE", "DEBIT"),
    ("6600", "Bank interest and charges", "EXPENSE", "DEBIT"),
    ("6700", "Insurance", "EXPENSE", "DEBIT"),
    ("6800", "Bad debts / debtor write-offs", "EXPENSE", "DEBIT"),
    ("9999", "Suspense / review", "ASSET", "DEBIT"),
]

DDL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_versions (
    version     INTEGER PRIMARY KEY,
    applied_at  TEXT NOT NULL,
    notes       TEXT
);

CREATE TABLE IF NOT EXISTS source_documents (
    id                INTEGER PRIMARY KEY,
    document_uuid     TEXT NOT NULL UNIQUE,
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

CREATE TABLE IF NOT EXISTS bank_accounts (
    id                INTEGER PRIMARY KEY,
    account_uuid      TEXT NOT NULL UNIQUE,
    bank_name         TEXT,
    account_name      TEXT,
    account_number    TEXT,
    iban              TEXT,
    currency          TEXT NOT NULL DEFAULT 'EUR',
    active            INTEGER NOT NULL DEFAULT 1,
    notes             TEXT
);

CREATE TABLE IF NOT EXISTS counterparties (
    id                  INTEGER PRIMARY KEY,
    counterparty_uuid   TEXT NOT NULL UNIQUE,
    name                TEXT NOT NULL UNIQUE,
    counterparty_type   TEXT
        CHECK (
            counterparty_type IN (
                'SUPPLIER', 'CUSTOMER', 'AGENT', 'BANK',
                'REVENUE', 'OWNER', 'EMPLOYER', 'OTHER'
            )
            OR counterparty_type IS NULL
        ),
    tax_reference       TEXT,
    phone               TEXT,
    email               TEXT,
    active              INTEGER NOT NULL DEFAULT 1,
    notes               TEXT
);

CREATE TABLE IF NOT EXISTS bookkeeping_categories (
    id          INTEGER PRIMARY KEY,
    code        TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL UNIQUE,
    description TEXT,
    active      INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS transaction_types (
    id                  INTEGER PRIMARY KEY,
    code                TEXT NOT NULL UNIQUE,
    name                TEXT NOT NULL,
    affects_profit_loss INTEGER NOT NULL,
    description         TEXT
);

CREATE TABLE IF NOT EXISTS ledger_accounts (
    id                  INTEGER PRIMARY KEY,
    account_code        TEXT NOT NULL UNIQUE,
    account_name        TEXT NOT NULL,
    account_type        TEXT NOT NULL
        CHECK (
            account_type IN (
                'ASSET', 'LIABILITY', 'CAPITAL',
                'INCOME', 'EXPENSE', 'COST_OF_SALES'
            )
        ),
    normal_balance      TEXT NOT NULL
        CHECK (normal_balance IN ('DEBIT', 'CREDIT')),
    parent_account_id   INTEGER REFERENCES ledger_accounts(id),
    active              INTEGER NOT NULL DEFAULT 1,
    requires_tax_review INTEGER NOT NULL DEFAULT 0,
    notes               TEXT
);

CREATE TABLE IF NOT EXISTS description_mapping_rules (
    id                     INTEGER PRIMARY KEY,
    pattern                TEXT NOT NULL,
    match_type             TEXT NOT NULL
        CHECK (
            match_type IN ('EXACT', 'NORMALISED', 'CONTAINS', 'REGEX')
        ),
    meaningful_description TEXT NOT NULL,
    counterparty_id        INTEGER REFERENCES counterparties(id),
    category_id            INTEGER REFERENCES bookkeeping_categories(id),
    transaction_type_id    INTEGER REFERENCES transaction_types(id),
    ledger_account_id      INTEGER REFERENCES ledger_accounts(id),
    priority               INTEGER NOT NULL DEFAULT 100,
    active                 INTEGER NOT NULL DEFAULT 1,
    review_required        INTEGER NOT NULL DEFAULT 0,
    created_at             TEXT NOT NULL,
    updated_at             TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    id                      INTEGER PRIMARY KEY,
    transaction_uuid        TEXT NOT NULL UNIQUE,
    transaction_date        TEXT NOT NULL,
    year                    INTEGER,
    month                   TEXT,
    day                     INTEGER,
    amount_cents            INTEGER NOT NULL,
    direction               TEXT NOT NULL
        CHECK (direction IN ('IN', 'OUT')),
    raw_description         TEXT NOT NULL,
    normalised_description  TEXT,
    meaningful_description  TEXT,
    -- Denormalised 1:1 with frozen Transaction (faithful store)
    bookkeeping_category    TEXT,
    counterparty            TEXT,
    transaction_type        TEXT,
    ledger_account          TEXT,
    capital_or_revenue      TEXT
        CHECK (
            capital_or_revenue IN ('CAPITAL', 'REVENUE', 'UNKNOWN')
            OR capital_or_revenue IS NULL
        ),
    business_percentage     INTEGER DEFAULT 100
        CHECK (business_percentage BETWEEN 0 AND 100),
    review_status           TEXT NOT NULL DEFAULT 'UNREVIEWED'
        CHECK (
            review_status IN (
                'UNREVIEWED', 'AUTO_CLASSIFIED', 'REVIEWED', 'LOCKED'
            )
        ),
    review_required         INTEGER NOT NULL DEFAULT 0,
    review_reason           TEXT,
    notes                   TEXT,
    source_document         TEXT,
    source_page             INTEGER,
    confidence              INTEGER,
    balance_cents           INTEGER,
    mapped_to_column        TEXT,
    -- Optional FK enrichment
    counterparty_id         INTEGER REFERENCES counterparties(id),
    category_id             INTEGER REFERENCES bookkeeping_categories(id),
    ledger_account_id       INTEGER REFERENCES ledger_accounts(id),
    transaction_type_id     INTEGER REFERENCES transaction_types(id),
    source_document_id      INTEGER REFERENCES source_documents(id),
    bank_account_id         INTEGER REFERENCES bank_accounts(id),
    created_at              TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transaction_classification_history (
    id                  INTEGER PRIMARY KEY,
    transaction_id      INTEGER NOT NULL REFERENCES transactions(id),
    changed_at          TEXT NOT NULL,
    field_name          TEXT NOT NULL,
    old_value           TEXT,
    new_value           TEXT,
    changed_by          TEXT,
    reason              TEXT
);

CREATE INDEX IF NOT EXISTS idx_transactions_date
    ON transactions(transaction_date);
CREATE INDEX IF NOT EXISTS idx_transactions_year_dir
    ON transactions(year, direction);
CREATE INDEX IF NOT EXISTS idx_transactions_review
    ON transactions(review_status, review_required);
"""

# Stage 1 journal scaffolding (additive; applied when SCHEMA_VERSION >= 3)
DDL_V3 = """
CREATE TABLE IF NOT EXISTS accounting_periods (
    id                  INTEGER PRIMARY KEY,
    label               TEXT NOT NULL UNIQUE,
    start_date          TEXT NOT NULL,
    end_date            TEXT NOT NULL,
    tax_year            INTEGER NOT NULL,
    trade_name          TEXT NOT NULL,
    accounting_basis    TEXT NOT NULL
        CHECK (accounting_basis IN ('accrual', 'cash')),
    status              TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'open', 'closed')),
    created_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS journal_entries (
    id                          INTEGER PRIMARY KEY,
    entry_uuid                  TEXT NOT NULL UNIQUE,
    period_id                   INTEGER NOT NULL
        REFERENCES accounting_periods(id),
    entry_date                  TEXT NOT NULL,
    narration                   TEXT NOT NULL,
    source_transaction_uuid     TEXT NOT NULL UNIQUE,
    status                      TEXT NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT', 'POSTED', 'VOID')),
    review_required             INTEGER NOT NULL DEFAULT 0,
    created_at                  TEXT NOT NULL,
    updated_at                  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS journal_lines (
    id                  INTEGER PRIMARY KEY,
    journal_entry_id    INTEGER NOT NULL
        REFERENCES journal_entries(id) ON DELETE CASCADE,
    line_no             INTEGER NOT NULL,
    account_code        TEXT NOT NULL,
    debit_cents         INTEGER NOT NULL DEFAULT 0,
    credit_cents        INTEGER NOT NULL DEFAULT 0,
    memo                TEXT,
    UNIQUE (journal_entry_id, line_no)
);

CREATE INDEX IF NOT EXISTS idx_journal_entries_period
    ON journal_entries(period_id);
CREATE INDEX IF NOT EXISTS idx_journal_entries_date
    ON journal_entries(entry_date);
CREATE INDEX IF NOT EXISTS idx_journal_lines_account
    ON journal_lines(account_code);

CREATE TABLE IF NOT EXISTS opening_balances (
    id                  INTEGER PRIMARY KEY,
    period_id           INTEGER NOT NULL
        REFERENCES accounting_periods(id),
    account_code        TEXT NOT NULL,
    debit_cents         INTEGER NOT NULL DEFAULT 0,
    credit_cents        INTEGER NOT NULL DEFAULT 0,
    notes               TEXT,
    UNIQUE (period_id, account_code)
);
"""
