# Copyright (C) 2019-2026 Boston Consulting Group

"""
Basic test cases for the `pytools.api` module.
"""

from typing import Any, TypeAlias, Union

import pytest

from pytools.api import (
    AllTracker,
    as_collection,
    as_list,
    as_set,
    as_tuple,
    deprecated,
    subsdoc,
    validate_element_types,
    validate_type,
)

PKG_TEST_PYTOOLS_TEST_API = "test.pytools.test_api"
MyTypeAlias: TypeAlias = Union["str", int]


def test_deprecated() -> None:
    """
    Test that ``@deprecated`` warns about calls to the decorated function.

    The warning text is asserted, not only its category, since users rely on the
    function name to locate deprecated calls. Both forms of the decorator are covered:
    bare, and with an additional message.
    """

    @deprecated
    def _f() -> None:
        # dummy function to test the @deprecated decorator
        pass

    with pytest.warns(
        expected_warning=FutureWarning,
        match="Call to deprecated function test_deprecated.<locals>._f",
    ):
        _f()

    @deprecated(message="test message")
    def _g() -> None:
        # dummy function to test the @deprecated decorator
        pass

    with pytest.warns(
        expected_warning=FutureWarning,
        match="Call to deprecated function test_deprecated.<locals>._g: test message",
    ):
        _g()


def test_subsdoc() -> None:
    """
    Test that ``@subsdoc`` substitutes patterns in docstrings.

    Two cases: a docstring that is substituted in place, and a docstring that is derived
    from another function's already substituted docstring. The second case checks that
    substitutions chain, as needed by subclasses that refine documentation they inherit.
    """

    class _A:
        @subsdoc(pattern=r"a(\d)c", replacement=r"A\1C")
        def f(self) -> None:
            # the docstring is test input for subsdoc, not prose
            """a5c aac a3c"""  # noqa: D415

    assert _A.f.__doc__ == "A5C aac A3C"

    @subsdoc(pattern="A5C", replacement="Foo", using=_A.f)
    def _g() -> None:
        # empty function
        pass

    assert _g.__doc__ == "Foo aac A3C"


def test_collection_conversions() -> None:
    """
    Test the collection conversion helpers.

    The helpers distinguish three kinds of input: single elements, collections, and
    iterators. The test covers, in turn: the result for each kind of input, and that
    inputs that already have the target type are returned as is, without copying.
    """
    assert as_set(1) == {1}
    assert as_list(1) == [1]
    assert as_tuple(1) == (1,)
    assert as_collection(1) == (1,)

    assert as_set([1, 2]) == {1, 2}
    assert as_list((1, 2)) == [1, 2]
    assert as_tuple([1, 2]) == (1, 2)
    assert as_collection({1, 2}) == {1, 2}
    assert as_collection([1, 2]) == [1, 2]
    assert as_collection((1, 2)) == (1, 2)
    assert as_collection(iter([1, 2])) == (1, 2)

    my_set = {1, 2}
    my_list = [1, 2]
    my_tuple = (1, 2)
    my_dict = {1: 10, 2: 20}

    assert as_set(my_set) is my_set  # NOSONAR
    assert as_list(my_list) is my_list  # NOSONAR
    assert as_tuple(my_tuple) is my_tuple  # NOSONAR
    assert as_collection(my_set) is my_set  # NOSONAR
    assert as_collection(my_list) is my_list  # NOSONAR
    assert as_collection(my_tuple) is my_tuple  # NOSONAR
    assert as_collection(my_dict) is my_dict  # NOSONAR


def test_collection_conversions_of_none() -> None:
    """
    Test how the collection conversion helpers handle ``None``.

    With ``optional=True``, ``None`` converts to an empty collection; otherwise, it is
    an ordinary element.
    """
    assert as_set(None, optional=True) == set()
    assert as_list(None, optional=True) == []
    assert as_tuple(None, optional=True) == ()
    assert as_collection(None, optional=True) == ()

    assert as_set(None) == {None}
    assert as_list(None) == [None]
    assert as_tuple(None) == (None,)
    assert as_collection(None) == (None,)


def test_collection_element_type_validation() -> None:
    """
    Test the element type validation of the collection helpers.

    Validation must fail for single elements and mixed collections, and must refuse
    strings and bytes, since they are iterable but are never meant to be collections of
    characters.
    """
    with pytest.raises(TypeError):
        as_set(1, element_type=str)
    with pytest.raises(TypeError):
        as_list(1, element_type=str)
    with pytest.raises(TypeError):
        as_tuple(1, element_type=str)
    with pytest.raises(TypeError):
        as_collection(1, element_type=str)

    with pytest.raises(TypeError):
        as_set(["a", 1], element_type=str)
    with pytest.raises(TypeError):
        as_list(["a", 1], element_type=str)
    with pytest.raises(TypeError):
        as_tuple(["a", 1], element_type=str)
    with pytest.raises(TypeError):
        as_collection(["a", 1], element_type=str)

    validate_element_types([1, 2, 3], expected_type=int)
    with pytest.raises(TypeError, match=r"^xyz "):
        validate_element_types(iter([1, 2, 3]), expected_type=str, name="xyz")

    with pytest.raises(
        TypeError, match=r"^xyz must not be a string or bytes instance$"
    ):
        validate_element_types("abc", expected_type=str, name="xyz")

    with pytest.raises(
        TypeError, match=r"^expected an iterable other than a string or bytes instance$"
    ):
        validate_element_types("abc", expected_type=str)


def test_type_validation() -> None:
    """
    Test the validation of a single value against one or more types.

    The accepted cases (one type, several types, ``None`` if optional) are listed first,
    then the rejected ones. The exact error messages are asserted, since they are the
    user-facing contract: they differ depending on whether a name was given, and whether
    one type, several types, or an optional value was expected.
    """
    validate_type(3, expected_type=int)
    validate_type(3, expected_type=int, optional=True)
    validate_type(None, expected_type=int, optional=True)

    # noinspection PyTypeChecker
    validate_type(3, expected_type=(int, float))
    # noinspection PyTypeChecker
    validate_type(3.0, expected_type=(int, float))
    # noinspection PyTypeChecker
    validate_type(3.0, expected_type=(int, float), optional=True)
    # noinspection PyTypeChecker
    validate_type(None, expected_type=(int, float), optional=True)

    with pytest.raises(
        TypeError, match=r"^expected an instance of float but got: int$"
    ):
        validate_type(3, expected_type=float)

    with pytest.raises(
        TypeError, match=r"^value requires an instance of float but got: int$"
    ):
        validate_type(3, expected_type=float, name="value")

    with pytest.raises(
        TypeError, match=r"^value requires an instance of float but got: int$"
    ):
        validate_type(3, expected_type=float, name="value")

    with pytest.raises(
        TypeError,
        match=r"^value requires an instance of one of {int, float} but got: str$",
    ):
        # noinspection PyTypeChecker
        validate_type("3", expected_type=(int, float), name="value")

    with pytest.raises(
        TypeError,
        match=(
            r"^value requires an instance of one of \{int, float, NoneType\} "
            r"but got: str$"
        ),
    ):
        # noinspection PyTypeChecker
        validate_type("3", expected_type=(int, float), optional=True, name="value")


def test_all_tracker() -> None:
    """
    Test that the AllTracker enforces the export conventions of a module.

    Each block mocks the globals of a module and calls ``validate()``. The default case
    covers private names, and a type alias that is exported and must be evaluated.
    Global constants are rejected by default, and accepted when explicitly allowed.
    Symbols that are defined in a different module than the exporting one are rejected
    by default, and accepted when explicitly allowed. Each opt-in is tested right after
    its failing default, using the same setup, so that the flag is the only variable
    that changes between the two outcomes.
    """

    class A:
        pass

    class B:
        pass

    class _C:
        pass

    # test with defaults, no constant declaration

    mock_globals: dict[str, Any] = {
        "__all__": ["A", "B", "MyTypeAlias"],
        "__name__": PKG_TEST_PYTOOLS_TEST_API,
    }
    tracker = AllTracker(mock_globals)

    mock_globals.update(
        {
            "A": A,
            "B": B,
            "_C": _C,
            "MyTypeAlias": MyTypeAlias,
        }
    )
    tracker.validate()

    assert tracker.get_tracked() == ["A", "B", "MyTypeAlias"]
    assert tracker.is_tracked("A", A)
    assert tracker.is_tracked("B", B)
    assert not tracker.is_tracked("_C", _C)
    # typing.Union is the expected form of the evaluated alias
    assert mock_globals["MyTypeAlias"] == Union[str, int]  # noqa: UP007

    # test with defaults, with constant declaration

    mock_globals = {
        "__all__": ["A", "B", "CONST"],
        "__name__": PKG_TEST_PYTOOLS_TEST_API,
    }
    tracker = AllTracker(mock_globals)

    mock_globals.update(
        {
            "A": A,
            "B": B,
            "_C": _C,
            "CONST": 1,
        }
    )
    with pytest.raises(
        AssertionError, match=r"^exporting a global constant is not permitted: 1$"
    ):
        tracker.validate()

    # test with constant declarations allowed

    mock_globals = {
        "__all__": ["A", "B", "CONST"],
        "__name__": PKG_TEST_PYTOOLS_TEST_API,
    }
    tracker = AllTracker(mock_globals, allow_global_constants=True)

    mock_globals.update(
        {
            "A": A,
            "B": B,
            "_C": _C,
            "CONST": 1,
        }
    )
    tracker.validate()

    # test with defaults, with foreign import

    mock_globals = {
        "__all__": ["A", "B"],
        "__name__": "test.pytools.test_api_other",
    }
    tracker = AllTracker(mock_globals)

    mock_globals.update(
        {
            "A": A,
            "B": B,
            "_C": _C,
        }
    )
    with pytest.raises(
        AssertionError,
        match=(
            r"A is exported by module test\.pytools\.test_api_other but defined in "
            r"module test\.pytools\.test_api"
        ),
    ):
        tracker.validate()

    # test with imported definitions allowed

    mock_globals = {
        "__all__": ["A", "B"],
        "__name__": "test.pytools.test_api_other",
    }
    tracker = AllTracker(mock_globals, allow_imported_definitions=True)

    mock_globals.update(
        {
            "A": A,
            "B": B,
            "_C": _C,
        }
    )
    tracker.validate()
