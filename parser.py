#!/usr/bin/env python3
"""
parser.py
---------
Reads configuration from bookkeepingColumns.yaml, parses the listed PDF bank
statements into a unified TransactionManager.
"""
import pdfplumber
import yaml
import re
from pathlib import Path
from typing import List
import traceback

try:
    from .statement_page import StatementPage
    from .transaction_manager import TransactionManager
    from .transaction import Transaction
    from .transaction_mapper import TransactionMapper
except (ImportError, ModuleNotFoundError):
    from statement_page import StatementPage
    from transaction_manager import TransactionManager
    from transaction import Transaction
    from transaction_mapper import TransactionMapper


class Parser:
    """
    Parses one or more multi-page PDF bank statements into a TransactionManager.
    Reads configuration from a YAML file defining the PDFs and mapping paths.
    """
    TRXN_HEADER_END_MARKERS = [
        re.compile(r"Deposit\s+Guarantee\s+Scheme", re.IGNORECASE),
        re.compile(r"Additional\s+Information", re.IGNORECASE),
    ]
    

    def __init__(self, config_path: Path, debug: bool = False) -> None:
        self.config_path = Path(config_path)
        self.debug = debug
        self.pdf_paths: List[Path] = []
        self.map_raw_to_meaning: Path | None = None
        self.map_meaning_to_column: Path | None = None
        self.output_dir: Path | None = Path("./output")
        self.db_path: Path | None = Path("./bookkeeping/database/bookkeeping.sqlite3")
        self._load_config()

    # ------------------------------------------------------------------
    def _load_config(self) -> None:
        """Read the YAML configuration and extract relevant paths."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                cfg = yaml.safe_load(f) or {}
        except Exception as e:
            raise RuntimeError(f"❌ Failed to read config file: {self.config_path}\n{e}")

        paths = cfg.get("paths", {})
        self.pdf_paths = [Path(p) for p in paths.get("pdfs", [])]
        self.map_raw_to_meaning = Path(paths.get("map_raw_to_meaning", "")) if paths.get("map_raw_to_meaning") else None
        self.map_meaning_to_column = Path(paths.get("map_meaning_to_column", "")) if paths.get("map_meaning_to_column") else None
        self.output_dir=Path(paths.get("output_dir", "./output")) if paths.get("output_dir") else None
        self.db_path=Path(paths.get("database_path", "")) if paths.get("database_path") else None
        
        if self.debug:
            print(f"📘 Loaded config from {self.config_path}")
            print(f"   PDFs: {len(self.pdf_paths)} files")
            print(f"   Raw→Meaning map: {self.map_raw_to_meaning}")
            print(f"   Meaning→Column map: {self.map_meaning_to_column}")
            print(f"   Output dir: {self.output_dir}")
            print(f"   DB path: {self.db_path}")

    # ------------------------------------------------------------------
    def get_output_path(self) -> Path | None:
        return self.output_dir
    # ------------------------------------------------------------------

    def get_db_path(self) -> Path | None:
        return self.db_path
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------

    def parse(self) -> TransactionManager:
        """Parse all PDFs listed in the YAML config into a TransactionManager."""
        tm = TransactionManager()
        acct_mapper = TransactionMapper(self.map_raw_to_meaning, self.map_meaning_to_column, self.debug)

        for pdf_path in self.pdf_paths:
            if not pdf_path.exists():
                print(f"⚠️  Skipping missing file: {pdf_path}")
                continue

            print("-------------------------------------------------------")
            print(f"📄 Parsing statement: {pdf_path}")
            print("-------------------------------------------------------\n")

            try:
                with pdfplumber.open(pdf_path) as pdf:
                    for i, page in enumerate(pdf.pages, start=1):
                        if self.debug:
                            print(f"\n========== PAGE {i} ==========\n")

                        # Peek at the first lines to detect the appendix start
                        try:
                            text = page.extract_text(x_tolerance=3, y_tolerance=3) or ""
                            first_lines = [l.strip() for l in text.splitlines()[:20] if l.strip()]
                        except Exception as e:
                            print(f"⚠️  Page {i}: failed to read text: {e}")
                            continue

                        #check if the page is no longer showing transactions.. doing this by looking for some specific text information.. 
                        stopProcessing:bool = False
                        for line in first_lines:
#                            if self.debug:
#                                print("Page header line: " +line+"\n")
                            if any(p.search(line) for p in self.TRXN_HEADER_END_MARKERS):
                                print(f"🧾 Detected end of statement on page {i} → stopping further page processing for {pdf_path.name}\n")
                                stopProcessing = True
                                break  # stop iterating pages for this PDF
                        if stopProcessing == True:
                            break

                        # Normal transaction page handling
                        try:
                            stmt_page = StatementPage(
                                page_number=i,
                                page=page,
                                mapper=acct_mapper,
                                debug=self.debug,
                                source_document=str(pdf_path.name),
                            )
                        except Exception as e:
                            print(f"Exception creating StatementPage on page {i}: {e!r}")
                            traceback.print_exc()
                            continue  # skip this page

                        try:
                            stmt_page.parse_sections(debug=self.debug)
                        except Exception as e:
                            print(f"Exception creating/parsing StatementPage {i}: {e!r}")
                            traceback.print_exc()
                            continue  # skip this page

                        transactions: List[Transaction] = stmt_page.getTransactions()
                        if transactions:
                            try:
                                for txn in transactions:
                                    tm.add_transaction(txn)
                            except Exception as e:
                                print(f"Failed to add transactions from page {i}: {e}")

                        if self.debug:
                            print(f"📑 Added {len(transactions)} transactions from page {i}")
            except Exception as e:
                print(f"❌ Error reading {pdf_path}: {e}")

        print(f"\n✅ Parser.parse(). Completed parsing. Total transactions: {tm.count()}")
        return tm
