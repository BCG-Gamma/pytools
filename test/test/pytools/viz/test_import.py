# Copyright (C) 2019-2026 Boston Consulting Group

# PLC0415 (import-outside-top-level) is disabled for this module: its tests check that
# the modules can be imported, so the imports must happen inside the tests.
# ruff: noqa: PLC0415

"""
Test the pytools.viz module.
"""


def test_imports() -> None:
    from pytools.viz import color, dendrogram, distribution, matrix, util
    from pytools.viz.dendrogram import base as dendrogram_base

    # we need this assertion to prevent an "unused imports" error during linting
    assert all(
        module is not None
        for module in [
            color,
            dendrogram,
            dendrogram_base,
            distribution,
            matrix,
            util,
        ]
    )
