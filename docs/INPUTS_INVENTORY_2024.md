# 2024 accounts inputs inventory

**Date:** 2026-08-13 · **Updated:** 2026-08-17  
**Decision:** Produce **2024** accounts first (not 2025). Closing TB / BS for 2024 becomes the opening pack for **2025** (via `--roll-forward-openings`).  
**Refs:** [`accounts_period_prereqs.md`](accounts_period_prereqs.md), [`STAGE1_ACCOUNTS_PLAN.md`](STAGE1_ACCOUNTS_PLAN.md), [`HOW_TO_GENERATE_ACCOUNTS.md`](HOW_TO_GENERATE_ACCOUNTS.md).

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
| 1 | Current-year categorised transactions | **Ready (draft)** | Full 2024 in SQLite; cash ODS via `--regen-from-db`. Optional: lock classifications. |
| 2 | Previous-year closing BS / TB (openings) | **Ready** | YE **2023** Trial Balance → `opening_balances` for 2024. Farming stock **€138,727**; HIT €25,000 — **no suspense plug**. |
| 3 | Opening and closing stock | **Ready** | Schedule + YE stock journals DRAFT (farming €99,707 / HIT €22,841.20 close). |
| 4 | FA additions / disposals (2024) | **Partial** | FA_register + provisional dep DRAFT; confirm rates; no disposals booked. |
| 5 | Closing debtors YE 2024 | **Ready (draft)** | **€17,700** Neary (agreed); ye-bs journals posted. |
| 6 | Closing creditors YE 2024 | **Ready (draft)** | **€0** accruals/creditors (agreed). |
| 7 | Closing loan balances | **Ready (draft)** | Business loans **€0** (completion); new home mortgage personal. |
| 8 | Capital introduced & drawings | **Partial** | Bank classifications + YE close into capital; no separate formal schedule. |
| 9 | Non-bank / personally paid | **Missing** | Not gathered. |
| 10 | Tax carry-forwards into 2024 | **Partial** | Losses/CA C/F in `provisional_inputs`; shown on Losses_CF tab. |
| 11 | Draft accounts pack / YE close | **Ready (draft)** | `Accounts_2024.ods`; `--post-closing-journals` + 2025 openings rolled. |
### Structural template

| Artefact | Path | Use |
| --- | --- | --- |
| Signed accounts YE 2022 | `2022/output/Accounts to Bank Year Ended 31 December 2022.xlsx` | P&L / BS / capital **headings** only |

---

## What “done” for 2024 unlocks for 2025

| 2024 deliverable | Becomes for 2025 |
| --- | --- |
| Closing trial balance / BS | Opening TB — **done (DRAFT)** via `--roll-forward-openings` |
| Closing stock (sheet 2024) | Already = 2025 opening stock on schedule |
| Closing FA NBV + register | 2025 FA openings (from rolled TB / FA_register) |
| Closing debtors / creditors / loans / capital | Included in rolled `opening_balances` for 2025 |

---

## Honest gaps before file-ready 2024

Draft pack is regenerable; **sign-off** still needs accountant confirmation of:

- YE debtors / creditors / loans / provisional dep (figures posted but DRAFT),
- suspense / 2200 loan coding / farm sale + CGT journals,
- optional LOCKED cash classifications.

YE close + 2025 openings roll-forward are implemented (re-run after 2024 changes).  
See [`HOW_TO_GENERATE_ACCOUNTS.md`](HOW_TO_GENERATE_ACCOUNTS.md).

---

## Suggested next build steps

1. ~~Point CLI at `2024/collateral/bookkeepingColumns.yaml`; ingest → SQLite year **2024**.~~
2. ~~Seed `opening_balances` for period 2024~~ — from YE 2023 TB.
3. ~~YE stock / FA / BS leads / Draft_TB / P&L / BS / Losses_CF~~ — DRAFT on `Accounts_2024.ods`.
4. ~~YE close + roll-forward 2025 openings~~ — DRAFT.
5. Accountant review → tidy known draft notes → Form 11 (M8).
6. Generalize YE helpers + lock figures for **2025** pack.
