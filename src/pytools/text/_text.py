# Copyright (C) 2019-2026 Boston Consulting Group

"""
Utilities for rendering text.
"""

import logging
from collections.abc import Iterable, Iterator, Sequence
from typing import Any

import numpy.typing as npt
import pandas as pd

from pytools.api import AllTracker

log = logging.getLogger(__name__)


#
# Exported names
#

__all__ = ["CharacterMatrix", "format_table"]


#
# Ensure all symbols introduced below are included in __all__
#

__tracker = AllTracker(globals())


#
# Type definitions
#

_TextCoordinates = tuple[int | slice, int | slice]


#
# Classes
#


class CharacterMatrix:
    """
    A matrix of characters, indexed by rows and columns.

    The matrix is initialised with space characters (`" "`).

    Characters can be "painted" in the matrix using 2D index assignments:

    - ``matrix[r, c] = chr`` assigns character `chr` at position `(r, c)`
    - ``matrix[r, c1:c2] = str`` writes string `str` at positions
      `(r, c1) … (r, c2 - 1)`; excess characters in `str` are clipped if ``len(s)`` is
      greater than `c2 - c1`
    - ``matrix[r, c1:c2] = chr`` (where `chr` is a single character) repeats `chr` at
      every position `(r, c1) … (r, c2 - 1)`
    - ``matrix[r1:r2, …] = …`` applies the same insertion at each of rows `r1 … r2 - 1`
    - full slice notation is supported so even slices of shape ``start:stop:step`` work
      as expected
    """

    def __init__(self, n_rows: int, n_columns: int) -> None:
        """
        :param n_rows: the matrix height
        :param n_columns: the matrix width
        """  # noqa: D205
        if n_columns <= 0:
            msg = f"arg width must be positive but is {n_columns}"
            raise ValueError(msg)
        if n_rows <= 0:
            msg = f"arg height must be positive but is {n_rows}"
            raise ValueError(msg)
        self._n_columns = n_columns
        self._matrix = [[" " for _ in range(n_columns)] for _ in range(n_rows)]

    @property
    def n_rows(self) -> int:
        """
        The height of this matrix.

        Same as ``len(self)``.
        """
        return len(self._matrix)

    @property
    def n_columns(self) -> int:
        """
        The width of this matrix.
        """
        return self._n_columns

    def lines(self, subset: Iterable[int] | None = None) -> Iterable[str]:
        """
        Get this character matrix as strings representing the matrix rows.

        Trailing whitespace is stripped.

        :param subset: indices of rows to return
        :return: the matrix rows as strings
        """
        matrix = self._matrix
        return (
            "".join(matrix[line]).rstrip()
            for line in (range(len(matrix)) if subset is None else subset)
        )

    @staticmethod
    def __key_as_slices(key: _TextCoordinates) -> tuple[slice, slice]:
        def _to_slice(index: int | slice) -> slice:
            if isinstance(index, int):
                return slice(index, index + 1)
            return index

        if not isinstance(key, tuple) or len(key) != 2:  # noqa: PLR2004
            msg = f"expected (row, column) tuple but got {key}"
            raise ValueError(msg)

        row, column = key
        return _to_slice(row), _to_slice(column)

    def __str__(self) -> str:
        return "\n".join(self.lines())

    def __len__(self) -> int:
        return self.n_rows

    def __getitem__(self, key: _TextCoordinates) -> str:
        rows, columns = self.__key_as_slices(key)
        return "\n".join("".join(line[columns]) for line in self._matrix[rows])

    def __setitem__(self, key: _TextCoordinates, value: object) -> None:
        rows, columns = self.__key_as_slices(key)
        value = str(value)
        single_char = len(value) == 1
        positions = range(*columns.indices(self.n_columns))
        for line in self._matrix[rows]:
            if single_char:
                for pos in positions:
                    line[pos] = value
            else:
                for pos, char in zip(positions, value, strict=False):
                    line[pos] = char


_ALIGNMENT_OPTIONS = ["<", "^", ">"]


# the complexity of this function is accepted for now: the tests do not cover it
# well enough to refactor it safely
def format_table(  # noqa: C901
    headings: Sequence[str],
    data: pd.DataFrame | npt.NDArray[Any] | Sequence[Sequence[Any]],
    formats: Sequence[str | None] | None = None,
    alignment: Sequence[str | None] | None = None,
) -> str:
    """
    Print a formatted text table.

    :param headings: the table headings
    :param data: the table data, as an array-like with shape `[n_rows, n_columns]`
    :param formats: formatting strings for data in each row (optional);
        uses ``str()`` conversion for any formatting strings stated as ``None``
    :param alignment: text alignment for each column (optional); use ``"<"`` to align
        left, ``"="`` to center, ``">"`` to align right (defaults to left alignment)
    :return: the formatted table as a multi-line string
    """
    n_columns = len(headings)

    formats_seq: Sequence[str | None]

    if formats is None:
        formats_seq = [None] * n_columns
    elif len(formats) != n_columns:
        msg = "arg formats must have the same length as arg headings"
        raise ValueError(msg)
    else:
        formats_seq = formats

    alignment_seq: Sequence[str | None]

    if alignment is None:
        alignment_seq = ["<"] * n_columns
    elif len(alignment) != n_columns:
        msg = "arg alignment must have the same length as arg headings"
        raise ValueError(msg)
    elif not all(align in _ALIGNMENT_OPTIONS for align in alignment):
        msg = (
            f"arg alignment must only contain alignment options "
            f"{', '.join(_ALIGNMENT_OPTIONS)}"
        )
        raise ValueError(msg)
    else:
        alignment_seq = alignment

    def _formatted(item: object, format_string: str | None) -> str:
        if format_string is None:
            return str(item)
        return f"{item:{format_string}}"

    def _iterate_row_data() -> Iterable[Sequence[Any]] | Iterable[pd.Series]:
        if isinstance(data, pd.DataFrame):
            return (row for _, row in data.iterrows())
        return iter(data)

    def _make_row(items: Sequence[Any] | pd.Series) -> list[str]:
        if len(items) != n_columns:
            msg = "rows in data matrix must have the same length as arg headings"
            raise ValueError(msg)
        return [
            _formatted(item, format_string)
            for item, format_string in zip(items, formats_seq, strict=False)
        ]

    body_rows: list[list[str]] = [_make_row(items) for items in _iterate_row_data()]

    column_widths: list[int] = [
        max(column_lengths)
        for column_lengths in zip(
            *(
                (len(item) for item in row)
                for row in (
                    headings,
                    *[_make_row(items) for items in _iterate_row_data()],
                )
            ),
            strict=False,
        )
    ]

    dividers = ["=" * column_width for column_width in column_widths]

    def _format_rows(rows: Sequence[Sequence[str]], *, align: bool) -> Iterator[str]:
        return (
            "  ".join(
                (
                    f"{item:{align_char if align else ''}{column_width}s}"
                    for item, align_char, column_width in zip(
                        row, alignment_seq, column_widths, strict=False
                    )
                )
            )
            for row in rows
        )

    return "\n".join(
        (
            *(_format_rows(rows=[headings, dividers], align=False)),
            *(_format_rows(rows=body_rows, align=True)),
            "",
        )
    )


__tracker.validate()
