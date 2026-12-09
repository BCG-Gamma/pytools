# Copyright (C) 2019-2026 Boston Consulting Group

"""
Core implementation of :mod:`pytools.api`.
"""

import contextlib
import logging
import re
import sys
import warnings
from collections.abc import Callable, Collection, Iterable
from types import FunctionType
from typing import (
    Any,
    ForwardRef,
    TypeAlias,
    TypeVar,
    get_args,
    get_type_hints,
)

from typing_inspect import is_forward_ref

log = logging.getLogger(__name__)

__all__ = [
    "AllTracker",
    "get_public_alias_name",
    "get_public_aliases",
    "public_module_prefix",
    "update_forward_references",
]


#
# Type variables
#

T = TypeVar("T")
T_Collection = TypeVar("T_Collection", bound=Collection[Any])
T_Callable = TypeVar("T_Callable", bound=Callable[..., Any])
T_Iterable = TypeVar("T_Iterable", bound=Iterable[Any])
T_Type = TypeVar("T_Type", bound=type)


#
# The AllTracker, used to check that __all__ includes all publicly defined symbols
#


class AllTracker:
    """
    Track the global, public items defined in a module.

    Validates that all eligible items have been included in the ``__all__`` variable.

    Items will be tracked if:

    - their name does not start with an underscore character
    - they are defined after the :class:`.AllTracker` instance has been created

    The underlying idea (and widely used pattern in GAMMA packages) is to define all
    items in one or more private submodules, export all public items using the
    ``__all__`` keyword, and import them into a public package one level up
    (usually the package's ``__init__.py``).

    This ensures a clean namespace in the public package, uncluttered by any imports
    used in the private module.

    The tracker also performs additional checks to validate the eligibility of
    definitions for being exported:

    - constant definitions should not be exported, as this will pose difficulties
      with Sphinx documentation and - from an API design perspective - provides less
      context than defining constants inside classes
    - definitions exported from other modules should not be re-exported by the importing
      module

    These validation checks can be overridden if required in special cases.
    """

    #: if ``True``, automatically replace all forward
    #: type references in function annotations with the referenced classes;
    #: see :func:`.update_forward_references`
    update_forward_references: bool

    #: if ``True``, allow exporting public global constants in ``__all__``;
    #: these typically have no ``__module__`` or ``__doc__`` attributes and will
    #: not be properly rendered in generated documentation
    allow_global_constants: bool

    #: if ``True``, allow exporting definitions in ``__all__`` even if they have been
    #: imported from another module
    allow_imported_definitions: bool

    # noinspection PyShadowingNames
    def __init__(
        self,
        globals_: dict[str, Any],
        *,
        public_module: str | None = None,
        update_forward_references: bool = True,
        allow_global_constants: bool = False,
        allow_imported_definitions: bool = False,
    ) -> None:
        """
        :param globals_: the dictionary of global variables obtained by calling
            :meth:`.globals` in the current module scope
        :param public_module: full name of the public module that will export the items
            managed by this tracker
        :param update_forward_references: if ``True``, automatically replace all forward
            type references in function annotations with the referenced classes; see
            :func:`.update_forward_references`
            (default: ``True``)
        :param allow_global_constants: if ``True``, allow exporting public global
            constants in ``__all__``;
            these typically have no ``__module__`` or ``__doc__`` attributes and will
            not be properly rendered in generated documentation (default: ``False``)
        :param allow_imported_definitions: if ``True``, allow exporting definitions in
            ``__all__`` even if they have been imported from another module
            (default: ``False``)
        """  # noqa: D205
        self._globals = globals_
        self._imported = set(globals_.keys())

        try:
            self._module = module = globals_["__name__"]
        except KeyError:
            msg = "arg globals_ does not define module name in __name__"
            raise ValueError(msg) from None

        if not public_module:
            public_module = public_module_prefix(module)

        self.public_module = globals_["__publicmodule__"] = public_module

        self.update_forward_references = update_forward_references
        self.allow_global_constants = allow_global_constants
        self.allow_imported_definitions = allow_imported_definitions

    #: Full name of the public module that will export the items managed by this
    #: tracker.
    public_module: str

    def validate(self) -> None:
        """
        Validate that eligible items are listed in the ``__all__`` variable.

        Only items defined since the creation of this tracker are considered.

        :raise AssertionError: if ``__all__`` is not as expected, or if one or more
            definitions do not meet the required criteria to be exported (
        """
        all_expected = self.get_tracked()

        globals_ = self._globals

        if set(globals_.get("__all__", [])) != set(all_expected):
            msg = (
                "missing or unexpected all declaration, "
                f"expected:\n__all__ = {all_expected}"
            )
            raise AssertionError(msg)

        module = self._module
        public_module = self.public_module
        allow_global_constants = self.allow_global_constants
        forbid_imported_definitions = not self.allow_imported_definitions

        if self.update_forward_references:
            self._resolve_forward_references(all_expected)

        for name in all_expected:
            obj = globals_[name]

            # check that the object was defined locally
            try:
                obj_module = obj.__module__
            except AttributeError:
                if allow_global_constants:
                    obj_module = None
                else:
                    msg = f"exporting a global constant is not permitted: {obj!r}"
                    raise AssertionError(msg) from None

            if (
                forbid_imported_definitions
                and obj_module
                and obj_module != module
                # Special case: special types such as `Union` can be exported as part
                # of type aliases, so we allow them to be imported from other modules;
                # unions created using the `|` operator are defined in `types` up to
                # Python 3.13
                and obj_module not in ("typing", "types")
            ):
                msg = (
                    f"{_qualname(obj)} is exported by module {module} "
                    f"but defined in module {obj_module}; "
                    "remove it from __all__, or create the AllTracker with parameter "
                    "allow_imported_definitions=True"
                )
                raise AssertionError(msg)

            # set public module field
            # objects without a __dict__ will not permit setting the public module
            with contextlib.suppress(AttributeError):
                obj.__publicmodule__ = public_module

    def get_tracked(self) -> list[str]:
        """
        List the names of all locally tracked, public items.

        :return: the list of object names, sorted alphabetically
        """
        return sorted(filter(self._is_eligible, self._globals))

    def is_tracked(self, name: str, item: object) -> bool:
        """
        Check if the given item is tracked by this tracker under the given name.

        :param name: the name of the item in the tracker's global namespace
        :param item: the item referred to by the name
        :return: ``True`` if the given item is tracked by this tracker under the given
            name; ``False`` otherwise
        """
        try:
            return self._globals[name] is item and self._is_eligible(name)
        except KeyError:
            return False

    def _is_eligible(self, name: str) -> bool:
        # check if the given item is eligible for tracking by this tracker
        return not (name.startswith("_") or name in self._imported)

    def _resolve_forward_references(self, names: Iterable[str]) -> None:
        # resolve the forward references in the given tracked items
        globals_ = self._globals

        # names of type aliases that must not be substituted by their definition, so
        # that documentation refers to them by name
        exported_aliases = {
            name for name in names if self._is_type_alias(name=name, obj=globals_[name])
        }
        keep_unresolved = set(exported_aliases)

        # aliases exported by other modules are public too, so we also refer to
        # them by name
        keep_unresolved.update(self._get_imported_public_aliases())

        # string type aliases must be evaluated before we resolve any annotations
        # that refer to them
        self._resolve_string_aliases(keep_unresolved=keep_unresolved)

        # private recursive aliases cannot be substituted either
        keep_unresolved.update(
            self._find_recursive_aliases(keep_unresolved=keep_unresolved)
        )

        for name in names:
            obj = globals_[name]

            if name in exported_aliases:
                # an exported type alias is not substituted, but its own forward
                # references are resolved, except for references to other
                # exported or recursive aliases; aliases imported from other
                # modules have already been processed
                if id(obj) not in _PUBLIC_ALIASES:
                    globals_[name] = obj = self._evaluate_type_alias(
                        alias=obj, keep_unresolved=keep_unresolved
                    )
                    _PUBLIC_ALIASES[id(obj)] = (obj, f"{self.public_module}.{name}")
            else:
                # update forward references in annotations
                update_forward_references(obj, keep_unresolved=keep_unresolved)

    def _evaluate_type_alias(
        self, alias: object, keep_unresolved: Collection[str] = ()
    ) -> object:
        # evaluate a type alias by creating a dummy class with a field annotation
        # so we can use get_type_hints() to resolve the forward reference;
        # references to the names in keep_unresolved are not resolved

        # define the dummy name we'll use for the field we'll annotate
        dummy_field = "x"
        # create a dummy class with a field annotation
        cls = type(
            "ClassWithTypeAlias",
            (),
            {"__annotations__": {dummy_field: alias}},
        )
        # get the type hints for the class and return the evaluated type alias
        # from the dummy field
        return get_type_hints(
            cls,
            globalns=self._globals,
            localns=_unresolved_namespace(None, keep_unresolved),
        )[dummy_field]

    def _get_imported_public_aliases(self) -> set[str]:
        # Get the names of type aliases that were imported into this module from
        # another module that exports them. Aliases defined in this module are
        # annotated as type aliases, which sets them apart from imported ones.
        globals_ = self._globals
        annotations = self._get_module_annotations()
        return {
            name
            for name in self._imported
            if id(globals_.get(name)) in _PUBLIC_ALIASES
            and not self._is_type_alias_annotation(annotations.get(name))
        }

    def _is_type_alias(self, name: str, obj: object) -> bool:
        # check if a global variable is a type alias: it is either annotated as such,
        # or it is a forward reference or a type with arguments
        annotation = self._get_module_annotations().get(name)
        return (
            self._is_type_alias_annotation(annotation)
            or is_forward_ref(obj)
            or bool(get_args(obj))
        )

    def _resolve_string_aliases(self, keep_unresolved: Collection[str]) -> None:
        # Evaluate type aliases that are defined as plain strings, e.g.,
        # `Alias: TypeAlias = "A | B[C]"`.
        # Left as strings, these cannot be combined with other types in annotations,
        # e.g., `Alias | Sequence[Alias]` would raise a TypeError.
        # The aliases may be private, or defined before this tracker was created, so
        # we inspect all annotated globals, not only the tracked ones.
        globals_ = self._globals
        for name, annotation in self._get_module_annotations().items():
            if self._is_type_alias_annotation(annotation):
                value = globals_.get(name)
                if isinstance(value, str):
                    globals_[name] = self._evaluate_type_alias(
                        alias=value, keep_unresolved=keep_unresolved
                    )

    def _find_recursive_aliases(self, keep_unresolved: Collection[str]) -> set[str]:
        # Find private type aliases that refer to themselves, directly or indirectly.
        # These cannot be substituted by their definition, so we warn and keep
        # references to them unresolved.
        # An alias is recursive if its evaluation leaves forward references to names
        # other than the aliases we keep unresolved anyway.
        globals_ = self._globals
        recursive: set[str] = set()
        for name, annotation in self._get_module_annotations().items():
            if name in keep_unresolved or not self._is_type_alias_annotation(
                annotation
            ):
                continue
            value = globals_.get(name)
            if value is None or isinstance(value, str):
                continue
            evaluated = self._evaluate_type_alias(
                alias=value, keep_unresolved=keep_unresolved
            )
            if any(
                ref not in keep_unresolved for ref in _get_forward_references(evaluated)
            ):
                recursive.add(name)
                warnings.warn(
                    f"type alias {name} in module {self._module} is recursive and "
                    "will not be substituted by its definition in annotations",
                    stacklevel=3,
                )
        return recursive

    def _get_module_annotations(self) -> dict[str, Any]:
        # get the annotations of the global variables in this tracker's module
        annotations: dict[str, Any] | None = self._globals.get("__annotations__")

        if annotations is None and sys.version_info >= (3, 14):
            # annotations are evaluated lazily and have not been accessed yet
            # annotationlib only exists on Python 3.14 and later
            import annotationlib  # noqa: PLC0415

            module = sys.modules.get(self._module)
            if module is not None:
                annotations = annotationlib.get_annotations(
                    module, format=annotationlib.Format.FORWARDREF
                )

        return annotations or {}

    @staticmethod
    def _is_type_alias_annotation(annotation: object) -> bool:
        # check if the annotation of a global variable is `TypeAlias`; the annotation
        # is a string if the module uses `from __future__ import annotations`
        return annotation is TypeAlias or (
            isinstance(annotation, str)
            and annotation.rsplit(".", 1)[-1].strip() == "TypeAlias"
        )

    def __getitem__(self, name: str) -> object:
        # get a tracked item by name

        item = self._globals[name]
        if self._is_eligible(name=name):
            return item
        raise KeyError(name)


# regular expression to extract the public prefix of a private module
# this is the module path up to the first submodule with a leading underscore
# noinspection RegExpUnnecessaryNonCapturingGroup
__RE_PUBLIC_MODULE = re.compile(
    # start of match group for the public part of the module path
    r"("
    # first module component must not start with '_')
    r"(?:[a-zA-Z]\w+)"
    # then as many path components as can be matched non-greedily …)
    r"(?:\.\w+)*?"
    # but when we hit the first private path component, we stop matching the
    # public part of the path …
    r")"
    # … and match the rest as the private path
    r"(?:\._\w*(?:\.\w+)*)?"
)


def public_module_prefix(module_name: str) -> str:
    """
    Get the public prefix of the given module name.

    A module name is composed of one or more identifiers, separated by ``.`` operators.
    The public prefix is the module name including all identifiers up to, and excluding,
    the first identifier starting with an underscore character (``_``) .
    If there is no such identifier, then the public prefix is the same as the full
    module name.
    If the first identifier starts with a ``_``, then the public prefix is not defined.

    For example:

    - the public module prefix of ``a.b._c.d._e`` is ``a.b``
    - the public module prefix of ``a.b`` is ``a.b``
    - the public module prefix of ``_a.b.c`` is undefined

    :param module_name: the module name for which to get the public prefix
    :return: the public prefix
    :raise ValueError: the public prefix is undefined
    """
    match = __RE_PUBLIC_MODULE.fullmatch(module_name)
    if not match:
        msg = f"cannot infer public module path from module {module_name}"
        raise ValueError(msg)
    return match[1]


#
# Ensure all symbols introduced below are included in __all__
#

__tracker = AllTracker(globals())
# we forget that class AllTracker itself is already defined, because we want to include
# it in the __all__ statement
# SLF001: the tracker is a module-level helper of this module, and the symbols defined
# above are not imports, so the module adjusts the tracker's record of imports directly
__tracker._imported.remove(AllTracker.__name__)  # noqa: SLF001
# the tracker is private to this module, as documented above
__tracker._imported.remove(public_module_prefix.__name__)  # noqa: SLF001


def update_forward_references(
    obj: type | FunctionType,
    *,
    globals_: dict[str, Any] | None = None,
    keep_unresolved: Collection[str] = (),
) -> None:
    """
    Replace all forward references with their referenced classes.

    :param obj: a function or class
    :param globals_: a global namespace to search the referenced classes in (optional)
    :param keep_unresolved: names of type aliases that should not be replaced with
        their definition, so that annotations refer to them by name (optional)
    """
    try:
        my_module = obj.__module__
    except AttributeError:
        # the object cannot be a type or function; no action required
        return

    # keep track of classes we already visited to prevent infinite recursion
    visited: set[type] = set()

    def _update(
        _obj: type | FunctionType, local_ns: dict[str, Any] | None = None
    ) -> None:
        if isinstance(_obj, type) and _obj.__module__ == my_module:
            if _obj not in visited:
                visited.add(_obj)
                local_ns = dict(_obj.__dict__)
                for member in vars(_obj).values():
                    _update(member, local_ns=local_ns)
                _resolve_annotations(
                    _obj, local_ns, globals_=globals_, keep_unresolved=keep_unresolved
                )

        elif isinstance(_obj, FunctionType) and _obj.__module__ == my_module:
            _resolve_annotations(
                _obj, local_ns, globals_=globals_, keep_unresolved=keep_unresolved
            )

    _update(obj)


def _resolve_annotations(
    obj: type | FunctionType,
    local_ns: dict[str, Any] | None,
    *,
    globals_: dict[str, Any] | None,
    keep_unresolved: Collection[str],
) -> None:
    # replace the forward references in the annotations of the given class or function
    # with the classes they refer to

    # unwrap the object to get the underlying function, if applicable
    while isinstance(obj, FunctionType):
        try:
            obj = obj.__wrapped__  # type: ignore[attr-defined]
        except AttributeError:
            break
    annotations = get_type_hints(
        obj,
        globalns=getattr(obj, "__globals__", globals_),
        localns=_unresolved_namespace(local_ns, keep_unresolved),
    )
    if annotations:
        obj.__annotations__ = annotations


# the type aliases exported by all modules validated so far, by object id, with their
# fully qualified public names; holding the objects prevents their ids from being
# reused
_PUBLIC_ALIASES: dict[int, tuple[object, str]] = {}


def _unresolved_namespace(
    local_ns: dict[str, Any] | None, keep_unresolved: Collection[str]
) -> dict[str, Any] | None:
    # Extend a local namespace for resolving forward references with the given names
    # evaluating to forward references to themselves; resolution then stops at these
    # names, and annotations keep referring to them by name.
    if not keep_unresolved:
        return local_ns
    return {
        **(local_ns or {}),
        **{name: ForwardRef(name) for name in keep_unresolved},
    }


def _get_forward_references(type_: object) -> Iterable[str]:
    # recursively get the names of all forward references in a type
    if isinstance(type_, ForwardRef):
        yield type_.__forward_arg__
    else:
        for arg in get_args(type_):
            yield from _get_forward_references(arg)


def get_public_alias_name(alias: object) -> str | None:
    """
    Get the fully qualified public name of an exported type alias.

    Only type aliases exported by modules that use an :class:`.AllTracker`, and which
    have been validated by the tracker, are known by name.

    :param alias: the object to look up
    :return: the fully qualified public name of the alias, e.g.,
        ``pytools.repr.JsonLike``; ``None`` if the object is not an exported alias
    """
    try:
        registered_alias, name = _PUBLIC_ALIASES[id(alias)]
    except KeyError:
        return None
    # guard against ids that were reused for a different object
    return name if registered_alias is alias else None


def get_public_aliases(public_module: str) -> dict[str, object]:
    """
    Get the type aliases exported by a public module.

    See :func:`get_public_alias_name` for the aliases that are known.

    :param public_module: the full name of the public module, e.g., ``pytools.repr``
    :return: the exported type aliases by name, in alphabetical order
    """
    prefix = f"{public_module}."
    return {
        name[len(prefix) :]: alias
        for alias, name in sorted(_PUBLIC_ALIASES.values(), key=lambda item: item[1])
        if name.startswith(prefix) and "." not in name[len(prefix) :]
    }


__tracker.validate()


#
# Auxiliary functions
#


def _qualname(_obj: object) -> str:
    name: str

    try:
        name = _obj.__qualname__  # type: ignore[attr-defined]
    except AttributeError:
        try:
            name = _obj.__name__  # type: ignore[attr-defined]
        except AttributeError:
            name = repr(_obj)

    return name
