# Copyright (C) 2019-2026 Boston Consulting Group

"""
Core implementation of :mod:`pytools.viz.matrix`.
"""

import itertools
import logging
from collections.abc import Callable, Iterable
from typing import Any, TextIO, TypeVar, cast

import numpy as np
import numpy.typing as npt
import pandas as pd
from matplotlib import __version__ as __matplotlib_version__
from matplotlib.axes import Axes
from matplotlib.axis import Axis
from matplotlib.colors import Normalize
from matplotlib.patches import Rectangle
from matplotlib.ticker import FixedLocator, Formatter, FuncFormatter, NullLocator
from packaging import version

from .base import MatrixStyle
from pytools.api import AllTracker, inheritdoc
from pytools.data import Matrix
from pytools.viz import ColorbarMatplotStyle, Drawer, TextStyle
from pytools.viz.color import MatplotColorScheme, RgbColor
from pytools.viz.util import FittedText, PercentageFormatter

log = logging.getLogger(__name__)

#: below this absolute cell value, percentages are shown with one decimal place;
#: from here upwards, rounding to one decimal would display 10.0% or more
_CELL_FORMAT_DECIMALS_THRESHOLD = 0.0995


#
# constants
#

IS_MATPLOTLIB_3_5_OR_LATER: bool = version.parse(
    __matplotlib_version__
) >= version.parse("3.5")

#
# exported names
#

__all__ = [
    "MatrixDrawer",
    "MatrixMatplotStyle",
    "MatrixReportStyle",
    "PercentageMatrixMatplotStyle",
]


#
# Type variables
#

T = TypeVar("T")


#
# Ensure all symbols introduced below are included in __all__
#

__tracker = AllTracker(globals())


#
# Helper functions
#


def _set_ticks(
    tick_locations: npt.NDArray[np.float64],
    tick_labels: npt.NDArray[Any] | None,
    axis: Axis,
    tick_params: dict[str, Any],
) -> None:
    # set the ticks for the given axis
    if tick_labels is None:
        axis.set_major_locator(NullLocator())

    else:
        # Replace the tick locator with a fixed locator, preserving the tick
        # locations determined by the MaxNLocator. This is needed for
        # compatibility with the FixedFormatter that will be created when
        # setting the tick labels
        axis.set_major_locator(FixedLocator(tick_locations))

        # Set the tick labels; behind the scenes this will create a
        # FixedFormatter.
        axis.set_ticklabels(tick_labels, **tick_params)


def _column_tick_params(column_names: npt.NDArray[Any] | None) -> dict[str, Any]:
    # rotate column labels if they are categorical and not all single-character
    if (
        column_names is not None
        and not np.issubdtype(column_names.dtype, np.number)
        and any(len(str(name)) > 1 for name in column_names)
    ):
        return {"rotation": 45, "ha": "right", "rotation_mode": "anchor"}
    return {}


def _value_range(values: npt.NDArray[Any]) -> tuple[float, float] | None:
    # get the minimum and maximum of the defined values, or None if there are none
    defined_values = values[~np.isnan(values)]
    if defined_values.size == 0:
        return None
    return float(defined_values.min()), float(defined_values.max())


def _grid_visible_kwarg(*, value: bool) -> dict[str, bool]:
    if IS_MATPLOTLIB_3_5_OR_LATER:
        return {"visible": value}
    return {"b": value}


#
# Style classes
#


@inheritdoc(match="See superclass.")
class MatrixMatplotStyle(MatrixStyle, ColorbarMatplotStyle):
    """
    Matplot style for matrices.

    Numerical values of matrix cells are rendered as colors from a color map,
    with a color bar attached as a legend.
    Unless a color normalization is specified, the colors are scaled linearly to the
    range of the defined matrix values.

    Matrix cells will be annotated with their values if a *cell format* is specified.
    Cell formats can be defined in different ways:

    - a new-style Python format string, e.g., ``{:.3g}``
    - a function accepting the value to be formatted as its only positional argument,
      e.g., ``lambda x: f"{x * 100:.3g}%"``
    - a :class:`~matplotlib.ticker.Formatter` instance
    """

    #: Formatter for annotating each matrix cell with its value; if ``None``,
    #: no cells are annotated.
    cell_formatter: Formatter | None = None

    #: The value to look up in the colormap for undefined matrix cells.
    nan_substitute: float

    def __init__(
        self,
        *,
        ax: Axes | None = None,
        colors: MatplotColorScheme | None = None,
        font_family: str | Iterable[str] | None = None,
        colormap_normalize: Normalize | None = None,
        colorbar_major_formatter: Formatter | None = None,
        colorbar_minor_formatter: Formatter | None = None,
        cell_format: str | Formatter | Callable[[Any], str] | None = None,
        nan_substitute: float | None = None,
    ) -> None:
        """
        :param cell_format: format for annotating each matrix cell with
            its value if sufficient space is available (optional – do not annotate
            cells if omitted);
            if no colorbar major formatter is specified, use the cell format also
            as the colorbar major formatter
        :param nan_substitute: value to look up in the colormap for undefined matrix
            cells (default: 0.0)
        """  # noqa: D205
        if cell_format is None:
            cell_formatter = None
        elif isinstance(cell_format, str):
            cell_formatter = FuncFormatter(func=lambda x, _: cell_format.format(x))
        elif isinstance(cell_format, Formatter):
            cell_formatter = cell_format
        elif callable(cell_format):
            cell_formatter = FuncFormatter(func=lambda x, _: cell_format(x))
        else:
            msg = (
                "arg cell_format must be a format string, a Formatter, or a callable, "
                f"but a {type(cell_format).__name__} was passed"
            )
            raise TypeError(msg)

        if colorbar_major_formatter is None:
            colorbar_major_formatter = cell_formatter

        super().__init__(
            ax=ax,
            colors=colors,
            font_family=font_family,
            colormap_normalize=(
                colormap_normalize if colormap_normalize is not None else Normalize()
            ),
            colorbar_major_formatter=colorbar_major_formatter,
            colorbar_minor_formatter=colorbar_minor_formatter,
        )

        self.cell_formatter = cell_formatter
        self.nan_substitute = 0.0 if nan_substitute is None else nan_substitute

        # if no normalization is specified, we scale the colors to the data
        self._scale_colors_to_data = colormap_normalize is None

    __init__.__doc__ = cast("str", ColorbarMatplotStyle.__init__.__doc__) + cast(
        "str", __init__.__doc__
    )

    def draw_matrix(
        self,
        data: npt.NDArray[Any],
        *,
        names: tuple[
            npt.NDArray[Any] | None,
            npt.NDArray[Any] | None,
        ],
        weights: tuple[
            npt.NDArray[np.float64] | None,
            npt.NDArray[np.float64] | None,
        ],
    ) -> None:
        """See superclass."""
        # replace undefined weights with all ones
        weights_rows, weights_columns = (
            np.ones(n) if w is None else w
            for w, n in zip(weights, data.shape, strict=False)
        )

        # calculate the horizontal and vertical matrix cell bounds based on the
        # cumulative sums of the axis weights
        row_bounds = -np.array([0, *weights_rows]).cumsum()
        column_bounds = np.array([0, *weights_columns]).cumsum()

        self._draw_cells(data, row_bounds=row_bounds, column_bounds=column_bounds)

        # the tick marks are in the center of each row and column
        x_tick_locations = (column_bounds[:-1] + column_bounds[1:]) / 2
        y_tick_locations = (row_bounds[:-1] + row_bounds[1:]) / 2

        row_names, column_names = names
        _set_ticks(
            tick_locations=x_tick_locations,
            tick_labels=column_names,
            axis=self.ax.xaxis,
            tick_params=_column_tick_params(column_names),
        )
        _set_ticks(
            tick_locations=y_tick_locations,
            tick_labels=row_names,
            axis=self.ax.yaxis,
            tick_params={},
        )

        # only draw cell labels if a cell formatter is defined
        if self.cell_formatter is not None:
            self._draw_cell_labels(
                data,
                cell_formatter=self.cell_formatter,
                x_tick_locations=x_tick_locations,
                y_tick_locations=y_tick_locations,
                weights_rows=weights_rows,
                weights_columns=weights_columns,
            )

        self._draw_grid(row_bounds=row_bounds, column_bounds=column_bounds)

    def _draw_cells(
        self,
        data: npt.NDArray[Any],
        *,
        row_bounds: npt.NDArray[np.float64],
        column_bounds: npt.NDArray[np.float64],
    ) -> None:
        # draw the matrix cells, with undefined cells hatched
        ax = self.ax

        # calculate the colors based on the data
        cell_colors = self.color_for_value(
            np.nan_to_num(data.ravel(), nan=self.nan_substitute)
        ).reshape((*data.shape, 4))

        # define hatch parameters
        hatch_params: dict[bool, dict[str, Any]] = {
            False: {},
            True: {
                "hatch": "////",
                "edgecolor": (
                    *self.colors.contrast_color(
                        cast("RgbColor", self.color_for_value(self.nan_substitute)[:3])
                    ),
                    0.25,
                ),
            },
        }

        for c, (x0, x1) in enumerate(itertools.pairwise(column_bounds)):
            for r, (y1, y0) in enumerate(itertools.pairwise(row_bounds)):
                ax.add_patch(
                    Rectangle(
                        (x0, y0),
                        x1 - x0,
                        y1 - y0,
                        facecolor=cell_colors[r, c],
                        linewidth=0,
                        **hatch_params[np.isnan(data[r, c])],
                    )
                )

        # noinspection PyTypeChecker
        ax.update_datalim([(0, 0), (column_bounds[-1], row_bounds[-1])])

    def _draw_cell_labels(
        self,
        data: npt.NDArray[Any],
        *,
        cell_formatter: Formatter,
        x_tick_locations: npt.NDArray[np.float64],
        y_tick_locations: npt.NDArray[np.float64],
        weights_rows: npt.NDArray[np.float64],
        weights_columns: npt.NDArray[np.float64],
    ) -> None:
        # render the text for every box where the text fits
        for r, (y, height) in enumerate(
            zip(y_tick_locations, weights_rows, strict=False)
        ):
            for c, (x, width) in enumerate(
                zip(x_tick_locations, weights_columns, strict=False)
            ):
                cell_value = data[r, c]
                self.ax.add_artist(
                    FittedText(
                        x=x,
                        y=y,
                        width=width,
                        height=height,
                        text=cell_formatter(cell_value),
                        ha="center",
                        va="center",
                        color=self.colors.contrast_color(
                            self.color_for_value(z=cell_value)
                        ),
                    )
                )

    def _draw_grid(
        self,
        *,
        row_bounds: npt.NDArray[np.float64],
        column_bounds: npt.NDArray[np.float64],
    ) -> None:
        ax = self.ax

        # create a white grid using minor tick positions
        ax.xaxis.set_minor_locator(FixedLocator(column_bounds[1:-1]))
        ax.yaxis.set_minor_locator(FixedLocator(row_bounds[1:-1]))

        ax.grid(
            which="minor",
            color=self.colors.background,
            linestyle="-",
            linewidth=0.5,
            **_grid_visible_kwarg(value=True),
        )
        ax.tick_params(which="minor", bottom=False, left=False)

        # make sure we have no major grid, overriding any global settings
        ax.grid(which="major", **_grid_visible_kwarg(value=False))

    def start_drawing(
        self,
        *,
        title: str,
        name_labels: tuple[str | None, str | None] = (None, None),
        weight_label: str | None = None,
        value_range: tuple[float, float] | None = None,
        **kwargs: Any,
    ) -> None:
        """See superclass."""
        # Scale the colors to the range of the data unless a normalization was
        # specified. This must happen before the superclass creates the color bar,
        # which would otherwise set the limits to the defaults 0 and 1.
        if self._scale_colors_to_data and value_range is not None:
            self.colormap_normalize = Normalize(
                vmin=value_range[0], vmax=value_range[1]
            )

        super().start_drawing(
            title=title,
            name_labels=name_labels,
            weight_label=weight_label,
            colorbar_label=weight_label,
            **kwargs,
        )

        ax: Axes = self.ax

        # make this a square matrix
        ax.set_aspect("equal")

        # remove margins
        ax.margins(0)

        # set axis labels
        ylabel_name, xlabel_name = name_labels
        if ylabel_name is not None:
            ax.set_ylabel(ylabel_name, color=self.colors.foreground)
        if xlabel_name is not None:
            ax.set_xlabel(xlabel_name, color=self.colors.foreground)

        # hide spines
        for spine in ax.spines.values():
            spine.set_visible(False)


@inheritdoc(match="""See superclass.""")
class PercentageMatrixMatplotStyle(MatrixMatplotStyle):
    """
    A matrix plot where all values are percentages.

    Annotates matrix cells with percentage values.
    """

    # defined in superclass, repeated here for Sphinx
    nan_substitute: float

    def __init__(
        self,
        *,
        ax: Axes | None = None,
        colors: MatplotColorScheme | None = None,
        font_family: str | Iterable[str] | None = None,
        colormap_normalize: Normalize | None = None,
        nan_substitute: float | None = None,
    ) -> None:
        """
        :param nan_substitute: the value to look up in the colormap for undefined matrix
            cells (default: 0.0)
        """  # noqa: D205
        super().__init__(
            ax=ax,
            colors=colors,
            font_family=font_family,
            colormap_normalize=(colormap_normalize or Normalize(vmin=0.0, vmax=1.0)),
            nan_substitute=nan_substitute,
            colorbar_major_formatter=PercentageFormatter(),
            colorbar_minor_formatter=None,
            cell_format=lambda x: (
                f"{x * 100:.1f}"
                if abs(x) < _CELL_FORMAT_DECIMALS_THRESHOLD
                else f"{x * 100:.0f}"
            ),
        )

    __init__.__doc__ = "\n".join(
        line
        for line in cast("str", ColorbarMatplotStyle.__init__.__doc__).split("\n")
        if "_formatter:" not in line
    ) + cast("str", __init__.__doc__)

    @classmethod
    def get_default_style_name(cls) -> str:
        """See superclass."""
        return f"{super().get_default_style_name()}%"


@inheritdoc(match="See superclass.")
class MatrixReportStyle(MatrixStyle, TextStyle):
    """
    Text report style for matrices.
    """

    # defined in superclass, repeated here for Sphinx
    out: TextIO

    # defined in superclass, repeated here for Sphinx
    width: int

    def start_drawing(
        self,
        *,
        title: str,
        name_labels: tuple[str | None, str | None] = (None, None),
        weight_label: str | None = None,
        value_range: tuple[float, float] | None = None,
        **kwargs: Any,
    ) -> None:
        """See superclass."""
        super().start_drawing(
            title=title,
            name_labels=name_labels,
            weight_label=weight_label,
            value_range=value_range,
            **kwargs,
        )

        for i, dim_name in enumerate(("rows", "columns")):
            if name_labels[i]:
                print(f"{dim_name}: {name_labels[i]}", file=self.out)
        if weight_label:
            print(f"weights: {weight_label}", file=self.out)

    def draw_matrix(
        self,
        data: npt.NDArray[Any],
        *,
        names: tuple[
            npt.NDArray[Any] | None,
            npt.NDArray[Any] | None,
        ],
        weights: tuple[
            npt.NDArray[np.float64] | None,
            npt.NDArray[np.float64] | None,
        ],
    ) -> None:
        """See superclass."""

        def _axis_marks(
            axis_names: npt.NDArray[Any] | None,
            axis_weights: npt.NDArray[np.float64] | None,
        ) -> Iterable[str] | None:
            axis_names_iter: Iterable[Any]

            if axis_names is None:
                if axis_weights is None:
                    return None
                axis_names_iter = (f"#{i}" for i in range(len(axis_weights)))
            elif axis_weights is None:
                return axis_names
            else:
                axis_names_iter = axis_names

            return (
                f"{name} ({weight:g})"
                for name, weight in zip(axis_names_iter, axis_weights, strict=False)
            )

        row_labels, column_labels = (
            _axis_marks(axis_names, axis_weights)
            for axis_names, axis_weights in zip(names, weights, strict=False)
        )

        pd.DataFrame(data, index=row_labels, columns=column_labels).to_string(
            buf=self.out, line_width=self.width
        )


#
# Drawer classes
#


@inheritdoc(match="See superclass.")
class MatrixDrawer(Drawer[Matrix[Any], MatrixStyle]):
    """
    Drawer for matrices of numerical values.

    Supports the following pre-defined styles:

    - ``"matplot"``: `matplotlib` plot of the matrix using a
      :class:`.MatrixMatplotStyle`
    - ``"matplot%"``: `matplotlib` plot of matrix with annotations formatted as
      percentages, using a :class:`.PercentageMatrixMatplotStyle`
    - ``"text"``: text representation of the matrix, using a :class:`.MatrixReportStyle`
    """

    #: see :attr:`.Drawer.style`
    style: MatrixStyle

    def __init__(self, style: MatrixStyle | str | None = None) -> None:
        """
        :param style: the style to be used for drawing (default: ``"matplot"``)
        """
        super().__init__(style=style)

    @classmethod
    def get_style_classes(cls) -> Iterable[type[MatrixStyle]]:
        """See superclass."""
        return [
            MatrixMatplotStyle,
            PercentageMatrixMatplotStyle,
            MatrixReportStyle,
        ]

    @classmethod
    def get_default_style(cls) -> MatrixStyle:
        """See superclass."""
        return MatrixMatplotStyle()

    def get_style_kwargs(self, data: Matrix[Any]) -> dict[str, Any]:
        """See superclass."""
        return dict(
            name_labels=data.name_labels,
            weight_label=data.value_label,
            value_range=_value_range(data.values),
            **super().get_style_kwargs(data=data),
        )

    def _draw(self, data: Matrix[Any]) -> None:
        # draw the matrix
        self.style.draw_matrix(data.values, names=data.names, weights=data.weights)


__tracker.validate()
