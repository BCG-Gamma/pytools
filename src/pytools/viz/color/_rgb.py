# Copyright (C) 2019-2026 Boston Consulting Group

"""
Core implementation of :mod:`pytools.viz.color`.
"""

from __future__ import annotations

import logging
from typing import Any, Self, TypeAlias, cast, overload

from matplotlib.colors import to_rgb

from pytools.api import AllTracker

log = logging.getLogger(__name__)


#
# Constants
#

ALPHA_DEFAULT = 1.0

#: the number of channels of an RGB color
_RGB_CHANNELS = 3

#: the number of channels of an RGBA color
_RGBA_CHANNELS = 4


#
# Exported names
#

__all__ = [
    "RgbColor",
    "RgbaColor",
]


#
# Type aliases
#
TupleRgb: TypeAlias = tuple[float, float, float]

#
# Ensure all symbols introduced below are included in __all__
#

__tracker = AllTracker(globals())


#
# Classes
#


class _RgbBase(tuple):  # type: ignore[type-arg]
    __slots__ = ()

    @property
    def r(self: tuple[float, ...]) -> float:
        """
        The luminosity value for the *red* channel.
        """
        return self[0]

    @property
    def g(self: tuple[float, ...]) -> float:
        """
        The luminosity value for the *green* channel.
        """
        return self[1]

    @property
    def b(self: tuple[float, ...]) -> float:
        """
        The luminosity value for the *blue* channel.
        """
        return self[2]

    @classmethod
    def _check_arg_count(
        cls, args: tuple[Any, ...], kwargs: dict[str, Any], max_allowed: int
    ) -> None:
        if len(args) + len(kwargs) > max_allowed:
            args_list = ", ".join(
                (
                    *map(repr, args),
                    *(f"{name}={value!r}" for name, value in kwargs.items()),
                )
            )
            msg = (
                f"{cls.__name__} expects at most {max_allowed} arguments but got: "
                f"{args_list}"
            )
            raise ValueError(msg)

    @property
    def hex(self) -> str:
        """
        The hexadecimal representation of this color.
        """
        # convert floats to bytes in the range 0-255
        return "#" + "".join(f"{round(c * 255):02x}" for c in self)


class RgbColor(_RgbBase):
    """
    RGB color type for use in color schemas and colored drawing styles.
    """

    @overload
    def __new__(cls, r: float, g: float, b: float) -> RgbColor:
        pass

    @overload
    def __new__(cls, c: str) -> RgbColor:
        pass

    def __new__(cls, *args: Any, **kwargs: Any) -> Self:
        """
        :param r: the luminosity value for the *red* channel
        :param g: the luminosity value for the *green* channel
        :param b: the luminosity value for the *blue* channel
        :param c: a named color (see
            `matplotlib.colors <https://matplotlib.org/stable/api/colors_api.html>`__)
        """  # noqa: D205
        cls._check_arg_count(args, kwargs, 3)

        rgb, alpha = _to_rgba(*args, **kwargs)

        if alpha is not None:
            msg = "alpha channel is not supported by RgbColor, use RgbaColor instead"
            raise ValueError(msg)

        return cast("_RgbBase", super()).__new__(cls, rgb)


class RgbaColor(_RgbBase):
    """
    RGB + Alpha color type for use in color schemas and colored drawing styles.
    """

    @overload
    def __new__(
        cls, r: float, g: float, b: float, alpha: float | None = None
    ) -> RgbaColor:
        pass

    @overload
    def __new__(cls, c: str, alpha: float | None = None) -> RgbaColor:
        pass

    def __new__(cls, *args: Any, **kwargs: Any) -> Self:
        """
        :param r: the luminosity value for the *red* channel
        :param g: the luminosity value for the *green* channel
        :param b: the luminosity value for the *blue* channel
        :param alpha: the opacity value for the *alpha* channel
        :param c: a named color (see
            `matplotlib.colors <https://matplotlib.org/stable/api/colors_api.html>`__)
        """  # noqa: D205
        cls._check_arg_count(args, kwargs, 4)

        rgb, alpha = _to_rgba(*args, **kwargs)

        return cast("_RgbBase", super()).__new__(
            cls,
            (*rgb, ALPHA_DEFAULT if alpha is None else alpha),
        )

    @property
    def alpha(self: tuple[float, ...]) -> float:
        """
        The opacity value for the *alpha* channel.
        """
        return self[3]


@overload
def _to_rgba(
    r: float, g: float, b: float, alpha: float | None = None
) -> tuple[TupleRgb, float | None]:
    pass


@overload
def _to_rgba(c: str, alpha: float | None = None) -> tuple[TupleRgb, float | None]:
    pass


def _to_rgba(
    *args: Any,
    r: float | None = None,
    g: float | None = None,
    b: float | None = None,
    alpha: float | None = None,
    c: str | None = None,
) -> tuple[TupleRgb, float | None]:
    _validate_color_arguments(args, r=r, g=g, b=b, c=c)

    # handle the named color case

    c, alpha = _named_color_from_args(args, c=c, alpha=alpha)

    if not (alpha is None or isinstance(alpha, (float, int))):
        msg = f"alpha must be numeric but is: {alpha!r}"
        raise ValueError(msg)

    if isinstance(c, str):
        return to_rgb(c), alpha
    if c is not None:
        msg = f"single color argument must be a string but is: {c!r}"
        raise ValueError(msg)

    # handle the color channels case

    rgb: TupleRgb

    if r is not None and g is not None and b is not None:
        rgb = (r, g, b)
    else:
        rgb, alpha = _channels_from_args(args, alpha=alpha)

    if not all(isinstance(x, (float, int)) and 0.0 <= x <= 1.0 for x in rgb):
        msg = f"invalid RGB values: {rgb}"
        raise ValueError(msg)

    if not (alpha is None or 0.0 <= alpha <= 1.0):
        msg = f"invalid alpha value: {alpha}"
        raise ValueError(msg)

    return rgb, alpha


def _validate_color_arguments(
    args: tuple[Any, ...],
    *,
    r: float | None,
    g: float | None,
    b: float | None,
    c: str | None,
) -> None:
    # verify that the arguments use exactly one way of specifying a color
    n_rgb_kwargs = (r is not None) + (g is not None) + (b is not None)
    if n_rgb_kwargs in (1, 2):
        msg = "incomplete RGB keyword arguments: need to provide r, g, and b"
        raise ValueError(msg)

    has_rgb_kwargs = n_rgb_kwargs > 0
    has_c = c is not None

    if args and (has_rgb_kwargs or has_c):
        msg = "mixed use of positional and keyword arguments for color arguments"
        raise ValueError(msg)
    if has_rgb_kwargs and has_c:
        msg = "mixed use of named color and color channels"
        raise ValueError(msg)


def _named_color_from_args(
    args: tuple[Any, ...], *, c: str | None, alpha: float | None
) -> tuple[Any, float | None]:
    # get the named color and alpha value from positional arguments, if they have the
    # form (name,) or (name, alpha); otherwise, return the arguments unchanged
    if args and isinstance(args[0], str):
        if len(args) == 1:
            return args[0], alpha
        # the (name, alpha) form has two positional arguments
        if len(args) == 2 and alpha is None:  # noqa: PLR2004
            return args
    return c, alpha


def _channels_from_args(
    args: tuple[Any, ...], *, alpha: float | None
) -> tuple[TupleRgb, float | None]:
    # get the color channels, and the alpha value, from positional arguments
    if not all(isinstance(x, (float, int)) for x in args):
        msg = f"all color arguments must be numeric, but are: {args}"
        raise ValueError(msg)

    if len(args) == _RGB_CHANNELS:
        return cast("TupleRgb", args), alpha

    if len(args) == _RGBA_CHANNELS:
        if alpha is not None:
            msg = f"need 3 RGB values but got {args}"
            raise ValueError(msg)
        return cast("TupleRgb", args[:_RGB_CHANNELS]), args[_RGB_CHANNELS]

    msg = f"need 3 RGB values or 4 RGBA values but got: {args}"
    raise ValueError(msg)


# check consistency of __all__

__tracker.validate()


#
# helper methods
#
