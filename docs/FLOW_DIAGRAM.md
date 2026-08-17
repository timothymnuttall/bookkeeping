# Flow diagrams

Runtime paths through `main.py` (2026-08). Always run from the **`accounts/`**
root so YAML-relative paths resolve.

## Default path — PDF → SQLite → ODS

```mermaid
flowchart TD
    A[CLI: main.py --config --year] --> B[Parser loads YAML]
    B --> C[Open each PDF with pdfplumber]
    C --> D[StatementPage per page]
    D --> E[PageTransactions extract lines]
    E --> F[TransactionMapper classify]
    F --> G[TransactionManager in memory]
    G --> H{--skip-rules-sync?}
    H -->|no| I[RulesCsvSync: CSVs → SQLite masters]
    H -->|yes| J[SQLiteWriter.write_year]
    I --> J
    J --> K[SQLiteWriter.load_year_as_manager]
    K --> L[ODSWriter.write_year]
    L --> M[Outgoings + Incomings ODS in year/output]
    K --> N{--review-report?}
    N -->|yes| O[review_items_YEAR.csv]
```

SQLite is the **source of truth** for ODS on this path. Re-parse overwrites /
upserts the year via stable content-addressed UUIDs (no duplicate rows on re-run).

## Regen reports from DB only

```mermaid
flowchart LR
    A[CLI: --regen-from-db] --> B[Require database_path]
    B --> C[Optional RulesCsvSync]
    C --> D[load_year_as_manager]
    D --> E[ODSWriter.write_year]
```

No PDF parse. Use after classification tweaks or when only reports need refresh.

## Post draft cash journals

```mermaid
flowchart TD
    A[CLI: --post-journals] --> B[Load year transactions from SQLite]
    B --> C{--locked-only?}
    C -->|yes| D[Filter review_status = LOCKED]
    C -->|no| E[Allow AUTO_CLASSIFIED / others as DRAFT]
    D --> F[JournalPoster.build_entries]
    E --> F
    F --> G[BookkeepingToLedgerMapper → DR/CR pair]
    G --> H[JournalEntry + JournalLines balanced]
    H --> I[Persist journal_entries / journal_lines]
    I --> J[opening_balances still empty]
```

This does **not** produce a file-ready trial balance. Openings wait for the
2024 pack.

## Rules sync only

```mermaid
flowchart LR
    A[CLI: --sync-rules] --> B[Read description_rules.csv]
    B --> C[Read classification_rules.csv]
    C --> D[counterparties / categories / types / ledger codes]
    D --> E[description_mapping_rules]
```

## Classification of one bank line

```mermaid
sequenceDiagram
    participant PT as PageTransactions
    participant Tx as Transaction
    participant M as TransactionMapper
    participant Desc as description_rules
    participant Cls as classification_rules

    PT->>Tx: date, amount, direction, raw_description
    PT->>M: classify(txn)
    M->>Desc: match pattern (priority)
    Desc-->>M: meaningful_description, counterparty
    M->>Cls: match meaning
    Cls-->>M: type, ledger, category, capital/revenue
    M->>Tx: fill classification fields + review_status
```

## Where provisional packs fit

```mermaid
flowchart TB
    subgraph collateral [Year collateral]
        PDF[Bank PDFs]
        STOCK[Closing Stock Schedule]
        TAX[Income Tax Submission 2023]
        BS[Balance Sheet Lead Schedules 2023]
        TBxlsx[YE 2023 Trial Balance]
    end

    PDF -->|parse → write_year| TXN[(transactions)]
    TBxlsx -->|import_opening_balances_2024| OB[(opening_balances 2024)]
    STOCK -->|--post-stock-journals 2024| YE[YE stock / FA / BS journals]
    TAX -->|import_provisional_2023_tax| PROV[(provisional_inputs)]
    BS -->|import_provisional_2023_bs_leads| PROV
    TXN -->|--post-journals| JE[(journal_entries)]
    YE --> JE
    OB --> DraftTB[Draft_TB computed]
    JE --> DraftTB
    DraftTB -->|--export-accounts| ODS[Accounts_YYYY.ods P&L BS Losses_CF]
    PROV --> ODS
    DraftTB -->|--post-closing-journals| Close[ye-close journals]
    Close --> DraftTB
    DraftTB -->|--roll-forward-openings| OB2025[(opening_balances 2025)]
```

Solid arrows = implemented for **2024** (including YE close + 2025 openings roll-forward).  
Closing TB is **not** a SQLite table — computed from openings + journals on export.  
P&L on export ignores `ye-close:` so the farm result remains visible after close.

**Next:** generalize YE stock/FA/BS helpers for **2025**; Form 11 (M8).

See also [`HOW_TO_GENERATE_ACCOUNTS.md`](HOW_TO_GENERATE_ACCOUNTS.md).
