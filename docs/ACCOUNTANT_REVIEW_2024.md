# 2024 accounts — workings note for accountant review

**Prepared:** 2026-08-13 · **Updated:** 2026-08-17  
**Entity:** Timothy Nuttall, Beacon Stud, Kilcappagh, Cloneygowan, Co. Offaly — farm sole trader (thoroughbred breeding and farming)  
**Accounting period (first build):** 1 Jan 2024 – 31 Dec 2024 · accrual basis  
**Purpose:** Show sources, locked decisions, and opening figures so far — for review, not a final signed pack.

Software lives in `accounts/bookkeeping/`. Year inputs under `accounts/2024/` (and shared stock/TB collateral as noted).  
**CLI runbook:** [`HOW_TO_GENERATE_ACCOUNTS.md`](HOW_TO_GENERATE_ACCOUNTS.md).

---

## 1. Approach

We are building **2024** accounts first. Completing 2024 closing TB/BS supplies **1 Jan 2025** openings (via `--post-closing-journals` + `--roll-forward-openings`) instead of waiting for a separate external 2024 signed pack.

Cash bookkeeping (bank PDFs → classified transactions → ODS) is in place for 2024. Accounts-layer openings for 1 Jan 2024 have been loaded from the YE 2023 Trial Balance. Draft P&L / BS / Losses_CF export to `Accounts_2024.ods`. YE close and 2025 openings roll-forward are implemented (DRAFT; re-run after any 2024 journal changes).

---

## 2. Locked decisions (with Tim)

| Topic | Decision |
| --- | --- |
| First accounts year to produce | **2024** |
| Stock BS total basis (schedule) | **Lower of cost and NRV** |
| “In training” notes on stock schedule | **Narrative/status only** — no valuation effect |
| Opening stock (horse farming) at 1 Jan 2024 | **Trial Balance figure €138,727** (not the schedule footer €83,060) |
| Opening HIT stock | **TB €25,000** (separate BS line on TB) |
| Closing farming stock 31 Dec 2024 | **€99,707** (schedule sheet 2024 lower-of) |
| Closing HIT stock 31 Dec 2024 | **€22,841.20** (sum of training fees: Foley + Monfort + Murphy) |
| 2024 FA depreciation | **Provisional YE 2023 charges** — equip €208, motor €563, buildings €0 (flagged review) |
| YE 2024 debtors | **€17,700** — Ryan Neary Motors (jeep purchase failed; net of €1,000 refund) |
| YE 2024 creditors / accruals | **€0** — nothing outstanding; stud fees for coverings only due on live foal (2024: own stallion + Nurma bought in foal — no fee). Contingent policy: do not accrue until condition met. |
| YE 2024 business loans | **€0** — agri term loan, old mortgages/CU cleared on farm/land sale via solicitor completion (not on BoI as full payoff). New home mortgage with spouse = **personal**, not on sole trader BS. |
| Property completion surplus | **€47,348.09** IN 03 Apr 2024 Boland Solicitors — net leftover after sale, loan payoff, 50% new farm; coded **CAPITAL_INTRODUCED / 3000** (review; full sale/CGT journals later). |
| Share / Pershing CGT (Xilinx SPS) | **DRAFT pack for accountant:** `2024/output/cgt/SHARE_CGT_2024_accountant_note.html` + `SHARE_CGT_2024_accountant.ods`. Evidence in `2024/collateral/cgt/`. Gain €110,549.18; CGT €36,481.23; 10% late-filing surcharge €3,648.12; paid €33,479.32. Farm/land CGT still separate. |
| Do not invent | Missing YE figures; private-use %; FA disposals without evidence; CGT on farm sale (later) |

---

## 3. Opening position at 1 Jan 2024 (loaded)

**Source:** `2024/collateral/Trial Balance Year Ended 31.12.2023.xlsx`  
**Import:** `bookkeeping/import_opening_balances_2024.py` → SQLite `opening_balances`  
**Check:** Total debits = total credits = **€459,422.75** (no suspense plug)

| Account (system code) | DR € | CR € | Notes |
| --- | ---: | ---: | --- |
| Freehold land & residence (1520) | 209,463.10 | | At cost |
| Farm buildings (1530) | 15,000.00 | | At cost |
| Accum. dep. — buildings (1539) | | 15,000.00 | b/f + charge |
| Equipment (1500) | 4,525.00 | | At cost |
| Accum. dep. — equipment (1509) | | 4,321.00 | b/f + charge |
| Motor vehicles (1510) | 12,700.00 | | At cost |
| Accum. dep. — motor (1519) | | 9,326.00 | b/f + charge − disposals |
| Stock — horse farming (1200) | **138,727.00** | | Per TB (confirmed) |
| Stock — horses in training (1210) | 25,000.00 | | Per TB |
| Debtors (1100) | 356.48 | | |
| BOI current account (1000) | 3,651.17 | | |
| Prize bonds (1400) | 50,000.00 | | |
| BOI term loan — land (2210) | | 104,030.62 | |
| BOI mortgage — house (2220) | | 39,229.33 | |
| Credit Union loan (2230) | | 5,756.75 | |
| Accruals (2010) | | 1,557.00 | |
| Owner capital (3000) | | 280,202.05 | Balancing / net assets figure |
| **Totals** | **459,422.75** | **459,422.75** | |

**Earlier draft (superseded):** openings from BS lead schedules + stock schedule €83,060 + suspense plug — replaced once the TB was available.

**Stock schedule note:** `Closing Stock Schedule 31.12.2025.ods` sheet **2023** lower-of footer is €83,060. That register remains the detailed animal schedule; **accounts opening stock farming follows the TB**. Please confirm this treatment is acceptable.

---

## 4. Cash bookkeeping (2024) — status

| Item | Status |
| --- | --- |
| Bank PDFs + Sprint 1 classification rules | In `2024/collateral/` |
| SQLite transactions for 2024 | Generated via `bookkeeping/main.py` |
| Outgoings / incomings ODS | Generating correctly |
| **Accounts pack ODS** | `2024/output/Accounts_2024.ods` — Milestones, Opening_TB, Stock_YE, FA_register, BS_leads, Draft_TB, Profit_and_Loss, Balance_Sheet, **Losses_CF** |
| Review CSV | `2024/output/review_items_2024.csv` |
| Classification lock (`LOCKED`) | Still to complete for accounts posting preference |

**Classification fix (2026-08-14):** sale of fencing (Niall O'Neill, €400) → **Other Income / ledger 4200** (was `customers` with blank ledger).

**Closing stock / HIT (2026-08-15):** farming close **€99,707**; HIT close **€22,841.20**. YE stock journals DRAFT (−€39,020 / −€2,158.80).

**FA (2026-08-15):** additions from CAPITAL_PURCHASE; provisional dep @ YE 2023 rates. No disposals booked.

**BS leads (2026-08-16):** debtors **€17,700** (Neary); accruals/creditors **€0**; business loans **€0** (cleared on completion). Completion surplus **€47,348.09** → capital. Full farm sale / land disposal / CGT journals **later**. Note: generic **2200** loan-repayment cash coding still to tidy.

**YE close + 2025 openings (2026-08-17):** `--post-closing-journals` clears P&L + drawings into capital; `--roll-forward-openings --to-year 2025` loaded balanced openings (**DR = CR = €538,698.24**; capital CR **€437,008.50**). Draft farm P&L still exports (~**−€100,837**) because P&L ignores `ye-close:` journals. Indicative farming losses C/F + current year on **Losses_CF** tab ≈ **€298,044** (working note, not Form 11).

---

## 5. Not yet done (for file-ready 2024)

- ~~Year-end 2024 debtors, creditors/accruals, loan closes~~ — DRAFT figures locked above; **confirm with accountant**
- ~~YE stock movement journals~~ — posted DRAFT 2026-08-15 (farming + HIT)
- ~~Fixed asset additions/disposals / depreciation for 2024~~ — register + provisional dep DRAFT 2026-08-15 (confirm rates; disposals still none)
- ~~YE BS leads~~ — debtors/accruals/loans DRAFT 2026-08-16; **farm sale / land / CGT journals still outstanding**
- ~~Draft P&L / BS / closing TB pack~~ — on `Accounts_2024.ods`; **not** for sign-off until suspense/loan/sale review
- ~~YE close + 2025 openings roll-forward~~ — implemented 2026-08-17 (DRAFT; re-run after 2024 changes)
- Formal capital introduced / drawings schedule beyond bank classifications
- Non-bank / personally paid business transactions (if any)
- Tidy suspense **9999**, debit balances on **2000/2200/2300**, investments **1400** credit
- Tax bridge / Form 11 (M8)

---

## 6. Key file index

| Artefact | Path |
| --- | --- |
| YE 2023 Trial Balance | `2024/collateral/Trial Balance Year Ended 31.12.2023.xlsx` |
| Stock register (multi-year) | `2025/collateral/Closing Stock Schedule 31.12.2025.ods` |
| BS lead schedules (supporting) | `2024/collateral/Balance Sheet Lead Schedules.xlsx` (and/or 2025 copy) |
| 2023 tax submission (C/F notes) | `2024/collateral/Income Tax Submission 2023.xlsx.ods` |
| 2022 signed accounts (heading template only) | `2022/output/Accounts to Bank Year Ended 31 December 2022.xlsx` |
| Accounts pack (milestones + Opening TB + Draft_TB + P&L + BS + Losses_CF) | `2024/output/Accounts_2024.ods` (`--export-accounts`) |
| Living progress log | `bookkeeping/docs/PHASE2_PROGRESS.md` |
| **CLI runbook (generate pack)** | `bookkeeping/docs/HOW_TO_GENERATE_ACCOUNTS.md` |
| 2024 inputs checklist | `bookkeeping/docs/INPUTS_INVENTORY_2024.md` |
| Prerequisites / decisions | `bookkeeping/docs/accounts_period_prereqs.md` |

---

## 7. Please review / confirm

1. Opening TB mapping above (especially stock farming €138,727 + HIT €25,000).  
2. Treatment of prize bonds as investments on the BS.  
3. Opening capital €280,202.05 from YE 2023 TB; draft YE 2024 closing capital ≈ **€437,008.50** (after P&L close).  
4. Closing stock farming **€99,707** / HIT **€22,841.20** (as posted).  
5. YE debtors **€17,700**, creditors/loans **€0**, provisional dep rates.  
6. Draft notes: suspense, 2200 loan coding, farm sale/CGT still outstanding.  
7. Indicative losses C/F + 2024 farm loss on Losses_CF (~€298k) — tax working only.

---

*This note is working documentation produced alongside the bookkeeping software build. It is not a substitute for signed accounts.*

**Maintain with:** `PHASE2_PROGRESS.md`, `CLASS_DIAGRAM.md`, and `HOW_TO_GENERATE_ACCOUNTS.md` whenever the build moves on.
