# Copyright (C) 2019-2026 Boston Consulting Group

"""
Implementation of ``MissingClassMeta``.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, NoReturn

from typing_extensions import override

log = logging.getLogger(__name__)

__all__ = ["MissingClassMeta", "missing_function"]


def missing_function(name: str, module: str) -> Callable[..., NoReturn]:
    """
    Create a placeholder for a function missing from an optional dependency.

    The placeholder function raises an ImportError when called, stating that the given
    function is missing, and the module that defines it needs to be installed.

    :param name: the name of the missing function
    :param module: the name of the module that defines the function
    :return: a callable that raises an ImportError when called
    """

    def _missing(*_args: Any, **_kwargs: Any) -> NoReturn:
        msg = f"Module {module!r} needs to be installed to use the {name!r} function"
        raise ImportError(msg)

    return _missing


class MissingClassMeta(type):
    """
    A metaclass creating a placeholder for a class missing from an optional dependency.

    The placeholder class raises an ImportError when instantiated, stating that the
    given class is missing, and the module that defines it needs to be installed.

    Usage:

    .. code-block:: python

        try:
            from some_module import SomeClass
        except ImportError:
            class SomeClass(metaclass=MissingClassMeta, module="some_module"):
                \"""Placeholder class for the missing ``SomeClass``.\"""
    """  # noqa: D300 (the examples contain escaped triple quotes)

    def __init__(
        cls,
        name: str,
        base: tuple[type, ...],
        namespace: dict[str, Any],
        *,
        module: str,
    ) -> None:
        """
        :param name: the name of the missing class
        :param base: the base classes of the missing class
        :param namespace: the namespace of the missing class
        :param module: the name of the package dependency that is missing
        """  # noqa: D205
        super().__init__(name, base, namespace)
        # set the module of the missing class to the package name
        cls.__module__ = module

    def __new__(
        cls,
        name: str,
        # bases, namespace and module are unused here; see the comment in the body
        bases: tuple[type, ...],  # noqa: ARG004
        # see above
        namespace: dict[str, Any],  # noqa: ARG004
        *,
        # see above
        module: str,  # noqa: ARG004
    ) -> MissingClassMeta:
        # type.__call__ passes the same arguments to __new__ and __init__, so the
        # signature must match __init__; however, the class is created empty here,
        # and bases, namespace and module are only applied in __init__
        return super().__new__(cls, name, (), {})

    @override
    def __call__(cls, *args: Any, **kwargs: Any) -> None:
        msg = (
            f"Module {cls.__module__!r} needs to be installed to use the "
            f"{cls.__name__!r} class"
        )
        raise ImportError(msg)
