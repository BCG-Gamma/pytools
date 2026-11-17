# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for package pytools.viz.dendrogram.
"""

import logging
from io import StringIO

import numpy as np
import numpy.typing as npt
import pytest
import scipy.cluster.hierarchy as hc

from pytools.data import LinkageTree
from pytools.viz.dendrogram import (
    DendrogramDrawer,
    DendrogramMatplotStyle,
    DendrogramReportStyle,
)

log = logging.getLogger(__name__)


@pytest.fixture
def linkage_matrix() -> npt.NDArray[np.int_]:
    """Create a linkage matrix."""
    x = np.array([[i] for i in [2, 8, 0, 4, 1, 9, 9, 0]])
    linkage: npt.NDArray[np.int_] = hc.linkage(x)
    return linkage


@pytest.fixture
def linkage_tree(linkage_matrix: npt.NDArray[np.float64]) -> LinkageTree:
    """Create a linkage tree for drawing tests."""
    return LinkageTree(
        scipy_linkage_matrix=linkage_matrix,
        leaf_names=list("ABCDEFGH"),
        leaf_weights=[(w + 1) / 36 for w in range(8)],
    )


def test_dendrogram_drawer_text(linkage_matrix: npt.NDArray[np.float64]) -> None:
    """
    Test the text rendering of a dendrogram against its expected output.

    The rendering is deterministic, so the complete report is compared to a golden
    string. The tree is sorted by weight, which also tests the leaf order. A maximum
    distance below the height of the tree is rejected. Two renderings follow, with the
    default scale and with a larger maximum distance, which must stretch the layout and
    add an empty margin.
    """
    leaf_names = list("ABCDEFGH")
    leaf_weights = [(w + 1) / 36 for w in range(8)]

    with pytest.raises(
        ValueError, match=r"arg max_distance=1 must be equal to or greater than"
    ) as value_error:
        LinkageTree(
            scipy_linkage_matrix=linkage_matrix,
            leaf_names=leaf_names,
            leaf_weights=leaf_weights,
            max_distance=1,
        )
    assert value_error.value.args == (
        (
            "arg max_distance=1 must be equal to or greater than the maximum distance "
            "(= 4.0) in the linkage tree"
        ),
    )

    linkage_tree = LinkageTree(
        scipy_linkage_matrix=linkage_matrix,
        leaf_names=leaf_names,
        leaf_weights=[(w + 1) / 36 for w in range(8)],
        distance_label="distance",
        leaf_label="label",
        weight_label="weight",
    )

    with StringIO() as out:
        dd = DendrogramDrawer(style=DendrogramReportStyle(out=out))
        dd.draw(data=linkage_tree.sort_by_weight(), title="Test")
        report_str = str(out.getvalue())
        log.debug("\n%s", report_str)

        print(report_str)
    report_str_expected = (
        r"""
===================================== Test =====================================

G 19% \_________________
F 17% /                 \------------------------------------------------------\
B  6% ------------------/                                                      |
H 22% \_________________                                                       |
C  8% /                 \_________________                                     |
E 14% ------------------/                 \------------------------------------/
A  3% ------------------/                 |
D 11% ------------------------------------/

"""
    )[1:]
    assert report_str == report_str_expected

    linkage_tree = LinkageTree(
        scipy_linkage_matrix=linkage_matrix,
        leaf_names=leaf_names,
        leaf_weights=[(w + 1) / 36 for w in range(8)],
        max_distance=5.0,
        distance_label="distance",
        leaf_label="label",
        weight_label="weight",
    )

    with StringIO() as out:
        dd = DendrogramDrawer(style=DendrogramReportStyle(out=out))
        dd.draw(data=linkage_tree.sort_by_weight(), title="Test")
        report_str = str(out.getvalue())
        log.debug("\n%s", report_str)

        print(report_str)
    report_str_expected = (
        r"""
===================================== Test =====================================

G 19% \_____________
F 17% /             \--------------------------------------------\
B  6% --------------/                                            |
H 22% \_____________                                             |_____________
C  8% /             \______________                              |
E 14% --------------/              \-----------------------------/
A  3% --------------/              |
D 11% -----------------------------/

"""
    )[1:]
    assert report_str == report_str_expected


def test_dendrogram_style_arguments() -> None:
    """
    Test that the dendrogram styles reject missing drawing arguments.
    """
    with pytest.raises(ValueError, match=r"keyword arguments must not be None"):
        DendrogramMatplotStyle().start_drawing(title="Test")

    with pytest.raises(ValueError, match=r"keyword arguments must not be None"):
        DendrogramReportStyle().start_drawing(title="Test")


def test_dendrogram_report_style_lifecycle() -> None:
    """
    Test that the text dendrogram style must be started before drawing.
    """
    style = DendrogramReportStyle(out=StringIO())

    with pytest.raises(RuntimeError, match=r"start_drawing\(\) has not been called"):
        style.draw_leaf_labels(names=["A"], weights=[1.0])

    with pytest.raises(RuntimeError, match=r"start_drawing\(\) has not been called"):
        style.draw_link_leg(
            bottom=0.0,
            top=1.0,
            leaf=0,
            weight=1.0,
            weight_cumulative=1.0,
            tree_height=1.0,
        )

    with pytest.raises(RuntimeError, match=r"start_drawing\(\) has not been called"):
        style.finalize_drawing()

    # draw_leaf_labels() must be called before finalize_drawing()
    style.start_drawing(
        title="Test",
        leaf_label="label",
        distance_label="distance",
        weight_label="weight",
        max_distance=1.0,
        leaf_names=["A"],
    )
    with pytest.raises(RuntimeError, match=r"draw_leaf_labels\(\) has not been called"):
        style.finalize_drawing()
