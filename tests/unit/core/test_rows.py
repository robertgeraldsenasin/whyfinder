from __future__ import annotations

import numpy as np
import pytest

from whyfinder.core.blend import score
from whyfinder.core.rows import RowMatrix


def test_reads_match_the_dense_matrix() -> None:
    dense = np.array([[0.0, 2.0, 0.0], [0.5, 0.0, -1.0], [0.0, 0.0, 0.0]])
    rows = RowMatrix(
        3,
        [np.array([1]), np.array([0, 2]), np.array([], dtype=np.int64)],
        [np.array([2.0]), np.array([0.5, -1.0]), np.array([])],
    )
    assert rows.shape == (3, 3)
    for j in range(3):
        np.testing.assert_array_equal(rows[j], dense[j])
        for i in range(3):
            assert rows[j, i] == dense[j, i]
    history = [(1, 2.0), (0, 0.5)]
    np.testing.assert_array_equal(score(history, rows), score(history, dense))  # type: ignore[arg-type]


def test_rows_handed_out_are_copies() -> None:
    rows = RowMatrix(2, [np.array([1]), np.array([0])], [np.array([1.0]), np.array([3.0])])
    r = rows[0]
    r[1] = 99.0
    assert rows[0, 1] == 1.0


@pytest.mark.parametrize(
    ("cols", "values", "message"),
    [
        ([np.array([0])], [np.array([1.0])], "need 2 rows"),
        (
            [np.array([0]), np.array([1, 0])],
            [np.array([1.0]), np.array([1.0])],
            "one value per column",
        ),
        ([np.array([2]), np.array([0])], [np.array([1.0]), np.array([1.0])], "outside"),
    ],
)
def test_rejects_malformed_rows(
    cols: list[np.ndarray], values: list[np.ndarray], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        RowMatrix(2, cols, values)
