# Stage 1 accounts — implementation plan

**Status:** Slice A–B largely **implemented** for **2024** draft (journals, openings, YE stock/FA/BS, Draft_TB, P&L/BS, Losses_CF, YE close + 2025 openings roll-forward) as of 2026-08-17.  
**Pivot (2026-08-13):** first file-ready year = **2024** (open from YE 2023 TB + stock); 2025 openings come from 2024 close.  
**Runbook:** [`HOW_TO_GENERATE_ACCOUNTS.md`](HOW_TO_GENERATE_ACCOUNTS.md).  
**Refs:** [`INPUTS_INVENTORY_2024.md`](INPUTS_INVENTORY_2024.md), [`INPUTS_INVENTORY_2025.md`](INPUTS_INVENTORY_2025.md), [`accounts_period_prereqs.md`](accounts_period_prereqs.md), [`PHASE2_PROGRESS.md`](PHASE2_PROGRESS.md).

---

## Goal

Add an accounts-production layer that posts **double-entry journals** from LOCKED (or explicitly draft) bank transactions in SQLite, without inventing missing YE balances.

Cash bookkeeping ODS path stays as today (`PDF → SQLite → ODSWriter`).

```text
SQLite transactions (cash)
        ↓
BookkeepingToLedgerMapper (classification / ledger_account)
        ↓
JournalEntry + JournalLine (debit/credit cents)
        ↓
TrialBalance (openings + journals; YE close optional)
        ↓
P&L / BalanceSheet / Stock / FA schedules  →  Accounts_YYYY.ods
        ↓
YE close → roll-forward openings (next year)
        ↓
Tax / Form 11 (Stage 2–3 / M8)
```

---

## Principles (locked)

1. No debit/credit on `Transaction` — only on journal lines.
2. Do not invent opening balances, stock valuations, or FA cost/accum. dep.
3. Accounts posting prefers `review_status = LOCKED`; draft posting must be labelled.
4. 2022 signed accounts = structural template for report headings, not 2025 numbers.
5. Continuity: do not break cash ODS generation.

---

## Slice A — scaffolding (implement next)

### A1. Domain modules (new package suggested: `accounts/` under bookkeeping)

| Module | Responsibility |
| --- | --- |
| `AccountingPeriod` | First build: 2024-01-01 … 2024-12-31, tax_year=2024, accrual, draft |
| `ChartOfAccounts` / use existing `ledger_accounts` table | Ensure full COA stubs matching 2022 BS/P&L headings |
| `JournalEntry` / `JournalLine` | Header + lines; amount_cents; debit/credit; period_id; source_transaction_uuid |
| `BookkeepingToLedgerMapper` | Map bank txn → suggested DR/CR accounts from `transaction_type` + `ledger_account` + direction |
| `JournalPoster` | Create balanced cash journals (bank ↔ expense/income/drawings/…) |

### A2. SQLite additions (schema v3 — after explicit implement)

Suggested tables (names indicative):

- `accounting_periods`
- `journal_entries`
- `journal_lines`
- Optional: `opening_balances` (empty until 2024 pack arrives)

Keep MVP nine cash tables unchanged. New tables are additive.

### A3. Mapping rules (cash journals only)

Examples (refine in code, do not hard-code tax judgements):

| Bank direction / type | Typical DR | Typical CR |
| --- | --- | --- |
| OUT + EXPENSE | expense / COS ledger | 1000 Bank |
| IN + INCOME | 1000 Bank | income ledger |
| OUT + DRAWINGS | 3200 Drawings | 1000 Bank |
| OUT + LOAN_REPAYMENT | 2200 Loans | 1000 Bank |
| IN + LOAN_RECEIVED | 1000 Bank | 2200 Loans |
| OUT + CAPITAL_PURCHASE | 15xx Fixed asset (or suspense) | 1000 Bank |
| TRANSFER / INTERNAL_TRANSFER | suspense / review | suspense / review |

Unmapped → suspense + `review_required`.

### A4. Deliverables for Slice A

- Unit tests: period seed; simple EXPENSE outflow posts balanced journal; LOAN_RECEIVED inflow posts correctly.
- CLI or main flag: `--post-journals --year 2025` (draft) writing to SQLite.
- Optional ODS sheet later: “Journals” / “TB draft” — not required for first PR.

### A5. Explicit non-goals for Slice A

- Balanced YE trial balance
- P&L / BS builders
- StockRegister / FixedAssetRegister automation
- Depreciation vs capital allowances
- Form 11

---

## Slice B — openings and YE (when inputs Ready)

1. Import opening TB from 2024 final accounts into `opening_balances`.
2. Import / accept opening stock from sheet **2024** and closing from sheet **2025** in `2025/collateral/Closing Stock Schedule 31.12.2025.ods` (**Ready** artefact).
3. Attach FA register; link `CAPITAL_PURCHASE` bank lines to assets.
4. YE adjustments: stock movement, accruals, debtors, depreciation (accountant-driven).
5. Balanced TB → P&L → BS builders → accounts ODS pack.

**Entry criteria for Slice B:** prereqs inputs **2** Ready; **3** Ready (done); **4** Ready or waived.

---

## Slice C — cash dataset hygiene (parallel, before lock)

1. Full-year 2025 already in SQLite (Jan–Dec from both collateral PDFs) — re-parse only if PDFs change.
2. Review → `LOCKED` workflow for rows accounts may post.
3. Keep `--regen-from-db` ODS path for cash reports.

---

## Suggested first coding PR (when Tim says implement)

1. `accounts/period.py` + COA seed from 2022 heading list + existing `ledger_accounts`.
2. `accounts/journal.py` models + SQLite DDL v3.
3. `accounts/poster.py` cash DR/CR from frozen Transaction fields.
4. Tests + `--post-journals` dry-run/apply.
5. Update `PHASE2_PROGRESS.md`.

Do **not** start Slice B builders in that PR.

---

## Open human actions (blockers for Slice B)

- Drop 2024 signed accounts / opening TB into the tree.
- Drop FA register (or waive).
- Stock register artefact Ready (`Closing Stock Schedule 31.12.2025.ods`).
- Full-year bank coverage confirmed (Jan–Dec 2025 in SQLite).
- Confirm stock valuation method with accountant before automating carrying values.
