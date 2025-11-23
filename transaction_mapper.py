#!/usr/bin/env python3
"""
transaction_mapper.py
---------------------
Maps raw transaction descriptions into normalised and categorised forms
using two mapping files:

  1. raw_to_meaning.csv  → maps raw keywords to clean "meanings"
  2. meaning_to_column.csv → maps meanings to spreadsheet columns
"""

import csv
import re
from pathlib import Path
from typing import Dict, Tuple


class TransactionMapper:
    def __init__(self, raw_to_meaning: Path, meaning_to_column: Path, debug: bool = False):
        self.raw_to_meaning_path = Path(raw_to_meaning)
        self.meaning_to_column_path = Path(meaning_to_column)
        self.debug = debug

        self.raw_to_mean: Dict[str, str] = {}
        self.meaning_to_col: Dict[str, str] = {}
        self._load_mappings()

    # ----------------------------------------------------------
    def _load_mappings(self) -> None:
        """Load both mapping CSVs into memory once."""
        def load_csv(path: Path) -> Dict[str, str]:
            if not path.exists():
                print(f"⚠️ Mapping file not found: {path}")
                return {}
            mapping = {}
            with open(path, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                key_field = list(reader.fieldnames or [])[0]
                val_field = list(reader.fieldnames or [])[1]
                for row in reader:
                    mapping[row[key_field].strip().lower()] = row[val_field].strip()
                return mapping
        self.raw_to_mean = load_csv(self.raw_to_meaning_path)
        self.meaning_to_col = load_csv(self.meaning_to_column_path)
        if self.debug:
            for key in self.meaning_to_col:
                print(" ")
    # ----------------------------------------------------------

    def normalize(self, desc: str) -> str:
        """Return a fully normalised description suitable for mapping."""
#        print("for normalisation: " +desc+ "\n")
        d = desc.strip().lower()

        # --------------------------------------------
        # 1. POS / POSC patterns with embedded dates
        #    Example: "posc05may dunnes city" → "posc<> dunnes city"
        # --------------------------------------------
        d = re.sub(r'\b(posc?)(\d{1,2}[a-z]{3})\b', r'\1<>', d)

        # --------------------------------------------
        # 2. ATM with embedded dates
        # --------------------------------------------
        d = re.sub(r'\batm\d{1,2}[a-z]{3}\b', 'atm', d)

        # ATM normalisation:
        # Examples:
        #   "ATM Knutsford" → "atm <>"
        #   "atm 02feb" → "atm <>"
        #   "ATM BOI 12345" → "atm <>"
        d = re.sub(
            r'\batm\b(?:\s*[a-z0-9]{2,20})*', 
            'atm <>', 
            d,
            flags=re.IGNORECASE
        )
        
        # --------------------------------------------
        # 3. ATMD (ATM deposit)
        # --------------------------------------------
        d = re.sub(r'\batmd\b', 'atmd', d)

        # ATMD normalisation:
        # Examples:
        #   "ATMD 02FEB BOI 906494" → "atmd <>"
        #   "atmd02feb" → "atmd <>"
        d = re.sub(
            r'\batmd\b(?:\s*\d{1,2}[a-z]{3})?(?:\s*[a-z]{2,10})?(?:\s*\d{3,})?',
            'atmd <>',
            d,
            flags=re.IGNORECASE
        )
        
        # --------------------------------------------
        # 4. CK/BK GOV DUTY — drop trailing numeric code
        # --------------------------------------------
        d = re.sub(r'(ck/bk gov duty)\s+\d+', r'\1', d)
        
        # --------------------------------------------
        # 5. H01550EXPENSExxxx → h01550expense
        # --------------------------------------------
        d = re.sub(r'\b(h\d{5}expense)\w*', r'\1', d)
        
        # --------------------------------------------
        # 6. REVCOMxxxxxx → revcom
        # --------------------------------------------
        d = re.sub(r'\b(revcom)\w*', r'\1', d)

        # --------------------------------------------
        # 7. Collapse multiple spaces
        # --------------------------------------------
        d = re.sub(r'\s+', ' ', d).strip()

        # --------------------------------------------
        # FX POS normalisation:
        #   P0601GB 34.95@1.19914  →  p<>gb <>@<>
        # --------------------------------------------
        d = re.sub(
            r'\bp\d{4}([a-z]{2})\b\s*\d+(?:\.\d+)?@\d+(?:\.\d+)?',
            r'p<>\1 <>@<>',
            d
        )


        # --------------------------------------------
        # FX-style POS: P0601GB 7.99@1.19399  →  p<>gb <>@<>
        # --------------------------------------------
        d = re.sub(
            r'\bp\d{4}([a-z]{2})\b\s*\d+(?:\.\d+)?@\d+(?:\.\d+)?',
            r'p<>\1 <>@<>',
            d
        )
        return d        

    # ----------------------------------------------------------
    def map_description(self, raw_desc: str) -> Tuple[str, str]:
        """
        Map raw description → (meaning, spreadsheet column)
        Returns (normalised desc, 'Sundry') if no match found.
        """
  #      if self.debug:
   #         print("Raw Description: "+raw_desc+"\n")
        norm = self.normalize(raw_desc)
#        if self.debug:
 #           print("Normalised Description: "+norm+"\n")

        meaning = norm
        for key, value in self.raw_to_mean.items():
#            if self.debug:
#                print("Key: " +key+" Value: "+value+"\n")
            if key in norm:
                meaning = value
                break

        if self.debug:
            print("")
            #            print("Meaning: " +meaning+". Column: "+self.meaning_to_col.get(meaning.lower(), "Drawings")+"\n")
        column = self.meaning_to_col.get(meaning.lower(), "Drawings")
#        if self.debug:
 #           print("Mapped description: " +meaning+" Mapped Column: " +column+"\n")
  #      if self.debug:
#            print(f"🔎 Map: {raw_desc} → {meaning} ({column})")

        return meaning, column
