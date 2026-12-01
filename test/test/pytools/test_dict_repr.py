# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for dictionary representations of objects.
"""

import json
import logging
from collections.abc import Iterable, Mapping
from typing import Self

import pytest

from pytools.data.taxonomy import Category
from pytools.repr import HasDictRepr

log = logging.getLogger(__name__)


class A(HasDictRepr):
    """
    A persona.
    """

    def __init__(self, x: str) -> None:
        """
        :param x: a string that is stored as the only parameter of the object
        """
        self.x = x

    # compared by value, so not hashable
    __hash__ = None  # type: ignore[assignment]

    def __eq__(self, other: object) -> bool:
        """
        Compare by value.

        This lets tests check that an object restored from its dictionary representation
        equals the original, without relying on object identity.
        """
        return isinstance(other, A) and self.x == other.x


class B(HasDictRepr):
    """
    A challenge generated from the perspective of a persona.
    """

    def __init__(self, y: str, *, a: A) -> None:
        """
        :param y: a string parameter
        :param a: a nested object that has a dictionary representation
        """  # noqa: D205
        self.y = y
        self.a = a

    # compared by value, so not hashable
    __hash__ = None  # type: ignore[assignment]

    def __eq__(self, other: object) -> bool:
        """
        Compare by value, including the nested object.

        This lets tests check that an object restored from its dictionary representation
        equals the original, including the objects nested in it.
        """
        return isinstance(other, B) and self.y == other.y and self.a == other.a


class C(HasDictRepr):
    """
    A class with a mapping parameter.
    """

    def __init__(self, data: Mapping[str, object]) -> None:
        """
        :param data: a mapping with string keys, converted by the dictionary
            representation
        """  # noqa: D205
        self.data = data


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


def test_invalid_dict_repr() -> None:
    """
    Test that invalid or missing keys in a dict representation raise a ValueError.
    """
    # missing key
    with pytest.raises(ValueError, match="Expected keys 'cls' and 'params'"):
        HasDictRepr.from_dict({"cls": "unknown_module.UnknownClass"})
    with pytest.raises(ValueError, match="Expected keys 'cls' and 'params'"):
        HasDictRepr.from_dict({"params": "value"})

    # invalid key
    with pytest.raises(ValueError, match="Unexpected keys"):
        HasDictRepr.from_dict({"invalid": "value"})

    def from_dict_with_x(x: object) -> HasDictRepr:
        # the class must be fully qualified and a subclass of HasDictRepr, so that
        # the parameters get processed
        return HasDictRepr.from_dict(
            {"cls": f"{__name__}.{A.__qualname__}", "params": {"x": x}}
        )

    # invalid nested dict
    with pytest.raises(ValueError, match="Expected key 'dict'"):
        from_dict_with_x({"a": 1})

    with pytest.raises(ValueError, match="Unexpected keys"):
        from_dict_with_x({"a": 1, "b": 2})

    with pytest.raises(ValueError, match="Invalid object representation"):
        from_dict_with_x({"a": 1, "b": 2, "c": 3})

    with pytest.raises(ValueError, match="Invalid object representation"):
        from_dict_with_x(object())


def test_invalid_source_object() -> None:
    """
    Test that converting objects without a dict representation raises a ValueError.
    """

    class NoDictRepr:
        pass

    class WithDictRepr(HasDictRepr):
        def __init__(self, no_dict_repr: NoDictRepr) -> None:
            self.no_dict_repr = no_dict_repr

    with pytest.raises(TypeError, match="does not implement HasDictRepr"):
        WithDictRepr(NoDictRepr()).to_dict()


def test_mapping_params() -> None:
    """
    Test that mappings with string keys survive a round trip through JSON.
    """
    c = C({"a": 1, "b": [1, 2.5, None, True], "c": {"d": "e"}})

    dict_repr = c.to_dict()
    assert dict_repr["params"] == {
        "data": {"dict": {"a": 1, "b": [1, 2.5, None, True], "c": {"dict": {"d": "e"}}}}
    }

    c_restored = HasDictRepr.from_dict(json.loads(json.dumps(dict_repr)))
    assert isinstance(c_restored, C)
    assert c_restored.data == c.data


@pytest.mark.parametrize(
    argnames="invalid_key", argvalues=[1, 1.5, True, None, b"k", (1, 2), frozenset([1])]
)
def test_invalid_mapping_keys(invalid_key: object) -> None:
    """
    Test that mapping keys that are not strings are rejected.

    Source objects with such keys raise a TypeError, malformed dict representations a
    ValueError.
    """
    with pytest.raises(TypeError, match="Mapping keys must be strings"):
        C({invalid_key: 1}).to_dict()  # type: ignore[dict-item]

    with pytest.raises(ValueError, match="Mapping keys must be strings"):
        HasDictRepr.from_dict(
            {
                "cls": f"{__name__}.{C.__qualname__}",
                "params": {"data": {"dict": {invalid_key: 1}}},
            }
        )


@pytest.mark.parametrize(
    argnames="invalid_value", argvalues=[b"bytes", bytearray(b"bytes")]
)
def test_invalid_bytes(invalid_value: object) -> None:
    """
    Test that bytes-like objects are rejected.

    Source objects raise a TypeError, malformed dict representations a ValueError.

    They must not be passed through, or converted to lists of integers.
    """
    with pytest.raises(TypeError, match="Bytes cannot be converted"):
        C({"a": invalid_value}).to_dict()

    with pytest.raises(ValueError, match="Invalid object representation"):
        HasDictRepr.from_dict(
            {
                "cls": f"{__name__}.{C.__qualname__}",
                "params": {"data": {"dict": {"a": invalid_value}}},
            }
        )
