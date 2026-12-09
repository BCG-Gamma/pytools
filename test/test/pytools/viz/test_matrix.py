# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for package pytools.viz.matrix.
"""

from collections.abc import Iterator
from typing import Any

import matplotlib as mpl
import numpy as np
import numpy.typing as npt
import pytest

mpl.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.colors import Normalize
from matplotlib.patches import Rectangle
from matplotlib.ticker import FixedLocator, NullLocator

from pytools.data import Matrix
from pytools.viz.matrix import (
    MatrixDrawer,
    MatrixMatplotStyle,
    PercentageMatrixMatplotStyle,
)

#: A matrix of 2 rows and 3 columns, with one undefined cell.
VALUES = np.array([[1.0, np.nan, 3.0], [4.0, 5.0, 6.0]])
NAMES_ROWS = ["r1", "r2"]
NAMES_COLUMNS = ["alpha", "beta", "gamma"]


@pytest.fixture(autouse=True)
def _close_figures() -> Iterator[None]:
    yield
    plt.close("all")


def _draw(
    values: npt.NDArray[Any] = VALUES,
    *,
    names: tuple[list[Any] | None, list[Any] | None] | None = None,
    weights: tuple[list[float] | None, list[float] | None] | None = None,
    **style_kwargs: Any,
) -> tuple[MatrixMatplotStyle, Axes]:
    # draw a matrix with a fixed color normalization, and return the style and axes
    _, ax = plt.subplots()
    style = MatrixMatplotStyle(
        ax=ax, colormap_normalize=Normalize(vmin=0, vmax=6), **style_kwargs
    )
    MatrixDrawer(style=style).draw(
        data=Matrix(values, names=names, weights=weights), title="Test"
    )
    return style, ax


def _cells(ax: Axes) -> list[Rectangle]:
    return [patch for patch in ax.patches if isinstance(patch, Rectangle)]


def test_matrix_matplot_style_without_names() -> None:
    """
    Test drawing a matrix without row and column names, and without axis labels.
    """
    drawer = MatrixDrawer(style=MatrixMatplotStyle())
    drawer.draw(data=Matrix(np.arange(6).reshape((2, 3))), title="Test")


def test_matrix_cells_unweighted() -> None:
    """
    Test that cells of an unweighted matrix are unit squares, drawn column by column.

    Rows are drawn downwards from the origin, so their y coordinates are negative.
    """
    _, ax = _draw()
    cells = _cells(ax)

    assert [
        (cell.get_x(), cell.get_y(), cell.get_width(), cell.get_height())
        for cell in cells
    ] == [
        (0, -1, 1, 1),
        (0, -2, 1, 1),
        (1, -1, 1, 1),
        (1, -2, 1, 1),
        (2, -1, 1, 1),
        (2, -2, 1, 1),
    ]
    assert all(cell.get_linewidth() == 0 for cell in cells)
    assert ax.dataLim.bounds == (0, -2, 3, 2)


def test_matrix_cells_weighted() -> None:
    """
    Test that the cell sizes are given by the row and column weights.
    """
    _, ax = _draw(weights=([1, 3], [2, 1, 1]))

    assert [
        (cell.get_x(), cell.get_y(), cell.get_width(), cell.get_height())
        for cell in _cells(ax)
    ] == [
        (0, -1, 2, 1),
        (0, -4, 2, 3),
        (2, -1, 1, 1),
        (2, -4, 1, 3),
        (3, -1, 1, 1),
        (3, -4, 1, 3),
    ]
    assert ax.dataLim.bounds == (0, -4, 4, 4)

    # rows or columns with undefined weights default to a weight of one
    _, ax = _draw(weights=(None, [2, 1, 1]))
    assert [(cell.get_width(), cell.get_height()) for cell in _cells(ax)] == [
        (2, 1),
        (2, 1),
        (1, 1),
        (1, 1),
        (1, 1),
        (1, 1),
    ]


def test_matrix_cell_colors_and_undefined_cells() -> None:
    """
    Test that cells are colored by value, and that undefined cells are hatched.

    Undefined cells are colored as the substitute value, and drawn with a hatch in the
    contrasting color; the default substitute value is zero.
    """
    style, ax = _draw()
    cells = _cells(ax)

    # cells are listed column by column
    values = [VALUES[r, c] for c in range(3) for r in range(2)]
    for cell, value in zip(cells, values, strict=True):
        expected = style.color_for_value(0.0 if np.isnan(value) else value)
        assert np.allclose(cell.get_facecolor(), expected)
        assert (cell.get_hatch() is not None) == bool(np.isnan(value))

    undefined = next(cell for cell, v in zip(cells, values, strict=True) if np.isnan(v))
    assert undefined.get_hatch() == "////"
    assert np.allclose(
        undefined.get_edgecolor(),
        (*style.colors.contrast_color(style.color_for_value(0.0))[:3], 0.25),
    )

    style, ax = _draw(nan_substitute=6.0)
    undefined = next(cell for cell in _cells(ax) if cell.get_hatch())
    assert np.allclose(undefined.get_facecolor(), style.color_for_value(6.0))


def test_matrix_tick_labels() -> None:
    """
    Test the tick positions and labels, which are centered on the rows and columns.
    """
    _, ax = _draw(
        names=(NAMES_ROWS, NAMES_COLUMNS),
        weights=([1, 3], [2, 1, 1]),
    )

    assert isinstance(ax.xaxis.get_major_locator(), FixedLocator)
    assert list(ax.xaxis.get_ticklocs()) == [1.0, 2.5, 3.5]
    assert [t.get_text() for t in ax.get_xticklabels()] == NAMES_COLUMNS
    assert list(ax.yaxis.get_ticklocs()) == [-0.5, -2.5]
    assert [t.get_text() for t in ax.get_yticklabels()] == NAMES_ROWS


def test_matrix_tick_labels_rotation() -> None:
    """
    Test that column labels are rotated only if they are long, categorical labels.
    """

    def _rotations(column_names: list[Any]) -> list[float]:
        _, ax = _draw(names=(NAMES_ROWS, column_names))
        return [label.get_rotation() for label in ax.get_xticklabels()]

    # long categorical labels are rotated, and aligned to the right
    _, ax = _draw(names=(NAMES_ROWS, NAMES_COLUMNS))
    assert [label.get_rotation() for label in ax.get_xticklabels()] == [45] * 3
    assert {label.get_ha() for label in ax.get_xticklabels()} == {"right"}

    # row labels are never rotated
    assert [label.get_rotation() for label in ax.get_yticklabels()] == [0] * 2

    # a single long label is enough to rotate all
    assert _rotations(["a", "b", "cc"]) == [45] * 3

    # single-character labels are not rotated
    assert _rotations(["a", "b", "c"]) == [0] * 3

    # numeric labels are not rotated
    assert _rotations([100, 200, 300]) == [0] * 3


def test_matrix_without_names() -> None:
    """
    Test that an axis without names has no tick marks.
    """
    _, ax = _draw()
    assert isinstance(ax.xaxis.get_major_locator(), NullLocator)
    assert isinstance(ax.yaxis.get_major_locator(), NullLocator)

    _, ax = _draw(names=(NAMES_ROWS, None))
    assert isinstance(ax.xaxis.get_major_locator(), NullLocator)
    assert isinstance(ax.yaxis.get_major_locator(), FixedLocator)

    _, ax = _draw(names=(None, NAMES_COLUMNS))
    assert isinstance(ax.xaxis.get_major_locator(), FixedLocator)
    assert isinstance(ax.yaxis.get_major_locator(), NullLocator)


def test_matrix_cell_labels() -> None:
    """
    Test that cells are annotated with their formatted values if a format is given.

    Every cell is annotated, including undefined ones, in the color that contrasts
    with the cell color.
    """
    style, ax = _draw(cell_format="{:.1f}", weights=([1, 3], [2, 1, 1]))

    labels = list(ax.texts)
    assert [(label.get_text(), label.get_position()) for label in labels] == [
        ("1.0", (1.0, -0.5)),
        ("nan", (2.5, -0.5)),
        ("3.0", (3.5, -0.5)),
        ("4.0", (1.0, -2.5)),
        ("5.0", (2.5, -2.5)),
        ("6.0", (3.5, -2.5)),
    ]
    for label, value in zip(labels, VALUES.ravel(), strict=True):
        assert np.allclose(
            label.get_color(),
            style.colors.contrast_color(style.color_for_value(z=value)),
        )
        assert label.get_ha() == "center"
        assert label.get_va() == "center"


def test_matrix_without_cell_labels() -> None:
    """
    Test that cells are not annotated without a cell format.
    """
    _, ax = _draw()
    assert len(ax.texts) == 0


def test_matrix_grid() -> None:
    """
    Test that cells are separated by a minor grid, and that there is no major grid.
    """
    style, ax = _draw(names=(NAMES_ROWS, NAMES_COLUMNS), weights=([1, 3], [2, 1, 1]))

    # the minor ticks are at the cell boundaries, excluding the outer ones
    assert list(ax.xaxis.get_minorticklocs()) == [2, 3]
    assert list(ax.yaxis.get_minorticklocs()) == [-1]

    for axis in (ax.xaxis, ax.yaxis):
        minor_tick = axis.get_minor_ticks()[0]
        assert minor_tick.gridline.get_visible()
        assert minor_tick.gridline.get_color() == style.colors.background
        assert minor_tick.gridline.get_linewidth() == 0.5
        assert minor_tick.gridline.get_linestyle() == "-"
        assert not minor_tick.tick1line.get_visible()

        assert not axis.get_major_ticks()[0].gridline.get_visible()


def _draw_default(
    values: npt.NDArray[Any], style: MatrixMatplotStyle | None = None
) -> tuple[MatrixMatplotStyle, Axes]:
    # draw a matrix with a style that does not specify the color normalization
    _, ax = plt.subplots()
    if style is None:
        style = MatrixMatplotStyle(ax=ax)
    MatrixDrawer(style=style).draw(data=Matrix(values), title="Test")
    return style, style.ax


def test_matrix_colors_are_scaled_to_the_data() -> None:
    """
    Test that the colors are scaled to the range of the data by default.

    The smallest value gets the lowest color of the color map, the largest value gets
    the highest, and the color bar shows the same range. Undefined cells do not
    contribute to the range.
    """
    style, ax = _draw_default(VALUES)

    norm = style.colormap_normalize
    assert (norm.vmin, norm.vmax) == (1.0, 6.0)
    assert style.colorbar is not None
    assert style.colorbar.ax.get_ylim() == (1.0, 6.0)

    colormap = style.colors.colormap
    cells = _cells(ax)
    # cells are listed column by column, so the cell at (row 0, column 0) is first
    # and the cell at (row 1, column 2) is last
    assert np.allclose(cells[0].get_facecolor(), colormap(0.0))
    assert np.allclose(cells[-1].get_facecolor(), colormap(1.0))

    # all defined cells have different colors
    colors = {tuple(cell.get_facecolor()) for cell in cells if not cell.get_hatch()}
    assert len(colors) == 5


def test_matrix_colors_specified_normalization() -> None:
    """
    Test that a specified color normalization is used as it is.

    The normalization object is neither replaced nor modified, even if it does not
    specify limits. This includes the percentage style, which always scales from zero
    to one.
    """
    _, ax = plt.subplots()
    norm = Normalize(vmin=0.0, vmax=10.0)
    style = MatrixMatplotStyle(ax=ax, colormap_normalize=norm)
    _draw_default(VALUES, style)
    assert style.colormap_normalize is norm
    assert (norm.vmin, norm.vmax) == (0.0, 10.0)

    _, ax = plt.subplots()
    norm = Normalize()
    style = MatrixMatplotStyle(ax=ax, colormap_normalize=norm)
    _draw_default(VALUES, style)
    assert style.colormap_normalize is norm

    _, ax = plt.subplots()
    style = PercentageMatrixMatplotStyle(ax=ax)
    _draw_default(np.array([[0.1, 0.2], [0.3, 0.9]]), style)
    assert (style.colormap_normalize.vmin, style.colormap_normalize.vmax) == (0, 1)


@pytest.mark.parametrize(
    "values",
    [
        np.full((2, 2), 3.0),
        np.full((2, 2), np.nan),
        np.array([[1, 2], [3, 4]]),
    ],
)
def test_matrix_colors_degenerate_data(values: npt.NDArray[Any]) -> None:
    """
    Test that matrices without a range of values can be drawn.

    This includes matrices with constant values, with only undefined values, and with
    integer values.
    """
    _, ax = _draw_default(values)
    assert len(_cells(ax)) == 4
