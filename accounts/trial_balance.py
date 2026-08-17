#!/usr/bin/env python3
"""Draft trial balance from opening_balances + journal_lines."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence


@dataclass(frozen=True)
class TrialBalanceLine:
    account_code: str
    account_name: str
    opening_debit_cents: int = 0
    opening_credit_cents: int = 0
    period_debit_cents: int = 0
    period_credit_cents: int = 0

    @property
    def closing_debit_cents(self) -> int:
        net = (
            self.opening_debit_cents
            - self.opening_credit_cents
            + self.period_debit_cents
            - self.period_credit_cents
        )
        return net if net > 0 else 0

    @property
    def closing_credit_cents(self) -> int:
        net = (
            self.opening_debit_cents
            - self.opening_credit_cents
            + self.period_debit_cents
            - self.period_credit_cents
        )
        return -net if net < 0 else 0


@dataclass
class TrialBalance:
    year: int
    lines: List[TrialBalanceLine]

    def total_opening_debits(self) -> int:
        return sum(ln.opening_debit_cents for ln in self.lines)

    def total_opening_credits(self) -> int:
        return sum(ln.opening_credit_cents for ln in self.lines)

    def total_period_debits(self) -> int:
        return sum(ln.period_debit_cents for ln in self.lines)

    def total_period_credits(self) -> int:
        return sum(ln.period_credit_cents for ln in self.lines)

    def total_closing_debits(self) -> int:
        return sum(ln.closing_debit_cents for ln in self.lines)

    def total_closing_credits(self) -> int:
        return sum(ln.closing_credit_cents for ln in self.lines)

    def closing_balanced(self) -> bool:
        return self.total_closing_debits() == self.total_closing_credits()

    def to_rows(self) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for ln in self.lines:
            rows.append(
                {
                    "account_code": ln.account_code,
                    "account_name": ln.account_name,
                    "opening_debit": round(ln.opening_debit_cents / 100.0, 2),
                    "opening_credit": round(ln.opening_credit_cents / 100.0, 2),
                    "period_debit": round(ln.period_debit_cents / 100.0, 2),
                    "period_credit": round(ln.period_credit_cents / 100.0, 2),
                    "closing_debit": round(ln.closing_debit_cents / 100.0, 2),
                    "closing_credit": round(ln.closing_credit_cents / 100.0, 2),
                }
            )
        return rows


def build_trial_balance_from_maps(
    year: int,
    *,
    openings: Sequence[Dict[str, Any]],
    movements: Sequence[Dict[str, Any]],
    names: Optional[Dict[str, str]] = None,
) -> TrialBalance:
    """
    Combine opening rows and period journal movements.

    ``openings``: account_code, debit_cents, credit_cents, account_name?
    ``movements``: account_code, debit_cents, credit_cents
    """
    names = names or {}
    by_code: Dict[str, Dict[str, Any]] = {}

    def _ensure(code: str, name: str = "") -> Dict[str, Any]:
        if code not in by_code:
            by_code[code] = {
                "account_code": code,
                "account_name": name or names.get(code, ""),
                "opening_debit_cents": 0,
                "opening_credit_cents": 0,
                "period_debit_cents": 0,
                "period_credit_cents": 0,
            }
        elif name and not by_code[code]["account_name"]:
            by_code[code]["account_name"] = name
        return by_code[code]

    for r in openings:
        code = str(r["account_code"])
        row = _ensure(code, str(r.get("account_name") or ""))
        row["opening_debit_cents"] += int(r.get("debit_cents") or 0)
        row["opening_credit_cents"] += int(r.get("credit_cents") or 0)

    for r in movements:
        code = str(r["account_code"])
        row = _ensure(code, str(r.get("account_name") or ""))
        row["period_debit_cents"] += int(r.get("debit_cents") or 0)
        row["period_credit_cents"] += int(r.get("credit_cents") or 0)

    lines = [
        TrialBalanceLine(
            account_code=v["account_code"],
            account_name=v["account_name"],
            opening_debit_cents=v["opening_debit_cents"],
            opening_credit_cents=v["opening_credit_cents"],
            period_debit_cents=v["period_debit_cents"],
            period_credit_cents=v["period_credit_cents"],
        )
        for v in sorted(by_code.values(), key=lambda x: x["account_code"])
    ]
    # Drop zero lines
    lines = [
        ln
        for ln in lines
        if ln.opening_debit_cents
        or ln.opening_credit_cents
        or ln.period_debit_cents
        or ln.period_credit_cents
    ]
    return TrialBalance(year=year, lines=lines)
