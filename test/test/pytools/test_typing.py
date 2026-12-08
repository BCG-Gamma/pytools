# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for utility functions related to generic types.
"""

import typing
from collections.abc import (
    AsyncIterable,
    AsyncIterator,
    Collection,
    Iterable,
    Iterator,
    Mapping,
    MutableMapping,
    MutableSequence,
    Sequence,
)
from collections.abc import AsyncIterable as AsyncIterable_typing
from collections.abc import AsyncIterator as AsyncIterator_typing
from collections.abc import Set as AbstractSet
from typing import Any, Generic, Never, TypeVar

import pytest

from pytools.typing import get_generic_instance, issubclass_generic
from pytools.typing._typing import _SPECIAL_GENERIC_BASES

Iterable_typing = typing.Iterable
Iterator_typing = typing.Iterator


T = TypeVar("T")
U = TypeVar("U")
T_bound = TypeVar("T_bound", bound=int)
T_constrained = TypeVar("T_constrained", int, str)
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


class Pair(Generic[T, U]):
    """
    Generic class with two type parameters.
    """


class Swapped(Pair[U, T], Generic[T, U]):
    """
    Generic class that passes on its type parameters to its base in reverse order.
    """


class Nested(B[list[T]], Generic[T]):
    """
    Generic class that passes on its type parameter inside a list type argument.
    """


class DeeplyNested(B[list[dict[T, U]]], Generic[T, U]):
    """
    Generic class that passes on its type parameters in deeply nested type arguments.
    """


class SwappedTwice(Swapped[U, T], Generic[T, U]):
    """
    Generic class that reverses the type parameters of an already reversed base.
    """


class NestedTwice(Nested[list[T]], Generic[T]):
    """
    Generic class that passes on its type parameter inside the type argument of a base.
    """


class MultipleBases(C, Nested[str]):
    """
    Non-generic class that inherits two different instances of the same generic base.
    """


class Bounded(B[T_bound], Generic[T_bound]):
    """
    Generic class whose type parameter has an upper bound.
    """


class Constrained(B[T_constrained], Generic[T_constrained]):
    """
    Generic class whose type parameter is constrained to several types.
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


@pytest.mark.parametrize(
    ("subclass", "base", "expected"),
    [
        # a generic class is its own base; free parameters become Any
        (B[float], B, [B[float]]),
        (B, B, [B[Any]]),
        # a non-generic base is returned as is
        (C, A, [A]),
        (A, A, [A]),
        # type arguments are propagated along the class hierarchy
        (C, B, [B[int]]),
        (Swapped[int, str], Pair, [Pair[str, int]]),
        (Swapped, Pair, [Pair[Any, Any]]),
        (Nested[int], B, [B[list[int]]]),
        (Nested, B, [B[list[Any]]]),
        (DeeplyNested[int, str], B, [B[list[dict[int, str]]]]),
        (SwappedTwice[int, str], Pair, [Pair[int, str]]),
        (SwappedTwice, Pair, [Pair[Any, Any]]),
        (NestedTwice[int], B, [B[list[list[int]]]]),
        (NestedTwice, B, [B[list[list[Any]]]]),
        # type variables with a bound are inferred from the bound
        (Bounded, B, [B[int]]),
        (Bounded[bool], B, [B[bool]]),
        # a constrained type variable is fine if it is bound to a type
        (Constrained[str], B, [B[str]]),
        # Generic is not a nominal base of generic classes, so there is no instance
        (C, Generic, []),
    ],
)
def test_get_generic_instance_cases(
    subclass: type, base: type, expected: list[type]
) -> None:
    """
    Test how type arguments propagate to the generic base along the class hierarchy.
    """
    assert get_generic_instance(subclass, base) == expected


def test_get_generic_instance_multiple_inheritance() -> None:
    """
    Test that every generic instance of a base is returned if there are several.

    The order of the instances is not defined.
    """
    assert set(get_generic_instance(MultipleBases, B)) == {B[int], B[list[str]]}


def test_get_generic_instance_errors() -> None:
    """
    Test that invalid arguments and ambiguous type variables raise errors.
    """
    with pytest.raises(
        TypeError,
        match=r"^arg base must not be a generic instance, but got .*B\[int\]$",
    ):
        get_generic_instance(C, B[int])

    with pytest.raises(TypeError, match=r"^Class int is not a subclass of B$"):
        get_generic_instance(int, B)

    with pytest.raises(TypeError, match=r"^Class A is not a subclass of B$"):
        get_generic_instance(A, B)

    # an unbound type variable with several constraints has no unique type argument
    with pytest.raises(
        TypeError, match=r"^Type variable ~T_constrained has multiple constraints"
    ):
        get_generic_instance(Constrained, B)


class MyList(list[int]):
    """
    User-defined subclass of a built-in container with a type argument.
    """


@pytest.mark.parametrize(
    ("subclass", "base", "expected"),
    [
        # covariant: the type arguments of the subclass must be subtypes
        (list[int], Iterable[int], True),
        (list[bool], Iterable[int], True),
        (list[int], Iterable[object], True),
        (list[int], Iterable[Any], True),
        (list[int], Sequence[int], True),
        (list[int], Collection[int], True),
        (tuple[int, ...], Sequence[int], True),
        (set[int], AbstractSet[int], True),
        (frozenset[bool], AbstractSet[int], True),
        # invariant: the type arguments must be equal
        (list[int], MutableSequence[int], True),
        # the key of a mapping is invariant, the value is covariant
        (dict[str, int], Mapping[str, int], True),
        (dict[str, bool], Mapping[str, int], True),
        (dict[str, int], MutableMapping[str, int], True),
        # no type arguments
        (list[int], Iterable, True),
        # a built-in container without type arguments counts as a container of Any
        (list, Iterable[Any], True),
        (list, Iterable[int], False),
        # the same type arguments are checked for the class itself
        (list[int], list[str], False),
        (list[bool], list[int], False),
        # the type arguments of an iterator are checked for its base, Iterable
        (Iterator[int], Iterable[str], False),
        # unrelated classes
        (list[int], str, False),
        # type arguments that do not match
        (tuple[int, str], Sequence[object], True),
        (tuple[int, str], Sequence[int], False),
        (tuple[()], Sequence[int], False),
        (tuple, Sequence[Any], True),
        (dict, Mapping[Any, Any], True),
        (MyList, Iterable[int], True),
        (MyList, Iterable[str], False),
        (list[int], Iterable[str], False),
        (list[int], Sequence[str], False),
        (list[int], Collection[str], False),
        (list[int], MutableSequence[str], False),
        (list[bool], MutableSequence[int], False),
        (tuple[int, ...], Sequence[str], False),
        (set[int], AbstractSet[str], False),
        (dict[str, int], Mapping[int, int], False),
        (dict[str, int], Mapping[str, str], False),
        (dict[str, int], MutableMapping[str, str], False),
    ],
)
def test_issubclass_generic_builtin_containers(
    subclass: object, base: object, *, expected: bool
) -> None:
    """
    Test the type arguments of built-in containers against their abstract bases.

    The built-in containers are only registered, not nominal subclasses, of the
    abstract base classes in :mod:`collections.abc`, so their type arguments have to
    be passed on to these bases explicitly.
    """
    assert issubclass_generic(subclass, base) is expected


@pytest.mark.parametrize(
    ("subclass", "base", "expected"),
    [
        (list[int], list, [list[int]]),
        (MyList, Iterable, [Iterable[int]]),
        (tuple[int, ...], Sequence, [Sequence[int]]),
        (tuple[int, str], Iterable, [Iterable[int | str]]),
        (list, Iterable, [Iterable[Any]]),
        (dict, Mapping, [Mapping[Any, Any]]),
        (list[int], Iterable, [Iterable[int]]),
        (list[int], Sequence, [Sequence[int]]),
        (dict[str, int], Mapping, [Mapping[str, int]]),
    ],
)
def test_get_generic_instance_builtin_containers(
    subclass: type, base: type, expected: list[type]
) -> None:
    """
    Test the generic instance of the abstract base of a built-in container.
    """
    assert get_generic_instance(subclass, base) == expected


# str, bytes, bytearray and range are not generic, but they are registered as
# sequences of a fixed element type, which is not part of their type
_FIXED_ELEMENT_XFAIL = pytest.mark.xfail(
    strict=True,
    reason=(
        "get_generic_instance() finds no generic instance of the abstract base class "
        "of a non-generic sequence, so the type arguments are not compared"
    ),
)


@pytest.mark.parametrize(
    ("subclass", "base", "expected"),
    [
        (str, Sequence[str], True),
        (str, Iterable[str], True),
        (str, Sequence[object], True),
        (str, Sequence[Any], True),
        (str, Sequence, True),
        (bytes, Sequence[int], True),
        (bytes, Iterable[int], True),
        (bytearray, MutableSequence[int], True),
        (bytearray, Sequence[int], True),
        (range, Sequence[int], True),
        (range, Collection[int], True),
        (str, str, True),
        (str, int, False),
        (str, MutableSequence, False),
        pytest.param(str, Sequence[int], False, marks=_FIXED_ELEMENT_XFAIL),
        pytest.param(str, Collection[int], False, marks=_FIXED_ELEMENT_XFAIL),
        pytest.param(str, Iterable[bytes], False, marks=_FIXED_ELEMENT_XFAIL),
        pytest.param(bytes, Sequence[str], False, marks=_FIXED_ELEMENT_XFAIL),
        pytest.param(
            bytearray, MutableSequence[str], False, marks=_FIXED_ELEMENT_XFAIL
        ),
        pytest.param(bytearray, Sequence[str], False, marks=_FIXED_ELEMENT_XFAIL),
        pytest.param(range, Sequence[str], False, marks=_FIXED_ELEMENT_XFAIL),
        pytest.param(range, Iterable[bool], False, marks=_FIXED_ELEMENT_XFAIL),
    ],
)
def test_issubclass_generic_fixed_element_sequences(
    subclass: object, base: object, *, expected: bool
) -> None:
    """
    Test the type arguments of non-generic sequences against their abstract bases.

    A string is a sequence of strings, bytes are sequences of integers, and a range is
    a sequence of integers; the cases that must be rejected are expected failures until
    these element types are passed on to the abstract bases.
    """
    assert issubclass_generic(subclass, base) is expected


@pytest.mark.parametrize(
    ("subclass", "base", "expected"),
    [
        (str, str, [str]),
        (range, range, [range]),
        pytest.param(str, Sequence, [Sequence[str]], marks=_FIXED_ELEMENT_XFAIL),
        pytest.param(str, Iterable, [Iterable[str]], marks=_FIXED_ELEMENT_XFAIL),
        pytest.param(bytes, Sequence, [Sequence[int]], marks=_FIXED_ELEMENT_XFAIL),
        pytest.param(
            bytearray,
            MutableSequence,
            [MutableSequence[int]],
            marks=_FIXED_ELEMENT_XFAIL,
        ),
        pytest.param(range, Sequence, [Sequence[int]], marks=_FIXED_ELEMENT_XFAIL),
    ],
)
def test_get_generic_instance_fixed_element_sequences(
    subclass: type, base: type, expected: list[type]
) -> None:
    """
    Test the generic instance of the abstract base of a non-generic sequence.
    """
    assert get_generic_instance(subclass, base) == expected


def test_special_generic_bases() -> None:
    """
    Test that the special cases of generic bases are consistent.

    They must agree with the class hierarchy, i.e., each special generic base is a base
    of its origin; for abstract base classes, it must be an actual base.
    """
    for origin, special_generic_bases in _SPECIAL_GENERIC_BASES.items():
        for special_generic_base, _ in special_generic_bases:
            assert issubclass(origin, special_generic_base)
            if origin.__module__ == "collections.abc":
                # abstract base classes declare their generic bases as actual bases
                assert special_generic_base in origin.__bases__
