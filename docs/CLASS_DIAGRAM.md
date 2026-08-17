# Full class diagram

Complete inventory of **production** types developed so far (as of 2026-08-17).  
Test classes (`test_*.py`) are omitted. Debit/credit live on **journals**, not on `Transaction`.

For runtime paths see [`FLOW_DIAGRAM.md`](FLOW_DIAGRAM.md). For tables see [`DB_SCHEMA.md`](DB_SCHEMA.md).

---

## Class inventory

| Module | Class | Role |
| --- | --- | --- |
| `transaction.py` | `Transaction` | Frozen bank event (1:1 SQLite row) |
| `transaction_manager.py` | `TransactionManager` | In-memory collection / year queries |
| `transaction_mapper.py` | `DescriptionRule` | Pattern → meaning / counterparty |
| | `ClassificationRule` | Meaning → type / ledger / category |
| | `ClassificationResult` | Output of one classify pass |
| | `TransactionMapper` | Normalize + classify a transaction |
| `parser.py` | `Parser` | YAML + multi-PDF orchestration |
| `statement_page.py` | `StatementPage` | One PDF page → sections / lines |
| `page_transactions.py` | `PageTransactions` | Lines → `Transaction` list |
| `sqlite_writer.py` | `SQLiteWriter` | Persist / load / journals / periods |
| `ods_writer.py` | `ODSWriter` | Cash outgoings / incomings ODS |
| `csv_db_sync.py` | `RulesCsvSync` | Sprint 1 CSVs → SQLite masters |
| | `SyncStats` | Counts from a sync run |
| `accounts/period.py` | `AccountingPeriod` | Calendar / tax period |
| `accounts/journal.py` | `JournalLine` | One DR or CR line |
| | `JournalEntry` | Balanced multi-line journal |
| `accounts/mapper.py` | `LedgerPosting` | Suggested DR/CR codes |
| | `BookkeepingToLedgerMapper` | Bank txn → cash posting |
| `accounts/poster.py` | `JournalPoster` | Build entries from txns |
| | `PostResult` | Batch post summary |
| `accounts/openings.py` | `OpeningBalanceLine` | One opening TB DR or CR line |
| `accounts/stock_schedule.py` | *(functions)* | Read lower-of-cost/NRV totals from stock ODS |
| `accounts/stock_journals.py` | `YeStockFigures` | YE open/close stock movement journals |
| `accounts/fa_journals.py` | `Ye2024FaFigures` | FA register + provisional dep journals |
| `accounts/bs_leads_journals.py` | `Ye2024BsLeads` | YE debtors / accruals / loan clears |
| `accounts/trial_balance.py` | `TrialBalance` / `TrialBalanceLine` | Draft TB from openings + journals |
| `accounts/financial_statements.py` | `ProfitAndLoss` / `BalanceSheet` | Draft P&L + BS from Draft_TB |
| `accounts/closing_journals.py` | *(functions)* | YE close P&L/drawings → capital; BS roll-forward |
| `accounts/accounts_ods.py` | *(functions)* | Export `Accounts_{year}.ods` |
| `mapping_manager.py` | `PostingRule` | **Legacy** ODS column posting rule |
| | `MappingManager` | **Legacy** map CSV helper (not on main path) |

**Module-level helpers (no class):** `main.py`, `review_report.py`, `apply_review_to_rules.py`,
`import_opening_balances_2024.py`, `import_provisional_2023_tax.py`,
`import_provisional_2023_bs_leads.py`, `sqlite_schema.py`, `config_loader.py`,
`verify_db.py`, `generate_sprint1_csvs.py`.

**Openings builders (functions on `accounts.openings`):** `build_2024_openings_from_tb`,
`build_2024_provisional_openings` (legacy suspense path), `lines_from_2023_trial_balance`,
`balance_with_capital`, `balance_with_suspense_plug`.

**Stock helpers (`accounts.stock_schedule`):** `lower_of_cost_nrv_total`, `expand_row`.

**Legacy duplicates (same type names, not imported by `main.py`):**
`ods_writer_old_ver2.py`, `ods_writer_working.py`, `page_transactions19112025.py`.

---

## 1. Full system diagram

```mermaid
classDiagram
    direction TB

    %% ===== Domain =====
    class Transaction {
        +str date
        +float amount
        +str direction
        +str raw_description
        +str normalised_description
        +str meaningful_description
        +str bookkeeping_category
        +str counterparty
        +str transaction_type
        +str ledger_account
        +str capital_or_revenue
        +int business_percentage
        +str review_status
        +bool review_required
        +str review_reason
        +str notes
        +str source_document
        +int source_page
        +str transaction_uuid
        +int confidence
        +float balance
        +str mapped_to_column
        +get_year()
        +get_month()
        +get_day()
    }

    class TransactionManager {
        -List~Transaction~ _transactions
        +add_transaction()
        +remove_transaction()
        +clear()
        +get_all_transactions()
        +count()
        +get_transactions_for_year()
        +get_transactions_for_month()
        +get_transactions_for_date()
        +get_incoming_transactions()
        +get_outgoing_transactions()
        +summarise_year()
        +summarise_month()
        +sort_chronologically()
    }

    %% ===== Parse pipeline =====
    class Parser {
        +Path config_path
        +bool debug
        +List~Path~ pdf_paths
        +Path map_raw_to_meaning
        +Path map_meaning_to_column
        +Path output_dir
        +Path db_path
        +get_output_path()
        +get_db_path()
        +parse() TransactionManager
    }

    class StatementPage {
        +int page_number
        +page pdf_page
        +TransactionMapper mapper
        +str source_document
        +parse_sections()
        +clean_transactions()
        +getTransactions()
    }

    class PageTransactions {
        +List lines
        +TransactionMapper mapper
        +int source_page
        +str source_document
        +dict line_directions
        +parse_transactions()
        +getTransactions()
    }

    %% ===== Classification =====
    class DescriptionRule {
        +str pattern
        +str meaning
        +str counterparty
        +str match_type
        +int priority
        +bool review_required
    }

    class ClassificationRule {
        +str meaning
        +str bookkeeping_category
        +str transaction_type
        +str ledger_account
        +int business_percentage
        +bool review_required
    }

    class ClassificationResult {
        +str normalised_description
        +str meaningful_description
        +str counterparty
        +str bookkeeping_category
        +str transaction_type
        +str ledger_account
        +int business_percentage
        +bool review_required
        +str review_reason
        +str matched_pattern
    }

    class TransactionMapper {
        +Path raw_to_meaning
        +Path meaning_to_column
        +List~DescriptionRule~ description_rules
        +List~ClassificationRule~ classification_rules
        +normalize()
        +classify() ClassificationResult
        +map_description()
    }

    %% ===== Persistence / reports =====
    class SQLiteWriter {
        +Path db_path
        +bool debug
        +assign_stable_uuids()
        +write_year()
        +load_transaction()
        +row_to_transaction()
        +load_year()
        +load_year_as_manager()
        +count_year()
        +ensure_accounting_period()
        +post_journals_for_year()
        +count_journals()
        +ensure_ledger_account()
        +replace_opening_balances()
        +close()
    }

    class ODSWriter {
        +Path output_dir
        +bool debug
        +write_year()
        +write_outgoings()
        +write_incomings()
    }

    class RulesCsvSync {
        +SQLiteWriter store
        +Path collateral_dir
        +bool debug
        +sync() SyncStats
    }

    class SyncStats {
        +int counterparties
        +int categories
        +int transaction_types
        +int ledger_accounts
        +int description_rules
        +summary()
    }

    %% ===== Accounts Stage 1 =====
    class AccountingPeriod {
        +date start_date
        +date end_date
        +int tax_year
        +str trade_name
        +str accounting_basis
        +str status
        +label
    }

    class JournalLine {
        +str account_code
        +int debit_cents
        +int credit_cents
        +str memo
    }

    class JournalEntry {
        +str entry_date
        +str narration
        +str source_transaction_uuid
        +List~JournalLine~ lines
        +str status
        +bool review_required
        +str period_label
        +str entry_uuid
        +total_debits()
        +total_credits()
        +is_balanced()
        +assert_balanced()
    }

    class LedgerPosting {
        +str debit_code
        +str credit_code
        +int amount_cents
        +bool review_required
        +str reason
    }

    class BookkeepingToLedgerMapper {
        +map_transaction() LedgerPosting
    }

    class JournalPoster {
        +BookkeepingToLedgerMapper mapper
        +AccountingPeriod period
        +build_entry() JournalEntry
        +build_entries() PostResult
    }

    class PostResult {
        +List~JournalEntry~ entries
        +int posted
        +int skipped
        +int review_flagged
    }

    class OpeningBalanceLine {
        +str account_code
        +int debit_cents
        +int credit_cents
        +str notes
    }

    %% ===== Legacy =====
    class PostingRule {
        <<legacy>>
        +str pattern
        +str description
        +str debit_col
        +str credit_col
    }

    class MappingManager {
        <<legacy>>
        +Path csv_path
        +resolve_posting()
        +collect_unmapped()
        +append_unmapped_to_template()
        +write_unmapped_summary()
    }

    %% ===== Associations =====
    TransactionManager "1" *-- "*" Transaction : holds
    Parser --> TransactionMapper : builds
    Parser --> StatementPage : per page
    Parser --> TransactionManager : returns
    StatementPage --> PageTransactions : delegates
    StatementPage --> TransactionMapper : uses
    PageTransactions --> TransactionMapper : classify
    PageTransactions --> Transaction : creates
    TransactionMapper "1" *-- "*" DescriptionRule
    TransactionMapper "1" *-- "*" ClassificationRule
    TransactionMapper ..> ClassificationResult : produces
    ClassificationResult ..> Transaction : applied onto

    SQLiteWriter ..> TransactionManager : write / load
    SQLiteWriter ..> JournalPoster : post_journals_for_year
    SQLiteWriter ..> AccountingPeriod : ensure period
    ODSWriter ..> TransactionManager : cash ODS
    RulesCsvSync --> SQLiteWriter : masters
    RulesCsvSync ..> SyncStats : returns

    JournalPoster --> BookkeepingToLedgerMapper : uses
    JournalPoster --> AccountingPeriod : optional
    JournalPoster ..> Transaction : reads
    JournalPoster ..> PostResult : batch
    BookkeepingToLedgerMapper ..> LedgerPosting : returns
    BookkeepingToLedgerMapper ..> Transaction : reads
    JournalEntry "1" *-- "2..*" JournalLine
    JournalEntry ..> Transaction : source_transaction_uuid
    PostResult "1" *-- "*" JournalEntry
    SQLiteWriter ..> OpeningBalanceLine : replace_opening_balances
    MappingManager "1" *-- "*" PostingRule : legacy
```

---

## 2. Package view (dependencies)

```mermaid
flowchart LR
    subgraph cli [CLI / scripts]
        main[main.py]
        review[review_report.py]
        apply[apply_review_to_rules.py]
        tax[import_provisional_2023_tax.py]
        bs[import_provisional_2023_bs_leads.py]
        ob[import_opening_balances_2024.py]
    end

    subgraph parse [Parse]
        Parser
        StatementPage
        PageTransactions
    end

    subgraph model [Bank model]
        Transaction
        TransactionManager
        TransactionMapper
    end

    subgraph persist [Persist / report]
        SQLiteWriter
        ODSWriter
        RulesCsvSync
        sqlite_schema[sqlite_schema.py]
    end

    subgraph accounts [accounts/]
        AccountingPeriod
        JournalEntry
        JournalLine
        BookkeepingToLedgerMapper
        JournalPoster
        OpeningBalanceLine
        stock_schedule[stock_schedule.py]
        openings[openings.py]
        accounts_ods[accounts_ods.py]
        stock_journals[stock_journals.py]
        fa_journals[fa_journals.py]
        bs_leads_journals[bs_leads_journals.py]
        trial_balance[trial_balance.py]
        financial_statements[financial_statements.py]
        closing_journals[closing_journals.py]
    end

    main --> Parser
    main --> SQLiteWriter
    main --> ODSWriter
    main --> RulesCsvSync
    main --> review
    main --> accounts_ods
    Parser --> StatementPage --> PageTransactions --> TransactionMapper
    PageTransactions --> Transaction
    Parser --> TransactionManager
    SQLiteWriter --> TransactionManager
    SQLiteWriter --> JournalPoster
    ODSWriter --> TransactionManager
    accounts_ods --> SQLiteWriter
    stock_journals --> JournalEntry
    fa_journals --> JournalEntry
    bs_leads_journals --> JournalEntry
    closing_journals --> JournalEntry
    trial_balance --> OpeningBalanceLine
    financial_statements --> trial_balance
    closing_journals --> trial_balance
    JournalPoster --> BookkeepingToLedgerMapper
    JournalPoster --> JournalEntry
    JournalEntry --> JournalLine
    tax --> SQLiteWriter
    bs --> SQLiteWriter
    ob --> openings
    openings --> OpeningBalanceLine
    openings --> stock_schedule
    ob --> SQLiteWriter
    apply -.-> TransactionMapper
```

---

## 3. Review status on `Transaction`

```text
UNREVIEWED → AUTO_CLASSIFIED → REVIEWED → LOCKED
```

`JournalPoster` posts `DRAFT` journals by default; `--locked-only` requires `LOCKED`.

---

## Notes

- **Frozen:** do not casually add fields to `Transaction` — see [`TRANSACTION_MODEL_FROZEN.md`](TRANSACTION_MODEL_FROZEN.md).
- **No DR/CR on bank rows:** `BookkeepingToLedgerMapper` / `JournalLine` own debit and credit.
- **`opening_balances`:** persisted via `OpeningBalanceLine` + `SQLiteWriter.replace_opening_balances`. Preferred source for 2024: YE 2023 Trial Balance (`build_2024_openings_from_tb`). Next year: `--roll-forward-openings` after `--post-closing-journals`.
- **`provisional_inputs`:** table created by import scripts; no dedicated class. Feeds Losses_CF.
- **Stock schedule:** `lower_of_cost_nrv_total` reads ODS; 2024 *opening stock farming* figure comes from the TB (€138,727), not the schedule footer.
- **Runbook:** [`HOW_TO_GENERATE_ACCOUNTS.md`](HOW_TO_GENERATE_ACCOUNTS.md).
