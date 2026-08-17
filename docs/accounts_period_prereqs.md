# Accounts period prerequisites and first-year inputs

Confirmed from existing records and Tim’s locked design (not invented by software).  
Gathered: 2026-08-06. **Re-inventory:** 2026-08-11. **Pivot:** 2026-08-13 — first accounts-production year is **2024** (see [`INPUTS_INVENTORY_2024.md`](INPUTS_INVENTORY_2024.md)); 2025 follows from 2024 close.

---

## 1. Four facts (before coding accounts layer)

| # | Fact | Status | Confirmed value | Evidence |
| --- | --- | --- | --- | --- |
| 1 | Tax year / accounts period | **Confirmed (pivot)** | First build: **1 Jan 2024 – 31 Dec 2024**; Form 11 tax year **2024**. Then 2025 from that close. | Tim 2026-08-13; year folders; stock sheets 2023/2024 |
| 2 | Accounting basis | **Confirmed** | **Accrual** | Signed 2022 P&L uses opening/closing stock and depreciation; BS has debtors, creditors, accruals |
| 3 | Opening balances at 1 Jan 2024 | **Ready** | From `2024/collateral/Trial Balance Year Ended 31.12.2023.xlsx` (farming stock €138,727 confirmed). | `import_opening_balances_2024.py` |
| 4 | Horse classification & valuation | **Partial** | Classifications confirmed; **BS total = lower of cost and NRV**; training notes = status only | `Closing Stock Schedule 31.12.2025.ods` |

### Locked `AccountingPeriod` seed (first build)

```python
AccountingPeriod(
    start_date=date(2024, 1, 1),
    end_date=date(2024, 12, 31),
    tax_year=2024,
    trade_name="Thoroughbred breeding and farming",
    accounting_basis="accrual",
    status="draft",
)
```

Entity: **Timothy Nuttall, Beacon Stud, Kilcappagh, Cloneygowan, Co. Offaly** — farm sole trader (thoroughbred breeding and farming).  
(Historical 2022 signed pack address Ballinree / Carlow superseded for current workings.) Accountant signatory on 2022 pack: Tadhg Brennan FCA BBS (10 Oct 2023).

---

## 2. Horse classifications (from existing stock register)

| Classification | Role in existing records |
| --- | --- |
| Brood mares | Breeding stock; in-foal flag; nomination / keep costs |
| Foals | Home-bred or bought in utero |
| Yearlings | Home-bred or bought (e.g. Tattersalls / Goffs) |
| Two / three / … year olds | Age-classed home-breds |
| Horses in training | Activity note on schedule only (not a separate value split from this register) |
| Other (e.g. pony teaser historically) | Rare; review case-by-case |

**BS stock total (locked 2026-08-13):** **lower of cost and NRV** on the schedule. For period **2024**: sheets **2023** / **2024** = open / close. For period **2025**: sheets **2024** / **2025**. Training narrative = status only.

---

## 3. Opening-balance reference

**Fundamental rule:** prior YE close = this YE open. For **2024**: 31 Dec **2023** = 1 Jan **2024**. For **2025**: 31 Dec **2024** = 1 Jan **2025** (produced by completing 2024 accounts).

| Source | Path | Use for 2024 |
| --- | --- | --- |
| Signed accounts YE 31 Dec 2022 | `../2022/output/Accounts to Bank Year Ended 31 December 2022.xlsx` | Template of required BS/P&L headings; **not** opening figures |
| YE 2023 BS lead schedules | `../2025/collateral/Balance Sheet Lead Schedules.xlsx.ods` | Provisional openings (FA / stock / debtors / creditors); incomplete TB |
| Stock register (canonical) | `../2025/collateral/Closing Stock Schedule 31.12.2025.ods` | Sheet **2023** open, **2024** close; lower of cost/NRV |
| Prior stock copy | `../2024/output/Closing Stock Schedule 31.12.2024.ods` | Alternate; prefer 2025 collateral workbook |
| Final 2024 cash bookkeeping | `../2024/output/final_bookkeeping_*.ods` | Cash layer; not a full BS |
| Signed / accountant 2024 final accounts | **Not required first** if we **produce** 2024 ourselves | Output of this pivot becomes 2025 openings |

Expected opening TB headings (from 2022 BS shape): land & residence; farm buildings cost + accum. dep.; equipment cost + accum. dep.; motor cost + accum. dep.; stock (horse farming — lower of cost/NRV); debtors & prepayments; cash at bank; bank borrowings; creditors & accruals; capital account. Separate HIT only if the opening pack carries it (not from stock narrative).

---

## 4. Minimum viable inputs — year inventories

- **2024 (first build):** [`INPUTS_INVENTORY_2024.md`](INPUTS_INVENTORY_2024.md)  
- **2025 (after 2024 close):** [`INPUTS_INVENTORY_2025.md`](INPUTS_INVENTORY_2025.md)

---

## 5. Stage gating (updated 2026-08-13)

### Stage 1 — scaffolding (allowed now)

- `AccountingPeriod` for **2024** (then 2025)
- Journals from bank txns (draft); incomplete TB OK if labelled provisional

### Stage 1 — file-ready TB / P&L / BS for 2024

Needs: YE 2023 openings (leads + stock sheet 2023) with plug/waiver for bank/loans/capital; stock 2023/2024; FA path or waiver; YE 2024 debtors/creditors/loans or waivers; cash LOCKED.

### Form 11

After file-ready year accounts (2024 first).

---

## 6. Working defaults locked for implementation

1. First build period = calendar **2024**, tax year **2024**, accrual, thoroughbred breeding and farming, draft.
2. Do **not** invent missing openings without an explicit plug/waiver.
3. 2022 signed accounts = structural template for headings only.
4. Stock: `Closing Stock Schedule 31.12.2025.ods`; for 2024 use sheets **2023**/**2024**; **lower of cost and NRV**; training notes ignored for value.
5. Flag missing inputs until supplied or waived.
6. Do **not** invent FA register from bank narratives alone.
7. Completing 2024 close is the path to 2025 openings — **implemented** (`--post-closing-journals` + `--roll-forward-openings`; DRAFT until accountant sign-off).
8. **Docs habit (locked):** when accounts work lands, update in the same pass — [`PHASE2_PROGRESS.md`](PHASE2_PROGRESS.md) (changelog), [`CLASS_DIAGRAM.md`](CLASS_DIAGRAM.md) if types/modules change, [`ACCOUNTANT_REVIEW_2024.md`](ACCOUNTANT_REVIEW_2024.md), and [`HOW_TO_GENERATE_ACCOUNTS.md`](HOW_TO_GENERATE_ACCOUNTS.md).

---

## 7. Immediate follow-ups (human)

1. ~~Confirm plug policy for missing YE 2023 opening lines~~ — superseded by YE 2023 TB import for 2024.
2. ~~Gather YE 2024 debtors, creditors, loan balances~~ — DRAFT figures locked; **confirm with accountant**.
3. Ingest / LOCK 2024 cash in SQLite (optional hygiene).
4. Confirm FA rates / disposals; farm sale / CGT journals.
5. ~~After 2024 draft close: open 2025 from that TB~~ — roll-forward done (DRAFT); re-run after 2024 changes.
6. Lock YE 2025 stock/FA/BS leads and generalize post helpers for 2025 pack.
