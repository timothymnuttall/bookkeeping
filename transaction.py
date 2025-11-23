
#!/usr/bin/env python3
"""
transaction.py
---------------
Defines the Transaction data model used throughout the bookkeeping parser.

Each Transaction represents a single entry from the parsed bank statement,
and now includes mapping metadata from the TransactionMapper.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Transaction:
    """
    Represents a single transaction line parsed from a bank statement.

    Attributes:
        day: int — transaction day
        month: str — month name (e.g., "May")
        year: int — four-digit year
        date_value: datetime — parsed date object
        description: str — mapped or meaningful description
        normalizedDesc: str — normalized raw description (e.g., 'pos<> supervalu')
        raw_description: str - the raw transaction from the pdf statement
        type: str - inflow or outflow
        mapped_to_column: str — target spreadsheet column (e.g., 'Suppliers')
        value: float — signed transaction amount
        balance: Optional[float] — account balance (optional)
    """

    date: str
    description: str
    type: str
    value: float
    raw_description: str = field(default="")
    normalizedDesc: str = field(default="")
    mapped_to_column: str = field(default="")
    balance: Optional[float] = None

    # ------------------------------------------------------------------
    def __post_init__(self):
        """Post-init hook to parse the date into structured components."""
        self.day, self.month, self.year, self.date_value = self._parse_date(self.date)

    # ------------------------------------------------------------------
    @staticmethod
    def _parse_date(date_str: str):
        """Internal helper to convert '05 May 2024' → components."""
        try:
            dt = datetime.strptime(date_str.strip(), "%d %b %Y")
            return dt.day, dt.strftime("%B"), dt.year, dt
        except Exception:
            return None, None, None, None

    # ------------------------------------------------------------------
    # 📅 Accessors
    def get_date_value(self) -> Optional[datetime]:
        return self.date_value

    def get_day(self) -> Optional[int]:
        return self.day

    def get_month(self) -> Optional[str]:
        return self.month

    def get_year(self) -> Optional[int]:
        return self.year

    def get_type(self) -> Optional[str]:
        return self.type

    # ------------------------------------------------------------------
    # 💬 Description fields
    def get_raw_description(self) -> Optional[str]:
        return self.raw_description

    def set_raw_description(self, rawDesc: str) -> None:
        self.raw_description = rawDesc

    def get_description(self) -> str:
        return self.description

    def set_description(self, desc: str) -> None:
        self.description = desc

    def get_normalized_desc(self) -> str:
        return self.normalizedDesc

    def set_normalized_desc(self, val: str) -> None:
        self.normalizedDesc = val

    # ------------------------------------------------------------------
    # 📊 Mapping / Spreadsheet
    def get_mapped_column(self) -> str:
        return self.mapped_to_column

    def set_mapped_column(self, val: str) -> None:
        self.mapped_to_column = val

    # ------------------------------------------------------------------
    # 💶 Amount / Balance
    def get_value(self) -> float:
        return self.value

    def set_value(self, val: float) -> None:
        self.value = val

    def get_balance(self) -> Optional[float]:
        return self.balance

    def set_balance(self, val: float) -> None:
        self.balance = val

    def set_type(self, tpe: str) -> None:
        self.type = tpe
        
    # ------------------------------------------------------------------
    # 🧾 Display
    @property
    def date_str(self) -> str:
        """Return formatted date string for spreadsheet export."""
        return self.date_value.strftime("%d %b %Y") if self.date_value else self.date

    def __repr__(self) -> str:
        sign = "+" if self.value >= 0 else ""
        return (
            f"Transaction({self.date_str}, {self.description!r}, "
            f"{sign}{self.value:.2f}, mapped_to={self.mapped_to_column!r})"
        )
    
