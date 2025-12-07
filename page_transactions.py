#!/usr/bin/env python3
"""
page_transactions.py
Corrected version with robust FX description extraction & FX amount handling.
"""

from __future__ import annotations
import re
import unicodedata
from typing import List, Optional

from bookkeeping.transaction import Transaction
from bookkeeping.transaction_mapper import TransactionMapper


class PageTransactions:

    DATE_PATTERN = re.compile(r"^\s*(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})\b")

    AMOUNT_FINDER = re.compile(
        r"([+-]?\s?(?:€)?\s?\d{1,3}(?:,\d{3})*\.\d{2}\s?(?:CR|DR|OD)?"
        r"|"
        r"-?\s?(?:€)?\s?\d+\.\d{2})",
        re.IGNORECASE,
    )

    # Detect PxxxxGB – identifies FX POS lines
    FX_POS = re.compile(r"\bp\d{4}[a-z]{2}\b", re.IGNORECASE)

    # ⭐ FX block that covers all 3 of your FX patterns
    FX_BLOCK = re.compile(
        r'\bp\d{4}[a-z]{2}\b'     # merchant code
        r'\s*'
        r'\d{1,3}\.\d{2}'         # foreign amount: 7.99 / 34.95 / 102.25
        r'@'
        r'1\.\d{2,6}',            # FX rate: 1.xx to 1.xxxxxx
        re.IGNORECASE
    )

    INFLOW_HINTS = re.compile(
        r"(revcom|received|refund|credit|repay|pershing|cto|corp2003|CHQM CR|bal term|Rtn|NU006|Orlagh\s*SP|foley|\s*Credit\s*SP|h01)",
        re.IGNORECASE,
    )


    # ----------------------------------------------------------------------
    def __init__(self, lines: List[str], mapper: TransactionMapper):
        self.raw_lines = [
            unicodedata.normalize("NFKD", l).replace("\xa0", " ").strip()
            for l in lines if l.strip()
        ]
        self.mapper = mapper
        self._transactions: List[Transaction] = []

    # ----------------------------------------------------------------------
    def parse_transactions(self, debug: bool = False) -> None:
        last_date: Optional[str] = None

        for line in self.raw_lines:

            # 1. Detect date
            m_date = self.DATE_PATTERN.match(line)
            has_date = bool(m_date)
            if has_date:
                last_date = " ".join(m_date.groups())
            elif not last_date:
                continue

            # 2. Find ALL numeric tokens (foreign, payment, balance)
            matches = list(self.AMOUNT_FINDER.finditer(line))
            if not matches:
                continue

            is_fx = bool(self.FX_POS.search(line))

            # ----------------------------------------------------------
            # 3. FX AMOUNT HANDLING — the key fix
            # ----------------------------------------------------------
            if is_fx:

                # Extract the FX block (never slice inside it)
                m_fx_block = self.FX_BLOCK.search(line)
                if not m_fx_block:
                    # Fallback to old behaviour if strange data
                    amt_match = matches[0]
                else:
                    fx_block_end = m_fx_block.end()

                    # Find 2-decimal numbers AFTER FX block (so no fragments)
                    post_fx_text = line[fx_block_end:]
                    two_dp = re.findall(r"\d{1,3}\.\d{2}", post_fx_text)

                    if two_dp:
                        # First valid 2dp value AFTER FX block = payment amount
                        amt_str = two_dp[0]
                        # Create a fake match-like object for slicing later
                        class Fake:
                            def __init__(self, s, idx):
                                self._s = s
                                self._idx = idx
                            def group(self, *_):
                                return self._s
                            def start(self):
                                return self._idx
                        # Locate this occurrence in the original string
                        idx = line.find(amt_str, fx_block_end)
                        amt_match = Fake(amt_str, idx)
                    else:
                        amt_match = matches[0]

            else:
                # Non-FX: first match is payment
                amt_match = matches[0]

            amt_str = amt_match.group(0)

            # ----------------------------------------------------------
            # 4. EXTRACT DESCRIPTION
            # ----------------------------------------------------------
            if is_fx and (m_fx_block := self.FX_BLOCK.search(line)):
                # FULL FX block becomes the raw description
                desc = m_fx_block.group(0)
            else:
                # Normal lines slice before amount
                desc_start = m_date.end() if has_date else 0
                desc = line[desc_start:amt_match.start()].strip()

            desc = re.sub(r"\s{2,}", " ", desc)
            raw_desc = desc

            # Skip "balance forward"
            if re.search(r"balance\s+forward", desc, re.IGNORECASE):
                continue

            # ----------------------------------------------------------
            # 5. Clean amount
            # ----------------------------------------------------------
            amt_clean = re.sub(r"(CR|DR|OD)", "", amt_str, flags=re.IGNORECASE)
            amt_clean = amt_clean.replace("€", "").replace(",", "").replace(" ", "")

            try:
                value = float(amt_clean)
            except ValueError:
                continue

            value = abs(value)

            # ----------------------------------------------------------
            # 6. inflow vs outflow
            # ----------------------------------------------------------
            if re.search(r"365\s*online", raw_desc, re.IGNORECASE):
                txn_type = "outflow"
            elif self.INFLOW_HINTS.search(raw_desc):
                txn_type = "inflow"
            else:
                txn_type = "outflow"

            # ----------------------------------------------------------
            # 7. Let the mapper normalise + map it (your architecture)
            # ----------------------------------------------------------
            meaning, mapped_col = self.mapper.map_description(raw_desc)

            # ----------------------------------------------------------
            # 8. Build transaction
            # ----------------------------------------------------------
            txn = Transaction(
                date=last_date,
                raw_description=raw_desc,
                description=meaning,
                normalizedDesc=raw_desc,
                mapped_to_column=mapped_col,
                value=value,
                type=txn_type,
            )

            self._transactions.append(txn)

#            if debug:
 #               print(f"[FX={is_fx}] RAW={raw_desc}  VALUE={value}")

    # ----------------------------------------------------------------------
    def getTransactions(self) -> List[Transaction]:
        return self._transactions



