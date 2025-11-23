from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Dict, Optional, Tuple

from .transaction import Transaction


@dataclass(frozen=True)
class PostingRule:
    pattern: str            # substring/regex pattern from CSV
    description: str        # cleaned (friendly) description
    debit_col: Optional[str]
    credit_col: Optional[str]


class MappingManager:
    """
    Loads the mapping template CSV and resolves posting targets for transactions.
    Also appends any previously-unmapped descriptions into the template so the
    user can fill in the two 'x' markers.

    CSV expectations:
      - Column 'pattern' (required): substring to search for in txn.description
      - Column 'description' (required): friendly label
      - All other columns = posting columns (e.g., 'Motor', 'Drawings', 'Total', ...)
      - Each mapped row should have exactly two 'x' entries: one debit, one credit (usually 'Total').

    Matching rule:
      - Case-insensitive substring match of txn.description against each 'pattern'
      - If multiple match, use the longest pattern (most specific)
    """

    def __init__(self, csv_path: Path) -> None:
        self.csv_path = Path(csv_path)
        self.posting_columns: List[str] = []
        self.rules: List[PostingRule] = []
        self._load()

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def resolve_posting(self, txn: Transaction) -> Optional[Tuple[str, str, str]]:
        """
        Try to resolve a mapping for a transaction.

        Returns:
            (friendly_description, debit_col, credit_col) if found, else None
        """
        desc_lc = (txn.get_description() or "").lower()

        candidates: List[PostingRule] = []
        for r in self.rules:
            if r.pattern and r.pattern.lower() in desc_lc:
                candidates.append(r)

        if not candidates:
            return None

        # Choose most specific (longest) pattern
        best = max(candidates, key=lambda r: len(r.pattern))
        if not best.debit_col or not best.credit_col:
            return None

        return (best.description, best.debit_col, best.credit_col)

    def collect_unmapped(self, txns: Iterable[Transaction]) -> Dict[str, Dict]:
        """
        Group unmapped transactions by a normalized key (simple lowercased
        description snippet) for summarisation and export.

        Returns:
            dict[key] = {
                'pattern': str,              # suggestion to use as mapping 'pattern'
                'sample_desc': str,          # example description
                'count': int,
                'total_outflow': float,      # sum of negative values (abs)
                'total_inflow': float,       # sum of positive values
            }
        """
        buckets: Dict[str, Dict] = {}
        for t in txns:
            if self.resolve_posting(t) is not None:
                continue

            raw = (t.get_description() or "").strip()
            if not raw:
                key = "(empty)"
            else:
                # crude normalisation: collapse runs of whitespace and lower
                key = " ".join(raw.split()).lower()

            if key not in buckets:
                buckets[key] = {
                    "pattern": key,               # initial suggestion
                    "sample_desc": raw[:140],
                    "count": 0,
                    "total_outflow": 0.0,
                    "total_inflow": 0.0,
                }

            buckets[key]["count"] += 1
            val = t.get_amount() or 0.0
            if val >= 0:
                buckets[key]["total_inflow"] += val
            else:
                buckets[key]["total_outflow"] += abs(val)

        return buckets

    def append_unmapped_to_template(self, unmapped: Dict[str, Dict]) -> int:
        """
        Append rows for unmapped keys to the mapping CSV.
        Prefill:
          - pattern = normalized key
          - description = sample_desc (you can tidy later)
          - place an 'x' in 'Total' **only**
        User later adds exactly one more 'x' to the desired debit column.

        Returns:
            number of new rows appended
        """
        if not unmapped:
            return 0

        # Load existing patterns to avoid duplicates
        existing_patterns = {r.pattern.lower() for r in self.rules}

        # Ensure 'Total' column exists
        if "Total" not in self.posting_columns:
            raise ValueError("Mapping template must contain a 'Total' column.")

        new_rows: List[Dict[str, str]] = []
        for key, info in unmapped.items():
            if key in existing_patterns:
                continue
            row = {col: "" for col in ["pattern", "description", *self.posting_columns]}
            row["pattern"] = info["pattern"]
            row["description"] = info["sample_desc"] or info["pattern"]
            row["Total"] = "x"  # pre-mark credit; user will add the debit 'x'
            new_rows.append(row)

        if not new_rows:
            return 0

        # Append to CSV (preserve header order)
        with self.csv_path.open("a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["pattern", "description", *self.posting_columns])
            for r in new_rows:
                writer.writerow(r)

        # Reload rules so subsequent resolution sees the added rows (still incomplete)
        self._load()
        return len(new_rows)

    def write_unmapped_summary(self, out_path: Path, unmapped: Dict[str, Dict]) -> None:
        """
        Write a helper CSV report of unmapped groups so you can
        prioritise mapping work.
        """
        out_path = Path(out_path)
        with out_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["pattern_suggestion", "sample_desc", "count", "total_outflow", "total_inflow"])
            # Sort by largest absolute outflow first
            rows = sorted(
                unmapped.values(),
                key=lambda d: (d["total_outflow"], d["count"]),
                reverse=True
            )
            for r in rows:
                writer.writerow([r["pattern"], r["sample_desc"], r["count"], f"{r['total_outflow']:.2f}", f"{r['total_inflow']:.2f}"])

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #
    def _load(self) -> None:
        if not self.csv_path.exists():
            raise FileNotFoundError(f"Mapping CSV not found: {self.csv_path}")

        with self.csv_path.open("r", newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []
            if "pattern" not in fieldnames or "description" not in fieldnames:
                raise ValueError("Mapping CSV must include 'pattern' and 'description' columns.")

            self.posting_columns = [c for c in fieldnames if c not in ("pattern", "description")]
            if not self.posting_columns:
                raise ValueError("Mapping CSV has no posting columns (e.g., 'Total', 'Motor', etc.).")

            rules: List[PostingRule] = []
            for row in reader:
                pattern = (row.get("pattern") or "").strip()
                description = (row.get("description") or "").strip()

                # Identify the two 'x' markers if present
                x_cols = [col for col in self.posting_columns if str(row.get(col, "")).strip().lower() == "x"]
                debit_col = None
                credit_col = None

                if len(x_cols) == 2:
                    # Convention: credit is 'Total' if present, otherwise keep order
                    if "Total" in x_cols:
                        credit_col = "Total"
                        debit_col = next((c for c in x_cols if c != "Total"), None)
                    else:
                        # Fallback: treat last as credit
                        debit_col, credit_col = x_cols[0], x_cols[1]
                elif len(x_cols) == 1:
                    # Incomplete mapping (user hasn’t added second 'x' yet)
                    debit_col = x_cols[0] if x_cols[0] != "Total" else None
                    credit_col = "Total" if x_cols[0] != "Total" else None

                rules.append(PostingRule(pattern=pattern, description=description,
                                         debit_col=debit_col, credit_col=credit_col))

            # Keep longer patterns first for specificity (tie-breaker in resolve)
            self.rules = sorted(rules, key=lambda r: len(r.pattern or ""), reverse=True)
