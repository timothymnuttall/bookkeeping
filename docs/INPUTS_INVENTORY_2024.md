# 2024 accounts inputs inventory

**Date:** 2026-08-13  
**Decision:** Produce **2024** accounts first (not 2025). Closing TB / BS for 2024 becomes the opening pack for **2025**.  
**Refs:** [`accounts_period_prereqs.md`](accounts_period_prereqs.md), [`STAGE1_ACCOUNTS_PLAN.md`](STAGE1_ACCOUNTS_PLAN.md).

---

## Locked period

```text
AccountingPeriod 2024:
  1 Jan 2024 – 31 Dec 2024
  tax_year = 2024
  accrual, draft
  trade = Thoroughbred breeding and farming
```

Opening rule: **31 Dec 2023 close = 1 Jan 2024 open.**

---

## Input readiness (2024)

| # | Input package | Status | Location / notes |
| --- | --- | --- | --- |
| 1 | Current-year categorised transactions | **Partial** | PDFs + rules in `2024/collateral/`; final cash ODS in `2024/output/final_bookkeeping_*.ods`. Need full **2024** slice in SQLite + review → `LOCKED`. |
| 2 | Previous-year closing BS / TB (openings) | **Ready** | YE **2023** Trial Balance: `2024/collateral/Trial Balance Year Ended 31.12.2023.xlsx` → `opening_balances` for period 2024 (loaded 2026-08-13). Farming stock **€138,727** (Tim confirmed); HIT €25,000; bank/loans/capital present — **no suspense plug**. |
| 3 | Opening and closing stock | **Ready** | Prefer `2025/collateral/Closing Stock Schedule 31.12.2025.ods`: sheet **2023** = open, sheet **2024** = close. Alt: `2024/output/Closing Stock Schedule 31.12.2024.ods`. **BS total = lower of cost and NRV**. Training notes = status only. |
| 4 | FA additions / disposals (2024) | **Partial** | Opening FA from YE 2023 leads; 2024 movements from bank `CAPITAL_PURCHASE` / Fixed Cap + lead disposal notes. Full register still thin. |
| 5 | Closing debtors YE 2024 | **Missing** | YE 2023 debtors in leads (€356.48) are **openings**, not YE 2024 close. |
| 6 | Closing creditors YE 2024 | **Missing** | YE 2023 creditors in leads (€1,557) are openings only. |
| 7 | Closing loan balances | **Missing** | Only historical 2022 agri loan PDFs under `2022/collateral/pdfs/`. |
| 8 | Capital introduced & drawings | **Partial** | In cash bookkeeping categories / bank types; no separate formal schedule. |
| 9 | Non-bank / personally paid | **Missing** | Not gathered. |
| 10 | Tax carry-forwards into 2024 | **Partial** | `Income Tax Submission 2023.xlsx.ods` (in 2024 and 2025 collateral): losses C/F, CA C/F → `provisional_inputs` (replaceable). |

### Structural template

| Artefact | Path | Use |
| --- | --- | --- |
| Signed accounts YE 2022 | `2022/output/Accounts to Bank Year Ended 31 December 2022.xlsx` | P&L / BS / capital **headings** only |

---

## What “done” for 2024 unlocks for 2025

| 2024 deliverable | Becomes for 2025 |
| --- | --- |
| Closing trial balance / BS | Opening TB (`opening_balances` for period 2025) |
| Closing stock (sheet 2024) | Already = 2025 opening stock |
| Closing FA NBV + register | 2025 FA openings |
| Closing debtors / creditors / loans / capital | 2025 openings (once gathered for YE 2024) |

---

## Honest gaps before file-ready 2024

Even with this pivot, file-ready 2024 still needs either:

- bank + loans + capital openings (or an **approved** suspense/capital plug), and  
- YE 2024 debtors, creditors, loan closes (or waivers),

plus cash LOCKED and stock open/close posted.

Scaffolding / draft TB labelled provisional is OK now.

---

## Suggested next build steps

1. ~~Point CLI at `2024/collateral/bookkeepingColumns.yaml`; ingest → SQLite year **2024**.~~ (Tim: cash ODS OK)
2. ~~Seed `opening_balances` for period 2024~~ — from YE 2023 TB (stock farming €138,727 confirmed).

```bash
python3 bookkeeping/import_opening_balances_2024.py \
  --db bookkeeping/database/bookkeeping.sqlite3
```
