# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for package pytools.viz.distribution.
"""

import pytest

from pytools.viz.distribution.base import XYSeries


def test_xy_series_validation() -> None:
    """
    Test that the x and y coordinates of a series must have the same length.
    """
    series = XYSeries(x=[1.0, 2.0], y=[3.0, 4.0])
    assert series.x == [1.0, 2.0]
    assert series.y == [3.0, 4.0]

    with pytest.raises(
        ValueError,
        match=r"args x and y must have the same length, but have lengths 1 and 2",
    ):
        XYSeries(x=[1.0], y=[3.0, 4.0])
