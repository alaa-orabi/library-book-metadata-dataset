"""Shared helpers: config, UTC logging, CSV input/output, change log."""
import logging
import time
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("pipeline")
SEP = " | "  # separator for list values stored in one CSV cell
CHANGE_COLUMNS = ["step", "column", "rule", "rows_affected", "example_before", "example_after"]


def load_config(path=None):
    with open(path or ROOT / "config.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cfg["paths"] = {k: ROOT / v for k, v in cfg["paths"].items()}
    return cfg


def setup_logging(log_file):
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter("%(asctime)sZ %(levelname)s %(message)s", "%Y-%m-%dT%H:%M:%S")
    formatter.converter = time.gmtime  # timestamps in UTC
    for handler in log.handlers:
        handler.close()
    log.handlers.clear()
    log.setLevel(logging.INFO)
    for handler in (logging.FileHandler(log_file, encoding="utf-8"), logging.StreamHandler()):
        handler.setFormatter(formatter)
        log.addHandler(handler)


def write_csv(rows, path, columns):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(rows, columns=columns)
    frame.to_csv(path, index=False, encoding="utf-8")
    return frame


def read_csv(path):
    """Read everything as text so ISBNs keep leading zeros; missing values are ''."""
    if not Path(path).exists():
        raise FileNotFoundError(f"{path} is missing: run the earlier pipeline stages first")
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")


class ChangeLog:
    """Counts rows changed per (step, column, rule) and keeps one example."""

    def __init__(self, step):
        self.step, self.entries = step, {}

    def add(self, column, rule, before, after):
        entry = self.entries.setdefault(
            (column, rule), [self.step, column, rule, 0, str(before)[:200], str(after)[:200]])
        entry[3] += 1

    def save(self, cfg):
        """Each step keeps its own file, so one stage can be re-run alone."""
        write_csv(list(self.entries.values()),
                  cfg["paths"]["interim"] / f"changes_{self.step}.csv", CHANGE_COLUMNS)
