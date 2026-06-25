"""Shared helpers: attrition logging and a tiny assertion wrapper."""
from __future__ import annotations
import pandas as pd
from pathlib import Path
from . import config as C  # noqa: F401  (kept for callers that import via package)


class Attrition:
    """Accumulates a sample-attrition table: each step records N and what dropped."""

    def __init__(self, name: str):
        self.name = name
        self.rows = []

    def step(self, label: str, n: int, dropped: int | None = None, why: str = ""):
        self.rows.append({"step": label, "n_remaining": n,
                          "n_dropped": ("" if dropped is None else dropped), "why": why})
        d = "" if dropped is None else f"  (-{dropped})"
        print(f"  [{self.name}] {label}: N={n}{d}  {why}")
        return n

    def frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.rows, columns=["step", "n_remaining", "n_dropped", "why"])

    def save(self, path: Path):
        self.frame().to_csv(path, index=False)
        print(f"  [{self.name}] attrition table -> {path}")


def check(cond: bool, msg: str):
    """Assertion that prints a clear message; used for sanity checks."""
    if not cond:
        raise AssertionError(f"SANITY CHECK FAILED: {msg}")
    print(f"  ok: {msg}")
