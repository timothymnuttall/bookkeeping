#!/usr/bin/env python3
"""
page_transactions.py
Corrected version with robust FX description extraction & FX amount handling.
"""

from __future__ import annotations
import re
import unicodedata
from typing import List, Optional, Sequence

try:
    from .transaction import Transaction
    from .transaction_mapper import TransactionMapper
except (ImportError, ModuleNotFoundError):
    from transaction import Transaction
    from transaction_mapper import TransactionMapper


def _capital_or_revenue_from_type(transaction_type: str) -> str:
    """Derive CAPITAL / REVENUE / UNKNOWN from classified transaction type."""
    t = (transaction_type or "").strip().upper()
    if t in {"CAPITAL_PURCHASE", "CAPITAL_SALE", "INVESTMENT_PURCHASE", "INVESTMENT_SALE"}:
        return "CAPITAL"
    if t in {"EXPENSE", "INCOME", "INTEREST", "BANK_CHARGE"}:
        return "REVENUE"
    # EMPLOYMENT_INCOME, DRAWINGS, loans, transfers, TAX_PAYMENT, etc.
    return "UNKNOWN"


def _review_fields_from_classify(matched_pattern: str, review_required: bool, review_reason: str):
    """
    Auto-classification confidence / status.
    Matched rules → AUTO_CLASSIFIED; unmatched → UNREVIEWED.
    """
    if matched_pattern:
        if review_required:
            return "AUTO_CLASSIFIED", 40, True, review_reason or "matched rule needs review"
        return "AUTO_CLASSIFIED", 100, False, ""
    return "UNREVIEWED", None, True, review_reason or "no description rule matched"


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
        r"(revcom|received|refund|credit|repay|pershing|cto|corp2003|CHQM CR|bal term|Rtn|one4all|NU006|Orlagh\s*SP|foley|\s*Credit\s*SP|h01)",
        re.IGNORECASE,
    )


    # ----------------------------------------------------------------------
    def __init__(
        self,
        lines: List[str],
        mapper: TransactionMapper,
        source_page: Optional[int] = None,
        source_document: str = "",
        line_directions: Optional[Sequence[Optional[str]]] = None,
    ):
        # Keep directions aligned with kept lines (skip blanks the same way)
        kept_dirs: List[Optional[str]] = []
        kept_lines: List[str] = []
        for idx, raw in enumerate(lines):
            if not raw or not raw.strip():
                continue
            kept_lines.append(
                unicodedata.normalize("NFKD", raw).replace("\xa0", " ").strip()
            )
            if line_directions is not None and idx < len(line_directions):
                d = line_directions[idx]
                kept_dirs.append(d.upper() if d else None)
            else:
                kept_dirs.append(None)

        self.raw_lines = kept_lines
        self.line_directions = kept_dirs
        self.mapper = mapper
        self.source_page = source_page
        self.source_document = source_document or ""
        self._transactions: List[Transaction] = []

    # ----------------------------------------------------------------------
    def parse_transactions(self, debug: bool = False) -> None:
        last_date: Optional[str] = None

        for line_idx, line in enumerate(self.raw_lines):
            column_direction = (
                self.line_directions[line_idx]
                if line_idx < len(self.line_directions)
                else None
            )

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
            # Prefer PDF column position (Payments-in vs Payments-out).
            # Do NOT force all "365 online" to outflow — credits use that
            # narrative too (e.g. loan movements into the account).
            # ----------------------------------------------------------
            if column_direction == "IN":
                txn_type = "inflow"
            elif column_direction == "OUT":
                txn_type = "outflow"
            elif self.INFLOW_HINTS.search(raw_desc):
                txn_type = "inflow"
            else:
                txn_type = "outflow"

            # ----------------------------------------------------------
            # 7. Classify: normalise → rules → accounting fields
            # ----------------------------------------------------------
            classified = self.mapper.classify(raw_desc)
            review_status, confidence, review_required, review_reason = (
                _review_fields_from_classify(
                    classified.matched_pattern,
                    classified.review_required,
                    classified.review_reason,
                )
            )
            ttype = classified.transaction_type
            category = classified.bookkeeping_category
            # Mapper defaults unmatched rows to Drawings (legacy outflow bias).
            # Unmatched credits must not land in Drawings — use Other Income.
            if not classified.matched_pattern:
                category = "Other Income" if txn_type == "inflow" else "Drawings"
            elif not category:
                category = "Other Income" if txn_type == "inflow" else "Drawings"
            # Loan money in is a receipt/drawdown, not a repayment
            if txn_type == "inflow" and (ttype or "").upper() == "LOAN_REPAYMENT":
                ttype = "LOAN_RECEIVED"
                if not category or category.lower() in {"loan_repayment", "loan repayment"}:
                    category = "Other Income"
            # ODS continuity: spreadsheet column comes from bookkeeping_category
            mapped_col = category

            # ----------------------------------------------------------
            # 8. Build accounting Transaction (legacy ODS getters still work)
            # ----------------------------------------------------------
            txn = Transaction(
                date=last_date,
                amount=value,
                direction="IN" if txn_type == "inflow" else "OUT",
                raw_description=raw_desc,
                normalised_description=classified.normalised_description,
                meaningful_description=classified.meaningful_description,
                bookkeeping_category=category,
                counterparty=classified.counterparty,
                transaction_type=ttype,
                ledger_account=classified.ledger_account,
                capital_or_revenue=_capital_or_revenue_from_type(ttype),
                business_percentage=classified.business_percentage,
                review_status=review_status,
                review_required=review_required,
                review_reason=review_reason,
                confidence=confidence,
                mapped_to_column=mapped_col,
                source_document=self.source_document,
                source_page=self.source_page,
            )

            self._transactions.append(txn)

#            if debug:
 #               print(f"[FX={is_fx}] RAW={raw_desc}  VALUE={value}")

    # ----------------------------------------------------------------------
    def getTransactions(self) -> List[Transaction]:
        return self._transactions



