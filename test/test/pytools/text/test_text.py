# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for the text utilities.
"""

import logging
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
import pytest

from pytools.text import camel_case_to_snake_case, format_table

log = logging.getLogger(__name__)


def test_string_conversion() -> None:
    """
    Test the conversion of camel case to snake case on a table of inputs.

    The inputs cover the edge cases: empty strings and strings without letters; acronyms
    at the start, in the middle and at the end of a name, which stay together; existing
    underscores, single and repeated, which are preserved; and digits, which are
    separated from letters that follow them, but attached to the word that precedes
    them.
    """
    camel_snake_conversions = [
        ("", ""),
        ("RandomForestDF", "random_forest_df"),
        ("!@#$%", "!@#$%"),
        ("HTTPRequest", "http_request"),
        ("MyHTTPRequest", "my_http_request"),
        ("My_HTTP_Request", "my_http_request"),
        ("My__HTTP__Request", "my__http__request"),
        ("My_HT_TP_Request", "my_ht_tp_request"),
        ("My___HT___TP___Request", "my___ht___tp___request"),
        ("MyHTTPRequest123", "my_http_request123"),
        ("MyHT123TPRequest123", "my_ht_123_tp_request123"),
        ("MyHT$!3&TPRequest$^&7&", "my_ht_$!_3_&_tp_request_$^&_7_&"),
    ]

    for camel, snake in camel_snake_conversions:
        assert camel_case_to_snake_case(camel) == snake


def _lines(*lines: str) -> str:
    # the expected table: one string per line, with a final line break
    return "\n".join((*lines, ""))


def test_format_table_default() -> None:
    """
    Test a table with the default formats and alignment.

    Items are converted with ``str()``, left-aligned and padded to the widest item of
    their column, which can be the heading; the headings are underlined with dividers.
    """
    assert format_table(
        ["Name", "Qty", "Price"], [["apple", 3, 1.5], ["kiwi", 12, 22.25]]
    ) == _lines(
        "Name   Qty  Price",
        "=====  ===  =====",
        "apple  3    1.5  ",
        "kiwi   12   22.25",
    )

    # items without a format are converted with str(), including None
    assert format_table(["A"], [[None]]) == _lines("A   ", "====", "None")


def test_format_table_formats_and_alignment() -> None:
    """
    Test the formatting strings and the alignment of the columns.

    The width of a column is determined by the formatted items, not by the raw values,
    and each column is aligned independently.
    """
    assert format_table(
        ["Name", "Qty", "Price"],
        [["apple", 3, 1.5], ["kiwi", 12, 22.25]],
        formats=[None, "d", ".2f"],
        alignment=["<", ">", ">"],
    ) == _lines(
        "Name   Qty  Price",
        "=====  ===  =====",
        "apple    3   1.50",
        "kiwi    12  22.25",
    )

    # the formatted item is wider than the heading and the raw value
    assert format_table(["N"], [[7]], formats=["05d"]) == _lines(
        "N    ", "=====", "00007"
    )

    # mixed alignment: right-aligned and centered columns next to a wide heading
    assert format_table(
        ["Wide heading", "Centered"],
        [["x", "ab"]],
        alignment=[">", "^"],
    ) == _lines(
        "Wide heading  Centered",
        "============  ========",
        "           x     ab   ",
    )


@pytest.mark.parametrize(
    "data",
    [
        [[1.5, 0.25], [2.0, 0.5]],
        np.array([[1.5, 0.25], [2.0, 0.5]]),
        pd.DataFrame({"a": [1.5, 2.0], "b": [0.25, 0.5]}),
    ],
    ids=["list", "ndarray", "dataframe"],
)
def test_format_table_data_types(
    data: pd.DataFrame | npt.NDArray[Any] | list[list[float]],
) -> None:
    """
    Test that lists, numpy arrays and data frames give the same table.
    """
    assert format_table(["A", "B"], data, formats=[".1f", ".2f"]) == _lines(
        "A    B   ",
        "===  ====",
        "1.5  0.25",
        "2.0  0.50",
    )


def test_format_table_iterables() -> None:
    """
    Test that the data can be a generator or an iterator that is read only once.

    The second row is wider than the first, so the column widths are wrong if the
    data is read for the widths, but not for the items.
    """
    expected = _lines("A    B ", "===  ==", "1    2 ", "100  44")

    assert format_table(["A", "B"], ([1, 2], [100, 44])) == expected
    assert format_table(["A", "B"], iter([[1, 2], [100, 44]])) == expected
    assert format_table(["A", "B"], (row for row in [[1, 2], [100, 44]])) == expected


def test_format_table_empty() -> None:
    """
    Test tables without rows and without columns.
    """
    assert format_table(["A", "Bb"], []) == _lines("A  Bb", "=  ==")
    assert format_table([], []) == _lines("", "")


def test_format_table_validation() -> None:
    """
    Test that arguments of inconsistent length, and unknown alignments, are rejected.
    """
    with pytest.raises(ValueError, match="rows in data matrix"):
        format_table(["A", "B"], [[1, 2, 3]])
    with pytest.raises(ValueError, match="rows in data matrix"):
        format_table(["A", "B"], [[1, 2], [3]])
    with pytest.raises(ValueError, match="arg formats must have the same length"):
        format_table(["A", "B"], [[1, 2]], formats=["d"])
    with pytest.raises(ValueError, match="arg alignment must have the same length"):
        format_table(["A", "B"], [[1, 2]], alignment=["<"])
    with pytest.raises(ValueError, match="alignment options <, \\^, >"):
        format_table(["A", "B"], [[1, 2]], alignment=["<", "x"])
