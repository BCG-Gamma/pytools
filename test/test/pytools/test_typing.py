# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for utility functions related to generic types.
"""

import typing
from collections.abc import AsyncIterable, AsyncIterator, Iterable, Iterator, Mapping
from collections.abc import AsyncIterable as AsyncIterable_typing
from collections.abc import AsyncIterator as AsyncIterator_typing
from typing import Any, Generic, Never, TypeVar

import pytest

from pytools.typing import get_generic_instance, issubclass_generic
from pytools.typing._typing import _SPECIAL_GENERIC_BASES

Iterable_typing = typing.Iterable
Iterator_typing = typing.Iterator


T = TypeVar("T")
T_arg_contra = TypeVar("T_arg_contra", contravariant=True)
T_ret_co = TypeVar("T_ret_co", covariant=True)


class A:
    """
    Non-generic base class.
    """


class B(A, Generic[T]):
    """
    Generic class that derives from a non-generic class, with a free type parameter.
    """


class BArg(Generic[T_arg_contra]):
    """
    Generic class with a contravariant type parameter.
    """


class BRet(Generic[T_ret_co]):
    """
    Generic class with a covariant type parameter.
    """


class C(B[int]):
    """
    Non-generic class that fixes the type parameter of its generic base to ``int``.
    """


class CArg(BArg[T_arg_contra], Generic[T_arg_contra]):
    """
    Generic class that passes on its contravariant type parameter to its base.
    """


class CRet(BRet[T_ret_co], Generic[T_ret_co]):
    """
    Generic class that passes on its covariant type parameter to its base.
    """


class CNotGeneric(B):  # type: ignore[type-arg]
    """
    Subclass of a generic class that omits the type arguments, implying ``Any``.
    """


def test_issubclass_generic() -> None:
    """
    Test the subclass check that takes generic type arguments into account.

    The built-in check ignores type arguments, so the test covers what has to be added:
    invariant parameters need equal arguments, contravariant ones reverse the direction
    of the relation, and covariant ones keep it. Further groups: plain inheritance;
    unparameterised generics, which count as ``Any``; the ``collections.abc`` and
    ``typing`` aliases of the same type, since both occur in annotations; unions and
    tuples of types; ``None`` and ``Never``. Unsupported constructs and invalid
    arguments must raise an error with a clear message, rather than give a wrong answer.
    """
    assert issubclass_generic(CRet[list[A]], BRet[list[A]])

    assert issubclass_generic(C, B[int])
    assert not issubclass_generic(C, B[float])
    assert not issubclass_generic(C, B)

    assert issubclass_generic(C, A)
    assert issubclass_generic(B[float], A)

    assert not issubclass_generic(C, int)

    assert issubclass_generic(CArg[A], BArg[C])
    assert not issubclass_generic(CArg[C], BArg[A])

    assert not issubclass_generic(CRet[A], BRet[C])
    assert issubclass_generic(CRet[C], BRet[A])

    assert not issubclass_generic(CNotGeneric, B[int])
    assert issubclass_generic(CNotGeneric, B[Any])
    assert issubclass_generic(CNotGeneric, B)

    with pytest.raises(TypeError, match=r"^Unsupported type construct: tuple\["):
        issubclass_generic(
            CRet[tuple[B, ...]],  # type: ignore[type-arg]
            BRet[tuple[A, ...]],
        )
    with pytest.raises(TypeError, match=r"^Unsupported type construct: tuple\["):
        assert issubclass_generic(
            CRet[tuple[A, B]],  # type: ignore[type-arg]
            BRet[tuple[A, B]],  # type: ignore[type-arg]
        )
    with pytest.raises(TypeError, match=r"^Unsupported type construct: tuple\["):
        assert not issubclass_generic(
            CRet[tuple[A, B]],  # type: ignore[type-arg]
            BRet[tuple[A, Any]],
        )
    with pytest.raises(TypeError, match=r"^Unsupported type construct: tuple\["):
        assert not issubclass_generic(
            CRet[tuple[A, ...]],
            BRet[tuple[B, ...]],  # type: ignore[type-arg]
        )

    assert issubclass_generic(AsyncIterator[int], AsyncIterable[int])
    assert issubclass_generic(Iterator[int], Iterable[int])
    assert issubclass_generic(AsyncIterator_typing[int], AsyncIterable_typing[int])
    assert issubclass_generic(Iterator_typing[int], Iterable_typing[int])
    assert not issubclass_generic(
        AsyncIterator_typing[dict[str, int]], AsyncIterable[dict[str, Any]]
    )
    assert issubclass_generic(
        AsyncIterator_typing[Mapping[str, int]], AsyncIterable[Mapping[str, Any]]
    )

    assert issubclass_generic(int, float | int)
    assert issubclass_generic(float, float | int)
    assert issubclass_generic(int | float, float | int)
    assert issubclass_generic(
        int | float,
        typing.Union[float | int],  # noqa: UP007
    )

    assert issubclass_generic(int, (float, int))

    assert issubclass_generic(Never, None)
    assert issubclass_generic(None, None)
    assert not issubclass_generic(None, int)

    with pytest.raises(
        TypeError,
        match=(
            r"^isinstance_generic\(\) arg 2 must be a type, type-like, or tuple of "
            r"types or type-likes, but got 3$"
        ),
    ):
        issubclass_generic(int, 3)

    with pytest.raises(
        TypeError,
        match=(
            r"^isinstance_generic\(\) arg 2 must be a type, type-like, or tuple of "
            r"types or type-likes, but got \(3, <class 'int'>\)$"
        ),
    ):
        issubclass_generic(int, (3, int))

    with pytest.raises(
        TypeError,
        match=(
            r"^isinstance_generic\(\) arg 1 must be a type or type-like, but got 3$"
        ),
    ):
        issubclass_generic(3, int)


def test_get_generic_instance() -> None:
    """
    Test that the generic base of a type is returned with its type arguments.

    Type arguments are propagated through subclasses, unparameterised bases are returned
    as ``Any``, and the ``collections.abc`` and ``typing`` aliases are interchangeable.
    """
    assert get_generic_instance(CRet[int], BRet) == [BRet[int]]
    assert get_generic_instance(CNotGeneric, B) == [B[Any]]
    assert get_generic_instance(AsyncIterator[int], AsyncIterable) == [
        AsyncIterable[int]
    ]
    assert get_generic_instance(Iterator_typing[int], Iterable) == [Iterable[int]]
    assert get_generic_instance(Iterator[int], Iterable_typing) == [Iterable[int]]


def test_special_generic_bases() -> None:
    """
    Test that the special cases of generic bases are consistent.

    They must agree with the class hierarchy, i.e., each special generic base is the
    only base of its origin.
    """
    for origin, special_generic_base in _SPECIAL_GENERIC_BASES.items():
        assert origin.__bases__ == (special_generic_base,)
