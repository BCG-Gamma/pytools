# Copyright (C) 2019-2026 Boston Consulting Group

"""
Basic test cases for the `pytools.data` module.
"""

import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from pytools.data import Matrix

MSG_GOT_A_3_TUPLE = r"got a 3-tuple"
MSG_GOT_A_3D_ARRAY = r"got a 3d array"
MSG_GOT_A_STR = r"got a str"


def test_matrix_validation() -> None:
    """
    Test that the matrix constructor rejects malformed arguments.

    Each case violates exactly one constraint, so that the error message identifies the
    validation that fired: the number of dimensions of the values; the structure and
    types of the names, weights and labels, which come as one entry per axis; the shape
    of each names or weights array; and the sign of the weights.
    """
    with pytest.raises(ValueError, match=MSG_GOT_A_3D_ARRAY):
        Matrix(np.arange(20).reshape((4, 5, 1)))

    with pytest.raises(TypeError, match=MSG_GOT_A_STR):
        # noinspection PyTypeChecker
        Matrix(np.arange(20).reshape((4, 5)), names="invalid")  # type: ignore[arg-type]

    with pytest.raises(ValueError, match=MSG_GOT_A_3_TUPLE):
        # noinspection PyTypeChecker
        Matrix(
            np.arange(20).reshape((4, 5)),
            names=("invalid", "invalid", "invalid"),  # type: ignore[arg-type]
        )

    with pytest.raises(
        ValueError,
        match=r"arg names\[0\] must be a 1d array, but has shape \(\)",
    ):
        Matrix(np.arange(20).reshape((4, 5)), names=("invalid", "invalid"))

    with pytest.raises(ValueError, match=MSG_GOT_A_3_TUPLE):
        # noinspection PyTypeChecker
        Matrix(np.arange(20).reshape((4, 5)), weights=(1, 2, 3))  # type: ignore[arg-type]

    with pytest.raises(
        ValueError, match=r"arg weights\[0\] must be a 1d array, but has shape \(\)"
    ):
        # noinspection PyTypeChecker
        Matrix(np.arange(20).reshape((4, 5)), weights=(1, [2, 4]))  # type: ignore[arg-type]

    with pytest.raises(
        ValueError,
        match=(
            r"arg weights\[1\] must have same length as arg values.shape\[1\]=5, "
            r"but has length 2"
        ),
    ):
        Matrix(np.arange(20).reshape((4, 5)), weights=(None, [2, 4]))

    with pytest.raises(
        ValueError,
        match=(
            r"arg weights\[1\] should be all positive, but contains negative weights"
        ),
    ):
        Matrix(np.arange(20).reshape((4, 5)), weights=(None, [2, 4, -3, 2, 1]))

    with pytest.raises(
        ValueError,
        match=MSG_GOT_A_3_TUPLE,
    ):
        # noinspection PyTypeChecker
        Matrix(np.arange(20).reshape((4, 5)), name_labels=(1, 2, 3))  # type: ignore[arg-type]

    with pytest.raises(
        TypeError,
        match=(
            r"^arg value_label requires an instance of one of \{str, NoneType\} "
            r"but got: float$"
        ),
    ):
        # noinspection PyTypeChecker
        Matrix(np.arange(20).reshape((4, 5)), value_label=1.0)  # type: ignore[arg-type]

    with pytest.raises(
        TypeError,
        match=(
            r"^arg weight_label requires an instance of one of \{str, NoneType\} "
            r"but got: int$"
        ),
    ):
        # noinspection PyTypeChecker
        Matrix(np.arange(20).reshape((4, 5)), weight_label=1)  # type: ignore[arg-type]


def test_matrix_from_frame() -> None:
    """
    Test that a matrix and a data frame can be converted into each other.

    The test is a round trip: converting a frame to a matrix must equal a matrix built
    directly from the same values and names, and converting back must restore the frame.
    """
    values = np.arange(20).reshape((4, 5))
    rows = list("ABCD")
    columns = list("abcde")

    frame = pd.DataFrame(values, index=rows, columns=columns)
    matrix_from_frame: Matrix[np.int_] = Matrix.from_frame(frame)
    matrix_expected = Matrix(values, names=(rows, columns))
    assert matrix_from_frame == matrix_expected

    assert_frame_equal(matrix_from_frame.to_frame(), frame)


def test_matrix_resize() -> None:
    """
    Test that resizing a matrix keeps the rows and columns with the highest weights.

    The expected matrices are spelled out in full, so that the test verifies both which
    rows and columns are selected, and that they stay in their original order, with
    their names and weights, and the labels, carried over. Sizes are given as absolute
    counts or as a ratio of the total weight, per axis or for both axes, and ``None``
    leaves an axis untouched. Sizes that are out of range or of the wrong type must be
    rejected with a message that names the offending axis.
    """
    m: Matrix[np.int_] = Matrix(
        np.arange(20).reshape((4, 5)),
        names=(list("ABCD"), list("abcde")),
        weights=([2, 4, 2, 4], [1, 5, 4, 1, 5]),
        value_label="value",
        name_labels=("row", "column"),
        weight_label="weight",
    )

    assert m.resize(None) == m

    assert m.resize((1, None)) == Matrix(
        np.array([[5, 6, 7, 8, 9]]),
        names=(["B"], list("abcde")),
        weights=([4], [1, 5, 4, 1, 5]),
        value_label="value",
        name_labels=("row", "column"),
        weight_label="weight",
    )

    assert m.resize((None, 1)) == Matrix(
        np.array([[1], [6], [11], [16]]),
        names=(list("ABCD"), ["b"]),
        weights=([2, 4, 2, 4], [5]),
        value_label="value",
        name_labels=("row", "column"),
        weight_label="weight",
    )

    assert m.resize((1, 1)) == Matrix(
        np.array([[6]]),
        names=(["B"], ["b"]),
        weights=([4], [5]),
        value_label="value",
        name_labels=("row", "column"),
        weight_label="weight",
    )

    assert m.resize(1) == Matrix(
        np.array([[6]]),
        names=(["B"], ["b"]),
        weights=([4], [5]),
        value_label="value",
        name_labels=("row", "column"),
        weight_label="weight",
    )

    assert m.resize((3, 4)) == Matrix(
        np.array([[0, 1, 2, 4], [5, 6, 7, 9], [15, 16, 17, 19]]),
        names=(list("ABD"), list("abce")),
        weights=([2, 4, 4], [1, 5, 4, 5]),
        value_label="value",
        name_labels=("row", "column"),
        weight_label="weight",
    )

    assert m.resize((0.8, 0.0001)) == Matrix(
        values=np.array([[1], [6], [16]]),
        names=(list("ABD"), ["b"]),
        weights=([2, 4, 4], [5]),
        value_label="value",
        name_labels=("row", "column"),
        weight_label="weight",
    )

    assert m.resize((4, 5)) == m

    assert m.resize((3, 3)) != m

    with pytest.raises(
        ValueError,
        match=r"arg size=\(1, 2, 3\) must be a number or a pair of numbers",
    ):
        # noinspection PyTypeChecker
        m.resize((1, 2, 3))  # type: ignore[arg-type]

    with pytest.raises(
        ValueError,
        match=r"arg size=\(1, '5'\) must be a number or a pair of numbers",
    ):
        # noinspection PyTypeChecker
        m.resize((1, "5"))  # type: ignore[arg-type]

    with pytest.raises(
        ValueError,
        match=r"arg size='5' must be a number or a pair of numbers",
    ):
        # noinspection PyTypeChecker
        m.resize("5")  # type: ignore[arg-type]

    with pytest.raises(
        ValueError,
        match="row size must not be greater than the current number of rows, but is 5",
    ):
        m.resize(5)

    with pytest.raises(
        ValueError,
        match=(
            "column size must not be greater than the current number of rows, but is 6"
        ),
    ):
        m.resize((4, 6))

    with pytest.raises(ValueError, match="row size must not be negative, but is -4"):
        m.resize((-4, 5))

    with pytest.raises(
        ValueError, match=r"column size must not be greater than 1\.0, but is 1\.5"
    ):
        m.resize((None, 1.5))


def test_matrix_resize_without_weights() -> None:
    """
    Test resizing a matrix that has no weights.
    """
    m: Matrix[np.int_] = Matrix(np.arange(20).reshape((4, 5)))

    # without weights, we keep the topmost rows and the leftmost columns
    assert m.resize((2, 3)) == Matrix(np.array([[0, 1, 2], [5, 6, 7]]))

    # without weights, we cannot select rows or columns by a ratio of weights
    with pytest.raises(ValueError, match=r"weights are required"):
        m.resize((0.5, None))

    with pytest.raises(ValueError, match=r"weights are required"):
        m.resize((None, 0.5))
