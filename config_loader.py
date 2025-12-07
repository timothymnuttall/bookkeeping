#!/usr/bin/env python3
"""
config_loader.py
----------------
Loads and validates bookkeepingColumns.yaml.
"""

import yaml
from pathlib import Path
from typing import Any, Dict


def load_config(yaml_path: Path) -> Dict[str, Any]:
    """Read bookkeepingColumns.yaml and validate essential keys."""
    yaml_path = Path(yaml_path)

    if not yaml_path.exists():
        raise FileNotFoundError(f"Config file not found: {yaml_path}")

    with open(yaml_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}

    # Validate mandatory sections
    for section in ("paths", "spreadsheet"):
        if section not in cfg:
            raise ValueError(f"Missing required section: '{section}'")

    # Normalise paths to Path objects
    p = cfg["paths"]
    p["pdfs"] = [Path(x).expanduser().resolve() for x in p.get("pdfs", [])]
    p["mapping_template"] = Path(p["mapping_template"]).expanduser().resolve()
    p["output_dir"] = Path(p["output_dir"]).expanduser().resolve()

    return cfg
