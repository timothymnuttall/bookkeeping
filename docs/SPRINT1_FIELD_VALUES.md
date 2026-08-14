# Sprint 1 field values (review CSV / rule CSVs)

Use these when filling `review_items_YYYY.csv` or editing Sprint 1 rules in `YYYY/collateral/`.

Path: `docs/SPRINT1_FIELD_VALUES.md`

---

## `apply`

| Value | Meaning |
| --- | --- |
| `yes` / `true` / `y` / `1` | Promote this row into Sprint 1 rules |
| *(blank)* | Ignore this row |

---

## `direction` (from bank parse — usually don’t edit)

| Value | Meaning |
| --- | --- |
| `IN` | Money received |
| `OUT` | Money paid |

---

## `counterparty_type`

| Value | Use for |
| --- | --- |
| `SUPPLIER` | Trade suppliers (vet, feed, farrier, etc.) |
| `CUSTOMER` | Buyers who pay you directly |
| `AGENT` | Auction houses / agents (e.g. Goffs) — charge fees and remit sale proceeds |
| `BANK` | Bank, loans, bank charges |
| `REVENUE` | Revenue Commissioners / tax |
| `OWNER` | You personally (drawings, capital introduced) |
| `EMPLOYER` | Your employer (salary / wages paid to you) |
| `OTHER` | Anything else |

### Auction houses (Goffs, etc.)

Use **one** counterparty (`Goffs`) with `counterparty_type=AGENT`. Do not split into supplier vs customer.

| Bank line | `transaction_type` | Meaning (example) | Notes |
| --- | --- | --- | --- |
| Fee / commission / entry charged to you (`OUT`) | `EXPENSE` | `goffs fees` | Service cost |
| Sale proceeds remitted to you (`IN`) | `INCOME` | `horse sales` | Trading receipt; Goffs is agent, not the end buyer |

The economic “customer” for a horse sale is the buyer; Goffs is the intermediary on the bank statement.

---

## `transaction_type`

| Value | Affects farm P&L? | Typical use |
| --- | --- | --- |
| `INCOME` | Yes (trading) | Trading receipts (horse sales, boarding, etc.) |
| `EMPLOYMENT_INCOME` | No (not Case I trade) | PAYE / employer salary paid to you |
| `EXPENSE` | Yes | Trading costs (feed, vet, motor used for business, etc.) |
| `INTEREST` | Yes | Loan / overdraft interest |
| `BANK_CHARGE` | Yes | Account fees, govt duty on cards, etc. |
| `CAPITAL_PURCHASE` | No | Tractor, machinery, equipment capital buy |
| `CAPITAL_SALE` | No | Sale of a **fixed asset** (tractor, equipment, etc.) |
| `INVESTMENT_SALE` | No | Sale of **shares / listed investments** (usually CGT, not trading turnover) |
| `INVESTMENT_PURCHASE` | No | Purchase of shares / listed investments |
| `LOAN_RECEIVED` | No | Loan drawdown into the account |
| `LOAN_REPAYMENT` | No | Loan **capital** repayment |
| `DRAWINGS` | No | Owner takes money / private spend from business |
| `CAPITAL_INTRODUCED` | No | Owner puts personal money into the business |
| `TRANSFER` | No | Between own accounts |
| `TAX_PAYMENT` | No* | Tax paid (often via drawings / tax creditor — keep on review if unsure) |
| `UNKNOWN` | No | Not classified yet |

\*Tax coding can be subtle; prefer `rule_review_required=true` until confirmed.

**Your salary:** use `EMPLOYMENT_INCOME`, ledger `4300`, `counterparty_type=EMPLOYER`. Not `EXPENSE`, not trading `INCOME` (`4000`–`4200`). Money out to yourself as owner → `DRAWINGS` / `3200`.

**Share / investment sale:** use `INVESTMENT_SALE`, ledger `1400`, not trading `INCOME` / `Sales`. Usually CGT; keep `rule_review_required=true` until business vs personal is confirmed. ODS category may be `Other Income` only as a temporary park — not `Sales`.

---

## `capital_or_revenue` (on Transaction; derived from type when parsing)

| Value | Meaning |
| --- | --- |
| `REVENUE` | Trading P&L item |
| `CAPITAL` | Fixed asset capital item |
| `UNKNOWN` | Financing / owner / unclear |

---

## `bookkeeping_category` (ODS column — legacy names still in use)

Common values from your maps (lowercase as stored):

| Value | Typical ODS header |
| --- | --- |
| `creditors` | Creditors |
| `motor` | Motor |
| `drawings` | Drawings |
| `cash` | Cash |
| `sundry` | Sundry |
| `bank int` | Bank Charges/Interest |
| `internet` | Phone/Internet (note: name mismatch historically) |
| `employment_income` | Prefer **`Salary`** for ODS incomings (must match header name) |
| `Salary` | Incomings ODS “Salary” column — use for employer pay / bonus |

Prefer values that match your ODS headers where possible.

**Incomings ODS headers:** `Salary`, `Expenses`, `Revenue`, `Sales`, `Other Income`  
If `bookkeeping_category` is e.g. `employment_income`, it will **not** match and the amount falls through to **Other Income**.

---

## `ledger_account` (chart of accounts codes — stubs)

| Code | Account |
| --- | --- |
| `1000` | Bank |
| `1010` | Cash |
| `1100` | Trade debtors |
| `1200` | Livestock / bloodstock |
| `1400` | Investments (shares / listed securities) |
| `1500` | Plant and machinery |
| `1510` | Motor vehicles |
| `2000` | Trade creditors |
| `2200` | Bank loans |
| `3000` | Owner’s capital |
| `3100` | Capital introduced |
| `3200` | Drawings |
| `4000` | Horse sales |
| `4010` | Covering / boarding income |
| `4100` | Department of Agriculture receipts |
| `4200` | Other trading income |
| `4300` | Employment / PAYE income (non-trading) |
| `5000` | Horse purchases |
| `5010` | Feed |
| `5020` | Veterinary |
| `5030` | Farrier |
| `5040` | Transport |
| `6000` | Wages (staff only — not owner salary; owner pay = DRAWINGS or employment uses `4300`) |
| `6100` | Professional fees |
| `6200` | Motor and travel |
| `6300` | Repairs and renewals |
| `6400` | Telephone and Internet |
| `6500` | Rent |
| `6600` | Bank interest and charges |
| `6700` | Insurance |
| `6800` | Depreciation |
| `6900` | Other expenses |

Leave blank if unsure and set `rule_review_required=true`.

---

## `business_percentage`

| Value | Meaning |
| --- | --- |
| `100` | Fully business |
| `0` | Fully private / drawings |
| `1`–`99` | Mixed use (e.g. motor) — needs judgement |

---

## `rule_review_required`

| Value | Meaning |
| --- | --- |
| `false` | Happy for this rule to auto-classify |
| `true` | Still needs human/accountant judgement when matched |

---

## `review_status` (system — set by classifier, not usually edited in the report)

| Value | Meaning |
| --- | --- |
| `UNREVIEWED` | No confident rule match |
| `AUTO_CLASSIFIED` | Rule matched (may still need review) |
| `REVIEWED` | Human reviewed (future) |
| `LOCKED` | Approved for accounts posting (future) |
