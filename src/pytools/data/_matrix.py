# Copyright (C) 2019-2026 Boston Consulting Group

"""
Data type for matrices.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from copy import copy
from typing import Any, Generic, Self, TypeVar

import numpy as np
import numpy.typing as npt
import pandas as pd

from pytools.api import AllTracker, inheritdoc, validate_element_types, validate_type
from pytools.expression import Expression, HasExpressionRepr
from pytools.expression.atomic import Id

log = logging.getLogger(__name__)


#
# exported names
#

__all__ = ["Matrix"]


#
# Type Variables
#

T_Matrix = TypeVar("T_Matrix", bound="Matrix[Any]")
T_Number = TypeVar("T_Number", bound="np.number[Any]")

#
# Ensure all symbols introduced below are included in __all__
#

__tracker = AllTracker(globals())


#
# Classes
#


@inheritdoc(match="See superclass.")
class Matrix(HasExpressionRepr, Generic[T_Number]):
    """
    A 2D matrix with optional names and weights for rows and columns.
    """

    #: the values of the matrix cells, as a 2d array
    values: npt.NDArray[T_Number]

    #: the names of the rows and columns
    names: tuple[npt.NDArray[Any] | None, npt.NDArray[Any] | None]

    #: the weights of the rows and columns
    weights: tuple[npt.NDArray[np.float64] | None, npt.NDArray[np.float64] | None]

    #: the labels for the row and column axes
    name_labels: tuple[str | None, str | None]

    #: the label for the value axis
    value_label: str | None

    #: the label for the weight axis
    weight_label: str | None

    def __init__(
        self,
        values: npt.NDArray[T_Number],
        *,
        names: tuple[Iterable[Any] | None, Iterable[Any] | None] | None = None,
        weights: tuple[Iterable[float] | None, Iterable[float] | None] | None = None,
        value_label: str | None = None,
        name_labels: tuple[str | None, str | None] | None = None,
        weight_label: str | None = None,
    ) -> None:
        """
        :param values: the values of the matrix cells, as a 2d array
        :param names: the names of the rows and columns as a pair of iterables
            (each of which may be ``None`` if not applicable)
        :param weights: the weights of the rows and columns as a pair of iterables
            (each of which may be ``None`` if not applicable)
        :param value_label: the label for the value axis
        :param name_labels: the labels for the row and column axes as a pair of strings
        :param weight_label: the label for the weight axis
        """  # noqa: D205
        if not isinstance(values, np.ndarray):
            msg = (
                "arg values expected to be a numpy array, "
                f"but got a {type(values).__name__}"
            )
            raise TypeError(msg)
        if values.ndim != 2:  # noqa: PLR2004
            msg = (
                "arg values expected to be a 2d numpy array, "
                f"but got a {values.ndim}d array"
            )
            raise ValueError(msg)
        self.values = values

        args: list[tuple[Any, str]] = [
            (names, "names"),
            (weights, "weights"),
            (name_labels, "name_labels"),
        ]

        for arg, arg_name in args:
            if arg is None:
                continue
            if not isinstance(arg, tuple):
                msg = (
                    f"arg {arg_name} expected to be tuple, but got a "
                    f"{type(arg).__name__}"
                )
                raise TypeError(msg)
            if len(arg) != 2:  # noqa: PLR2004
                msg = (
                    f"optional arg {arg_name} expected to be 2-tuple, "
                    f"but got a {len(arg)}-tuple"
                )
                raise ValueError(msg)

        def _arg_to_array(
            axis: int, axis_arg: Iterable[Any] | None, arg_name_: str
        ) -> npt.NDArray[Any] | None:
            if axis_arg is None:
                return None
            arr = np.asarray(axis_arg)
            if arr.ndim != 1:
                msg = (
                    f"arg {arg_name_}[{axis}] must be a 1d array, but has "
                    f"shape {arr.shape}"
                )
                raise ValueError(msg)
            if arr.shape != (values.shape[axis],):
                msg = (
                    f"arg {arg_name_}[{axis}] must have same length as arg "
                    f"values.shape[{axis}]={values.shape[axis]}, "
                    f"but has length {len(arr)}"
                )
                raise ValueError(msg)
            return arr

        if names is None:
            self.names = (None, None)
        else:
            self.names = (
                _arg_to_array(0, names[0], "names"),
                _arg_to_array(1, names[1], "names"),
            )

        if weights is None:
            self.weights = (None, None)
        else:

            def _ensure_positive(
                w: npt.NDArray[np.float64] | None, axis: int
            ) -> npt.NDArray[np.float64] | None:
                if w is not None and (w < 0).any():
                    msg = (
                        f"arg weights[{axis}] should be all positive, "
                        "but contains negative weights"
                    )
                    raise ValueError(msg)
                return w

            self.weights = (
                _ensure_positive(_arg_to_array(0, weights[0], "weights"), axis=0),
                _ensure_positive(_arg_to_array(1, weights[1], "weights"), axis=1),
            )

        self.name_labels = (
            validate_element_types(
                name_labels, expected_type=str, optional=True, name="arg name_labels"
            )
            if name_labels
            else (None, None)
        )

        self.value_label = validate_type(
            value_label, expected_type=str, optional=True, name="arg value_label"
        )

        self.weight_label = validate_type(
            weight_label, expected_type=str, optional=True, name="arg weight_label"
        )

    @classmethod
    def from_frame(
        cls,
        frame: pd.DataFrame,
        *,
        weights: tuple[Iterable[float] | None, Iterable[float] | None] | None = None,
        name_labels: tuple[str | None, str | None] | None = None,
        value_label: str | None = None,
    ) -> Self:
        """
        Create a :class:`.Matrix` from a data frame.

        Uses the indices as the row and column names.

        :param frame: the data frame from which to create the matrix
        :param weights: the weights of the rows and columns
        :param name_labels: the labels for the row and column axes
        :param value_label: the label for the weight axis
        :return:
        """
        return cls(
            frame.values,
            names=(frame.index, frame.columns),
            weights=weights,
            name_labels=name_labels,
            value_label=value_label,
        )

    def to_frame(self) -> pd.DataFrame:
        """
        Create a data frame from this matrix.

        Uses the row and column names as the row and column indices.

        The resulting data frame does not include weight and label data.

        :return: the data frame created from this matrix
        """
        return pd.DataFrame(self.values, index=self.names[0], columns=self.names[1])

    def resize(
        self,
        size: float | tuple[int | float | None, int | float | None] | None,
    ) -> Matrix[T_Number]:
        r"""
        Create a version of this matrix with fewer rows and/or columns.

        Keeps the rows and columns with the greatest weight, and prioritizes the topmost
        rows and leftmost columns in case multiple rows and columns have the same weight
        and cannot all be included in the resulting, smaller matrix.

        A target size can be stated jointly or separately for rows and columns:

        - as a positive integer, indicating absolute target size (row or column count),
          not exceeding the original size
        - as a float, indicating target size as a ratio of the current size
          where :math:`0 < \mathit{ratio} \le 1`
        - as ``None``, preserving the original size

        :param size: the row and column target size as a scalar, or individual row and
            column target sizes as a tuple (passing ``None`` to keep the current size)
        :return: a resized version of this matrix
        """
        if size is None or size == (None, None):
            return self

        if (
            isinstance(size, tuple)
            and len(size) == 2  # noqa: PLR2004
            and all((x is None or isinstance(x, (int, float))) for x in size)
        ):
            rows, columns = size
        elif isinstance(size, (int, float)):
            rows = columns = size
        else:
            msg = f"arg size={size!r} must be a number or a pair of numbers"
            raise ValueError(msg)

        n_rows_current, n_columns_current = self.values.shape
        weights_rows, weights_columns = self.weights
        names_rows, names_columns = self.names

        values = self.values

        if rows:
            values, weights_rows, names_rows = _resize_rows(
                values=values,
                weights=weights_rows,
                names=names_rows,
                current_size=n_rows_current,
                target_size=_validate_resize_arg(rows, n_rows_current, "row"),
            )

        if columns:
            values_t, weights_columns, names_columns = _resize_rows(
                values=values.T,
                weights=weights_columns,
                names=names_columns,
                current_size=n_columns_current,
                target_size=_validate_resize_arg(columns, n_columns_current, "column"),
            )
            values = values_t.T

        resized = copy(self)
        resized.values = values
        resized.names = (names_rows, names_columns)
        resized.weights = (weights_rows, weights_columns)

        return resized

    def to_expression(self) -> Expression:
        """See superclass."""
        return Id(type(self))(
            values=Id("…"),
            names=self.names,
            weights=self.weights,
            name_labels=self.name_labels,
            weight_label=self.value_label,
        )

    # matrices are mutable and compared by value, so they are not hashable
    __hash__ = None  # type: ignore[assignment]

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Matrix):
            raise TypeError
        return (
            np.array_equal(self.values, other.values)
            and _arrays_equal_or_none(self.weights[0], other.weights[0])
            and _arrays_equal_or_none(self.weights[1], other.weights[1])
            and _arrays_equal_or_none(self.names[0], other.names[0])
            and _arrays_equal_or_none(self.names[1], other.names[1])
            and self.name_labels == other.name_labels
            and self.value_label == other.value_label
        )


def _validate_resize_arg(
    size_new: float | None, size_current: int, axis_name: str
) -> tuple[int | None, float | None]:
    def _message(error: str) -> str:
        return f"{axis_name} size {error}, but is {size_new!r}"

    result: tuple[int | None, float | None] = (None, None)

    if size_new is None:
        return result

    if isinstance(size_new, int):
        if size_new > size_current:
            raise ValueError(
                _message("must not be greater than the current number of rows")
            )
        result = (size_new, None)

    elif isinstance(size_new, float):
        if size_new > 1.0:
            raise ValueError(_message("must not be greater than 1.0"))
        result = (None, size_new)

    else:
        raise TypeError(_message("must be an int or float"))

    if size_new <= 0:
        raise ValueError(_message("must not be negative"))

    return result


def _top_items_mask(
    weights: npt.NDArray[np.float64] | None,
    current_size: int,
    target_size: tuple[int | None, float | None],
) -> npt.NDArray[np.bool_]:
    target_n, target_ratio = target_size

    if target_n:
        return _top_n_items_mask(
            weights=weights, current_size=current_size, target_n=target_n
        )

    if target_ratio:
        if weights is None:
            msg = "weights are required to resize by a ratio of weights"
            raise ValueError(msg)
        return _top_ratio_items_mask(
            weights=weights, current_size=current_size, target_ratio=target_ratio
        )

    msg = "one of target size or target ratio must be defined"
    raise ValueError(msg)


def _weights_descending_index(
    weights: npt.NDArray[np.float64], current_size: int
) -> npt.NDArray[np.intp]:
    # indices of the weights in descending order of weight, in stable order
    ix: npt.NDArray[np.intp] = (current_size - 1) - weights[::-1].argsort(
        kind="stable"
    )[::-1]
    return ix


def _top_n_items_mask(
    weights: npt.NDArray[np.float64] | None, current_size: int, target_n: int
) -> npt.NDArray[np.bool_]:
    if current_size == target_n:
        return np.ones(current_size, dtype=bool)

    if weights is None:
        mask = np.ones(current_size, dtype=bool)
        mask[target_n:] = False
        return mask

    # pick the top n items with the highest weight
    mask = np.zeros(current_size, dtype=bool)
    mask[_weights_descending_index(weights, current_size)[:target_n]] = True
    return mask


def _top_ratio_items_mask(
    weights: npt.NDArray[np.float64], current_size: int, target_ratio: float
) -> npt.NDArray[np.bool_]:
    # In descending order of item weight, pick the minimum set of items whose
    # total weight is equal to or greater than the target weight.
    #
    # The target weight is expressed as a ratio of total weight
    # (0 < target_ratio <= 1).

    mask = np.zeros(current_size, dtype=bool)
    ix_weights_descending_stable = _weights_descending_index(weights, current_size)
    weights_sorted_cumsum: npt.NDArray[np.float64] = weights[
        ix_weights_descending_stable
    ].cumsum()
    mask[
        : weights_sorted_cumsum.searchsorted(weights_sorted_cumsum[-1] * target_ratio)
        + 1
    ] = True
    mask[ix_weights_descending_stable] = mask.copy()
    return mask


def _resize_rows(
    values: npt.NDArray[T_Number],
    weights: npt.NDArray[np.float64] | None,
    names: npt.NDArray[Any] | None,
    current_size: int,
    target_size: tuple[int | None, float | None],
) -> tuple[
    npt.NDArray[T_Number], npt.NDArray[np.float64] | None, npt.NDArray[Any] | None
]:
    mask = _top_items_mask(
        weights=weights, current_size=current_size, target_size=target_size
    )

    return (
        values[mask],
        None if weights is None else weights[mask],
        None if names is None else names[mask],
    )


def _arrays_equal_or_none(
    a: npt.NDArray[T_Number] | None, b: npt.NDArray[T_Number] | None
) -> bool:
    if a is None:
        return b is None
    if b is None:
        return False
    return np.array_equal(a, b)


__tracker.validate()
