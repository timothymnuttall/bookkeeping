#!/usr/bin/env python3
"""Draft Profit & Loss and Balance Sheet from a TrialBalance."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .trial_balance import TrialBalance, TrialBalanceLine

# Employment / PAYE — on capital account (YE 2022 “Salary”), not farm P&L.
EMPLOYMENT_CODE = "4300"
CAPITAL_CODE = "3000"
DRAWINGS_CODE = "3200"

# Prefer chart names when DB still has stub “Account ####”.
DISPLAY_NAMES: Dict[str, str] = {
    "1510": "Motor vehicles",
    "2300": "Tax / Revenue (stub — review)",
    "5040": "Transport",
    "6300": "Repairs and renewals",
    "6900": "Other expenses",
}

# Fixed-asset cost / accum. dep codes (15xx)
FIXED_ASSET_PREFIX = "15"
CURRENT_ASSET_CODES_MAX = "1499"  # 1000–1499 current; 15xx fixed

DEFAULT_ACCOUNT_TYPES: Dict[str, str] = {
    "1000": "ASSET",
    "1010": "ASSET",
    "1100": "ASSET",
    "1200": "ASSET",
    "1210": "ASSET",
    "1400": "ASSET",
    "1500": "ASSET",
    "1509": "ASSET",
    "1510": "ASSET",
    "1519": "ASSET",
    "1520": "ASSET",
    "1530": "ASSET",
    "1539": "ASSET",
    "2000": "LIABILITY",
    "2010": "LIABILITY",
    "2200": "LIABILITY",
    "2210": "LIABILITY",
    "2220": "LIABILITY",
    "2230": "LIABILITY",
    "2300": "LIABILITY",
    "3000": "CAPITAL",
    "3200": "CAPITAL",
    "4000": "INCOME",
    "4200": "INCOME",
    "4300": "INCOME",
    "5010": "COST_OF_SALES",
    "5020": "COST_OF_SALES",
    "5030": "COST_OF_SALES",
    "5040": "COST_OF_SALES",
    "5100": "COST_OF_SALES",
    "5210": "EXPENSE",
    "5220": "EXPENSE",
    "5230": "EXPENSE",
    "6000": "EXPENSE",
    "6100": "EXPENSE",
    "6200": "EXPENSE",
    "6300": "EXPENSE",
    "6600": "EXPENSE",
    "6700": "EXPENSE",
    "6800": "EXPENSE",
    "6900": "EXPENSE",
    "9999": "ASSET",
}


def _cents_to_euros(cents: int) -> float:
    return round(int(cents or 0) / 100.0, 2)


def _closing_net_cents(ln: TrialBalanceLine) -> int:
    """Debit-positive net closing (DR − CR)."""
    return (
        ln.opening_debit_cents
        - ln.opening_credit_cents
        + ln.period_debit_cents
        - ln.period_credit_cents
    )


def display_name(code: str, fallback: str = "") -> str:
    if code in DISPLAY_NAMES:
        return DISPLAY_NAMES[code]
    name = (fallback or "").strip()
    if name and not name.startswith("Account "):
        return name
    return name or f"Account {code}"


def resolve_account_type(
    code: str, types: Optional[Dict[str, str]] = None
) -> str:
    types = types or {}
    if code in types and types[code]:
        return str(types[code]).upper()
    if code in DEFAULT_ACCOUNT_TYPES:
        return DEFAULT_ACCOUNT_TYPES[code]
    if code.startswith("1"):
        return "ASSET"
    if code.startswith("2"):
        return "LIABILITY"
    if code.startswith("3"):
        return "CAPITAL"
    if code.startswith("4"):
        return "INCOME"
    if code.startswith("5"):
        return "COST_OF_SALES"
    if code.startswith("6") or code.startswith("7"):
        return "EXPENSE"
    return "ASSET"


@dataclass
class StatementLine:
    section: str
    label: str
    amount_euros: float
    account_code: str = ""
    is_total: bool = False
    is_header: bool = False
    note: str = ""

    def to_row(self) -> Dict[str, Any]:
        return {
            "section": self.section,
            "label": self.label,
            "amount": self.amount_euros if not self.is_header else "",
            "account_code": self.account_code,
            "is_total": self.is_total,
            "is_header": self.is_header,
            "note": self.note,
        }


@dataclass
class ProfitAndLoss:
    year: int
    lines: List[StatementLine]
    trading_income_euros: float
    cost_of_sales_euros: float
    expenses_euros: float
    farm_net_euros: float  # profit positive / loss negative

    def to_rows(self) -> List[Dict[str, Any]]:
        return [ln.to_row() for ln in self.lines]


@dataclass
class BalanceSheet:
    year: int
    lines: List[StatementLine]
    net_assets_euros: float
    closing_capital_euros: float
    balanced: bool
    draft_notes: List[str] = field(default_factory=list)

    def to_rows(self) -> List[Dict[str, Any]]:
        return [ln.to_row() for ln in self.lines]


@dataclass
class FinancialStatements:
    year: int
    profit_and_loss: ProfitAndLoss
    balance_sheet: BalanceSheet


def build_profit_and_loss(
    tb: TrialBalance,
    account_types: Optional[Dict[str, str]] = None,
) -> ProfitAndLoss:
    """Farm trading P&L (excludes employment 4300)."""
    types = account_types or {}
    income_lines: List[Tuple[TrialBalanceLine, int]] = []
    cos_lines: List[Tuple[TrialBalanceLine, int]] = []
    exp_lines: List[Tuple[TrialBalanceLine, int]] = []

    for ln in tb.lines:
        at = resolve_account_type(ln.account_code, types)
        net = _closing_net_cents(ln)
        if net == 0:
            continue
        if at == "INCOME" and ln.account_code == EMPLOYMENT_CODE:
            continue
        if at == "INCOME":
            # Income: credit balance → positive revenue (−net if debit-positive)
            income_lines.append((ln, -net))
        elif at == "COST_OF_SALES":
            cos_lines.append((ln, net))
        elif at == "EXPENSE":
            exp_lines.append((ln, net))

    rows: List[StatementLine] = []
    rows.append(
        StatementLine(
            "title",
            f"Profit & Loss Account For The Year Ended 31 December {tb.year}: "
            "Horse Farming (DRAFT)",
            0.0,
            is_header=True,
        )
    )
    rows.append(StatementLine("income", "Sales / trading income", 0.0, is_header=True))

    income_total = 0
    for ln, amt in sorted(income_lines, key=lambda x: x[0].account_code):
        income_total += amt
        rows.append(
            StatementLine(
                "income",
                display_name(ln.account_code, ln.account_name),
                _cents_to_euros(amt),
                account_code=ln.account_code,
            )
        )
    rows.append(
        StatementLine(
            "income",
            "Total trading income",
            _cents_to_euros(income_total),
            is_total=True,
        )
    )

    rows.append(StatementLine("cos", "Cost of sales", 0.0, is_header=True))
    cos_total = 0
    for ln, amt in sorted(cos_lines, key=lambda x: x[0].account_code):
        cos_total += amt
        rows.append(
            StatementLine(
                "cos",
                display_name(ln.account_code, ln.account_name),
                _cents_to_euros(amt),
                account_code=ln.account_code,
            )
        )
    rows.append(
        StatementLine(
            "cos",
            "Total cost of sales",
            _cents_to_euros(cos_total),
            is_total=True,
        )
    )
    gross = income_total - cos_total
    rows.append(
        StatementLine(
            "gross",
            "Gross profit/(loss)",
            _cents_to_euros(gross),
            is_total=True,
        )
    )

    rows.append(StatementLine("expenses", "Expenses", 0.0, is_header=True))
    exp_total = 0
    for ln, amt in sorted(exp_lines, key=lambda x: x[0].account_code):
        exp_total += amt
        rows.append(
            StatementLine(
                "expenses",
                display_name(ln.account_code, ln.account_name),
                _cents_to_euros(amt),
                account_code=ln.account_code,
            )
        )
    rows.append(
        StatementLine(
            "expenses",
            "Total expenses",
            _cents_to_euros(exp_total),
            is_total=True,
        )
    )
    farm_net = income_total - cos_total - exp_total
    rows.append(
        StatementLine(
            "result",
            "Net profit/(loss) for the year: Horse Farming",
            _cents_to_euros(farm_net),
            is_total=True,
        )
    )

    return ProfitAndLoss(
        year=tb.year,
        lines=rows,
        trading_income_euros=_cents_to_euros(income_total),
        cost_of_sales_euros=_cents_to_euros(cos_total),
        expenses_euros=_cents_to_euros(exp_total),
        farm_net_euros=_cents_to_euros(farm_net),
    )


def _is_fixed_asset(code: str) -> bool:
    return code.startswith("15")


def _is_current_asset(code: str, atype: str) -> bool:
    if atype != "ASSET":
        return False
    if _is_fixed_asset(code):
        return False
    return True


def build_balance_sheet(
    tb: TrialBalance,
    *,
    farm_net_euros: float,
    account_types: Optional[Dict[str, str]] = None,
    capital_bridge_tb: Optional[TrialBalance] = None,
) -> BalanceSheet:
    """
    Balance sheet at year end from TB closings + capital bridge.

    Employment (4300) and drawings (3200) sit in Financed By, not assets.
    Farm P&L result is brought down from the P&L.

    When YE closing journals have been posted, pass ``capital_bridge_tb`` as the
    **pre-close** TB (exclude ``ye-close:``) so Financed By does not double-count
    P&L already absorbed into capital 3000. Asset/liability lines still use ``tb``
    (normally the post-close TB).
    """
    types = account_types or {}
    bridge_tb = capital_bridge_tb or tb
    bridge_by = {ln.account_code: ln for ln in bridge_tb.lines}

    fixed: List[Tuple[TrialBalanceLine, int]] = []
    current: List[Tuple[TrialBalanceLine, int]] = []
    liabilities: List[Tuple[TrialBalanceLine, int]] = []
    draft_notes: List[str] = []

    for ln in tb.lines:
        at = resolve_account_type(ln.account_code, types)
        net = _closing_net_cents(ln)
        if net == 0:
            continue
        if at in {"INCOME", "COST_OF_SALES", "EXPENSE"}:
            continue
        if at == "CAPITAL":
            continue
        if at == "LIABILITY":
            # Liability amount: credit-positive (−net)
            liabilities.append((ln, -net))
            if net > 0:
                draft_notes.append(
                    f"{ln.account_code} {display_name(ln.account_code, ln.account_name)} "
                    f"has a debit balance €{_cents_to_euros(net):,.2f} (shown as negative liability)"
                )
            continue
        if at == "ASSET":
            if _is_fixed_asset(ln.account_code):
                fixed.append((ln, net))
            elif _is_current_asset(ln.account_code, at):
                current.append((ln, net))
                if ln.account_code == "9999":
                    draft_notes.append(
                        f"Suspense 9999 €{_cents_to_euros(net):,.2f} included in current assets (review)"
                    )
                if ln.account_code == "1400" and net < 0:
                    draft_notes.append(
                        f"Investments 1400 credit balance €{_cents_to_euros(-net):,.2f} "
                        "(shown as negative asset — review)"
                    )

    rows: List[StatementLine] = []
    rows.append(
        StatementLine(
            "title",
            f"Balance Sheet as at 31 December {tb.year} (DRAFT)",
            0.0,
            is_header=True,
        )
    )

    rows.append(StatementLine("fa", "Fixed Assets", 0.0, is_header=True))
    fa_total = 0
    for ln, amt in sorted(fixed, key=lambda x: x[0].account_code):
        fa_total += amt
        rows.append(
            StatementLine(
                "fa",
                display_name(ln.account_code, ln.account_name),
                _cents_to_euros(amt),
                account_code=ln.account_code,
            )
        )
    rows.append(
        StatementLine(
            "fa",
            "Total fixed assets",
            _cents_to_euros(fa_total),
            is_total=True,
        )
    )

    rows.append(StatementLine("ca", "Current Assets", 0.0, is_header=True))
    ca_total = 0
    for ln, amt in sorted(current, key=lambda x: x[0].account_code):
        ca_total += amt
        rows.append(
            StatementLine(
                "ca",
                display_name(ln.account_code, ln.account_name),
                _cents_to_euros(amt),
                account_code=ln.account_code,
            )
        )
    rows.append(
        StatementLine(
            "ca",
            "Total current assets",
            _cents_to_euros(ca_total),
            is_total=True,
        )
    )

    rows.append(StatementLine("cl", "Current Liabilities", 0.0, is_header=True))
    cl_total = 0
    for ln, amt in sorted(liabilities, key=lambda x: x[0].account_code):
        cl_total += amt
        rows.append(
            StatementLine(
                "cl",
                display_name(ln.account_code, ln.account_name),
                _cents_to_euros(amt),
                account_code=ln.account_code,
            )
        )
    rows.append(
        StatementLine(
            "cl",
            "Total current liabilities",
            _cents_to_euros(cl_total),
            is_total=True,
        )
    )

    net_assets_cents = fa_total + ca_total - cl_total
    rows.append(
        StatementLine(
            "net",
            "Net Assets",
            _cents_to_euros(net_assets_cents),
            is_total=True,
        )
    )

    # --- Financed by / capital account (prefer pre-close bridge TB) ---
    cap = bridge_by.get(CAPITAL_CODE)
    drw = bridge_by.get(DRAWINGS_CODE)
    emp = bridge_by.get(EMPLOYMENT_CODE)

    opening_capital_cents = 0
    capital_introduced_cents = 0
    if cap:
        opening_capital_cents = cap.opening_credit_cents - cap.opening_debit_cents
        capital_introduced_cents = cap.period_credit_cents - cap.period_debit_cents
    drawings_cents = 0
    if drw:
        drawings_cents = _closing_net_cents(drw)  # debit-positive
    employment_cents = 0
    if emp:
        employment_cents = -_closing_net_cents(emp)  # credit → positive

    farm_net_cents = int(round(farm_net_euros * 100))
    closing_capital_cents = (
        opening_capital_cents
        + capital_introduced_cents
        + employment_cents
        + farm_net_cents
        - drawings_cents
    )

    rows.append(StatementLine("fin", "Financed By:", 0.0, is_header=True))
    rows.append(
        StatementLine(
            "fin",
            "Opening capital",
            _cents_to_euros(opening_capital_cents),
            account_code=CAPITAL_CODE,
        )
    )
    if capital_introduced_cents:
        rows.append(
            StatementLine(
                "fin",
                "Capital introduced / period movements (3000)",
                _cents_to_euros(capital_introduced_cents),
                account_code=CAPITAL_CODE,
            )
        )
    if employment_cents:
        rows.append(
            StatementLine(
                "fin",
                "Employment / PAYE income (salary)",
                _cents_to_euros(employment_cents),
                account_code=EMPLOYMENT_CODE,
            )
        )
    rows.append(
        StatementLine(
            "fin",
            "Net profit/(loss) for the year: Horse Farming",
            _cents_to_euros(farm_net_cents),
        )
    )
    if drawings_cents:
        rows.append(
            StatementLine(
                "fin",
                "Drawings",
                _cents_to_euros(-drawings_cents),
                account_code=DRAWINGS_CODE,
                note="shown as deduction",
            )
        )
    rows.append(
        StatementLine(
            "fin",
            "Closing capital",
            _cents_to_euros(closing_capital_cents),
            is_total=True,
        )
    )

    balanced = closing_capital_cents == net_assets_cents
    if not balanced:
        draft_notes.append(
            f"Financed-by closing capital €{_cents_to_euros(closing_capital_cents):,.2f} "
            f"≠ net assets €{_cents_to_euros(net_assets_cents):,.2f} "
            f"(diff €{_cents_to_euros(closing_capital_cents - net_assets_cents):,.2f}) — DRAFT review"
        )

    if draft_notes:
        rows.append(StatementLine("notes", "Draft notes", 0.0, is_header=True))
        for note in draft_notes:
            rows.append(StatementLine("notes", note, 0.0, is_header=True, note=note))

    return BalanceSheet(
        year=tb.year,
        lines=rows,
        net_assets_euros=_cents_to_euros(net_assets_cents),
        closing_capital_euros=_cents_to_euros(closing_capital_cents),
        balanced=balanced,
        draft_notes=draft_notes,
    )


def build_financial_statements(
    tb: TrialBalance,
    account_types: Optional[Dict[str, str]] = None,
) -> FinancialStatements:
    types = account_types or dict(DEFAULT_ACCOUNT_TYPES)
    pnl = build_profit_and_loss(tb, types)
    bs = build_balance_sheet(
        tb, farm_net_euros=pnl.farm_net_euros, account_types=types
    )
    return FinancialStatements(
        year=tb.year, profit_and_loss=pnl, balance_sheet=bs
    )


def build_losses_cf_note(
    year: int,
    *,
    farm_net_euros: float,
    tax_loss_cf_euros: Optional[float] = None,
    ca_cf_euros: Optional[float] = None,
    employment_euros: Optional[float] = None,
    tax_loss_source: str = "",
) -> List[Dict[str, Any]]:
    """
    Working note: prior tax farming losses C/F + current-year farm P&L.

    Loss amounts are shown as **positive** euros (easier to read).
    ``tax_loss_cf_euros`` / ``ca_cf_euros`` may be stored signed (negative = loss).
    """

    def _as_loss_positive(v: Optional[float]) -> Optional[float]:
        if v is None:
            return None
        return round(abs(float(v)), 2)

    rows: List[Dict[str, Any]] = []
    rows.append(
        {
            "section": "title",
            "label": f"Farming losses note — {year} (DRAFT / tax working)",
            "amount": "",
            "account_code": "",
            "note": "Not a Form 11 computation",
            "is_header": True,
        }
    )

    loss_cf = _as_loss_positive(tax_loss_cf_euros)
    if loss_cf is not None:
        rows.append(
            {
                "section": "cf",
                "label": f"Farming losses C/F into {year} (from prior tax comp)",
                "amount": loss_cf,
                "account_code": "",
                "note": tax_loss_source
                or "provisional_inputs TAX_LOSS_CF",
                "is_header": False,
            }
        )
    else:
        rows.append(
            {
                "section": "cf",
                "label": f"Farming losses C/F into {year}",
                "amount": "",
                "account_code": "",
                "note": "Not found in provisional_inputs — import 2023 tax submission",
                "is_header": False,
            }
        )

    # Current year: loss if farm_net negative
    cy_loss = round(-farm_net_euros, 2) if farm_net_euros < 0 else 0.0
    cy_profit = round(farm_net_euros, 2) if farm_net_euros > 0 else 0.0
    if farm_net_euros < 0:
        rows.append(
            {
                "section": "cy",
                "label": f"{year} farm trading loss (draft P&L)",
                "amount": cy_loss,
                "account_code": "",
                "note": "Profit_and_Loss tab — Horse Farming net",
                "is_header": False,
            }
        )
    else:
        rows.append(
            {
                "section": "cy",
                "label": f"{year} farm trading profit (draft P&L)",
                "amount": cy_profit,
                "account_code": "",
                "note": "Profit_and_Loss tab — reduces losses when set off",
                "is_header": False,
            }
        )

    if loss_cf is not None and farm_net_euros < 0:
        total = round(loss_cf + cy_loss, 2)
        rows.append(
            {
                "section": "total",
                "label": "Indicative farming losses (C/F + current year)",
                "amount": total,
                "account_code": "",
                "note": "Working estimate only — not for filing",
                "is_header": False,
                "is_total": True,
            }
        )
    elif loss_cf is not None and farm_net_euros >= 0:
        remaining = round(max(0.0, loss_cf - cy_profit), 2)
        rows.append(
            {
                "section": "total",
                "label": "Indicative losses still available after current-year profit",
                "amount": remaining,
                "account_code": "",
                "note": "Working estimate only — tax set-off rules apply",
                "is_header": False,
                "is_total": True,
            }
        )

    rows.append(
        {
            "section": "other",
            "label": "Other (not in farming-loss total above)",
            "amount": "",
            "account_code": "",
            "note": "",
            "is_header": True,
        }
    )
    ca = _as_loss_positive(ca_cf_euros)
    if ca is not None:
        rows.append(
            {
                "section": "other",
                "label": f"Capital allowances C/F into {year}",
                "amount": ca,
                "account_code": "",
                "note": "Tax CA pool — separate from accounts depreciation",
                "is_header": False,
            }
        )
    if employment_euros is not None and abs(employment_euros) > 0.005:
        rows.append(
            {
                "section": "other",
                "label": f"{year} employment / PAYE income",
                "amount": round(abs(float(employment_euros)), 2),
                "account_code": "4300",
                "note": "On Balance Sheet capital section — may offset tax; not farm P&L",
                "is_header": False,
            }
        )

    rows.append(
        {
            "section": "caveat",
            "label": (
                "Caveat: tax loss C/F comes from the prior Form 11 / IT comp; "
                "draft accounts P&L may change after suspense, loan coding, and sale/CGT journals. "
                "Form 11 (M8) is the filing source of truth."
            ),
            "amount": "",
            "account_code": "",
            "note": "",
            "is_header": True,
        }
    )
    return rows
