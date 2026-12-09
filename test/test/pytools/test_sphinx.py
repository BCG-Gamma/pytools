# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for the Sphinx extensions that resolve and document type information.
"""

import collections.abc
import inspect
import logging
import sys
import typing
from collections.abc import Iterable
from types import MethodType
from typing import Any, ForwardRef, Generic, Protocol, TypeVar, cast

import pytest

from pytools.repr import JsonLike
from pytools.sphinx.util import (
    AddInheritance,
    DocumentTypeAliases,
    RenamePrivateArguments,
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

    # the self type variable is the subject of the test; PYI019 recommends Self
    def g(self: S) -> S | None:  # noqa: PYI019
        """
        Return an optional instance of the (type-variable typed) class of ``self``.
        """

    @classmethod
    # the cls type variable is the subject of the test; PYI019 recommends Self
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
    # typing.Optional is used deliberately: the annotation is the expected result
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
    # typing.Optional is used deliberately: the annotation is the expected result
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


_MODULE = Container.__module__


def _class_name_with_generics(
    type_expression: object, collapsible_submodules: dict[str, str] | None = None
) -> str:
    # the rendering is only reachable through the public interface for real base
    # classes, so we test the private method directly to cover arbitrary expressions
    add_inheritance = AddInheritance(collapsible_submodules or {})
    # see the comment above: the private method is tested directly
    return add_inheritance._class_name_with_generics(type_expression)  # noqa: SLF001


@pytest.mark.parametrize(
    ("type_expression", "expected"),
    [
        # type variables are rendered by name
        (T, "~T"),
        # builtins are rendered without module and without type arguments
        (int, ":class:`int`"),
        (list[int], ":class:`list`"),
        (None, ":class:`None`"),
        (type(None), ":class:`NoneType`"),
        # objects without a module are rendered as is
        (1, ":class:`1`"),
        # classes are rendered as short references including the module
        (Container, f":class:`~{_MODULE}.Container`"),
        (typing.Any, ":class:`~typing.Any`"),
        # unevaluated forward references are rendered as local references
        (ForwardRef("Container"), ":class:`.Container`"),
        # parametrized generics are not classes, so they are rendered as objects
        # followed by their type arguments
        (
            Container[int, str],
            f":obj:`~{_MODULE}.Container` [:class:`int`, :class:`str`]",
        ),
        (
            Container[T, int],  # type: ignore[valid-type]
            f":obj:`~{_MODULE}.Container` [~T, :class:`int`]",
        ),
        (
            Container[int, Container[str, T]],  # type: ignore[valid-type]
            (
                f":obj:`~{_MODULE}.Container` [:class:`int`, "
                f":obj:`~{_MODULE}.Container` [:class:`str`, ~T]]"
            ),
        ),
        (
            int | str,
            ":obj:`~types.UnionType` [:class:`int`, :class:`str`]",
        ),
        (
            # typing.Optional is the type expression under test, not a style choice
            typing.Optional[int],  # noqa: UP045
            ":obj:`~typing.Union` [:class:`int`, :class:`NoneType`]",
        ),
        (typing.Literal[1], ":obj:`~typing.Literal` [:class:`1`]"),
        # the parameter list of a callable is rendered as a list
        (
            typing.Callable[[int, Container], str],
            (
                ":obj:`~typing.Callable` "
                f"[[:class:`int`, :class:`~{_MODULE}.Container`], :class:`str`]"
            ),
        ),
        (
            collections.abc.Callable[[], str],
            ":obj:`~collections.abc.Callable` [[], :class:`str`]",
        ),
        (
            collections.abc.Callable[..., str],
            ":obj:`~collections.abc.Callable` [:class:`Ellipsis`, :class:`str`]",
        ),
        # typing.List is the type expression under test, not a style choice
        (typing.List[int], ":obj:`~typing.list` [:class:`int`]"),  # noqa: UP006
    ],
)
def test_class_name_with_generics(type_expression: object, expected: str) -> None:
    """
    Test the rendering of types, type variables and forward references.
    """
    assert _class_name_with_generics(type_expression) == expected


def test_class_name_with_generics_collapsed_module() -> None:
    """
    Test that collapsible submodules are replaced in the rendered class names.
    """
    assert (
        _class_name_with_generics(Container[int, str], {_MODULE: "short.path"})
        == ":obj:`~short.path.Container` [:class:`int`, :class:`str`]"
    )


@pytest.mark.skipif(
    sys.version_info >= (3, 14),
    reason="forward references are no longer cached in Python 3.14",
)
def test_class_name_with_generics_evaluated_forward_reference() -> None:
    """
    Test that an evaluated forward reference is rendered as the class it refers to.
    """

    # typing.List is the type expression under test, not a style choice
    def func(x: typing.List["Container[Any, Any]"]) -> None:  # noqa: UP006
        pass

    (forward_ref,) = typing.get_args(func.__annotations__["x"])
    assert isinstance(forward_ref, ForwardRef)

    assert _class_name_with_generics(forward_ref) == (":class:`.Container[Any, Any]`")

    # evaluating the forward reference resolves it
    typing.get_type_hints(func, globalns=globals())
    assert _class_name_with_generics(forward_ref) == (
        f":obj:`~{_MODULE}.Container` [:class:`~typing.Any`, :class:`~typing.Any`]"
    )


def _module_level_function(_module_level_function__x: int) -> int:
    return _module_level_function__x


def _rename_private_arguments(obj: object, *, bound_method: bool = False) -> None:
    RenamePrivateArguments().process(
        app=type("Sphinx", (object,), {})(), obj=obj, bound_method=bound_method
    )


def test_rename_private_arguments() -> None:
    """
    Test that mangled argument and variable names are restored in a method.

    The annotations and the code object are updated, so the signature shows the
    original names.
    """

    class Mangled:
        # the double underscore is the subject of the test (name mangling)
        def method(self, __x: int, y: str) -> int:  # noqa: PYI063
            __tmp = __x + len(y)
            return __tmp * 2

    function = Mangled.method
    assert function.__code__.co_varnames == (
        "self",
        "_Mangled__x",
        "y",
        "_Mangled__tmp",
    )

    _rename_private_arguments(function)

    assert function.__annotations__ == {"__x": int, "y": str, "return": int}
    assert function.__code__.co_varnames == ("self", "__x", "y", "__tmp")
    assert list(inspect.signature(function).parameters) == ["self", "__x", "y"]


def test_rename_private_arguments_public_names() -> None:
    """
    Test that methods without private names are left unchanged.
    """

    class Public:
        def method(self, x: int, __dunder__: str) -> int:
            return x + len(__dunder__)

    function = Public.method
    annotations = dict(function.__annotations__)
    code = function.__code__

    _rename_private_arguments(function)

    assert function.__annotations__ == annotations
    assert function.__code__ is code


def test_rename_private_arguments_bound_method() -> None:
    """
    Test that the annotations of a bound method are renamed, but not its code.

    The code object of a bound method is read-only, so only the shared annotations
    are updated.
    """

    class Bound:
        # the double underscore is the subject of the test (name mangling)
        def method(self, __x: int) -> int:  # noqa: PYI063
            return __x

    _rename_private_arguments(Bound().method, bound_method=True)

    assert Bound.method.__annotations__ == {"return": int, "__x": int}
    assert Bound.method.__code__.co_varnames == ("self", "_Bound__x")


def test_rename_private_arguments_ignored_objects() -> None:
    """
    Test that objects that are not functions, or that have no class, are skipped.
    """
    # module-level functions have no containing class
    _rename_private_arguments(_module_level_function)
    assert _module_level_function.__annotations__ == {
        "_module_level_function__x": int,
        "return": int,
    }

    # neither a function nor a bound method
    unchanged = type("Unchanged", (), {})
    attributes = dict(vars(unchanged))
    _rename_private_arguments(unchanged)
    assert vars(unchanged) == attributes

    # a bound method with no qualified name
    _rename_private_arguments(object(), bound_method=True)

    # a bound method with a qualified name, but neither annotations nor code
    fake = type("Fake", (), {})()
    fake.__qualname__ = "Mangled.method"
    _rename_private_arguments(fake, bound_method=True)
    assert not hasattr(fake, "__annotations__")


def test_rename_private_arguments_private_class() -> None:
    """
    Test that private names are restored in methods of a class with a private name.

    Python strips leading underscores from the class name when it mangles names, so
    ``__x`` in class ``_Private`` becomes ``_Private__x``.
    """

    class _Private:
        # the double underscore is the subject of the test (name mangling)
        def method(self, __x: int) -> int:  # noqa: PYI063
            return __x

    _rename_private_arguments(_Private.method)
    assert _Private.method.__annotations__ == {"__x": int, "return": int}


def test_rename_private_arguments_underscore_class() -> None:
    """
    Test that names are not renamed in a class whose name consists of underscores.

    Python does not mangle names in such a class, so ``_x`` is not a private name.
    """

    # a class named only of underscores is not mangled; that is the subject of the test
    class __:  # noqa: N801
        # an argument name of underscores only is not a private name either
        def method(self, _____x: int) -> int:  # noqa: PYI063
            return _____x

    function = __.method
    annotations = dict(function.__annotations__)
    _rename_private_arguments(function)
    assert function.__annotations__ == annotations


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
