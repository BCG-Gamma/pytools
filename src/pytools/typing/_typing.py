# Copyright (C) 2019-2026 Boston Consulting Group

"""
Implementation of unions.
"""

from __future__ import annotations

import functools
import itertools
import logging
import operator
import typing
from collections.abc import (
    AsyncGenerator,
    AsyncIterable,
    AsyncIterator,
    Awaitable,
    Collection,
    Container,
    Generator,
    ItemsView,
    Iterable,
    Iterator,
    KeysView,
    Mapping,
    MutableMapping,
    MutableSequence,
    MutableSet,
    Reversible,
    Sequence,
    ValuesView,
)
from collections.abc import Set as AbstractSet
from types import GenericAlias, NoneType, UnionType
from typing import (
    Any,
    Generic,
    Never,
    TypeAlias,
    TypeVar,
    cast,
    get_args,
    get_origin,
)

import typing_inspect as ti

from pytools.api import subsdoc

log = logging.getLogger(__name__)

__all__ = [
    "get_common_generic_base",
    "get_common_generic_subclass",
    "get_generic_bases",
    "get_generic_instance",
    "get_type_arguments",
    "isinstance_generic",
    "issubclass_generic",
]


#
# Type aliases
#

EllipsisType: TypeAlias = type(Ellipsis)  # type: ignore[valid-type]


#
# Type variables
#
# Naming convention used here:
# _ret for covariant type variables used in return positions
# _arg for contravariant type variables used in argument positions

T = TypeVar("T")


#
# Constants
#

#: The generic bases of classes in which they are not declared as generic bases, i.e.,
#: built-in containers (which are only registered as subclasses of the abstract base
#: classes in :mod:`collections.abc`) and the abstract base classes themselves.
#: Each generic base is given with the indices of the type arguments of the derived
#: class that it receives; missing type arguments are replaced by ``Any``.
_SPECIAL_GENERIC_BASES: dict[type, tuple[tuple[type, tuple[int, ...]], ...]] = {
    # built-in containers
    list: ((MutableSequence, (0,)),),
    # the type argument of a tuple is the (union of the) types of its elements
    tuple: ((Sequence, (0,)),),
    set: ((MutableSet, (0,)),),
    frozenset: ((AbstractSet, (0,)),),
    dict: ((MutableMapping, (0, 1)),),
    # abstract base classes
    Iterator: ((Iterable, (0,)),),
    AsyncIterator: ((AsyncIterable, (0,)),),
    Reversible: ((Iterable, (0,)),),
    Collection: ((Iterable, (0,)), (Container, (0,))),
    Sequence: ((Reversible, (0,)), (Collection, (0,))),
    MutableSequence: ((Sequence, (0,)),),
    AbstractSet: ((Collection, (0,)),),
    MutableSet: ((AbstractSet, (0,)),),
    Mapping: ((Collection, (0,)),),
    MutableMapping: ((Mapping, (0, 1)),),
}


#: The generic bases of non-generic classes that are registered as sequences of a fixed
#: element type, each with the element type, which is not part of the class itself.
_FIXED_ELEMENT_GENERIC_BASES: dict[type, tuple[type, type]] = {
    str: (Sequence, str),
    bytes: (Sequence, int),
    bytearray: (MutableSequence, int),
    range: (Sequence, int),
}


_IMMUTABLE_GENERIC_ALIASES = {
    AbstractSet,
    AsyncGenerator,
    AsyncIterable,
    AsyncIterator,
    Awaitable,
    Collection,
    Container,
    frozenset,
    Generator,
    ItemsView,
    Iterable,
    Iterator,
    KeysView,
    Reversible,
    Sequence,
    ValuesView,
}


#
# Classes
#


def get_common_generic_base(classes: Iterable[type[T]]) -> type[T]:
    """
    Get the most specific common type of the given objects.

    :param classes: the objects to get the common type of
    :return: the most specific common type
    """
    # Get the unique classes
    classes_unique = set(classes)

    # Iterate over the unique origin classes
    iter_classes = iter({get_origin(cls) or cls for cls in classes_unique})

    common_type: type[T] = next(iter_classes)
    for cls in iter_classes:
        cls_mro: list[type] = cls.mro()
        # find the first common base class
        for base in common_type.mro():
            if base in cls_mro:
                common_type = base
                break

    if not ti.is_generic_type(common_type):
        return common_type

    # For each generic class, get the generic instance of the common origin class
    common_type_generic = set(
        itertools.chain.from_iterable(
            get_generic_instance(cls, common_type) for cls in classes_unique
        )
    )

    if len(common_type_generic) > 1:
        raise TypeError(
            f"Cannot find a common generic base class; the common base origin class "
            f"{common_type.__name__} has multiple generic instances: "
            + ", ".join(map(str, common_type_generic))
        )

    return common_type_generic.pop()


def get_common_generic_subclass(classes: Iterable[type[T]]) -> type[T]:
    """
    Get the most general common subclass of the given classes.

    Selects the class from the given classes that is a subclass of all other classes.

    :param classes: the classes to get the common subclass of
    :return: the most general common subclass
    :raises TypeError: if the classes have no common subclass
    """
    # iterate over the classes, excluding duplicates
    iter_classes = iter(set(classes))

    # start with the first class
    try:
        common_class = next(iter_classes)
    except StopIteration:
        msg = "get_common_generic_subclass() requires at least one class, but got none"
        raise TypeError(msg) from None

    for cls in iter_classes:
        if issubclass_generic(cls, common_class):
            common_class = cls
        elif not issubclass_generic(common_class, cls):
            msg = (
                f"Classes {common_class.__name__} and {cls.__name__} have no common "
                "subclass"
            )
            raise TypeError(msg)
    return common_class


# the complexity of this function is accepted for now: the tests do not cover it
# well enough to refactor it safely
def get_generic_instance(subclass: type, base: type) -> list[type]:
    # noinspection GrazieInspection
    """
    Given a subclass and a generic base class, get the generic instances of the base.

    All type arguments are substituted along the class hierarchy.

    In most cases this will return a single generic instance, but in the case of
    multiple inheritance with different type arguments, it may return more than one.

    As an example, consider this generic class and its instance:

    .. code-block:: python

            class MyClass(Generic[T]):

                def __init__(self, value: T):
                    self.value = value

            class MySubclass(MyClass[int]):

                def __init__(self, value: int):
                    super().__init__(value)

    Calling ``get_generic_base_arguments(MyClass[float], MyClass)`` will yield
    ``MyClass[float]``.
    Calling ``get_generic_base_arguments(MySubclass, MyClass)`` will yield
    ``MyClass[int]``.

    :param subclass: the subclass for which to get the type arguments of the base class
    :param base: the base class for which to get the type arguments
    :return: the generic instances of the base class
    :raises TypeError: if arg base is not a generic class, or if arg subclass is not a
        subclass of arg base
    """
    if typing.get_origin(base) is not None and get_args(base):
        msg = f"arg base must not be a generic instance, but got {base}"
        raise TypeError(msg)

    if not issubclass(get_origin(subclass) or subclass, base):
        msg = f"Class {subclass.__name__} is not a subclass of {base.__name__}"
        raise TypeError(msg)

    base = _replace_deprecated_type(base)

    return list(
        # eliminate duplicates by converting to a set, then convert to a list
        set(_walk_bases(_replace_deprecated_type(subclass), base, bindings={}))
    )


def _apply_bindings(tp: TypeVar | type, bindings: dict[TypeVar, type]) -> type:
    # Substitute the type variables in a type argument with their bindings
    if isinstance(tp, TypeVar):
        # We have a type variable, apply bindings
        bound_type = bindings.get(tp)
        if bound_type is None:
            # If the type variable is not bound, try to derive the type from
            # constraints or bounds
            return _infer_type_var(tp)
        return bound_type
    if ti.is_generic_type(tp):
        # Recursively apply bindings to unbound parameters of the type argument
        bound_args: tuple[type, ...] = tuple(
            _apply_bindings(arg_, bindings) for arg_ in ti.get_parameters(tp)
        )
        return (
            cast(
                "type",
                tp[bound_args],  # type: ignore[index]
            )
            if bound_args
            else tp
        )
    # We have a concrete type, no need to apply bindings
    return tp


def _walk_bases(
    subclass: type, base: type, bindings: dict[TypeVar, type]
) -> Iterator[type]:
    # Walk the class hierarchy of the given subclass and yield the generic instances
    # of the given base, substituting type arguments along the way.
    # Unbound type variables in the bindings are inferred and added to the bindings.

    # infer types for unbound type variables
    parameters = ti.get_parameters(subclass)
    for param in parameters:
        if param not in bindings:
            bindings[param] = _infer_type_var(param)

    origin = get_origin(subclass) or subclass

    if origin is base:
        # We have found the generic base
        # Substitute parameter values
        args_subs = tuple(bindings[param] for param in parameters)
        yield subclass[args_subs] if args_subs else subclass  # type: ignore[index]
        return

    # Map bases to original bases
    base_to_orig = {
        get_origin(base_): base_
        for base_ in get_generic_bases(generic_instance=subclass)
    }
    # Get substitutions
    base_bindings = {
        param: _apply_bindings(arg, bindings)
        for param, arg in zip(
            ti.get_parameters(origin), get_args(subclass), strict=False
        )
    }
    # Get bases, substituting original bases where available; include generic bases
    # that are not actual bases, e.g., the abstract bases of built-in containers
    for base_ in dict.fromkeys((*origin.__bases__, *base_to_orig)):
        if base_ is not Generic:
            yield from _walk_bases(
                subclass=base_to_orig.get(base_, base_),
                base=base,
                bindings=base_bindings,
            )


def _get_special_case_args(origin: type, args: tuple[Any, ...]) -> tuple[Any, ...]:
    # Get the type arguments that a special case passes on to its generic bases
    if origin is tuple and args:
        if args[-1] is Ellipsis:
            # a tuple of variable length has a single element type
            return args[:1]
        # a tuple of fixed length is a sequence of the union of its element types
        return (functools.reduce(operator.or_, args),)
    return args


def get_generic_bases(*, generic_instance: type) -> tuple[type, ...]:
    """
    Get the generic bases of a class, covering some special cases.

    Extends typing_inspect.get_generic_bases to cover special cases for generic
    instances of generic aliases.

    Must be called with a generic instance, rather than a generic alias.

    - If the origin is a :class:`.Iterator`, return a generic instance of its base
      class, :class:`.Iterable`
    - If the origin is a :class:`.AsyncIterator`, return a generic instance of its base
      class, :class:`.AsyncIterable`
    - If the origin is a built-in container, such as :class:`list`, return generic
      instances of its abstract base classes in :mod:`collections.abc`
    - If the origin is a string, bytes, or range, return the :class:`.Sequence` of its
      element type

    :param generic_instance: the generic instance to get the generic bases of (note that
        this is not a non-generic type, as in the original function in
        :mod:`typing_inspect`)
    :return: the generic bases of the generic instance
    """
    generic_instance = _replace_deprecated_type(generic_instance)
    origin = get_origin(generic_instance) or generic_instance
    generic_bases: tuple[type, ...] = ti.get_generic_bases(origin)

    if generic_bases:
        # The typing_inspect implementation returned generic bases; return these
        return generic_bases

    fixed_element_base = _FIXED_ELEMENT_GENERIC_BASES.get(origin)
    if fixed_element_base is not None:
        # A non-generic sequence has a fixed element type
        sequence_base, element_type = fixed_element_base
        return (sequence_base[element_type],)  # type: ignore[index]

    special_generic_bases = _SPECIAL_GENERIC_BASES.get(origin)
    if special_generic_bases is not None:
        # Inherit generic arguments from the generic bases for an identified special
        # case
        args = _get_special_case_args(origin, typing.get_args(generic_instance))
        return tuple(
            special_base[
                tuple(args[i] if i < len(args) else Any for i in arg_indices)  # type: ignore[index]
            ]
            for special_base, arg_indices in special_generic_bases
        )

    # The origin is not a generic alias
    return ()


@subsdoc(pattern="Given a subclass", replacement="Given an object")
@subsdoc(pattern="generic instances", replacement="type arguments")
@subsdoc(
    pattern="single generic instance", replacement="single tuple of type arguments"
)
@subsdoc(pattern=r"\[float\]", replacement="(3.0)")
@subsdoc(pattern=r"MySubclass, MyClass", replacement="MySubclass(), MyClass")
@subsdoc(pattern=r":param subclass: the subclass", replacement=":param obj: the object")
@subsdoc(
    pattern=r":return: the generic instances of the base class",
    replacement=(
        ":return: the type arguments of the base class, each as a tuple of types"
    ),
    using=get_generic_instance,
)
def get_type_arguments(obj: object, base: type) -> list[tuple[type, ...]]:
    """See above."""
    return list(map(get_args, get_generic_instance(ti.get_generic_type(obj), base)))


def issubclass_generic(subclass: object, base: object) -> bool:
    """
    Check if a class is a subclass of a generic instance.

    That is, it is a subclass of the generic class, and has compatible type arguments.

    :param subclass: the (potentially generic) subclass to check
    :param base: the (potentially generic) base class to check against
    :return: ``True`` if the class is a subclass of the generic instance, ``False``
        otherwise
    """
    special_case = _issubclass_any_or_never(subclass, base)
    if special_case is not None:
        return special_case

    special_case = _issubclass_union_or_tuple(subclass, base)
    if special_case is not None:
        return special_case

    # Typehints can contain `None` as a shorthand for `NoneType`; replace it with the
    # actual type, and replace deprecated types in typing with their canonical
    # replacements in collections.abc
    subclass = _normalize_type(subclass)
    base = _normalize_type(base)

    # Get the non-generic origin of the base class
    base_origin = _get_origin_type(
        base,
        expected="arg 2 must be a type, type-like, or tuple of types or type-likes",
    )

    # If the non-generic origin of the subclass is not a subclass of the non-generic
    # origin of the base class, the subclass cannot be a subclass of the base class
    subclass_origin = _get_origin_type(
        subclass, expected="arg 1 must be a type or type-like"
    )
    if not issubclass(subclass_origin, base_origin):
        return False

    # If the base class is not a generic class, there are no type arguments to check
    if not ti.is_generic_type(base):
        if isinstance(base, GenericAlias):
            msg = f"Unsupported type construct: {base!r}"
            raise TypeError(msg)
        return True

    # both are types or type-likes at this point, as verified above
    return _type_arguments_compatible(
        _infer_generic_types(cast("type", subclass)),
        _infer_generic_types(cast("type", base)),
        base_origin=base_origin,
    )


def _issubclass_any_or_never(subclass: object, base: object) -> bool | None:
    # Handle the special cases of the types `Any` and `Never`; return None if neither
    # applies

    # As a special case, type `Any` is a superclass of anything
    if base is Any:
        return True
    if subclass is Any:
        return False

    # As a special case, type `Never` is a subclass of anything
    if subclass is Never:
        return True
    if base is Never:
        return False

    return None


def _issubclass_union_or_tuple(subclass: object, base: object) -> bool | None:
    # Handle the special cases of union types and tuples of base classes; return None
    # if neither applies

    # Special case: if the subclass is a union type, check if all types in the union are
    # subclasses of the base class
    if get_origin(subclass) in (typing.Union, UnionType):
        return all(issubclass_generic(arg, base) for arg in get_args(subclass))

    # Special case: if the base class is a union type, check if the subclass is a
    # subclass of at least one of the types in the union
    if get_origin(base) in (typing.Union, UnionType):
        return any(issubclass_generic(subclass, arg) for arg in get_args(base))

    # Special case: if the base class is a tuple, check if the subclass is a subclass of
    # at least one type in the tuple
    if isinstance(base, tuple):
        try:
            return any(issubclass_generic(subclass, arg) for arg in base)
        except TypeError as e:
            msg = (
                f"isinstance_generic() arg 2 must be a type, type-like, or tuple of "
                f"types or type-likes, but got {base!r}"
            )
            raise TypeError(msg) from e

    return None


def _normalize_type(tp: object) -> object:
    # replace `None` with `NoneType`, and deprecated types in typing with their
    # canonical replacements in collections.abc
    if tp is None:
        tp = NoneType
    return _replace_deprecated_type(tp)


def _get_origin_type(tp: object, *, expected: str) -> type:
    # get the non-generic origin of a type, or raise a TypeError if it is not a type
    origin = get_origin(tp) or tp
    if not isinstance(origin, type):
        msg = f"isinstance_generic() {expected}, but got {tp!r}"
        raise TypeError(msg)
    return origin


def _type_arguments_compatible(
    subclass: type, base: type, *, base_origin: type
) -> bool:
    # Check the type arguments at the level of the base class

    for base_generic in get_generic_instance(subclass, base_origin):
        args: tuple[type, ...] = get_args(base_generic)
        # Get the type parameters of the base class
        base_params: tuple[TypeVar | EllipsisType, ...] = _get_origin_parameters(base)
        # Get the type arguments of given base class
        base_args: tuple[type, ...] = get_args(base)
        # For each parameter and argument, check compatibility depending on the
        # variance of the parameter
        if not len(args) == len(base_params) == len(base_args):
            msg = (
                f"Expected the number of type arguments of {base_generic.__name__} to "
                f"match the number of type parameters of {base.__name__} and the "
                f"number of type arguments of {base_origin.__name__} itself, but got "
                f"{args}, {base_params} and {base_args}, respectively"
            )
            raise TypeError(msg)
        arg: type
        base_param: TypeVar | EllipsisType
        base_arg: type
        for arg, base_param, base_arg in zip(
            args, base_params, base_args, strict=False
        ):
            if not _type_argument_compatible(arg, base_param, base_arg, base=base):
                return False
    return True


def _type_argument_compatible(
    arg: type, base_param: TypeVar | EllipsisType, base_arg: type, *, base: object
) -> bool:
    # Check a single type argument against the corresponding type argument of the base
    # class, depending on the variance of the type parameter
    if isinstance(base_param, EllipsisType):  # pragma: no cover
        msg = f"Unexpected Ellipsis type parameter in base class: {base}"
        raise TypeError(msg)
    if base_param.__covariant__:
        return issubclass_generic(arg, base_arg)
    if base_param.__contravariant__:
        return issubclass_generic(base_arg, arg)
    return bool(arg == base_arg)


def isinstance_generic(obj: object, base: type) -> bool:
    """
    Check if an object is an instance of a generic instance.

    That is, it is a subclass of the generic class, and has compatible type arguments.

    :param obj: the object to check
    :param base: the generic class to check against
    :return: ``True`` if the object is an instance of the generic instance, ``False``
        otherwise
    """
    return issubclass_generic(ti.get_generic_type(obj), base)


#
# Auxiliary functions
#


def _infer_type_var(tp: TypeVar) -> type:
    # Derive the most specific type argument from a type variable based on its
    # constraints or bounds

    # First try to get the bound
    bound: type = ti.get_bound(tp)
    if bound is not None:
        return bound

    # Alternatively, try to get the constraints
    constraints = ti.get_constraints(tp)
    if len(constraints) > 1:
        msg = (
            f"Type variable {tp} has multiple constraints "
            f"{constraints}; cannot determine unique type argument"
        )
        raise TypeError(msg)
    if len(constraints) == 1:
        return constraints[0]

    # If no bound or constraints are available, return Any
    return Any


def _infer_generic_types(cls: type) -> type:
    """
    Ensure that a class has no unbound type variables.

    :param cls: the class to check
    """
    unbound_parameters: tuple[TypeVar, ...] = ti.get_parameters(cls)
    if unbound_parameters:
        return cast(
            "type",
            cls[tuple(map(_infer_type_var, unbound_parameters))],  # type: ignore[index]
        )
    return cls


def _get_origin_parameters(
    generic_instance: type,
) -> tuple[TypeVar | EllipsisType, ...]:
    """
    Get the type parameters of a generic instance.

    Handles special cases for generic aliases.

    :param generic_instance: the class to get the type parameters of
    :return: the type parameters of the class
    """
    # We do not support union types
    origin = get_origin(generic_instance)
    if origin in {typing.Union, typing.Optional}:
        msg = f"Union types are not supported: {generic_instance}"
        raise TypeError(msg)

    parameters: tuple[TypeVar | EllipsisType, ...] = ti.get_parameters(origin)

    # If parameters are defined, or we do not have a generic alias, return the
    # parameters
    if parameters or not isinstance(generic_instance, GenericAlias):
        return parameters

    # We have a generic alias; derive the type parameters from its arguments
    args = get_args(generic_instance)

    # We only support generic types, types, type variables, and Ellipsis as arguments;
    # raise an error if we encounter anything else
    if not all(
        ti.is_generic_type(arg) or isinstance(arg, (type, TypeVar)) or arg is Ellipsis
        for arg in args
    ):
        msg = f"Generic alias {generic_instance} has unsupported arguments: {args}"
        raise TypeError(msg)

    # Derive type variables from the arguments

    # Type variables are covariant for iteration types, red-only containers,
    # and tuples, unless they contain an Ellipsis
    if origin in _IMMUTABLE_GENERIC_ALIASES or (
        origin is tuple and Ellipsis not in args
    ):
        # noinspection PyTypeHints
        return tuple(TypeVar(f"T{i}", covariant=True) for i, arg in enumerate(args))
    if origin is Mapping:
        # Mapping is only covariant in the value type
        # noinspection PyTypeHints
        return TypeVar("KT"), TypeVar("VT", covariant=True)
    # noinspection PyTypeHints
    return tuple(
        Ellipsis if arg is Ellipsis else TypeVar(f"T{i}") for i, arg in enumerate(args)
    )


def _replace_deprecated_type(tp: T) -> T:
    """
    Replace deprecated types in :mod:`typing` with their canonical replacements.

    The replacements are defined in :mod:`collections.abc`.

    :param tp: the type to check and possibly replace
    :return: the original type, or the replacement type if the original type is
        deprecated
    """
    origin: type | None = get_origin(tp)
    if (
        # Check if the same type is defined in collections.abc
        origin is not None
        and tp.__module__ == "typing"
        and origin.__module__ == "collections.abc"
    ):
        log.warning(
            "Type typing.%s is deprecated; please use %s.%s instead",
            tp.__name__,  # type: ignore[attr-defined]
            origin.__module__,
            origin.__name__,
        )
        args: tuple[type, ...] = get_args(tp)
        if args:
            # If the type has arguments, apply the same arguments to the replacement
            return cast("T", origin[args])  # type: ignore[index]
        return cast("T", origin)
    return tp
