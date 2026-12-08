# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for the Sphinx extensions that resolve and document type information.
"""

import logging
import typing
from collections.abc import Iterable
from types import MethodType
from typing import Any, ForwardRef, Generic, Protocol, TypeVar, cast

import pytest

from pytools.repr import JsonLike
from pytools.sphinx.util import (
    DocumentTypeAliases,
    ResolveTypeVariables,
    TrackCurrentClass,
    format_type_alias,
)
from pytools.sphinx.util._util import (
    _copy_generic_type_with_arguments,
    _substitute_generic_type_arguments,
)
from pytools.viz import Drawer
from pytools.viz.distribution import ECDFDrawer
from pytools.viz.distribution.base import ECDFStyle

log = logging.getLogger(__name__)

S = TypeVar("S")
T = TypeVar("T")
U = TypeVar("U")
V = TypeVar("V")


class A(Generic[T, U]):
    """
    Generic base class with methods that use type variables in annotations.

    The methods use the type variables of the class, and of ``self`` and ``cls``, in
    parameter and return positions. They are the subject of the type variable
    resolution.
    """

    # explicit TypeVar annotations are the subject of this test, so PYI019 is ignored
    def f(self: S, x: type[T]) -> U:  # type: ignore[empty-body]  # noqa: PYI019
        """
        Use class type variables in a parameter and in the return type.
        """

    def g(self: S) -> S | None:  # noqa: PYI019
        """
        Return an optional instance of the (type-variable typed) class of ``self``.
        """

    @classmethod
    def h(cls: type[S]) -> S:  # noqa: PYI019
        """
        Create an instance of the (type-variable typed) class of ``cls``.
        """
        return cls()


class B(A[U, int], Generic[U, V]):
    """
    Subclass of :class:`A` that fixes one of its type parameters.

    It binds the second parameter of :class:`A` to ``int`` and passes on the first.
    """


class C(B[str, T]):
    """
    Subclass of :class:`B` that fixes the other type parameter.

    It binds the first parameter of :class:`B` to ``str``, so that all parameters of
    :class:`A` are resolved, one of them through :class:`B`.
    """


# noinspection PyUnresolvedReferences
def test_resolve_generic_class_parameters() -> None:
    """
    Test that type variables in inherited methods resolve against the current class.

    Sphinx documents inherited methods under the subclass, so the extensions must show
    concrete types instead of the type variables of the base class. The hierarchy ``A ->
    B -> C`` binds the type parameters step by step. The annotations are modified in
    place, and the inherited methods are the same objects as in the base class (``B.f is
    A.f``), so the test processes each class in turn and checks the annotations at each
    step. Self-typed methods are covered, as is a real class of the library,
    :class:`.ECDFDrawer`.
    """
    sphinx = type("Sphinx", (object,), {})()

    track_current_class = TrackCurrentClass()
    resolve_type_variables = ResolveTypeVariables()

    def _set_current_class(cls: type[Any]) -> None:
        track_current_class.process(
            app=sphinx,
            what="class",
            name=cls.__name__,
            obj=cls,
            options={},
            signature="",
            return_annotation="",
        )

    _set_current_class(ECDFDrawer)

    resolve_type_variables.process(app=sphinx, obj=Drawer, bound_method=False)

    resolve_type_variables.process(app=sphinx, obj=ECDFDrawer, bound_method=False)

    resolve_type_variables.process(
        app=sphinx, obj=ECDFDrawer.get_named_styles, bound_method=True
    )

    assert ECDFDrawer.get_style_classes.__annotations__ == {
        "return": Iterable[type[ECDFStyle]]
    }

    _set_current_class(A)

    resolve_type_variables.process(app=sphinx, obj=A, bound_method=False)
    resolve_type_variables.process(app=sphinx, obj=A.f, bound_method=False)

    type_a = type[A]  # type: ignore[type-arg]
    type_b = type[B]  # type: ignore[type-arg]
    type_t = type[T]
    type_u = type[U]
    type_str = type[str]

    assert A.f.__annotations__ == {"self": A, "x": type_t, "return": U}
    resolve_type_variables.process(app=sphinx, obj=A.g, bound_method=False)
    assert A.g.__annotations__ == {"self": A, "return": typing.Optional[A]}  # noqa: UP045

    resolve_type_variables.process(app=sphinx, obj=A.h, bound_method=False)
    assert A.h.__annotations__ == {"cls": type_a, "return": A}

    _set_current_class(B)

    resolve_type_variables.process(app=sphinx, obj=B, bound_method=False)
    resolve_type_variables.process(app=sphinx, obj=B.f, bound_method=False)
    assert B.f is A.f
    assert A.f.__annotations__ == {"self": B, "x": type_u, "return": int}
    resolve_type_variables.process(app=sphinx, obj=B.g, bound_method=False)
    assert B.g is A.g
    assert A.g.__annotations__ == {"self": B, "return": typing.Optional[B]}  # noqa: UP045
    resolve_type_variables.process(app=sphinx, obj=B.h, bound_method=False)
    assert B.h is not A.h
    assert B.h.__annotations__ == {"cls": type_b, "return": B}

    _set_current_class(C)

    resolve_type_variables.process(app=sphinx, obj=C, bound_method=False)
    resolve_type_variables.process(app=sphinx, obj=C.f, bound_method=False)
    assert C.f is A.f
    assert A.f.__annotations__ == {"self": C, "x": type_str, "return": int}


class Container(Generic[T, U]):
    """
    Generic base class with static, class and instance methods, and no annotated self.

    The methods are the subject of the tests of the signature resolution that go
    beyond the self-typed methods of class :class:`A`.
    """

    def nested(self, x: list[T]) -> dict[T, list[U]]:
        """
        Use class type variables inside nested generic types.
        """
        raise NotImplementedError

    @staticmethod
    def static(x: T) -> U:
        """
        Use class type variables in a static method.
        """
        raise NotImplementedError

    @classmethod
    def class_plain(cls, x: T) -> U:
        """
        Use class type variables in a class method with an unannotated ``cls``.
        """
        raise NotImplementedError

    @classmethod
    def class_any(cls: type[Any], x: T) -> U:
        """
        Use class type variables in a class method with ``cls`` of type ``type[Any]``.
        """
        raise NotImplementedError

    @classmethod
    def class_other(cls: "type[Container[Any, Any]]", x: T) -> U:
        """
        Use class type variables in a class method whose ``cls`` has no type variable.
        """
        raise NotImplementedError

    def unannotated(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        """
        Have no annotations at all.
        """

    def plain(self, x: T) -> U:
        """
        Use class type variables in an instance method with an unannotated ``self``.
        """
        raise NotImplementedError

    def plain_return(self) -> T:
        """
        Return a class type variable from a method with an unannotated ``self``.
        """
        raise NotImplementedError


class IntStrContainer(Container[int, str]):
    """
    Subclass of :class:`Container` that binds both of its type parameters.
    """


class Orphan(Generic[T, U]):
    """
    Generic class with a class method whose qualified name is changed by the test.
    """

    @classmethod
    def method(cls, x: T) -> U:
        """
        Use class type variables in a class method.
        """
        raise NotImplementedError


class _ProcessInClass(Protocol):
    def __call__(self, cls: type[Any], obj: object, *, bound_method: bool) -> None: ...


@pytest.fixture
def process_in_class() -> _ProcessInClass:
    """
    Provide a function that processes an object as a member of a class, like Sphinx.

    The extensions are singletons that are only held by weak references, so the
    function keeps strong references to them to preserve their state between calls.
    """
    sphinx = type("Sphinx", (object,), {})()
    track_current_class = TrackCurrentClass()
    resolve_type_variables = ResolveTypeVariables()

    def _process(cls: type[Any], obj: object, *, bound_method: bool) -> None:
        track_current_class.process(
            app=sphinx,
            what="class",
            name=cls.__name__,
            obj=cls,
            options={},
            signature="",
            return_annotation="",
        )
        resolve_type_variables.process(app=sphinx, obj=obj, bound_method=bound_method)

    return _process


def test_resolve_signature_nested_types(
    process_in_class: _ProcessInClass,
) -> None:
    """
    Test that type variables are resolved inside nested generic types.

    Parameters and return types that contain the class type variables as arguments of
    generic types are rewritten recursively.
    """
    process_in_class(IntStrContainer, IntStrContainer.nested, bound_method=False)
    assert IntStrContainer.nested.__annotations__ == {
        "x": list[int],
        "return": dict[int, list[str]],
    }


def test_resolve_signature_static_and_class_methods(
    process_in_class: _ProcessInClass,
) -> None:
    """
    Test the resolution for static methods and for class methods.

    Static methods have no ``self`` or ``cls`` argument, and class methods only treat
    ``cls`` specially if it is annotated as ``type[T]`` for a type variable ``T``; all
    other type variables resolve against the current class.
    """
    process_in_class(IntStrContainer, IntStrContainer.static, bound_method=False)
    assert IntStrContainer.static.__annotations__ == {"x": int, "return": str}

    process_in_class(IntStrContainer, IntStrContainer.class_plain, bound_method=True)
    assert IntStrContainer.class_plain.__annotations__ == {"x": int, "return": str}

    process_in_class(IntStrContainer, IntStrContainer.class_any, bound_method=True)
    assert IntStrContainer.class_any.__annotations__ == {
        "cls": type[Any],
        "x": int,
        "return": str,
    }

    process_in_class(IntStrContainer, IntStrContainer.class_other, bound_method=True)
    assert IntStrContainer.class_other.__annotations__ == {
        "cls": type[Container[Any, Any]],
        "x": int,
        "return": str,
    }


def test_resolve_signature_without_annotations(
    process_in_class: _ProcessInClass,
) -> None:
    """
    Test that methods without annotations are left alone.
    """
    process_in_class(IntStrContainer, IntStrContainer.unannotated, bound_method=False)
    assert IntStrContainer.unannotated.__annotations__ == {}


def test_resolve_signature_unknown_defining_class(
    process_in_class: _ProcessInClass,
) -> None:
    """
    Test that a method is left alone if its defining class cannot be determined.

    This happens if the qualified name of the method does not name a class in the
    module of the method.
    """
    func = cast("MethodType", Orphan.method).__func__
    qualname = func.__qualname__
    func.__qualname__ = "Missing.method"
    try:
        process_in_class(Orphan, Orphan.method, bound_method=True)
    finally:
        func.__qualname__ = qualname

    assert func.__annotations__ == {"x": T, "return": U}


@pytest.mark.xfail(
    strict=True,
    reason=(
        "the first annotated parameter is mistaken for self if self is not annotated"
    ),
)
def test_resolve_signature_unannotated_self(
    process_in_class: _ProcessInClass,
) -> None:
    """
    Test that type variables resolve against the class if ``self`` is not annotated.

    Only a type variable that annotates ``self`` itself stands for the class; here,
    ``T`` is bound to ``int`` by the subclass, and ``self`` has no annotation.
    """
    process_in_class(IntStrContainer, IntStrContainer.plain, bound_method=False)
    assert IntStrContainer.plain.__annotations__ == {"x": int, "return": str}

    process_in_class(IntStrContainer, IntStrContainer.plain_return, bound_method=False)
    assert IntStrContainer.plain_return.__annotations__ == {"return": int}


def test_copy_generic_type_with_arguments_not_generic() -> None:
    """
    Test that copying type arguments requires a generic type expression.
    """
    with pytest.raises(TypeError, match=r"expected a generic type expression"):
        _copy_generic_type_with_arguments(int, ())


def test_type_alias_formatting() -> None:
    """
    Test that exported type aliases are formatted as cross-references.
    """
    assert format_type_alias(JsonLike, None) == ":py:data:`~pytools.repr.JsonLike`"
    assert format_type_alias(int | str, None) is None
    assert format_type_alias(dict[str, JsonLike], None) is None


def test_type_alias_documentation() -> None:
    """
    Test that the type aliases exported by a module are added to its documentation.
    """
    processor = DocumentTypeAliases()

    lines = ["Module docstring."]
    processor.process(
        app=None,
        what="module",
        name="pytools.repr",
        obj=None,
        options=None,
        lines=lines,
    )
    text = "\n".join(lines)
    assert text.startswith("Module docstring.\n")
    assert "Type aliases" in text
    assert (
        ".. py:data:: JsonLike\n   :module: pytools.repr\n   :type: TypeAlias" in text
    )
    assert (
        "   :value: str | int | float | bool | list[JsonLike] | dict[str, JsonLike]"
        " | None" in text
    )

    # modules without exported aliases, and other objects, are left alone
    for what, name in (("module", "pytools.api"), ("class", "pytools.repr")):
        lines = ["Docstring."]
        processor.process(
            app=None,
            what=what,
            name=name,
            obj=None,
            options=None,
            lines=lines,
        )
        assert lines == ["Docstring."]


def test_type_alias_substitution() -> None:
    """
    Test that exported aliases are replaced by forward references to themselves.
    """

    def substitute_type_vars(
        type_expression: type[Any] | TypeVar,
    ) -> type[Any] | TypeVar:
        # recurse into the type arguments, as the callers of the function do
        return _substitute_generic_type_arguments(type_expression, substitute_type_vars)

    # the alias is not descended into, but replaced by a reference to its name
    substitute = substitute_type_vars(dict[str, JsonLike])
    (_, alias_ref) = typing.get_args(substitute)
    assert isinstance(alias_ref, ForwardRef)
    assert alias_ref.__forward_arg__ == "JsonLike"

    # type hints resolve the reference to the alias object itself
    def f() -> dict[str, JsonLike]:  # pragma: no cover
        raise NotImplementedError

    f.__annotations__["return"] = substitute
    assert typing.get_args(typing.get_type_hints(f)["return"])[1] is JsonLike
