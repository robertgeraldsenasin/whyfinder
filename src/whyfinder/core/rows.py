"""A square matrix kept as sparse rows (the served catalogue, ADR-0022).

The scoring, re-ranking and explanation code reads a model by rows (`M[j]`), single entries
(`M[j, i]`) and its shape, never as a whole. `RowMatrix` answers those reads from sparse rows, so a
catalogue of tens of thousands of games serves from a few megabytes instead of gigabytes.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol

import numpy as np


class Rows(Protocol):
    """What scoring, re-ranking and attributions read from a model: rows, entries and the shape.
    A dense numpy matrix is one; so is a `RowMatrix`."""

    @property
    def shape(self) -> tuple[int, ...]: ...

    def __getitem__(self, key: Any) -> Any: ...


class RowMatrix:
    """n × n, row j holding `values[j]` at `cols[j]` and zeros elsewhere. Pure: rows handed out
    are fresh copies, so a caller can never change the matrix."""

    def __init__(self, n: int, cols: Sequence[np.ndarray], values: Sequence[np.ndarray]) -> None:
        if len(cols) != n or len(values) != n:
            raise ValueError(f"need {n} rows of columns and values")
        for c, v in zip(cols, values, strict=True):
            if c.shape != v.shape:
                raise ValueError("each row needs one value per column")
            if c.size and (c.min() < 0 or c.max() >= n):
                raise ValueError("a column is outside the matrix")
        self.n = n
        self.cols = [np.asarray(c, dtype=np.int64) for c in cols]
        self.values = [np.asarray(v, dtype=np.float64) for v in values]

    @property
    def shape(self) -> tuple[int, int]:
        return (self.n, self.n)

    def row(self, j: int) -> np.ndarray:
        out = np.zeros(self.n, dtype=np.float64)
        out[self.cols[j]] = self.values[j]
        return out

    def __getitem__(self, key: int | tuple[int, int]) -> np.ndarray | float:
        if isinstance(key, tuple):
            j, i = key
            hit = np.flatnonzero(self.cols[int(j)] == int(i))
            return float(self.values[int(j)][hit[0]]) if hit.size else 0.0
        return self.row(int(key))
