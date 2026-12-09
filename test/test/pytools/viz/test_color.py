# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for the color classes.
"""

import pytest

from pytools.viz.color import RgbColor, RgbaColor


def test_rgb() -> None:
    """
    Test the flexible constructor of RGB colors.

    A color can be given by name, by positional channels, or by keyword channels, and
    all equivalent forms must produce the same tuple. Every way to misuse the arguments
    (an alpha channel, the wrong number of channels, mixing positional and keyword
    arguments, incomplete keyword channels, values out of range) must raise an error
    with a specific message, rather than guess what was meant.
    """
    red = (1.0, 0.0, 0.0)

    assert RgbColor("red") == red
    assert RgbColor(c="red") == red
    assert RgbColor(1, 0, 0) == red
    assert RgbColor(r=1, g=0, b=0) == red

    with pytest.raises(
        ValueError,
        match="alpha channel is not supported by RgbColor, use RgbaColor instead",
    ):
        RgbColor("red", 1)  # type: ignore[call-overload]
    with pytest.raises(
        ValueError, match=r"need 3 RGB values or 4 RGBA values but got: \(1, 1\)"
    ):
        RgbColor(1, 1)  # type: ignore[call-overload]
    with pytest.raises(
        ValueError, match="RgbColor expects at most 3 arguments but got: 1, 0, 2, 4"
    ):
        # noinspection PyArgumentList
        RgbColor(1, 0, 2, 4)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError,
        match="mixed use of positional and keyword arguments for color arguments",
    ):
        # noinspection PyArgumentList
        RgbColor("red", c=1)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError,
        match="RgbColor expects at most 3 arguments but got: r=1, g=1, b=1, c=0",
    ):
        # noinspection PyArgumentList
        RgbColor(r=1, g=1, b=1, c=0)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError, match=r"need 3 RGB values or 4 RGBA values but got: \(1,\)"
    ):
        # noinspection PyTypeChecker
        RgbColor(1)  # type: ignore[call-overload]

    with pytest.raises(ValueError, match="invalid RGB values"):
        RgbColor(1, 0, 2)

    with pytest.raises(
        ValueError,
        match="incomplete RGB keyword arguments: need to provide r, g, and b",
    ):
        # noinspection PyArgumentList
        RgbColor(r=1, g=0)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError,
        match="incomplete RGB keyword arguments: need to provide r, g, and b",
    ):
        # noinspection PyArgumentList
        RgbColor(r=1, c=0)  # type: ignore[call-overload]


def test_rgba() -> None:
    """
    Test the flexible constructor of RGBA colors.

    As for :func:`test_rgb`, all equivalent ways of giving a color must produce the same
    tuple, and misuse must raise an error with a specific message. In addition, alpha
    defaults to opaque, can be given positionally or by keyword, and is validated.
    """
    red = (1.0, 0.0, 0.0, 1.0)

    assert RgbaColor("red") == red
    assert RgbaColor(c="red") == red
    assert RgbaColor(1, 0, 0) == red
    assert RgbaColor(r=1, g=0, b=0) == red

    red_alpha = (1.0, 0.0, 0.0, 0.5)

    assert RgbaColor("red", 0.5) == red_alpha
    assert RgbaColor("red", alpha=0.5) == red_alpha
    assert RgbaColor(c="red", alpha=0.5) == red_alpha
    assert RgbaColor(1, 0, 0, 0.5) == red_alpha
    assert RgbaColor(1, 0, 0, alpha=0.5) == red_alpha
    assert RgbaColor(r=1, g=0, b=0, alpha=0.5) == red_alpha

    with pytest.raises(
        ValueError, match="RgbaColor expects at most 4 arguments but got: 1, 1, 1, 1, 1"
    ):
        # noinspection PyArgumentList
        RgbaColor(1, 1, 1, 1, 1)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError,
        match="RgbaColor expects at most 4 arguments but got: 1, 1, 1, 1, alpha=1",
    ):
        # noinspection PyArgumentList
        RgbaColor(1, 1, 1, 1, alpha=1)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError,
        match=(
            "RgbaColor expects at most 4 arguments but got: r=1, b=1, g=1, c=1, alpha=1"
        ),
    ):
        # noinspection PyArgumentList
        RgbaColor(r=1, b=1, g=1, c=1, alpha=1)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError,
        match=r"all color arguments must be numeric, but are: \('red', 1, 1\)",
    ):
        # noinspection PyArgumentList
        RgbaColor("red", 1, 1)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError,
        match="mixed use of positional and keyword arguments for color arguments",
    ):
        # noinspection PyArgumentList
        RgbaColor("red", c=1, alpha=0)  # type: ignore[call-overload]

    with pytest.raises(ValueError, match="mixed use of named color and color channels"):
        # noinspection PyArgumentList
        RgbaColor(r=1, g=1, b=1, c=0)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError, match=r"need 3 RGB values or 4 RGBA values but got: \(1,\)"
    ):
        # noinspection PyTypeChecker
        RgbaColor(1)  # type: ignore[call-overload]
    with pytest.raises(
        ValueError, match=r"need 3 RGB values or 4 RGBA values but got: \(1, 1\)"
    ):
        # noinspection PyTypeChecker
        RgbaColor(1, 1)  # type: ignore[call-overload]
    with pytest.raises(
        ValueError, match=r"need 3 RGB values or 4 RGBA values but got: \(1,\)"
    ):
        # noinspection PyTypeChecker
        RgbaColor(1, alpha=0)  # type: ignore[call-overload]

    with pytest.raises(ValueError, match=r"invalid RGB values: \(1, 0, 2\)"):
        RgbaColor(1, 0, 2)
    with pytest.raises(ValueError, match="invalid alpha value: 2"):
        RgbaColor(1, 0, 1, alpha=2)

    with pytest.raises(
        ValueError,
        match="incomplete RGB keyword arguments: need to provide r, g, and b",
    ):
        # noinspection PyArgumentList
        RgbaColor(r=1, g=0, alpha=1)  # type: ignore[call-overload]
