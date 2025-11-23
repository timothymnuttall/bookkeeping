"""
statement_page.py
-----------------
Represents and parses a single PDF page of a bank statement.

Now fully self-contained:
- No dependency on PageHeader/PageFooter
- Only uses regex markers to detect start/end of transaction region
"""

from __future__ import annotations
import re
from typing import List
from bookkeeping.page_transactions import PageTransactions
from bookkeeping.transaction import Transaction
from bookkeeping.transaction_mapper import TransactionMapper

class StatementPage:
    """
    Represents a single page of a bank statement.

    Attributes:
        page_number (int): Sequential number of this page.
        page (pdfplumber.Page): The raw PDF page object.
        transactions (List[Transaction]): Parsed transactions for this page.
    """

    """
    Represents one statement page, coordinating extraction of
    transaction lines and converting them to Transaction objects.
    """
    HEADER_END_MARKER = re.compile(r"Your\s+Current\s+Account\s+Statement", re.IGNORECASE)
    # ✅ Accept both the usual "Subtotal" footer and the "Deposit Guarantee Scheme" variant

    FOOTER_START_MARKERS = [
        re.compile(r"\bSubtotal\b", re.IGNORECASE),
        re.compile(r"Deposit\s+Guarantee\s+Scheme", re.IGNORECASE),
    ]

    
    def __init__(self, page_number: int, page, mapper: TransactionMapper,debug: bool=False):
        self.page_number = page_number
        self.page = page
        self.debug = debug
        self.mapper = mapper  # ✅ store mapper for PageTransactions
        self._transactions: List[Transaction] = []

    # --------------------------------------------------------------
    def _extract_body_lines(self, lines: List[str]) -> List[str]:
        """Remove header and footer content from the page. Returns [] if no valid header found."""
        start_idx = None
        end_idx = len(lines)

        # Find header start and footer end
        for i, line in enumerate(lines):
            if self.HEADER_END_MARKER.search(line):
                start_idx = i + 1
            if any(p.search(line) for p in self.FOOTER_START_MARKERS):
                end_idx = i
                if self.debug:
                    print(f"🧾 Detected footer on page {self.page_number}: {line[:80]!r}")
                break


        # Extract only body content
        body_lines = lines[start_idx:end_idx]


        if self.debug:
            print(f"📄 Page {self.page_number}: trimmed from {len(lines)} → {len(body_lines)} body lines")
        return body_lines


    # --------------------------------------------------------------
    def parse_sections(self, debug: Optional[bool] = None) -> None:
        """
        Extract and parse the transaction section of this statement page.
        """
        debug = self.debug if debug is None else debug

        # Extract all text lines from the page
        text = self.page.extract_text(x_tolerance=3, y_tolerance=3) or ""
        lines = [line.strip() for line in text.splitlines() if line.strip()]

        # Trim header and footer
        body_lines = self._extract_body_lines(lines)
        if len(body_lines)>0:
            if debug:
                print(f"📄 Page {self.page_number}: {len(body_lines)} body lines after trimming")
            # Use PageTransactions to parse
            tx_parser = PageTransactions(lines=body_lines, mapper=self.mapper)
            tx_parser.parse_transactions(debug=debug)
            self._transactions = tx_parser.getTransactions()

        if len(self._transactions)>0:
            try:
                # Clean parsed transactions
                self.clean_transactions()
            except Exceptions as e:
                print("statementpage.parse(): " +str(e)+"\n")
        
        if debug:
#            print(f"DEBUG: Page {self.page_number}, body_lines={len(body_lines)}, parsed_transactions={len(self._transactions) if self._transactions else 0}")
            print("")
 #           print(f"📊 Page {self.page_number}: {len(self._transactions)} transactions parsed")


    # --------------------------------------------------------------
    def clean_transactions(self) -> None:
        """
        Cleans parsed transactions:
          - Removes 'Balance carried forward' or 'Subtotal' lines.
          - Normalises POSC<> → POS<> etc.
        """
        cleaned: List[Transaction] = []

        for txn in self._transactions:
            desc = txn.get_description().strip()
            # Skip empty or unwanted lines
            if not desc or "balance carried forward" in desc.lower() or "subtotal" in desc.lower():
                continue

            # Normalise formatting
            desc = desc.replace("POSC<>", "POS<>")
            txn.set_description(desc)
            cleaned.append(txn)

        self.transactions = cleaned

    # ----------------------------------------------------------------------

    def getTransactions(self) -> List[Transaction]:
        """Return parsed transactions for this page."""
        return self._transactions

    # ----------------------------------------------------------------------
    def print_summary(self, tx_preview: int = 10) -> None:
        """
        Prints a concise summary of transactions for this page.
        """
        print(f"--- Page {self.page_number}: {len(self.transactions)} transactions ---")

        for t in self.transactions[:tx_preview]:
            sign = "+" if t.get_value() >= 0 else "-"
            print(f"   {t.get_date_value()} | {t.get_description()} | {sign}{abs(t.get_value()):.2f}")
#            print(f"   {t.get_date_value()} | {t.get_raw_description()} | {t.get_description()} | {sign}{abs(t.get_value()):.2f} | {t.get_balance()}")
            
    # ----------------------------------------------------------------------
    def __repr__(self) -> str:
        return f"<StatementPage {self.page_number}: {len(self.transactions)} txns>"
    
