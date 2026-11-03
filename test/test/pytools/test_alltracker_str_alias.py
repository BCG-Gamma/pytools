# Copyright (C) 2019-2026 Boston Consulting Group

"""
Test that the AllTracker evaluates type aliases defined as strings.
"""

import importlib
from collections.abc import Sequence
from typing import get_type_hints

import pytest


@pytest.mark.parametrize(
    argnames="module_name",
    argvalues=["alias_future", "alias_plain", "alias_exported"],
)
def test_string_alias(module_name: str) -> None:
    """
    Test that the AllTracker evaluates type aliases that are defined as strings.

    One fixture module per way of writing the alias: with postponed evaluation of
    annotations (``from __future__ import annotations``), with quoted annotations but
    without it, and with the alias exported by the module. Each takes a different path
    through the type hint resolution, so all three must produce the same result. The
    test checks both the alias itself and the resolved hints of a class whose annotation
    refers to it, since the alias is only useful if hints that use it resolve.
    """
    module = importlib.import_module(f"test.pytools.{module_name}")

    assert module.StrAlias == int | str
    assert get_type_hints(module.Holder)["x"] == (
        int | str | Sequence[int | str] | None
    )
