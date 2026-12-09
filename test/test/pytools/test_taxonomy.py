# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for taxonomies: validation of category names and navigation of the tree.
"""

from collections.abc import Iterable
from typing import Self

import pytest

from pytools.data.taxonomy import Category, Taxonomy


class TestCategory(Category):
    """
    Minimal concrete category that is identified by its name.
    """

    # not a test class, despite its name: keep pytest from trying to collect it
    __test__ = False

    #: The name of the category.
    _name: str

    def __init__(
        self, name: str, *, children: Self | Iterable[Self] | None = None
    ) -> None:
        """
        :param name: the name of the category
        :param children: the subcategories of this category
        """  # noqa: D205
        super().__init__(children=children)
        self._name = name

    @property
    def name(self) -> str:
        """
        The name of this category.
        """
        return self._name


def test_double_categories() -> None:
    """
    Raise an error if a taxonomy is created with duplicate category names.
    """
    categories = TestCategory(
        name="root",
        children=[
            TestCategory(name="duplicated"),
            TestCategory(name="duplicated"),
            TestCategory(name="duplicated2"),
            TestCategory(name="duplicated2"),
        ],
    )

    with pytest.raises(
        ValueError,
        match=r"^Duplicate category names: duplicated, duplicated2$",
    ):
        Taxonomy(root=categories)


def test_lookup() -> None:
    """
    Test that categories are looked up by name, and paths run from the root.

    The paths to the root and to its children cover the empty and the non-empty case.
    """
    child1 = TestCategory(name="child1")
    child2 = TestCategory(name="child2")
    root = TestCategory(name="root", children=[child1, child2])
    taxonomy = Taxonomy(root=root)
    assert taxonomy["root"] == root
    assert taxonomy["child1"] == child1
    assert taxonomy["child2"] == child2
    assert taxonomy.get_path_to(root) == (root,)
    assert taxonomy.get_path_to(child1) == (root, child1)
    assert taxonomy.get_path_to(child2) == (root, child2)


def test_is_descendant() -> None:
    """
    Test that the descendant relation is strict and directional.

    A parent has its children as descendants, but not the other way around, and a
    category is not its own descendant.
    """
    child1 = TestCategory(name="child1")
    child2 = TestCategory(name="child2")
    root = TestCategory(name="root", children=[child1, child2])
    taxonomy = Taxonomy(root=root)
    assert taxonomy.is_descendant(parent=taxonomy["root"], child=taxonomy["child1"])
    assert taxonomy.is_descendant(parent=taxonomy["root"], child=taxonomy["child2"])
    assert not taxonomy.is_descendant(parent=taxonomy["child1"], child=taxonomy["root"])
    assert not taxonomy.is_descendant(
        parent=taxonomy["child1"], child=taxonomy["child1"]
    )
