"""
statement_page.py
-----------------
Represents and parses a single PDF page of a bank statement.

Now fully self-contained:
- No dependency on PageHeader/PageFooter
- Only uses regex markers to detect start/end of transaction region
- Uses word X positions to distinguish Payments-out vs Payments-in
"""

from __future__ import annotations
import re
from typing import List, Optional, Tuple

try:
    from .page_transactions import PageTransactions
    from .transaction import Transaction
    from .transaction_mapper import TransactionMapper
except (ImportError, ModuleNotFoundError):
    from page_transactions import PageTransactions
    from transaction import Transaction
    from transaction_mapper import TransactionMapper


class StatementPage:
    """
    Represents a single page of a bank statement.

    Attributes:
        page_number (int): Sequential number of this page.
        page (pdfplumber.Page): The raw PDF page object.
        transactions (List[Transaction]): Parsed transactions for this page.
    """

    HEADER_END_MARKER = re.compile(r"Your\s+Current\s+Account\s+Statement", re.IGNORECASE)
    # Accept both the usual "Subtotal" footer and the "Deposit Guarantee Scheme" variant
    FOOTER_START_MARKERS = [
        re.compile(r"\bSubtotal\b", re.IGNORECASE),
        re.compile(r"Deposit\s+Guarantee\s+Scheme", re.IGNORECASE),
    ]

    # Money token used when classifying column from word positions
    _AMOUNT_WORD = re.compile(r"^\d{1,3}(?:,\d{3})*\.\d{2}$")

    # Fallback BOI current-account column splits (points observed on 2025 statements)
    _DEFAULT_OUT_IN_SPLIT = 370.0
    _DEFAULT_IN_BAL_SPLIT = 485.0

    def __init__(
        self,
        page_number: int,
        page,
        mapper: TransactionMapper,
        debug: bool = False,
        source_document: str = "",
    ):
        self.page_number = page_number
        self.page = page
        self.debug = debug
        self.mapper = mapper
        self.source_document = source_document or ""
        self._transactions: List[Transaction] = []

    # --------------------------------------------------------------
    def _extract_body_rows(
        self, lines: List[str], directions: List[Optional[str]]
    ) -> Tuple[List[str], List[Optional[str]]]:
        """Trim header/footer; keep directions aligned with surviving lines."""
        start_idx = None
        end_idx = len(lines)

        for i, line in enumerate(lines):
            if self.HEADER_END_MARKER.search(line):
                start_idx = i + 1
            if any(p.search(line) for p in self.FOOTER_START_MARKERS):
                end_idx = i
                if self.debug:
                    print(f"🧾 Detected footer on page {self.page_number}: {line[:80]!r}")
                break

        if start_idx is None:
            return [], []

        body_lines = lines[start_idx:end_idx]
        body_dirs = directions[start_idx:end_idx]
        if self.debug:
            print(
                f"📄 Page {self.page_number}: trimmed from {len(lines)} → "
                f"{len(body_lines)} body lines"
            )
        return body_lines, body_dirs

    # --------------------------------------------------------------
    def _payment_column_splits(self, words: List[dict]) -> Tuple[float, float]:
        """
        Derive X split points between Payments-out / Payments-in / Balance
        from the statement column header row when present.
        """
        # Prefer header words near the top of the page body
        headerish = [w for w in words if w.get("top", 9999) < 280]
        pool = headerish or words

        payments = [w for w in pool if w.get("text") == "Payments"]
        outs = [w for w in pool if w.get("text") == "out"]
        ins = [w for w in pool if w.get("text") == "in"]
        bals = [w for w in pool if w.get("text") == "Balance"]

        out_x = None
        in_x = None
        bal_x = bals[0]["x0"] if bals else None

        # Header is "Payments - out" and "Payments - in" (two Payments words)
        for p in payments:
            near_out = [
                o
                for o in outs
                if abs(o["top"] - p["top"]) < 6 and 0 < (o["x0"] - p["x0"]) < 90
            ]
            near_in = [
                i
                for i in ins
                if abs(i["top"] - p["top"]) < 6 and 0 < (i["x0"] - p["x0"]) < 90
            ]
            if near_out:
                out_x = p["x0"]
            if near_in:
                in_x = p["x0"]

        if out_x is not None and in_x is not None and in_x > out_x:
            out_in = (out_x + in_x) / 2.0
        else:
            out_in = self._DEFAULT_OUT_IN_SPLIT

        if in_x is not None and bal_x is not None and bal_x > in_x:
            in_bal = (in_x + bal_x) / 2.0
        else:
            in_bal = self._DEFAULT_IN_BAL_SPLIT

        return out_in, in_bal

    # --------------------------------------------------------------
    def _direction_for_line_words(
        self, line_words: List[dict], out_in_split: float, in_bal_split: float
    ) -> Optional[str]:
        """Classify a line as IN/OUT from which amount column the payment sits in."""
        amounts = [
            w for w in line_words if self._AMOUNT_WORD.match(w.get("text") or "")
        ]
        if not amounts:
            return None

        # Ignore trailing balance column amounts when deciding direction
        payment_amounts = [w for w in amounts if w["x0"] < in_bal_split]
        if not payment_amounts:
            return None

        # Leftmost payment amount column wins (a line has at most one of out/in)
        amt = min(payment_amounts, key=lambda w: w["x0"])
        if amt["x0"] < out_in_split:
            return "OUT"
        return "IN"

    # --------------------------------------------------------------
    def _lines_with_directions(self) -> Tuple[List[str], List[Optional[str]]]:
        """
        Build text lines (same shape as extract_text) plus per-line IN/OUT
        from word X positions on Bank of Ireland statements.
        """
        words = self.page.extract_words() or []
        if not words:
            text = self.page.extract_text(x_tolerance=3, y_tolerance=3) or ""
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            return lines, [None] * len(lines)

        out_in_split, in_bal_split = self._payment_column_splits(words)

        # Cluster words into visual lines by vertical position
        sorted_words = sorted(words, key=lambda w: (round(w["top"], 1), w["x0"]))
        clusters: List[List[dict]] = []
        for w in sorted_words:
            if not clusters or abs(w["top"] - clusters[-1][0]["top"]) > 3.0:
                clusters.append([w])
            else:
                clusters[-1].append(w)

        lines: List[str] = []
        directions: List[Optional[str]] = []
        for cluster in clusters:
            cluster = sorted(cluster, key=lambda w: w["x0"])
            text = " ".join(w["text"] for w in cluster).strip()
            if not text:
                continue
            lines.append(text)
            directions.append(
                self._direction_for_line_words(cluster, out_in_split, in_bal_split)
            )

        if self.debug:
            print(
                f"📐 Page {self.page_number}: column splits out|in={out_in_split:.1f} "
                f"in|bal={in_bal_split:.1f}"
            )
        return lines, directions

    # --------------------------------------------------------------
    def parse_sections(self, debug: Optional[bool] = None) -> None:
        """
        Extract and parse the transaction section of this statement page.
        """
        debug = self.debug if debug is None else debug

        lines, directions = self._lines_with_directions()
        body_lines, body_dirs = self._extract_body_rows(lines, directions)

        if body_lines:
            if debug:
                print(f"📄 Page {self.page_number}: {len(body_lines)} body lines after trimming")
            tx_parser = PageTransactions(
                lines=body_lines,
                mapper=self.mapper,
                source_page=self.page_number,
                source_document=self.source_document,
                line_directions=body_dirs,
            )
            tx_parser.parse_transactions(debug=debug)
            self._transactions = tx_parser.getTransactions()

        if self._transactions:
            try:
                self.clean_transactions()
            except Exception as e:
                print("statementpage.parse(): " + str(e) + "\n")

        if debug:
            print("")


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

        self._transactions = cleaned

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
    
