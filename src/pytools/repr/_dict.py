# Copyright (C) 2019-2026 Boston Consulting Group

"""
Implementation of ``DictRepresentation``.
"""

from __future__ import annotations

import logging
from abc import ABCMeta
from collections.abc import Iterable, Mapping
from importlib import import_module
from typing import Any, Self, TypeAlias, TypeVar, final

from pytools.api import AllTracker, get_init_params, inheritdoc
from pytools.expression import Expression, HasExpressionRepr
from pytools.expression.atomic import Id

log = logging.getLogger(__name__)

__all__ = [
    "HasDictRepr",
    "JsonLike",
]

#
# Type variables
#


T_Class = TypeVar("T_Class", bound="HasDictRepr")


#
# Constants
#

KEY_CLASS = "cls"
KEY_PARAMS = "params"
KEY_DICT = "dict"


#
# Ensure all symbols introduced below are included in __all__
#

__tracker = AllTracker(globals())


#
# Type aliases
#

#: A JSON-like object: a string, number, boolean or ``None``, or a list or dictionary
#: of JSON-like objects.
JsonLike: TypeAlias = (
    str | int | float | bool | list["JsonLike"] | dict[str, "JsonLike"] | None
)


@inheritdoc(match="""See superclass.""")
class HasDictRepr(HasExpressionRepr, metaclass=ABCMeta):
    """
    A class that can be represented as a JSON-serializable dictionary.
    """

    @final
    def to_dict(self) -> dict[str, JsonLike]:
        """
        Convert this object to a dictionary that can be serialized to JSON.

        Calls private method :meth:`._get_params` to get the parameters that were
        used to initialize this object. By default, this uses class introspection to
        determine the class initializer parameters and access attributes of the same
        name. Subclasses can override this method to provide a custom implementation.

        Creates a dictionary with keys ``{KEY_CLASS}`` and ``{KEY_PARAMS}``,
        with the class name and a dictionary of parameters, respectively.

        Parameter values are recursively converted to JSON-serializable forms using the
        following rules:

        - If the value is a string, int, float, bool or ``None``, leave it as is
        - If the value is an instance of :class:`HasDictRepresentation`, call its
          :meth:`to_dict` method and use the result
        - If the value is a mapping, recursively convert its values, keeping its
          keys, which must be strings; collate the result into a dictionary and wrap
          it in a dictionary with a single key ``{KEY_DICT}`` to distinguish it from
          dictionary representations of classes
        - If the value is an iterable, recursively convert its elements and collate the
          result into a list
        - Otherwise, convert the value to a string using :func:`repr`.

        :return: the dictionary representation of the object
        :raises TypeError: if a parameter value is a bytes-like object, a mapping
            with keys that are not strings, or an object that does not implement
            :class:`.HasDictRepr`
        """
        # iterate over args of __init__; these must correspond to matching fields
        # in the class

        return {
            KEY_CLASS: f"{self.__module__}.{type(self).__qualname__}",
            KEY_PARAMS: {
                # recursively convert all parameter values to JSON-serializable forms
                name: _to_json_like(value)
                for name, value in self._get_params().items()
            },
        }

    to_dict.__doc__ = str(to_dict.__doc__).format(
        KEY_CLASS=KEY_CLASS, KEY_PARAMS=KEY_PARAMS, KEY_DICT=KEY_DICT
    )

    @classmethod
    @final
    def from_dict(cls, data: Mapping[str, Any], **kwargs: Any) -> Self:
        """
        Create a new instance of this class from a dictionary.

        This method is the inverse of :meth:`to_dict`. It creates an instance of the
        class from a dictionary representation.

        :param data: the dictionary representation of the object
        :param kwargs: additional keyword arguments for pre-processing the parameters
        :return: the new object
        :raises TypeError: if the class of the object in the dictionary representation
            is not a subclass of this class
        """
        # the dict should only have the keys we expect
        unexpected_keys: set[str] = data.keys() - [KEY_CLASS, KEY_PARAMS]
        if unexpected_keys:
            msg = f"Unexpected keys in object representation: {unexpected_keys}"
            raise ValueError(msg)

        # get the class name and parameters from the dictionary
        try:
            class_full_name: str = data[KEY_CLASS]
            params: dict[str, Any] = data[KEY_PARAMS]
        except KeyError as e:
            msg = (
                f"Expected keys {KEY_CLASS!r} and {KEY_PARAMS!r} in object "
                f"representation but got: {data!r}"
            )
            raise ValueError(msg) from e

        # get the class from the name
        module_name, _, class_name = class_full_name.rpartition(".")
        cls_target: type[Self] = getattr(import_module(module_name), class_name)

        if not issubclass(cls_target, cls):
            msg = f"Expected a subclass of {cls}, but got {cls_target}"
            raise TypeError(msg)

        # create an instance of the class with the parameters; _params_from_dict is a
        # protected hook that subclasses may override
        return cls_target(**cls_target._params_from_dict(params, **kwargs))  # noqa: SLF001

    def _get_params(self) -> dict[str, Any]:
        """
        Get the parameters that were used to initialize this object.
        """
        return get_init_params(self)

    @classmethod
    def _params_from_dict(
        cls, params: Mapping[str, Any], **kwargs: Any
    ) -> dict[str, Any]:
        """
        Process the parameters of a dict representation before creating a new object.

        This method is called by :meth:`to_dict`. By default, this method recursively
        de-serializes dictionary representations into instances of their original
        classes, and returns built-in data structures and data types as-is.

        Subclasses can override this method to provide a custom implementation.

        :param params: the parameters to process
        :return: the processed parameters
        """
        return {
            name: _from_json_like(value, **kwargs) for name, value in params.items()
        }

    def to_expression(self) -> Expression:
        """See superclass."""
        return Id(type(self))(**self._get_params())


def _to_json_like(obj: object) -> JsonLike:
    # helper function to convert an object to a JSON-serializable form
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, (bytes, bytearray)):
        # must be rejected before we get to iterables, which would convert the bytes
        # to a list of integers
        msg = f"Bytes cannot be converted to a JSON-like object: {obj!r}"
        raise TypeError(msg)
    if isinstance(obj, Mapping):
        return {KEY_DICT: {_check_key(k): _to_json_like(v) for k, v in obj.items()}}
    if isinstance(obj, Iterable):
        return list(map(_to_json_like, iter(obj)))
    if isinstance(obj, HasDictRepr):
        return obj.to_dict()
    msg = f"Object does not implement {HasDictRepr.__name__}: {obj!r}"
    raise TypeError(msg)


def _from_json_like(obj: object, **kwargs: Any) -> object:
    # helper function to convert a JSON-serializable object representation to
    # the original object
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, (bytes, bytearray)):
        # must be rejected before we get to iterables, which would convert the bytes
        # to a list of integers
        # The input is a dict representation, i.e., data that was not built by the
        # caller but typically loaded from JSON, which cannot contain bytes. So this is
        # malformed data, not an argument of the wrong type, and we raise ValueError
        # like for every other invalid representation in this function.
        msg = f"Invalid object representation: {obj!r}"
        raise ValueError(msg)  # noqa: TRY004 (malformed data, see above)
    if isinstance(obj, Mapping):
        if len(obj) == 1:
            try:
                dict_ = obj[KEY_DICT]
            except KeyError:
                msg = (
                    f"Expected key {KEY_DICT!r} in object representation but got: "
                    f"{obj!r}"
                )
                raise ValueError(msg) from None
            for key in dict_:
                if not isinstance(key, str):
                    # JSON only has string keys, so this is malformed data, not an
                    # argument of the wrong type: ValueError, like for every other
                    # invalid representation in this function. (to_dict raises a
                    # TypeError for the same keys, as there they come from the caller.)
                    msg = f"Mapping keys must be strings, but got: {key!r}"
                    raise ValueError(msg)  # noqa: TRY004 (malformed data, see above)
            return {k: _from_json_like(v) for k, v in dict_.items()}
        # a two-element list is the representation of an object: (class name, dict)
        if len(obj) == 2:  # noqa: PLR2004
            return HasDictRepr.from_dict(obj, **kwargs)
        msg = f"Invalid object representation: {obj}"
        raise ValueError(msg)
    if isinstance(obj, Iterable):
        return list(map(_from_json_like, iter(obj)))
    msg = f"Invalid object representation: {obj}"
    raise ValueError(msg)


def _check_key(key: object) -> str:
    # helper function to check that a mapping key is a string, as JSON requires;
    # other keys cannot be represented faithfully, and converting them to JSON-like
    # objects may yield unhashable objects
    if isinstance(key, str):
        return key
    msg = f"Mapping keys must be strings, but got: {key!r}"
    raise TypeError(msg)


__tracker.validate()
