# Copyright (C) 2019-2026 Boston Consulting Group

"""
Implementation of sphinx utility callbacks specific to building Gamma documentation.
"""

from __future__ import annotations

import collections.abc
import contextlib
import importlib
import inspect
import itertools
import logging
import re
import sys
import typing
from abc import ABCMeta, abstractmethod
from collections.abc import Callable, Generator, Iterable, Mapping
from inspect import getattr_static
from re import Pattern
from types import CodeType, FunctionType, GenericAlias, MethodType, UnionType
from typing import (
    Any,
    Final,
    ForwardRef,
    Generic,
    TypeVar,
    Union,
    cast,
    get_type_hints,
)

import typing_inspect
from typing_extensions import override

from pytools.api import (
    AllTracker,
    get_public_alias_name,
    get_public_aliases,
    inheritdoc,
    public_module_prefix,
    subsdoc,
    update_forward_references,
)
from pytools.meta import SingletonABCMeta
from pytools.sphinx import (
    AutodocBeforeProcessSignature,
    AutodocProcessDocstring,
    AutodocProcessSignature,
    AutodocSkipMember,
    ObjectDescriptionTransform,
)

try:
    # import sphinx classes if available ...
    from docutils.nodes import Element, Text
    from sphinx.application import Sphinx
except ImportError:
    # ... otherwise mock them up

    # noinspection PyMissingOrEmptyDocstring,PyUnusedLocal,SpellCheckingInspection
    class _Element:
        children: list[Element]
        attributes: dict[str, Any]

        # the arguments are unused on purpose: this mock of the docutils class only
        # raises an error, but must accept the arguments of the class it replaces
        def __init__(self, *args: Any, **kwargs: Any) -> None:  # noqa: ARG002
            msg = "docutils package is not installed"
            raise TypeError(msg)

        def replace(self, old: Element, new: Element) -> None: ...

    # noinspection PyMissingOrEmptyDocstring,SpellCheckingInspection
    class _Text(_Element):
        rawsource: str

        # noinspection SpellCheckingInspection
        def astext(self) -> str:  # type: ignore[empty-body]
            ...

    Sphinx = type("Sphinx", (object,), {})
    Element = _Element
    Text = _Text


#
# Constants
#


log = logging.getLogger(__name__)


#
# Exported names
#

__all__ = [
    "AddInheritance",
    "CollapseModulePaths",
    "CollapseModulePathsInDocstring",
    "CollapseModulePathsInSignature",
    "CollapseModulePathsInXRef",
    "DocumentTypeAliases",
    "RenamePrivateArguments",
    "Replace3rdPartyDoc",
    "ResolveTypeVariables",
    "SkipIndirectImports",
    "TrackCurrentClass",
    "UpdateForwardReferences",
    "format_type_alias",
]

#
# Type variables
#

method_descriptor: type[Any] = type(str.startswith)
wrapper_descriptor: type[Any] = type(str.__add__)
internal_function_or_method: type[Any] = type(iter)


#
# Constants
#

METHOD_TYPE_DYNAMIC = 0
METHOD_TYPE_STATIC = 1
METHOD_TYPE_CLASS = 2


#
# Ensure all symbols introduced below are included in __all__
#

__tracker = AllTracker(globals())


@inheritdoc(match="""See superclass.""")
class AddInheritance(AutodocProcessDocstring):
    """
    Add list of base classes as the first line of the docstring.

    Ignore builtin classes and classes that have already been visited once before.
    """

    def __init__(self, collapsible_submodules: Mapping[str, str]) -> None:
        """
        :param collapsible_submodules: mapping of submodule paths to shorter
            *(collapsed)* versions they should be replaced with
        """  # noqa: D205
        super().__init__()
        self.collapsible_submodules = collapsible_submodules

        #: Dict mapping visited classes to their unprocessed docstrings.
        self._visited: dict[type, str] = {}

    #: Field directive for base classes.
    F_BASES = ":bases:"
    #: Field directive for generic types.
    F_GENERICS = ":generic types:"
    #: Field directive for metaclasses.
    F_METACLASSES = ":metaclasses:"

    @override
    def process(
        self,
        app: Sphinx,
        what: str,
        name: str,
        obj: object,
        options: object,
        lines: list[str],
    ) -> None:
        """See superclass."""
        if what != "class":
            return

        # add bases and generics documentation to class

        # generate the RST for bases and generics
        class_ = cast("type", obj)

        _current_lines = "\n".join(lines)
        try:
            _seen_lines = self._visited[class_]
            if _current_lines != _seen_lines:
                # we are seeing another part of the docstring, probably in __init__
                # vs. the class docstring;
                # ignore this to prevent adding the same content at two places
                return
        except KeyError:
            # we are seeing a class for the first time; store its content, so we can
            # detect and allow repeat visits
            self._visited[class_] = _current_lines

        bases_lines: list[str] = [""]

        bases: list[type] = _get_minimal_bases(class_)
        if bases:
            base_names = (self._class_name_with_generics(base) for base in bases)
            bases_lines.append(f"{AddInheritance.F_BASES} {', '.join(base_names)}")

        generics: list[str] = self._get_generics(class_)
        if generics:
            bases_lines.append(f"{AddInheritance.F_GENERICS} {', '.join(generics)}")

        metaclasses: list[str] = self._get_metaclasses(class_)
        if metaclasses:
            bases_lines.append(
                f"{AddInheritance.F_METACLASSES} {', '.join(metaclasses)}"
            )

        bases_lines.append("")

        # insert this after the intro text, and before class parameters

        self._insert_bases_lines(bases_lines, lines)

    @staticmethod
    def _insert_bases_lines(bases_lines: list[str], lines: list[str]) -> None:
        def _insert_position() -> int:
            for n, line in enumerate(lines):
                if re.match(r"\s*:\w+(?:\s+\w+)*:", line) and (
                    n == 0 or not lines[n - 1].strip()
                ):
                    return n
            return len(lines)

        if len(bases_lines) > 0:
            pos = _insert_position()
            lines[pos:pos] = bases_lines

    def _class_module(self, cls: object) -> str:
        module_name: str = public_module_prefix(cls.__module__)

        # return the collapsed submodule if it exists,
        # else return the unchanged module name
        return self.collapsible_submodules.get(module_name, module_name)

    def _full_name(self, cls: object) -> str:
        # get the full name of the class, including the module prefix
        return f"{self._class_module(cls)}.{_class_name(cls)}"

    def _class_name_with_generics(self, cls: object) -> str:
        if isinstance(cls, TypeVar):
            return str(cls)

        if isinstance(cls, list):
            # the parameter list of a callable, e.g., the [int] in Callable[[int], str]
            return f"[{', '.join(self._class_name_with_generics(c) for c in cls)}]"

        if isinstance(cls, ForwardRef):
            forward_arg = cls.__forward_arg__
            cls = _forward_ref_value(cls)
            if cls is _UNRESOLVED:
                return _class_tag(forward_arg, is_local=True)

        if not hasattr(cls, "__module__"):
            return _class_tag(str(cls))

        if cls.__module__ in ("__builtin__", "builtins"):
            return _class_tag(cls.__name__)  # type: ignore[attr-defined]

        generic_args = [
            self._class_name_with_generics(arg) for arg in typing.get_args(cls)
        ]

        generic_arg_str = f" [{', '.join(generic_args)}]" if generic_args else ""

        return (
            _class_tag(
                self._full_name(cls), is_class=isinstance(cls, type), is_short=True
            )
            + generic_arg_str
        )

    def _typevar_name(self, cls: TypeVar) -> str:
        if isinstance(cls, TypeVar):
            args: list[str] = [
                self._class_name_with_generics(c)
                for c in getattr(cls, "__constraints__", ())
            ]
            if getattr(cls, "__bound__", None):
                args.append(f"bound= {self._class_name_with_generics(cls.__bound__)}")
            return f"{cls}({', '.join(args)})" if args else str(cls)
        return str(cls)

    def _get_generics(self, child_class: type) -> list[str]:
        return list(
            itertools.chain.from_iterable(
                (self._typevar_name(arg) for arg in typing.get_args(base))
                for base in _get_generic_bases(child_class)
                if typing.get_origin(base) is Generic
            )
        )

    def _get_metaclasses(self, class_: type) -> list[str]:
        return [
            self._class_name_with_generics(meta_)
            for meta_ in _get_bases(type(class_), include_subclass=True)
            if meta_ is not type
        ]


class CollapseModulePaths(metaclass=ABCMeta):
    """
    Replace private module paths with their public prefix.

    This allows object references to be matched by *intersphinx*.
    """

    # matches a full name of an object, including the preceding module path with at
    # least one private submodule (starting with a "_") directly preceding the item
    # name
    __RE_PRIVATE_MODULE_AND_ITEM = re.compile(
        r"\b(?# we start with a word break so we match full words)"
        r"(?# public module path)(\w+(?:\.\w+)*?)"
        r"(?# private module path)((?:\._\w+)+)"
        r"\."
        r"(?# item name)(\w+(?![.\w]))"
    )

    def __init__(
        self,
        collapsible_submodules: Mapping[str, str],
        *,
        collapse_private_modules: bool = True,
    ) -> None:
        """
        :param collapsible_submodules: mapping from module paths to their public
            prefix, e.g., ``{"pandas.core.frame": "pandas"}``
        :param collapse_private_modules: if ``True``, collapse module sub-paths
            consisting of one or more protected modules (i.e. the module name starts
            with an underscore)
        """  # noqa: D205
        super().__init__()
        self._classes_visited: set[type] = set()

        col = [
            self._make_substitution_pattern(old.replace(".", r"\."), new)
            for old, new in collapsible_submodules.items()
        ]

        self._intersphinx_collapsible_prefixes: list[tuple[Pattern[str], str]] = col
        self._collapse_private_modules = collapse_private_modules

    @abstractmethod
    def _make_substitution_pattern(
        self, old: str, new: str
    ) -> tuple[Pattern[str], str]:
        # create the regex substitution rule given a raw match and replacement patterns
        pass

    def collapse_module_paths(self, line: str) -> str:
        """
        In the given line, replace all module paths with their collapsed version.

        :param line: the line in which to collapse module paths
        :return: the resulting line with collapsed module paths
        """
        if self._collapse_private_modules:
            line = self._collapse_private_module_paths(line)

        for expanded, collapsed in self._intersphinx_collapsible_prefixes:
            line = expanded.sub(collapsed, line)

        return line

    @staticmethod
    def _collapse_private_module_paths(line: str) -> str:
        for (
            # e.g., "pytools.expression"
            public_module_path,
            # e.g., "._expression"
            private_module_path,
            # e.g., "Expression"
            item_name,
        ) in CollapseModulePaths.__RE_PRIVATE_MODULE_AND_ITEM.findall(line):
            module_path = public_module_path + private_module_path
            collapsed_path = public_module_path
            try:
                module = importlib.import_module(name=module_path)
                item = vars(module)[item_name]
                collapsed_path = item.__publicmodule__
            except KeyError:
                pass
            except AttributeError:
                pass
            except ModuleNotFoundError:
                pass

            line = line.replace(
                f"{module_path}.{item_name}", f"{collapsed_path}.{item_name}"
            )

        return line


@inheritdoc(match="""See superclass.""")
class CollapseModulePathsInDocstring(CollapseModulePaths, AutodocProcessDocstring):
    """
    Replace private module paths in docstrings with their public prefix.

    This allows object references to be matched by *intersphinx*.
    """

    @override
    def process(
        self,
        app: Sphinx,
        what: str,
        name: str,
        obj: object,
        options: object,
        lines: list[str],
    ) -> None:
        """See superclass."""
        for i, line in enumerate(lines):
            lines[i] = self.collapse_module_paths(line)

    def _make_substitution_pattern(
        self, old: str, new: str
    ) -> tuple[Pattern[str], str]:
        return re.compile(f"(`~?){old}"), f"\\1{new}"


@inheritdoc(match="""See superclass.""")
class CollapseModulePathsInSignature(CollapseModulePaths, AutodocProcessSignature):
    """
    Replace private module paths in signatures with their public prefix.

    This allows object references to be matched by *intersphinx*.
    """

    @override
    def process(
        self,
        app: Sphinx,
        what: str,
        name: str,
        obj: object,
        options: object,
        signature: str | None,
        return_annotation: str | None,
    ) -> tuple[str | None, str | None] | None:
        """See superclass."""
        if signature or return_annotation:
            return (
                self.collapse_module_paths(signature) if signature else None,
                (
                    self.collapse_module_paths(return_annotation)
                    if return_annotation
                    else None
                ),
            )

        return None

    def _make_substitution_pattern(
        self, old: str, new: str
    ) -> tuple[Pattern[str], str]:
        return re.compile(old), new


@inheritdoc(match="""See superclass.""")
class CollapseModulePathsInXRef(ObjectDescriptionTransform, CollapseModulePaths):
    # noinspection GrazieInspection
    """
    Replace private module paths in cross-references with their public prefix.

    This allows object references to be matched by *intersphinx*, and makes module paths
    correspond to what users are expected to use in their code.
    """

    # noinspection SpellCheckingInspection
    @override
    def process(
        self, app: Sphinx, domain: str, objtype: str, contentnode: Element
    ) -> None:
        """See superclass."""
        if domain == "py" and objtype == "class":
            self._process_children(contentnode)

    def _process_children(self, parent_node: Element) -> None:
        self._process_child(parent_node)
        try:
            children: Iterable[Element] = parent_node.children
        except AttributeError:
            # parent node is not an Element instance
            return
        for child_node in children:
            self._process_children(child_node)

    def _process_child(self, content_node: Element) -> None:
        if type(content_node).__name__ == "pending_xref" and tuple(
            type(c).__name__ for c in content_node.children
        ) == ("Text",):
            text_node: Text = cast("Text", content_node.children[0])
            text = text_node.astext()
            text_collapsed: str = self.collapse_module_paths(text)
            if text_collapsed != text:
                text_collapsed = text_collapsed.replace(
                    f"{content_node.attributes['py:module']}.", ""
                )
                content_node.replace(
                    old=text_node,
                    new=type(text_node)(
                        data=text_collapsed, rawsource=text_node.rawsource
                    ),
                )

    def _make_substitution_pattern(
        self, old: str, new: str
    ) -> tuple[Pattern[str], str]:
        return re.compile(old), new


@inheritdoc(match="""See superclass.""")
class SkipIndirectImports(AutodocSkipMember, metaclass=SingletonABCMeta):
    """
    Skip members imported by a private package.
    """

    @override
    def process(
        self,
        app: Sphinx,
        what: str,
        name: str,
        obj: object,
        skip: bool,
        options: object,
    ) -> bool | None:
        """See superclass."""
        if not skip and what == "module" and name.startswith("_"):
            log.info("skipping: %s: %s", what, name)
            return False

        return None


@inheritdoc(match="""See superclass.""")
class Replace3rdPartyDoc(AutodocProcessDocstring, metaclass=SingletonABCMeta):
    """
    Replace 3rd party docstrings with a reference to the 3rd party documentation.

    This is necessary for methods and attributes inherited from 3rd party packages,
    as these might use an incompatible format for docstrings.
    """

    __RE_ROOT_PACKAGE = re.compile(r"\w+(?=\.)")

    __RST_DIRECTIVE: Final = {
        "module": "mod",
        "class": "class",
        "exception": "exception",
        "function": "func",
        "method": "meth",
        "attribute": "attr",
        "property": "attr",
    }

    @override
    def process(
        self,
        app: Sphinx,
        what: str,
        name: str,
        obj: object,
        options: object,
        lines: list[str],
    ) -> None:
        """See superclass."""
        if what == "attribute":
            # we cannot determine docstrings for attributes, as the object represents
            # the value of the attribute, and not the attribute itself
            mod_obj_attr = name.rsplit(".", 2)
            # a name of the form module.object.attribute has three parts
            if len(mod_obj_attr) == 3:  # noqa: PLR2004
                mod_name, obj_name, _ = mod_obj_attr
                obj = getattr(importlib.import_module(mod_name), obj_name)
            else:
                log.debug("could not determine module for %s", name)
                return

        elif what == "property":
            obj = cast("property", obj).fget

        try:
            # if the object has an __objclass__ attribute, use that to determine the
            # module
            obj_module = getattr(obj, "__objclass__", obj).__module__
        except AttributeError:
            log.debug("could not determine module for %s", name)
            return

        name_root_package = self.__root_package(name)
        obj_root_package = self.__root_package(obj_module) if obj_module else None

        if name_root_package != obj_root_package:
            # replace 3rd party docstring with cross-reference

            directive = Replace3rdPartyDoc.__RST_DIRECTIVE.get(what, what)

            if not isinstance(
                obj,
                (
                    FunctionType,
                    MethodType,
                    method_descriptor,
                    wrapper_descriptor,
                    internal_function_or_method,
                ),
            ):
                log.warning("%r:%s is not a function or method", obj, type(obj))
                return

            if not obj_module or obj_module == "builtins":
                full_name = obj.__qualname__
            else:
                full_name = f"{public_module_prefix(obj_module)}.{obj.__qualname__}"

            del lines[:]
            lines.append(f"See :{directive}:`{full_name}`")

    @staticmethod
    def __root_package(name: str) -> str:
        root_package_match = Replace3rdPartyDoc.__RE_ROOT_PACKAGE.match(name)
        return root_package_match[0] if root_package_match else ""


#
# auxiliary functions
#


def _get_bases(subclass: type, *, include_subclass: bool) -> Generator[type]:
    # get the names of the immediate base classes of arg _subclass

    visited_classes: set[type] = set()

    def _inner(_subclass: type, *, _include_subclass: bool) -> Generator[type]:
        # ensure we have the non-generic origin class
        _subclass = typing.get_origin(_subclass) or _subclass

        if _subclass in visited_classes:
            return
        visited_classes.add(_subclass)

        # get the base classes; try generic bases first then fall back to regular
        # bases
        base_classes: tuple[type, ...] = (
            _get_generic_bases(_subclass) or _subclass.__bases__
        )

        # include the _subclass itself in the list of bases, if requested
        if _include_subclass:
            # noinspection PyTypeChecker
            base_classes = (_subclass, *base_classes)

        # get the names of all base classes; go up the class hierarchy in case of
        # hidden classes
        for base in base_classes:
            # exclude object and Generic types
            if base is object or typing.get_origin(base) is Generic:
                continue

            # exclude protected classes
            elif _class_name(base).startswith("_"):
                yield from _inner(base, _include_subclass=False)

            # all other classes will be listed as bases
            else:
                yield base

    return _inner(subclass, _include_subclass=include_subclass)


def _get_minimal_bases(class_: type) -> list[type]:
    bases_with_origin = [
        (base, typing.get_origin(base) or base)
        for base in set(_get_bases(class_, include_subclass=False))
    ]
    return [
        base
        for base, origin in bases_with_origin
        if not any(
            origin is not other and issubclass(other, origin)
            for _, other in bases_with_origin
        )
    ]


#: Marker for a forward reference that cannot be resolved to a value.
_UNRESOLVED = object()


def _forward_ref_value(forward_ref: ForwardRef) -> object:
    # Get the value a forward reference refers to, or _UNRESOLVED if it has not been
    # resolved
    if sys.version_info >= (3, 14):
        # ForwardRef no longer caches its value; evaluate it on demand, and
        # get the unresolved reference back if it cannot be evaluated
        # annotationlib only exists on Python 3.14 and later
        import annotationlib  # noqa: PLC0415

        value = forward_ref.evaluate(format=annotationlib.Format.FORWARDREF)
        return _UNRESOLVED if isinstance(value, ForwardRef) else value

    if forward_ref.__forward_evaluated__:
        return forward_ref.__forward_value__
    return _UNRESOLVED


def _class_tag(
    name: str,
    *,
    is_class: bool = True,
    is_local: bool = False,
    is_short: bool = False,
) -> str:
    # create a Sphinx cross-reference to a class or other object
    if is_local:
        name = f".{name}"
    if is_short:
        name = f"~{name}"
    if is_class:
        return f":class:`{name}`"
    return f":obj:`{name}`"


def _class_name(cls: object) -> str:
    return cast("str", _class_attr(cls=cls, attr=["__qualname__", "__name__", "_name"]))


def _class_attr(cls: object, attr: list[str]) -> object:
    def _get_attr(_cls: object) -> object:
        # we try to get the class attribute
        for attr_name in attr:
            attr_value = getattr(_cls, attr_name, None)
            if attr_value is not None:
                return attr_value

        # if the attribute is not defined, this class is likely to have generic
        # arguments, so we re-try recursively with the origin (unless the origin
        # is the class itself to avoid infinite recursion)
        cls_origin = typing.get_origin(_cls)
        if cls_origin is not None and cls_origin != _cls:
            return _get_attr(cls_origin)
        # as a last resort, we create the default value
        msg = f"none of the attributes not found in class {cls}: {', '.join(attr)}"
        raise AttributeError(msg)

    return _get_attr(_cls=typing.get_origin(cls) or cls)


class _TypeVarBindings:
    current_class: type[Any]
    _bindings: dict[
        type[Any],
        dict[
            TypeVar,
            type[Any] | TypeVar,
        ],
    ]

    def __init__(self, current_class: type[Any]) -> None:
        super().__init__()

        self.current_class = current_class
        self._bindings = self._get_parameter_bindings(
            cls=current_class, subclass_bindings={}
        )

    def resolve_parameter(
        self, defining_class: type[Any], parameter: TypeVar
    ) -> type[Any] | TypeVar:
        """
        Resolve a type parameter, substituting it with an actual type if possible.

        The parameter is substituted if it is bound to a type argument in the context of
        the current class; otherwise it is returned unchanged.

        :param defining_class: the class that introduced the type parameter; this is
            the current class itself, or a base class of the current class
        :param parameter: the type variable
        :return: the resolved parameter if bound to a type argument; else the original
            parameter as a type variable
        """
        return self._bindings.get(defining_class, {}).get(parameter, parameter)

    def _get_parameter_bindings(
        self,
        cls: type[Any],
        subclass_bindings: dict[TypeVar, type[Any] | TypeVar],
    ) -> dict[type[Any], dict[TypeVar, type[Any] | TypeVar]]:
        # get type variable bindings for all generic types defined in the class
        # hierarchy of the given parent class, applying the given bindings derived from
        # child classes

        # if arg cls has generic type parameters, it will have a corresponding
        cls_origin: type[Any] | None = None
        if typing_inspect.is_generic_type(cls):
            cls_origin = typing.get_origin(cls)

        class_bindings: dict[TypeVar, type[Any] | TypeVar]
        if cls_origin:
            class_bindings = {
                param: subclass_bindings.get(arg, arg) if subclass_bindings else arg
                for param, arg in zip(
                    typing_inspect.get_parameters(cls_origin),
                    typing.get_args(cls),
                    strict=False,
                )
            }
            cls = cls_origin
        else:
            # this class has no generic parameters of itself, so we adopt the existing
            # parameter bindings from the subclass(es)
            class_bindings = subclass_bindings

        superclass_bindings = {
            superclass: bindings
            for generic_superclass in _get_generic_bases(cls)
            for superclass, bindings in (
                self._get_parameter_bindings(
                    cls=generic_superclass, subclass_bindings=class_bindings
                ).items()
            )
            if bindings
        }

        if cls_origin:
            # we have generic type parameters in this class, so we remember the
            # associated bindings
            return {cls_origin: class_bindings, **superclass_bindings}
        # we have no generic type parameters in this class, so we return the
        # parameter bindings of the superclasses
        return superclass_bindings


@inheritdoc(match="""See superclass.""")
class ResolveTypeVariables(AutodocBeforeProcessSignature, metaclass=SingletonABCMeta):
    """
    Resolve type variables that can be inferred from the context.

    Type variables can be inferred through generic class parameters or ``self``/``cls``
    special arguments.

    For example, the Sphinx documentation for the inherited method ``B.f`` in the
    following example will be rendered with the signature ``(int) -> int``:

    .. code-block:: python

        T = TypeVar("T")

        class A(Generic[T]):
            def f(x: T) -> T:
                return x

        class B(A[int]):
            pass

    """

    original_signatures: dict[Any, dict[str, type[Any] | TypeVar]]

    _current_class: type[Any] | None
    _current_class_bindings: _TypeVarBindings | None
    _track_current_class: TrackCurrentClass

    def __init__(self) -> None:
        super().__init__()

        self.original_signatures = {}
        self._current_class = None
        self._current_class_bindings = None
        self._track_current_class = TrackCurrentClass()

    def connect(self, app: Sphinx, priority: int | None = None) -> int:
        """See superclass."""
        if TrackCurrentClass().app is not app:
            msg = (
                f"connect {TrackCurrentClass.__name__}() to the same app "
                f"before connecting {ResolveTypeVariables.__name__}()"
            )
            raise RuntimeError(msg)

        return super().connect(app, priority)

    def _resolve_function_signature(
        self, bindings: _TypeVarBindings, func: FunctionType
    ) -> None:
        # get the class in which the method has been defined
        defining_class: type[Any] | None = self._get_defining_class(func)
        if defining_class is None:
            # missing or unknown defining class: nothing to resolve in the signature
            return

        # get the actual signature object that we will modify
        signature = func.__annotations__
        if not signature:
            return

        # get the original signature and convert it to a list of (name, type) tuples
        signature_original_items = list(self._get_original_signature(func).items())

        # a type variable that annotates self or cls stands for the current class
        self_or_cls_type_var = self._get_self_or_cls_type_var(
            defining_class, func, signature_original_items
        )

        def _substitute_type_vars_in_type_expression(
            type_expression: type[Any] | TypeVar,
        ) -> type[Any] | TypeVar:
            # recursively substitute type vars with their resolutions
            if isinstance(type_expression, TypeVar):
                if self_or_cls_type_var is not None and (
                    type_expression == self_or_cls_type_var
                ):
                    # special case: substitute a type variable introduced by the
                    # initial self/cls argument of a dynamic or class method
                    return bindings.current_class
                # resolve type variables defined by Generic[] in the
                # class hierarchy
                return bindings.resolve_parameter(defining_class, type_expression)
            # dynamically resolve type variables inside nested type expressions
            return _substitute_generic_type_arguments(
                type_expression=type_expression,
                fn_substitute_type_vars=_substitute_type_vars_in_type_expression,
            )

        for name, tp in signature_original_items:
            signature[name] = _substitute_type_vars_in_type_expression(tp)

    def _get_self_or_cls_type_var(
        self,
        defining_class: type[Any],
        func: FunctionType,
        signature_items: list[tuple[str, type[Any] | TypeVar]],
    ) -> TypeVar | None:
        # Get the type variable that annotates the self or cls parameter of a dynamic
        # or class method, or None if there is none.
        # Self or cls is only annotated if it is the function's first parameter;
        # unannotated parameters are missing from the signature items.
        first_parameter = next(iter(inspect.signature(func).parameters), None)
        if not signature_items or signature_items[0][0] != first_parameter:
            return None

        arg_0_type = signature_items[0][1]
        method_type = self._get_method_type(defining_class, func)

        if method_type is METHOD_TYPE_DYNAMIC:
            # the annotation of self is a type variable
            return arg_0_type if isinstance(arg_0_type, TypeVar) else None

        if method_type is METHOD_TYPE_CLASS and typing.get_origin(arg_0_type) is type:
            # the annotation of cls is a type of a type variable
            arg_0_type_args = typing.get_args(arg_0_type)
            if len(arg_0_type_args) == 1 and isinstance(arg_0_type_args[0], TypeVar):
                return arg_0_type_args[0]

        return None

    def _resolve_attribute_signatures(self, cls: type[Any]) -> None:
        bindings: _TypeVarBindings = self._get_current_class_bindings()

        def _substitute_type_vars_in_type_expression(
            type_expression: type[Any] | TypeVar,
        ) -> type[Any] | TypeVar:
            # recursively substitute type vars with their resolutions
            if isinstance(type_expression, TypeVar):
                # resolve type variables defined by Generic[] in the
                # class hierarchy
                return bindings.resolve_parameter(cls, type_expression)
            return _substitute_generic_type_arguments(
                type_expression=type_expression,
                fn_substitute_type_vars=_substitute_type_vars_in_type_expression,
            )

        annotations = getattr(cls, "__annotations__", None)
        if annotations:
            cls.__annotations__ = {
                attr: _substitute_type_vars_in_type_expression(annotation)
                for attr, annotation in annotations.items()
            }

    @staticmethod
    def _get_defining_class(method: FunctionType) -> type[Any] | None:
        # get the class that defined the callable

        if "." not in method.__qualname__:
            # this is a function, not a method
            return None

        method_container: str
        if method.__qualname__.endswith(f".{method.__name__}"):
            method_container = method.__qualname__[: -len(method.__name__) - 1]
        else:
            method_container = method.__qualname__[: method.__qualname__.rfind(".")]

        try:
            return cast(
                "type[Any]",
                # method_container is derived from the method's own __qualname__
                eval(  # noqa: S307
                    method_container,
                    importlib.import_module(method.__module__).__dict__,
                ),
            )
        except NameError:
            # we could not find the container of the given method in the method's global
            # namespace - this is likely an inherited method where the parent class
            # sits in a different module
            log.debug(
                "failed to find container '%s.%s' of method '%s'",
                method.__module__,
                method_container,
                method.__name__,
            )
            return None

    @staticmethod
    def _get_method_type(defining_class: type[Any], func: FunctionType) -> int:
        # do we have a static or class method?
        try:
            raw_func = getattr_static(defining_class, func.__name__)
            if isinstance(raw_func, staticmethod):
                return METHOD_TYPE_STATIC
            if isinstance(raw_func, classmethod):
                return METHOD_TYPE_CLASS
        except AttributeError:
            # this should not happen, but we try to handle this gracefully
            log.warning(
                "failed to look up method %r in class %s",
                func.__name__,
                defining_class.__name__,
            )
        return METHOD_TYPE_DYNAMIC

    def _get_original_signature(
        self, func: FunctionType
    ) -> dict[str, type[Any] | TypeVar]:
        # get the original signature as defined in the code
        signature_original: dict[str, type[Any] | TypeVar]
        try:
            signature_original = self.original_signatures[func]
        except KeyError:
            signature_original = get_type_hints(func)
            self.original_signatures[func] = signature_original
        return signature_original

    @override
    def process(self, app: Sphinx, obj: object, bound_method: bool) -> None:
        """See superclass."""
        current_class = self._track_current_class.current_class
        if current_class is not None:
            self._update_current_class(current_class)

        if isinstance(obj, FunctionType):
            # instance method definitions are unbound, so we need to determine
            # the class we are currently in from context

            bindings: _TypeVarBindings
            if obj.__name__ == obj.__qualname__:
                # this is a function, not a method
                return

            defining_class = self._get_defining_class(obj)
            if defining_class is None:
                msg = f"function {obj.__qualname__} has no defining class"
                raise RuntimeError(msg)

            if obj.__name__ in ["__init__", "__init_subclass__", "__new__"] or (
                obj.__name__ == "__call__" and issubclass(defining_class, type)
            ):
                # special case of class initializer, this usually means that we are
                # starting to document a new class, or refer to a special method
                # of a metaclass
                bindings = self._update_current_class(defining_class)
            else:
                bindings = self._get_current_class_bindings()

            if not issubclass(bindings.current_class, defining_class):
                msg = (
                    f"current class {bindings.current_class.__name__} "
                    f"is not a subclass of the class of unbound method "
                    f"{obj.__qualname__}, class={defining_class}"
                )
                # an inconsistent state rather than an invalid argument type
                raise RuntimeError(msg)  # noqa: TRY004

            self._resolve_function_signature(bindings=bindings, func=obj)

        elif isinstance(obj, MethodType):
            # class method definitions are bound, so we can infer the current class
            cls = obj.__self__
            if not isinstance(cls, type):
                msg = (
                    f"expected a class method, but {obj.__qualname__} is bound to "
                    f"an instance of {type(cls).__name__}"
                )
                raise TypeError(msg)

            bindings = self._get_current_class_bindings()
            if bindings.current_class is not cls:
                msg = (
                    f"bindings are for class {bindings.current_class.__name__}, "
                    f"but bound method {obj.__qualname__} belongs to {cls.__name__}"
                )
                raise RuntimeError(msg)

            self._resolve_function_signature(
                bindings=bindings, func=cast("FunctionType", obj.__func__)
            )

    def _get_current_class_bindings(self) -> _TypeVarBindings:
        # get the type variable bindings for the class currently being processed
        bindings = self._current_class_bindings
        if bindings is None:
            msg = "no class is currently being processed"
            raise RuntimeError(msg)
        return bindings

    def _update_current_class(self, cls: type[Any]) -> _TypeVarBindings:
        bindings: _TypeVarBindings | None = self._current_class_bindings

        if bindings is None or bindings.current_class is not cls:
            # we're visiting a new class
            log.debug("visiting new class %s", cls.__name__)

            # create a TypeVar bindings object for this class
            bindings = self._current_class_bindings = _TypeVarBindings(cls)

            # and resolve type variables in type annotations for class attributes
            self._resolve_attribute_signatures(cls=cls)

        return bindings


@inheritdoc(match="""See superclass.""")
class TrackCurrentClass(AutodocProcessSignature, metaclass=SingletonABCMeta):
    """
    Keep track of the class currently being processed by autodoc.

    This is required to attribute unbound methods to the correct class, e.g.,
    in class :class:`.ResolveTypeVariables`.
    """

    #: The class currently being processed by autodoc.
    current_class: type[Any] | None

    def __init__(self) -> None:
        super().__init__()

        self.current_class = None

    @override
    def process(
        self,
        app: Sphinx,
        what: str,
        name: str,
        obj: object,
        options: object,
        signature: str | None,
        return_annotation: str | None,
    ) -> tuple[str | None, str | None] | None:
        """See superclass."""
        if what == "class":
            cls = cast("type", obj)
            self.current_class = cls

        return None


@inheritdoc(match="""See superclass.""")
class RenamePrivateArguments(AutodocBeforeProcessSignature, metaclass=SingletonABCMeta):
    """
    Rename private argument names to their original names given in the source code.

    For example, arg ``__x`` of method ``f`` in

    .. code-block:: python

        class A:
            def f(self, __x: int) -> None:
                ...

    will be renamed from its internal, private name ``_A__x`` back to ``__x``.
    """

    @override
    def process(self, app: Sphinx, obj: object, bound_method: bool) -> None:
        """See superclass."""
        if not (bound_method or isinstance(obj, FunctionType)):
            return

        private_prefix = self._get_private_prefix(obj)
        if private_prefix is None:
            return

        # rename the private names in the annotations, if there are any
        annotations: dict[str, Any] | None = getattr(obj, "__annotations__", None)
        if annotations is not None:
            self._rename_annotations(annotations, private_prefix)

        # rename the private names of arguments and variables in the code object
        code: CodeType | None = getattr(obj, "__code__", None)
        if code is not None:
            self._rename_variables(obj, code, private_prefix)

    @staticmethod
    def _get_private_prefix(obj: object) -> str | None:
        # Get the prefix of mangled private names in the class that the function is a
        # member of, or None if the function is not a method or the class does not
        # mangle names.
        try:
            qualname: str = obj.__qualname__  # type: ignore[attr-defined]
        except AttributeError:
            return None

        # get the name of the class that the function is a member of
        container_qualname = qualname.rpartition(".")[0]
        if not container_qualname:
            return None

        # Python strips leading underscores from the class name when mangling, and
        # does not mangle names at all in classes whose names consist of underscores
        class_name = container_qualname.rpartition(".")[2].lstrip("_")
        if not class_name:
            return None

        return f"_{class_name}__"

    @staticmethod
    def _public_name(name: str, private_prefix: str) -> str:
        # restore the name as it was written in the source code
        if name.startswith(private_prefix):
            return name[len(private_prefix) - 2 :]
        return name

    @classmethod
    def _rename_annotations(
        cls, annotations: dict[str, Any], private_prefix: str
    ) -> None:
        for name, annotation in list(annotations.items()):
            public_name = cls._public_name(name, private_prefix)
            if public_name != name:
                del annotations[name]
                annotations[public_name] = annotation

    @classmethod
    def _rename_variables(
        cls, obj: object, code: CodeType, private_prefix: str
    ) -> None:
        variable_names = code.co_varnames
        if any(name.startswith(private_prefix) for name in variable_names):
            # the code of a bound method is read-only
            with contextlib.suppress(AttributeError):
                obj.__code__ = code.replace(  # type: ignore[attr-defined]
                    co_varnames=tuple(
                        cls._public_name(name, private_prefix)
                        for name in variable_names
                    ),
                )


class UpdateForwardReferences(AutodocProcessSignature, metaclass=SingletonABCMeta):
    """
    A Sphinx autodoc process signature updating forward references in class docstrings.
    """

    @subsdoc(
        # match and delete the row that declares :return:
        # remember this is a multiline string, so we need to match the whole line
        pattern=r"\s*:return:.*",
        replacement="",
        using=AutodocProcessSignature.process,
    )
    @override
    def process(
        self,
        app: Sphinx,
        what: str,
        name: str,
        obj: object,
        options: object,
        signature: str | None,
        return_annotation: str | None,
    ) -> None:
        if what == "class":
            try:
                update_forward_references(cast("type", obj))
            except Exception:
                # log.exception also logs the traceback
                log.exception("failed to update forward references for %s", name)
                raise


# config is part of the signature required by the typehints_formatter option
def format_type_alias(annotation: object, config: object) -> str | None:  # noqa: ARG001
    """
    Format an exported type alias as a cross-reference to its documentation.

    Use this function as the value of configuration option ``typehints_formatter`` of
    the Sphinx extension *sphinx-autodoc-typehints*, so that signatures refer to
    exported type aliases by name, instead of the types they stand for.

    Only type aliases exported by modules that use an :class:`.AllTracker` are
    recognised; see :func:`.get_public_alias_name`.

    :param annotation: the type annotation to format
    :param config: the Sphinx configuration object (not used)
    :return: a cross-reference to the alias if the annotation is an exported type
        alias; ``None`` otherwise, so that the default formatting applies
    """
    name = get_public_alias_name(annotation)
    return None if name is None else f":py:data:`~{name}`"


@inheritdoc(match="""See superclass.""")
class DocumentTypeAliases(AutodocProcessDocstring, metaclass=SingletonABCMeta):
    """
    Document the type aliases exported by a module.

    Appends a section with an entry for each type alias to the docstring of the
    module that exports it. Only type aliases exported by modules that use an
    :class:`.AllTracker` are documented; see :func:`.get_public_aliases`.

    Use :func:`format_type_alias` to refer to the documented aliases by name in type
    hints.
    """

    @override
    def process(
        self,
        app: Sphinx,
        what: str,
        name: str,
        obj: object,
        options: object,
        lines: list[str],
    ) -> None:
        """See superclass."""
        if what != "module":
            return

        aliases = get_public_aliases(name)
        if not aliases:
            return

        lines.extend(["", "============", "Type aliases", "============", ""])
        for alias_name, alias in aliases.items():
            lines.extend(
                [
                    f".. py:data:: {alias_name}",
                    f"   :module: {name}",
                    "   :type: TypeAlias",
                    f"   :value: {_format_alias_definition(alias)}",
                    "",
                ]
            )
            lines.extend(
                f"   {line}" if line else ""
                for line in _get_alias_doc(public_module=name, name=alias_name)
                .strip()
                .splitlines()
            )
            lines.append("")


#
# validate __all__
#

__tracker.validate()


_SPECIAL_ALIAS_NAMES: dict[object, str] = {
    None: "None",
    type(None): "None",
    Ellipsis: "...",
}


def _format_alias_definition(alias: object) -> str:
    # format the definition of a type alias, referring to forward references by name
    if isinstance(alias, ForwardRef):
        return alias.__forward_arg__
    if isinstance(alias, list):
        return f"[{', '.join(map(_format_alias_definition, alias))}]"
    if alias in _SPECIAL_ALIAS_NAMES:
        return _SPECIAL_ALIAS_NAMES[alias]

    origin = typing.get_origin(alias)
    if origin is None:
        # a class, or a forward reference given as a string
        return str(getattr(alias, "__name__", alias))

    args = list(map(_format_alias_definition, typing.get_args(alias)))
    if origin in (Union, UnionType):
        return " | ".join(args)
    return f"{getattr(origin, '__name__', origin)}[{', '.join(args)}]"


def _get_alias_doc(public_module: str, name: str) -> str:
    # get the documentation comment of a type alias, which is defined in a private
    # submodule of the public module
    try:
        from sphinx.pycode import ModuleAnalyzer  # noqa: PLC0415 (optional)
    except ImportError:
        return ""

    prefix = f"{public_module}."
    for module_name in sorted(sys.modules):
        if module_name.startswith(prefix):
            try:
                attr_docs = ModuleAnalyzer.for_module(module_name).find_attr_docs()
            except Exception:  # noqa: BLE001, S112
                # modules without source code cannot be analysed
                continue
            try:
                return "\n".join(attr_docs["", name])
            except KeyError:
                continue
    return ""


def _substitute_generic_type_arguments(
    type_expression: type[Any] | TypeVar,
    fn_substitute_type_vars: typing.Callable[
        [type[Any] | TypeVar], type[Any] | TypeVar
    ],
) -> type[Any] | TypeVar:
    # dynamically resolve type variables inside nested type expressions

    alias_name = get_public_alias_name(type_expression)
    if alias_name is not None:
        # Exported type aliases are referred to by name in the documentation. If
        # we kept the alias object, a later call to get_type_hints() would descend
        # into it and replace it by an expanded copy, so we substitute a forward
        # reference that resolves to the alias object itself.
        return cast("type[Any]", ForwardRef(alias_name.rpartition(".")[2]))

    type_args: tuple[list[type[Any] | TypeVar] | type[Any] | TypeVar, ...] = (
        typing.get_args(type_expression)
    )

    if type_args:
        if isinstance(type_expression, UnionType):
            # typing.Union is needed to rebuild the union with substituted arguments
            type_expression = Union[type_args[0], type_args[1]]  # noqa: UP007
        return _copy_generic_type_with_arguments(
            type_expression=type_expression,
            new_arguments=tuple(
                (
                    list(map(fn_substitute_type_vars, arg))
                    if isinstance(arg, list)
                    else fn_substitute_type_vars(arg)
                )
                for arg in type_args
            ),
        )
    return type_expression


def _copy_generic_type_with_arguments(
    type_expression: type[Any] | TypeVar,
    new_arguments: tuple[list[type[Any] | TypeVar] | type[Any] | TypeVar, ...],
) -> type[Any] | TypeVar:
    # create a copy of the given type expression, replacing its type arguments with
    # the given new arguments

    origin = typing.get_origin(type_expression)
    if origin is None:
        msg = f"expected a generic type expression, got {type_expression!r}"
        raise TypeError(msg)

    try:
        copy_with: Callable[
            [
                tuple[
                    list[type[Any] | TypeVar] | type[Any] | TypeVar,
                    ...,
                ]
            ],
            type[Any] | TypeVar,
        ] = type_expression.copy_with  # type: ignore[union-attr]
    except AttributeError:
        # this is a generic type that does not support copying
        return cast("type[Any]", origin[new_arguments])

    # unpack callable args, since copy_with() expects a flat tuple
    # (arg_1, arg_2, ..., arg_n, return)
    # instead of ([arg_1, arg_2, ..., arg_n], return)
    if (origin is collections.abc.Callable) and isinstance(new_arguments[0], list):
        new_arguments = (*new_arguments[0], *new_arguments[1:])

    return copy_with(new_arguments)


def _get_generic_bases(class_: type) -> tuple[type, ...]:
    """
    Bugfix version of :func:`typing_inspect.get_generic_bases`.

    Prevents getting the generic bases of the parent class if not defined for the given
    class.

    :param class_: class to get the generic bases for
    :return: the generic base classes of the given class
    """
    bases: tuple[type, ...] = typing_inspect.get_generic_bases(class_)
    if not isinstance(
        class_, GenericAlias
    ) and bases is typing_inspect.get_generic_bases(super(class_, class_)):
        return ()
    return bases
