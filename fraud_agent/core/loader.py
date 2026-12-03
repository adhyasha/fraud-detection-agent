"""Load a dataset through the schema map and validate it.

The loader is the only way sub-agents receive data. It refuses to read any
path containing "ground_truth", so the answer key can never leak into detection.
"""
from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd
import yaml

from .schema import TABLES, ValidationReport, validate

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"
FORBIDDEN = "ground_truth"
log = logging.getLogger(__name__)


def _guard(path: Path) -> Path:
    if FORBIDDEN in str(path).replace("\\", "/").lower():
        raise PermissionError(f"The detection agent may not read {path}: ground-truth labels are for evaluation only.")
    return path


def load_yaml(path: str | Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_config(config_dir: str | Path | None = None) -> tuple[dict, dict]:
    """Return (schema_map, thresholds)."""
    d = Path(config_dir) if config_dir else CONFIG_DIR
    return load_yaml(d / "schema_map.yaml"), load_yaml(d / "thresholds.yaml")


def load_data(schema_map: dict, data_dir: str | Path | None = None) -> tuple[dict[str, pd.DataFrame], ValidationReport]:
    """Read every mapped table, rename to standard columns, apply value maps, validate."""
    src = Path(data_dir or schema_map.get("source_dir", "data/synthetic"))
    if not src.is_absolute():
        src = ROOT / src
    _guard(src)
    if not src.exists():
        raise FileNotFoundError(f"Data folder not found: {src}. Run: python -m fraud_agent.data_gen.generate")
    value_maps = schema_map.get("value_maps") or {}
    raw: dict[str, pd.DataFrame] = {}
    for table, spec in (schema_map.get("tables") or {}).items():
        path = _guard(src / spec["file"])
        if not path.exists():
            log.warning("table %s: file %s not found; skipped", table, path.name)
            continue
        df = pd.read_csv(path, low_memory=False) if path.suffix.lower() == ".csv" else pd.read_parquet(path)
        mapping = spec.get("columns") or {c: c for c in df.columns}
        present = {src_col: std for std, src_col in mapping.items() if src_col in df.columns}
        df = df[list(present)].rename(columns=present)
        for col, vmap in (value_maps.get(table) or {}).items():
            if col in df.columns:
                df[col] = df[col].replace(vmap)
        raw[table] = df
    unknown = set(raw) - set(TABLES)
    for u in unknown:
        log.info("table %s is not part of the standard schema; passed through unchanged", u)
    return validate(raw)
