# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for package pytools.viz.matrix.
"""

import matplotlib
import numpy as np

matplotlib.use("Agg")

from pytools.data import Matrix
from pytools.viz.matrix import MatrixDrawer, MatrixMatplotStyle


def test_matrix_matplot_style_without_names() -> None:
    """
    Test drawing a matrix without row and column names, and without axis labels.
    """
    drawer = MatrixDrawer(style=MatrixMatplotStyle())
    drawer.draw(data=Matrix(np.arange(6).reshape((2, 3))), title="Test")
