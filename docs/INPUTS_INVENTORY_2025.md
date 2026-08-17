# 2025 accounts inputs inventory

**Date:** 2026-08-11  
**Scope:** Files under `/home/tim/development/accounts` (and bookkeeping DB) relevant to Stage 1 accounts.  
**Purpose:** Honest go/no-go before journals / TB / P&L / BS coding.

---

## Found on disk

| Artefact | Path | Role for 2025 |
| --- | --- | --- |
| Closing stock register (canonical) | [`2025/collateral/Closing Stock Schedule 31.12.2025.ods`](../../2025/collateral/Closing%20Stock%20Schedule%2031.12.2025.ods) | Sheets **2016–2025**. Sheet **2024** = opening stock for 2025; sheet **2025** = closing. **BS total = lower of cost and NRV** (Tim, 2026-08-13). Training narrative = status only, not valuation. |
| Prior copy (superseded for 2025 work) | `2024/output/Closing Stock Schedule 31.12.2024.ods` | Older file (sheets through 2024 only); keep for history; prefer 2025 collateral workbook. |
| Signed accounts YE 2022 | [`2022/output/Accounts to Bank Year Ended 31 December 2022.xlsx`](../../2022/output/Accounts%20to%20Bank%20Year%20Ended%2031%20December%202022.xlsx) | **Template** for BS/P&L/capital headings only — **not** 1 Jan 2025 openings. |
| 2022 agri loan PDFs | `2022/collateral/pdfs/agriLoanStatement2022A.pdf`, `…2022B.pdf` | Historical loan evidence; not YE 2024/2025 balances. |
| 2025 bank PDFs | `2025/collateral/downloadStatement0524_0625.pdf`, `downloadStatement0525_0626.pdf` | Cash feed (May-ish 2024 through May-ish 2026 coverage in filenames). |
| 2025 bookkeeping ODS (final) | `2025/output/bookkeeping_*_2025_final.ods` | Cash-layer reports; not a TB. |
| 2025 Sprint 1 rule CSVs | `2025/collateral/{description,classification,counterparties}.csv` | Synced into SQLite masters. |
| 2023 income tax submission (provisional) | [`2025/collateral/Income Tax Submission 2023.xlsx.ods`](../../2025/collateral/Income%20Tax%20Submission%202023.xlsx.ods) | **Not** a TB/BS. Useful: tax loss & CA C/F to 2024; capital-allowances cost clues. Imported to `provisional_inputs` (replaceable). |
| 2023 BS lead schedules (provisional) | [`2025/collateral/Balance Sheet Lead Schedules.xlsx.ods`](../../2025/collateral/Balance%20Sheet%20Lead%20Schedules.xlsx.ods) | YE **2023** FA / stock / debtors / creditors leads — **not** a full BS/TB (no cash, loans, capital). Imported to `provisional_inputs` only; `opening_balances` untouched. |

### SQLite snapshot (2026-08-11)

| Metric | Value |
| --- | --- |
| 2025 transaction rows | **852** |
| Date range in DB | **02 Jan 2025 – 31 Dec 2025** (all 12 months; from both statement PDFs) |
| Review status | All `AUTO_CLASSIFIED` (none `LOCKED`) |
| Description mapping rules | 531 |
| Counterparties | 198 |

**Note:** An earlier inventory wrongly said Apr–Oct only — that was lexicographic min/max on `DD Mon YYYY` strings, not real coverage. PDFs `downloadStatement0524_0625.pdf` + `downloadStatement0525_0626.pdf` together cover calendar 2025; SQLite has Jan–Dec.

### Capital candidates in classification rules (not a FA register)

Meanings tagged `CAPITAL_PURCHASE` / `fixed cap` in `2025/collateral/classification_rules.csv` (e.g. farm machinery, jeep purchase, fencing, hedging, agri equipment). Useful to **seed FA movement review**, not a substitute for a fixed-asset register with cost, accum. dep., and disposals.

---

## Not found under `accounts/`

| Needed input | Status |
| --- | --- |
| Signed / accountant **2024** final accounts or opening TB at 1 Jan 2025 | **Draft path Ready** — 2025 openings rolled from 2024 close (`--roll-forward-openings`); still DRAFT pending accountant sign-off |
| Signed / accountant **2023** BS / TB (as provisional base) | **Partial** — YE 2023 TB used for **2024** openings; lead schedules also in provisional_inputs |
| Fixed asset register (cost / accum. dep. / 2025 additions & disposals) | **Partial** — YE 2023 FA lead + 2024 provisional dep; need 2025 movements |
| Closing debtors schedule YE 2025 | **Missing** |
| Closing creditors / accruals YE 2025 | **Missing** |
| Loan balances YE 2024 and YE 2025 | **2024 DRAFT** (€0 business loans); YE 2025 missing |
| Tax carry-forwards (CA, losses, averaging) | **Partial** — 2023 tax submission C/F loaded as provisional (Losses_CF tab) |
| Non-bank cash / personally paid business schedule | **Missing** |

---

## Stage 1 implication (summary)

| Work | Allowed now? |
| --- | --- |
| COA / `AccountingPeriod` / journal engine scaffolding | **Yes** |
| Post journals from bank txns (draft / AUTO_CLASSIFIED) | **Yes**, with clear “not LOCKED” flag |
| 2024 draft TB / P&L / BS pack | **Yes** (DRAFT) — `Accounts_2024.ods` |
| 1 Jan 2025 openings from 2024 close | **Yes** (DRAFT) — `--post-closing-journals` + `--roll-forward-openings` |
| Full 2025 YE pack (stock/FA/BS leads → P&L/BS) | **No** — need YE 2025 figures + generalize `YE_2024_*` helpers |
| Form 11 | **No** — Stage 2–3 after Stage 1 |

See [`STAGE1_ACCOUNTS_PLAN.md`](STAGE1_ACCOUNTS_PLAN.md), [`HOW_TO_GENERATE_ACCOUNTS.md`](HOW_TO_GENERATE_ACCOUNTS.md), and [`accounts_period_prereqs.md`](accounts_period_prereqs.md).
