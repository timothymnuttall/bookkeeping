#!/usr/bin/env python3
"""Year-end fixed asset schedule + provisional depreciation journals."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

try:
    from ..sqlite_writer import euros_to_cents
    from .journal import JournalEntry, JournalLine
    from .openings import (
        BUILDINGS_ACCUM_CODE,
        BUILDINGS_CODE,
        EQUIPMENT_ACCUM_CODE,
        EQUIPMENT_CODE,
        LAND_CODE,
        MOTOR_ACCUM_CODE,
        MOTOR_CODE,
    )
    from .period import AccountingPeriod, default_period_for_year
except (ImportError, ModuleNotFoundError):
    from sqlite_writer import euros_to_cents
    from accounts.journal import JournalEntry, JournalLine
    from accounts.openings import (
        BUILDINGS_ACCUM_CODE,
        BUILDINGS_CODE,
        EQUIPMENT_ACCUM_CODE,
        EQUIPMENT_CODE,
        LAND_CODE,
        MOTOR_ACCUM_CODE,
        MOTOR_CODE,
    )
    from accounts.period import AccountingPeriod, default_period_for_year

YE_FA_SOURCE_PREFIX = "ye-fa:"

# P&L depreciation expense codes
DEP_EXPENSE_EQUIPMENT = "5210"
DEP_EXPENSE_MOTOR = "5220"
DEP_EXPENSE_BUILDINGS = "5230"

DEP_LEDGER_EXTRAS = [
    (DEP_EXPENSE_EQUIPMENT, "Depreciation - equipment", "EXPENSE", "DEBIT"),
    (DEP_EXPENSE_MOTOR, "Depreciation - motor vehicles", "EXPENSE", "DEBIT"),
    (DEP_EXPENSE_BUILDINGS, "Depreciation - farm buildings", "EXPENSE", "DEBIT"),
]


@dataclass(frozen=True)
class FaClassOpen:
    label: str
    cost_code: str
    accum_code: Optional[str]
    open_cost: float
    open_accum: float
    dep_charge: float  # provisional YE charge
    dep_expense_code: Optional[str]
    additions: float = 0.0
    disposals_cost: float = 0.0
    disposals_accum: float = 0.0


@dataclass(frozen=True)
class Ye2024FaFigures:
    """2024 FA roll-forward with provisional YE 2023 depreciation rates."""

    land: FaClassOpen
    buildings: FaClassOpen
    equipment: FaClassOpen
    motor: FaClassOpen


# Openings from YE 2023 TB; dep charges = YE 2023 provisional rates (Tim)
# Additions filled at post time from CAPITAL_PURCHASE sums (defaults 0 here).
YE_2024_FA_BASE = Ye2024FaFigures(
    land=FaClassOpen(
        label="Freehold land and residence",
        cost_code=LAND_CODE,
        accum_code=None,
        open_cost=209_463.10,
        open_accum=0.0,
        dep_charge=0.0,
        dep_expense_code=None,
    ),
    buildings=FaClassOpen(
        label="Farm buildings",
        cost_code=BUILDINGS_CODE,
        accum_code=BUILDINGS_ACCUM_CODE,
        open_cost=15_000.00,
        open_accum=15_000.00,
        dep_charge=0.0,  # YE 2023 charge
        dep_expense_code=DEP_EXPENSE_BUILDINGS,
    ),
    equipment=FaClassOpen(
        label="Equipment / plant",
        cost_code=EQUIPMENT_CODE,
        accum_code=EQUIPMENT_ACCUM_CODE,
        open_cost=4_525.00,
        open_accum=4_321.00,
        dep_charge=208.00,  # provisional YE 2023 rate
        dep_expense_code=DEP_EXPENSE_EQUIPMENT,
    ),
    motor=FaClassOpen(
        label="Motor vehicles",
        cost_code=MOTOR_CODE,
        accum_code=MOTOR_ACCUM_CODE,
        open_cost=12_700.00,
        open_accum=9_326.00,
        dep_charge=563.00,  # provisional YE 2023 rate
        dep_expense_code=DEP_EXPENSE_MOTOR,
    ),
)


def ye_fa_source_uuid(year: int, kind: str) -> str:
    return f"{YE_FA_SOURCE_PREFIX}{year}:{kind}"


def with_additions(
    base: Ye2024FaFigures,
    *,
    equipment_additions: float,
    motor_additions: float,
    buildings_additions: float = 0.0,
    land_additions: float = 0.0,
) -> Ye2024FaFigures:
    """Return figures with bank CAPITAL_PURCHASE addition totals applied."""

    def _copy(cls: FaClassOpen, add: float) -> FaClassOpen:
        return FaClassOpen(
            label=cls.label,
            cost_code=cls.cost_code,
            accum_code=cls.accum_code,
            open_cost=cls.open_cost,
            open_accum=cls.open_accum,
            dep_charge=cls.dep_charge,
            dep_expense_code=cls.dep_expense_code,
            additions=add,
            disposals_cost=cls.disposals_cost,
            disposals_accum=cls.disposals_accum,
        )

    return Ye2024FaFigures(
        land=_copy(base.land, land_additions),
        buildings=_copy(base.buildings, buildings_additions),
        equipment=_copy(base.equipment, equipment_additions),
        motor=_copy(base.motor, motor_additions),
    )


def fa_register_rows(figures: Ye2024FaFigures) -> List[Dict[str, Any]]:
    """Schedule rows for Accounts ODS FA_register tab."""
    rows: List[Dict[str, Any]] = []
    for cls in (figures.land, figures.buildings, figures.equipment, figures.motor):
        close_cost = round(
            cls.open_cost + cls.additions - cls.disposals_cost, 2
        )
        close_accum = round(
            cls.open_accum + cls.dep_charge - cls.disposals_accum, 2
        )
        nbv = round(close_cost - close_accum, 2)
        rows.append(
            {
                "label": cls.label,
                "cost_code": cls.cost_code,
                "accum_code": cls.accum_code or "",
                "open_cost": cls.open_cost,
                "additions": cls.additions,
                "disposals_cost": cls.disposals_cost,
                "close_cost": close_cost,
                "open_accum": cls.open_accum,
                "dep_charge": cls.dep_charge,
                "disposals_accum": cls.disposals_accum,
                "close_accum": close_accum,
                "nbv": nbv,
                "dep_note": (
                    "provisional YE 2023 rate"
                    if cls.dep_charge
                    else ("n/a" if cls.accum_code is None else "YE 2023 rate €0")
                ),
            }
        )
    return rows


def build_ye_fa_dep_entries(
    year: int,
    figures: Ye2024FaFigures,
    *,
    period: Optional[AccountingPeriod] = None,
) -> List[JournalEntry]:
    """
    DRAFT depreciation journals only.

    Additions are already in cash CAPITAL_PURCHASE journals (DR FA / CR bank) —
    do not re-post them here.
    """
    period = period or default_period_for_year(year)
    entries: List[JournalEntry] = []
    for kind, cls in (
        ("equipment", figures.equipment),
        ("motor", figures.motor),
        ("buildings", figures.buildings),
    ):
        if not cls.dep_charge or not cls.accum_code or not cls.dep_expense_code:
            continue
        cents = euros_to_cents(cls.dep_charge)
        if cents <= 0:
            continue
        source = ye_fa_source_uuid(year, f"dep-{kind}")
        narration = (
            f"YE {year} depreciation ({kind}) provisional @ YE 2023 charge "
            f"€{cls.dep_charge:,.2f}"
        )
        entry = JournalEntry(
            entry_date=f"31 Dec {year}",
            narration=narration,
            source_transaction_uuid=source,
            lines=[
                JournalLine(
                    account_code=cls.dep_expense_code,
                    debit_cents=cents,
                    memo=narration,
                ),
                JournalLine(
                    account_code=cls.accum_code,
                    credit_cents=cents,
                    memo=narration,
                ),
            ],
            status="DRAFT",
            review_required=True,  # provisional rates — accountant review
            period_label=period.label,
            entry_uuid=str(
                uuid.uuid5(uuid.NAMESPACE_URL, f"bookkeeping:journal:{source}")
            ),
        )
        entry.assert_balanced()
        entries.append(entry)
    return entries
