# Copyright (C) 2019-2026 Boston Consulting Group

"""
Matplot styles for the GAMMA visualization library.
"""

import logging
from abc import ABCMeta
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING, Any, Final, cast, overload

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import numpy.typing as npt
from matplotlib.axes import Axes
from matplotlib.backend_bases import FigureCanvasBase, RendererBase
from matplotlib.colorbar import ColorbarBase, make_axes
from matplotlib.colors import Normalize
from matplotlib.font_manager import fontManager
from matplotlib.ticker import Formatter
from packaging.version import Version

from ._viz import ColoredStyle
from .color import MatplotColorScheme, RgbaColor
from pytools.api import AllTracker, as_list, inheritdoc

if TYPE_CHECKING:
    from matplotlib.legend import Legend

log = logging.getLogger(__name__)

#
# Exported names
#

__all__ = [
    "ColorbarMatplotStyle",
    "MatplotStyle",
]


__matplotlib_version__ = Version(mpl.__version__)
__matplotlib_3_6__ = Version("3.6")

#
# Ensure all symbols introduced below are included in __all__
#

__tracker = AllTracker(globals())


#
# Classes
#


@inheritdoc(match="See superclass.")
class MatplotStyle(ColoredStyle[MatplotColorScheme], metaclass=ABCMeta):
    """
    Base class of drawing styles using `matplotlib`.
    """

    _TEXT_PADDING_RATIO = 0.1
    _DEFAULT_FONT_FAMILY = "font.monospace"
    # noinspection SpellCheckingInspection
    _DEFAULT_FONT: Final = [
        ".SF NS Mono",
        "Lucida Console",
        "Lucida Sans Typewriter",
        "Menlo",
        "Monaco",
        "Bitstream Vera Sans Mono",
        "Andale Mono",
        "monospace",
    ]

    def __init__(
        self,
        *,
        ax: Axes | None = None,
        colors: MatplotColorScheme | None = None,
        font_family: str | Iterable[str] | None = None,
    ) -> None:
        """
        :param ax: optional axes object to draw on; create a new figure if not specified
        %%COLORS%%
        :param font_family: name of one or more fonts to use for all text, in descending
            order of preference; defaults to a monospaced font if undefined, or if none
            of the given fonts is available
        """  # noqa: D205
        super().__init__(colors=colors)
        self._ax = ax

        default_font_family: list[str] = (
            MatplotStyle._DEFAULT_FONT + mpl.rcParams[MatplotStyle._DEFAULT_FONT_FAMILY]
        )

        if font_family is not None:
            font_family = (
                as_list(font_family, element_type=str, arg_name="font")
                + default_font_family
            )
        else:
            font_family = default_font_family

        # filter out fonts that are not available
        existing_fonts = {f.name for f in fontManager.ttflist}

        self._font_family = [f for f in font_family if f in existing_fonts]
        self._font_family_original = None

    __init__.__doc__ = cast("str", __init__.__doc__).replace(
        "%%COLORS%%", cast("str", ColoredStyle.__init__.__doc__)
    )

    @classmethod
    def get_default_style_name(cls) -> str:
        """See superclass."""
        return "matplot"

    @property
    def ax(self) -> Axes:
        """
        The matplotlib :class:`~matplotlib.axes.Axes` object on which to draw.
        """
        ax = self._ax
        if ax is None:
            self._ax = ax = plt.gca()
        return ax

    def get_renderer(self) -> RendererBase:
        """
        Get the renderer used by this style's :class:`~matplotlib.axes.Axes` object.

        See :attr:`.ax`.

        :return: the renderer
        """
        renderer: RendererBase | None
        if __matplotlib_version__ < __matplotlib_3_6__:
            renderer = self.ax.get_renderer_cache()
        else:
            renderer = self.ax.figure.canvas.get_renderer()

        if renderer is not None:
            return renderer

        canvas: FigureCanvasBase = self.ax.figure.canvas
        try:
            # noinspection PyUnresolvedReferences
            canvas_get_renderer: Callable[[], RendererBase] = canvas.get_renderer
        except AttributeError:
            msg = (
                "get_renderer() is not supported "
                f"for canvas type {type(canvas).__name__}"
            )
            raise TypeError(msg) from None
        return canvas_get_renderer()

    def start_drawing(self, *, title: str, **kwargs: Any) -> None:
        """
        Set the title of the matplot chart to the given title.

        Also sets the foreground and background color according to the color scheme.

        :param title: the chart title
        :param kwargs: additional drawer-specific arguments
        """
        super().start_drawing(title=title, **kwargs)

        if self._font_family:
            self._font_family_original = mpl.rcParams["font.family"]
            mpl.rcParams["font.family"] = self._font_family

        ax = self.ax

        # set title plus title color
        ax.set_title(label=title, color=self.colors.foreground)

        # color the axes
        self.apply_color_scheme(ax)

        bg_color = self.colors.background

        # set the figure background color
        try:
            # does the axes' background color conflict with the figure background color?
            # SLF001: the background color is stored as a private attribute on the
            # matplotlib figure, which has no other way of holding it
            if ax.figure.__pytools_viz_background != bg_color:  # noqa: SLF001
                log.warning(
                    "subplots have conflicting color schemes; setting background color "
                    'according to color scheme %r of chart "%s"',
                    self.colors,
                    title,
                )
        except AttributeError:
            pass

        ax.figure.set_facecolor(bg_color)
        ax.figure.__pytools_viz_background = bg_color  # noqa: SLF001

    def finalize_drawing(self, **kwargs: Any) -> None:
        """See superclass."""
        try:
            # set legend color
            legend: Legend = self.ax.get_legend()

            if legend:
                patch = legend.legendPatch
                fg_color = self.colors.foreground

                patch.set_facecolor(self.colors.background)
                patch.set_alpha(0.5)
                patch.set_edgecolor(fg_color)

                for text in legend.get_texts():
                    text.set_color(fg_color)

            if self._font_family_original:
                mpl.rcParams["font.family"] = self._font_family_original

        finally:
            super().finalize_drawing(**kwargs)

    def apply_color_scheme(self, ax: Axes) -> None:
        """
        Apply this style's color scheme to the given :class:`~matplotlib.axes.Axes`.

        Style implementations can use this to apply the color scheme to sub-axes.
        Does not need to be applied to main axes, as this is already done in method
        :meth:`.start_drawing`.

        :param ax: the axes to apply the color scheme to
        """
        fg_color = self.colors.foreground
        bg_color = self.colors.background

        # set face color
        ax.set_facecolor(bg_color)

        # set figure face color
        ax.patch.set_facecolor(bg_color)

        # set tick and tick label color
        ax.tick_params(color=fg_color, labelcolor=fg_color)

        # set the outline color
        for spine in ax.spines.values():
            spine.set_edgecolor(fg_color)


class ColorbarMatplotStyle(MatplotStyle, metaclass=ABCMeta):
    """
    `matplotlib` style with added support for a color bar.

    The plot uses a color map to indicate a scalar value,
    and the color bar provides a legend for the color gradient.

    The color map is provided by the :class:`.MatplotColorScheme` associated with the
    style.
    """

    #: The colorbar associated with this style;
    #: set when :meth:`.ColorbarMatplotStyle.start_drawing` is called.
    colorbar: ColorbarBase | None = None

    def __init__(
        self,
        *,
        ax: Axes | None = None,
        colors: MatplotColorScheme | None = None,
        font_family: str | Iterable[str] | None = None,
        colormap_normalize: Normalize = None,
        colorbar_major_formatter: Formatter | None = None,
        colorbar_minor_formatter: Formatter | None = None,
    ) -> None:
        """
        :param colormap_normalize: the :class:`~matplotlib.colors.Normalize` object
            that maps values to color indices; unless otherwise specified, use a plain
            :class:`~matplotlib.colors.Normalize` object with linear autoscaling
        :param colorbar_major_formatter: major tick formatter for the color bar
            (optional)
        :param colorbar_minor_formatter: minor tick formatter for the color bar
            (optional; requires that also a major formatter is specified)
        """  # noqa: D205
        super().__init__(ax=ax, colors=colors, font_family=font_family)

        self.colormap_normalize = (
            Normalize() if colormap_normalize is None else colormap_normalize
        )
        if colorbar_minor_formatter is not None and colorbar_major_formatter is None:
            msg = (
                "arg colorbar_minor_formatter passed without passing "
                "arg colorbar_major_formatter"
            )
            raise ValueError(msg)
        self.colorbar_major_formatter = colorbar_major_formatter
        self.colorbar_minor_formatter = colorbar_minor_formatter

        self.colorbar = None

    __init__.__doc__ = cast("str", MatplotStyle.__init__.__doc__) + cast(
        "str", __init__.__doc__
    )

    @overload
    def color_for_value(self, z: float) -> RgbaColor: ...

    @overload
    def color_for_value(
        self, z: npt.NDArray[np.float64]
    ) -> npt.NDArray[np.float64]: ...

    def color_for_value(
        self, z: float | npt.NDArray[np.float64]
    ) -> RgbaColor | npt.NDArray[np.float64]:
        """
        Get the color(s) associated with the given value(s).

        The colors are based on the color map and normalization defined for this style.

        :param z: the scalar to be color-encoded
        :return: the resulting color for a single value as an RGBA tuple,
            or an array of shape `(n, 4)` if called with `n` values
        """
        colors = self.colors.colormap(self.colormap_normalize(z))
        if isinstance(colors, np.ndarray):
            return colors
        return RgbaColor(*colors)

    def start_drawing(
        self,
        *,
        title: str,
        colorbar_label: str | None = None,
        **kwargs: Any,
    ) -> None:
        """
        Add the color bar to the chart.

        :param title: the chart title
        :param colorbar_label: the label for the color bar
        :param kwargs: additional arguments, to be passed on to the superclass
        """
        super().start_drawing(title=title, **kwargs)

        fg_color = self.colors.foreground

        cax, _ = make_axes(self.ax)
        self.colorbar = cb = ColorbarBase(
            cax,
            cmap=self.colors.colormap,
            norm=self.colormap_normalize,
            orientation="vertical",
        )

        if self.colorbar_major_formatter is not None:
            cax.yaxis.set_major_formatter(self.colorbar_major_formatter)

        if self.colorbar_minor_formatter is not None:
            cax.yaxis.set_minor_formatter(self.colorbar_minor_formatter)
            cb.minorticks_on()
        else:
            cb.minorticks_off()

        # set the colorbar tick color
        cb.ax.yaxis.set_tick_params(colors=fg_color)

        # set the colorbar edge color
        cb.outline.set_edgecolor(fg_color)

        # set the colorbar label
        cb.set_label(colorbar_label or "", color=fg_color)


__tracker.validate()
