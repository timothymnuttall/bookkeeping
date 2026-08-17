#!/usr/bin/env python3
"""Year-end closing journals: clear P&L (+ drawings) into capital."""

from __future__ import annotations

import uuid
from typing import Dict, List, Optional, Sequence, Tuple

try:
    from .financial_statements import (
        CAPITAL_CODE,
        DRAWINGS_CODE,
        resolve_account_type,
    )
    from .journal import JournalEntry, JournalLine
    from .period import AccountingPeriod, default_period_for_year
    from .trial_balance import TrialBalance, TrialBalanceLine
except (ImportError, ModuleNotFoundError):
    from accounts.financial_statements import (
        CAPITAL_CODE,
        DRAWINGS_CODE,
        resolve_account_type,
    )
    from accounts.journal import JournalEntry, JournalLine
    from accounts.period import AccountingPeriod, default_period_for_year
    from accounts.trial_balance import TrialBalance, TrialBalanceLine

YE_CLOSE_SOURCE_PREFIX = "ye-close:"

# Account types cleared into capital at year end
PNL_TYPES = frozenset({"INCOME", "COST_OF_SALES", "EXPENSE"})


def ye_close_source_uuid(year: int, kind: str) -> str:
    return f"{YE_CLOSE_SOURCE_PREFIX}{year}:{kind}"


def _closing_net_cents(ln: TrialBalanceLine) -> int:
    return (
        ln.opening_debit_cents
        - ln.opening_credit_cents
        + ln.period_debit_cents
        - ln.period_credit_cents
    )


def _entry(
    *,
    year: int,
    kind: str,
    narration: str,
    lines: List[JournalLine],
    period: AccountingPeriod,
) -> JournalEntry:
    source = ye_close_source_uuid(year, kind)
    entry = JournalEntry(
        entry_date=f"31 Dec {year}",
        narration=narration,
        source_transaction_uuid=source,
        lines=lines,
        status="DRAFT",
        review_required=True,
        period_label=period.label,
        entry_uuid=str(
            uuid.uuid5(uuid.NAMESPACE_URL, f"bookkeeping:journal:{source}")
        ),
    )
    entry.assert_balanced()
    return entry


def accounts_to_close(
    tb: TrialBalance,
    account_types: Optional[Dict[str, str]] = None,
    *,
    include_drawings: bool = True,
) -> List[Tuple[TrialBalanceLine, int, str]]:
    """
    Return (line, closing_net_cents, reason) for accounts to clear into capital.

    ``closing_net_cents`` is debit-positive (DR − CR).
    """
    types = account_types or {}
    out: List[Tuple[TrialBalanceLine, int, str]] = []
    for ln in tb.lines:
        net = _closing_net_cents(ln)
        if net == 0:
            continue
        at = resolve_account_type(ln.account_code, types)
        if at in PNL_TYPES:
            out.append((ln, net, at))
        elif include_drawings and ln.account_code == DRAWINGS_CODE:
            out.append((ln, net, "DRAWINGS"))
    return sorted(out, key=lambda x: x[0].account_code)


def build_closing_entries(
    year: int,
    tb: TrialBalance,
    account_types: Optional[Dict[str, str]] = None,
    *,
    include_drawings: bool = True,
    period: Optional[AccountingPeriod] = None,
) -> List[JournalEntry]:
    """
    Build DRAFT journals that zero P&L (and optionally drawings) into capital.

    For each account with closing net N (debit-positive):
      - post the opposite on the account (to zero it)
      - post N on capital (DR if N>0, CR if N<0)
    """
    period = period or default_period_for_year(year)
    to_close = accounts_to_close(
        tb, account_types, include_drawings=include_drawings
    )
    if not to_close:
        return []

    pnl_lines: List[JournalLine] = []
    draw_lines: List[JournalLine] = []
    pnl_capital_net = 0
    draw_capital_net = 0

    for ln, net, reason in to_close:
        # Opposite on the account to clear
        if net > 0:
            clear = JournalLine(ln.account_code, credit_cents=net)
        else:
            clear = JournalLine(ln.account_code, debit_cents=-net)

        if reason == "DRAWINGS":
            draw_lines.append(clear)
            draw_capital_net += net
        else:
            pnl_lines.append(clear)
            pnl_capital_net += net

    entries: List[JournalEntry] = []

    if pnl_lines:
        if pnl_capital_net > 0:
            pnl_lines.append(JournalLine(CAPITAL_CODE, debit_cents=pnl_capital_net))
        elif pnl_capital_net < 0:
            pnl_lines.append(
                JournalLine(CAPITAL_CODE, credit_cents=-pnl_capital_net)
            )
        entries.append(
            _entry(
                year=year,
                kind="pnl",
                narration=(
                    f"YE {year} close P&L to capital "
                    f"(net to 3000: {pnl_capital_net / 100.0:,.2f} debit-positive)"
                ),
                lines=pnl_lines,
                period=period,
            )
        )

    if draw_lines:
        if draw_capital_net > 0:
            draw_lines.append(
                JournalLine(CAPITAL_CODE, debit_cents=draw_capital_net)
            )
        elif draw_capital_net < 0:
            draw_lines.append(
                JournalLine(CAPITAL_CODE, credit_cents=-draw_capital_net)
            )
        entries.append(
            _entry(
                year=year,
                kind="drawings",
                narration=f"YE {year} close drawings to capital",
                lines=draw_lines,
                period=period,
            )
        )

    return entries


def closing_bs_opening_lines(
    tb: TrialBalance,
    account_types: Optional[Dict[str, str]] = None,
    *,
    from_year: int,
    require_pnl_cleared: bool = True,
) -> List:
    """
    Build OpeningBalanceLine list from closing TB (BS accounts only).

    Raises ValueError if P&L/drawings still have balances when required.
    """
    try:
        from .openings import OpeningBalanceLine
    except (ImportError, ModuleNotFoundError):
        from accounts.openings import OpeningBalanceLine

    types = account_types or {}
    leftovers = accounts_to_close(tb, types, include_drawings=True)
    if require_pnl_cleared and leftovers:
        codes = ", ".join(f"{ln.account_code}({net})" for ln, net, _ in leftovers[:12])
        raise ValueError(
            "P&L/drawings still open on TB — post closing journals first. "
            f"Examples: {codes}"
        )

    lines: List[OpeningBalanceLine] = []
    note = f"Roll-forward from YE {from_year} closing TB (after P&L close)"
    for ln in tb.lines:
        net = _closing_net_cents(ln)
        if net == 0:
            continue
        at = resolve_account_type(ln.account_code, types)
        if at in PNL_TYPES or ln.account_code == DRAWINGS_CODE:
            continue
        if at not in {"ASSET", "LIABILITY", "CAPITAL"}:
            continue
        if net > 0:
            lines.append(
                OpeningBalanceLine(
                    ln.account_code, debit_cents=net, notes=note
                )
            )
        else:
            lines.append(
                OpeningBalanceLine(
                    ln.account_code, credit_cents=-net, notes=note
                )
            )
    lines.sort(key=lambda x: x.account_code)
    return lines
