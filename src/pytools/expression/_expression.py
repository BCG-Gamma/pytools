# Copyright (C) 2019-2026 Boston Consulting Group

"""
Implementation of :mod:`pytools.expression` and subpackages.
"""


# PLC0415 (import-outside-top-level) is disabled for this module: it defines the base
# class Expression, whose operator overloads and make_expression() must create instances
# of the subclasses in pytools.expression.atomic and .composite (and the default
# formatter in .formatter). Those subpackages import Expression from
# pytools.expression, so importing them at the top of this module would be circular;
# the imports are therefore deferred to the point of use.
# ruff: noqa: PLC0415

from __future__ import annotations

import functools
import logging
from abc import ABCMeta, abstractmethod
from collections.abc import Callable, Iterable
from types import EllipsisType
from typing import Any, TypeAlias, TypeVar

import numpy as np
import numpy.typing as npt

from .operator import BinaryOperator, UnaryOperator
from pytools.api import AllTracker, as_list, inheritdoc

log = logging.getLogger(__name__)

#
# Exported names
#

__all__ = [
    "Expression",
    "ExpressionAlias",
    "ExpressionFormatter",
    "FrozenExpression",
    "HasExpressionRepr",
    "freeze",
    "make_expression",
]

#
# Type variables
#

T = TypeVar("T")

#
# Ensure all symbols introduced below are included in __all__
#


__tracker = AllTracker(globals())


#
# Class definitions
#


class ExpressionFormatter(metaclass=ABCMeta):
    """
    Generates text representations of expression objects.

    This is an abstract base class; use :meth:`default` to create a default expression
    formatter.
    """

    @abstractmethod
    def to_text(self, expression: Expression) -> str:
        """
        Construct a text representation of the given expression.

        :param expression: the expression to represent as text
        :return: a text representation of the expression
        """

    @staticmethod
    def default(*, single_line: bool) -> ExpressionFormatter:
        """
        Get the default expression formatter.

        Formats expression objects as `Python` expressions with correct spacing and
        formatting.

        :param single_line: if ``True``, return a formatter that does not generate line
            breaks
        :return: a :class:`.PythonExpressionFormatter` with default parameters for all
            formatting settings except for ``single_line``
        """
        from .formatter import PythonExpressionFormatter

        return PythonExpressionFormatter(single_line=single_line)


class HasExpressionRepr(metaclass=ABCMeta):
    """
    Mix-in class for arbitrary classes, rendering their string representations.

    Renders :func:`repr` and :class:`str` representations using expression objects.
    """

    @abstractmethod
    def to_expression(self) -> Expression:
        """
        Render this object as an expression.

        :return: the expression representing this object
        """

    def __repr__(self) -> str:
        # get the expression representing this object, and use the default formatter
        # to get a textual representation of the expression
        return repr(self.to_expression())

    def __str__(self) -> str:
        # get the expression representing this object, and use the default formatter
        # to convert the expression to a formatted string
        return str(self.to_expression())

    def _repr_html_(self) -> str:
        # get the expression representing this object, and use the default formatter
        # to convert the expression to HTML for Jupyter notebooks
        return f"<pre>{self}\n</pre>\n"


@inheritdoc(match="See superclass.")
class Expression(HasExpressionRepr, metaclass=ABCMeta):
    """
    A representation of an expression.
    """

    @property
    @abstractmethod
    def precedence_(self) -> int:
        """
        The precedence of this expression, used to determine the need for parentheses.
        """

    @property
    @abstractmethod
    def subexpressions_(self) -> tuple[Expression, ...]:
        """
        The subexpressions of this expression.
        """

    def or_(self, other: Expression) -> Expression:
        """
        Create a logical `or` expression using this and another expression as operands.

        :param other: other operand to combine with this expression using a logical `or`
        :return: the logical `or` expression
        """
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.OR, self, other)

    def and_(self, other: Expression) -> Expression:
        """
        Create a logical `and` expression using this and another expression as operands.

        :param other: other operand to combine with this expression using a logical
            `and`
        :return: the logical `and` expression
        """
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.AND, self, other)

    def not_(self) -> Expression:
        """
        Create a logical `not` expression using this expression as the operand.

        :return: the logical `not` expression
        """
        from .composite import UnaryOperation

        return UnaryOperation(UnaryOperator.NOT, self)

    def eq_(self, other: Expression) -> bool:
        """
        Compare this expression with another for equality.

        For using Python's native equality operator ``==``, see
        :class:`.FrozenExpression`.

        :param other: the expression to compare this expression with
        :return: ``True`` if both expressions are equal; ``False`` otherwise
        """
        self_type = type(self)
        other_type = type(other)

        if self_type is ExpressionAlias:
            return other.eq_(self.expression_)
        if other_type is ExpressionAlias:
            return self.eq_(other.expression_)
        # noinspection PyProtectedMember
        return self_type is other_type and self._eq_same_type(other)

    @abstractmethod
    def hash_(self) -> int:
        """
        Calculate the hash code for this expression.

        For using Python's native ``hash`` function, see :class:`.FrozenExpression`.

        :return: the hash code for this expression
        """

    def to_expression(self) -> Expression:
        """See superclass."""
        return self

    @abstractmethod
    def _eq_same_type(self: T, other: T) -> bool:
        # assuming other is the same type as self, check if self and other are equal
        pass

    def __add__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.ADD, self, other)

    def __sub__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.SUB, self, other)

    def __mul__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.MUL, self, other)

    def __matmul__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.MATMUL, self, other)

    def __truediv__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.DIV, self, other)

    def __floordiv__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.FLOOR_DIV, self, other)

    def __mod__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.MOD, self, other)

    def __pow__(self, power: object, modulo: object = None) -> Expression:
        if modulo is not None:
            return NotImplemented
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.POW, self, power)

    def __lshift__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.LSHIFT, self, other)

    def __rshift__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.RSHIFT, self, other)

    def __and__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.AND_BITWISE, self, other)

    def __xor__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.XOR_BITWISE, self, other)

    def __or__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.OR_BITWISE, self, other)

    def __radd__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.ADD, other, self)

    def __rsub__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.SUB, other, self)

    def __rmul__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.MUL, other, self)

    def __rmatmul__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.MATMUL, other, self)

    def __rtruediv__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.DIV, other, self)

    def __rfloordiv__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.FLOOR_DIV, other, self)

    def __rmod__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.MOD, other, self)

    def __rpow__(self, power: object, modulo: object = None) -> Expression:
        if modulo is not None:
            return NotImplemented
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.POW, (power, self))

    def __rlshift__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.LSHIFT, other, self)

    def __rrshift__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.RSHIFT, other, self)

    def __rand__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.AND_BITWISE, other, self)

    def __rxor__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.XOR_BITWISE, other, self)

    def __ror__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.OR_BITWISE, other, self)

    def __neg__(self) -> Expression:
        from .composite import UnaryOperation

        return UnaryOperation(UnaryOperator.NEG, self)

    def __pos__(self) -> Expression:
        from .composite import UnaryOperation

        return UnaryOperation(UnaryOperator.POS, self)

    def __invert__(self) -> Expression:
        from .composite import UnaryOperation

        return UnaryOperation(UnaryOperator.INVERT, self)

    # we are returning an expression, not a bool so we need to disable type checks
    def __eq__(self, other: object) -> Expression:  # type: ignore[override]
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.EQ, self, other)

    # we are returning an expression, not a bool so we need to disable type checks
    def __ne__(self, other: object) -> Expression:  # type: ignore[override]
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.NEQ, self, other)

    def __gt__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.GT, self, other)

    def __ge__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.GE, self, other)

    def __lt__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.LT, self, other)

    def __le__(self, other: object) -> Expression:
        from .composite import BinaryOperation

        return BinaryOperation(BinaryOperator.LE, self, other)

    def __call__(self, *args: Any, **kwargs: Any) -> Expression:
        """
        Generate a :class:`.Call` expression.

        :return: the resulting expression
        """
        from .composite import Call

        return Call(self, *args, **kwargs)

    def __getitem__(self, key: object) -> Expression:
        from .composite import Index

        return Index(self, key)

    def __setitem__(self, key: object, value: object) -> None:
        msg = f"cannot set indexed item of Expression: {as_list(key)}"
        raise TypeError(msg)

    def __delitem__(self, key: object) -> None:
        msg = f"cannot delete indexed item of Expression: {as_list(key)}"
        raise TypeError(msg)

    def __getattr__(self, key: str) -> Expression:
        if key.startswith("_") or key.endswith("_"):
            raise AttributeError(key)
        from .composite import Attr

        return Attr(obj=self, attribute=key)

    def __setattr__(self, key: str, value: object) -> None:
        if key.startswith("_") or key.endswith("_"):
            super().__setattr__(key, value)
        else:
            msg = f"cannot set public field of Expression: {key}"
            raise TypeError(msg)

    def __iter__(self) -> None:
        # we need to rule iteration out explicitly, otherwise we'd get infinite 'for'
        # loops through iterating via __getitem__
        msg = f"'{type(self).__name__}' object is not iterable: {self!r}"
        raise TypeError(msg)

    def __bool__(self) -> bool:
        msg = f"{Expression.__name__} does not permit casting to bool type"
        raise TypeError(msg)

    def __repr__(self) -> str:
        # get a textual representation of the expression using the default formatter
        return ExpressionFormatter.default(single_line=True).to_text(self)

    def __str__(self) -> str:
        # convert the expression to a formatted string using the default formatter
        return ExpressionFormatter.default(single_line=False).to_text(self)

    # mypy rejects this assignment as incompatible with object.__hash__,
    # but setting __hash__ to None is a documented way to disable hashing
    __hash__ = None  # type: ignore[assignment]


class FrozenExpression(HasExpressionRepr):
    """
    A frozen expression.

    Frozen expressions cannot be used as subexpressions in other expressions,
    but instead support Python's native semantics for equality and hashing.
    """

    def __init__(self, expression: Expression) -> None:
        """
        :param expression: the expression to be frozen
        """
        self._expression = expression

    def to_expression(self) -> Expression:
        """
        Get the underlying un-frozen expression.

        :return: the underlying un-frozen expression
        """
        return self._expression

    def __eq__(self, other: object) -> bool:
        # noinspection PyProtectedMember
        return type(self) is type(other) and self._expression.eq_(other._expression)

    def __hash__(self) -> int:
        return self._expression.hash_()


#: A function that converts an object to an expression.
_ElementConverter: TypeAlias = Callable[[object], Expression]


def make_expression(value: object, *, strict: bool = False) -> Expression:
    """
    Convert a Python :class:`object` into an expression.

    Expressions are generated as follows:

    - Instances of :class:`HasExpressionRepr` are converted by calling method
      :meth:`~.HasExpressionRepr.to_expression`
    - Python literals (:class:`bool`, :class:`int`, :class:`float`, :class:`complex`,
      :class:`str`, :class:`bytes`) are converted to :class:`Lit` expressions; numpy
      scalars are first converted to the equivalent Python literals
    - ``None`` and ``...`` are converted to :class:`Id` expressions
    - Python tuples, lists, sets, and dictionaries are converted to equivalent
      expressions, and all elements are converted to expressions recursively
    - Numpy arrays are converted to ``array(…)`` expressions, and all elements
      are converted to expressions recursively
    - Other objects implementing the ``__name__`` attribute are converted to an
      :class:`Id` expression with the same name
    - All other values are converted to a :class:`Lit` expression, which is rendered
      using :func:`repr`, unless ``strict`` is ``True``

    :param value: value to convert to an expression
    :param strict: if ``True``, raise a :class:`TypeError` for values that have no
        expression representation, instead of converting them to a :class:`Lit`
        expression; this applies to all values that are converted recursively,
        i.e., the elements of containers (default: ``False``)
    :return: the resulting expression
    :raises TypeError: if ``strict`` is ``True`` and the value cannot be converted to
        an expression
    """
    # the elements of containers are converted with the same strictness
    element: _ElementConverter = functools.partial(make_expression, strict=strict)

    for value_type, convert in _EXPRESSION_CONVERTERS:
        if isinstance(value, value_type):
            return convert(value, element)

    name: str | None = getattr(value, "__name__", None)
    if name:
        from .atomic import Id

        return Id(value)

    if strict:
        msg = (
            f"cannot convert an object of type {type(value).__name__} to an expression"
        )
        raise TypeError(msg)

    from .atomic import Lit

    # any other object is rendered using its repr; Lit does not validate the type
    return Lit(value)  # type: ignore[type-var]


def _elements(values: Iterable[Any], element: _ElementConverter) -> list[Expression]:
    # convert the elements of a container
    return [element(value) for value in values]


def _from_expression_repr(
    value: HasExpressionRepr, _element: _ElementConverter
) -> Expression:
    return value.to_expression()


def _from_numpy_scalar(value: np.generic, element: _ElementConverter) -> Expression:
    # numpy scalars are not necessarily instances of the Python types they resemble,
    # e.g., np.int64 is not an int; convert them to the equivalent Python literals
    return element(value.item())


def _from_literal(
    value: complex | str | bytes, _element: _ElementConverter
) -> Expression:
    # complex also covers bool, int and float for the type checker
    from .atomic import Lit

    # mypy cannot match a union of the literal types to the constrained type variable
    return Lit(value)  # type: ignore[type-var]


def _from_none(_value: None, _element: _ElementConverter) -> Expression:
    from .atomic import Id

    return Id("None")


def _from_list(value: list[Any], element: _ElementConverter) -> Expression:
    from .composite import ListLiteral

    return ListLiteral(*_elements(value, element))


def _from_tuple(value: tuple[Any, ...], element: _ElementConverter) -> Expression:
    from .composite import TupleLiteral

    return TupleLiteral(*_elements(value, element))


def _from_set(value: set[Any], element: _ElementConverter) -> Expression:
    from .atomic import Id
    from .composite import SetLiteral

    # an empty set has no literal form
    return SetLiteral(*_elements(value, element)) if value else Id(set)()


def _from_frozenset(value: frozenset[Any], element: _ElementConverter) -> Expression:
    from .atomic import Id

    return Id.frozenset(*_elements(value, element))


def _from_dict(value: dict[Any, Any], element: _ElementConverter) -> Expression:
    from .composite import DictLiteral

    return DictLiteral(*((element(key), element(val)) for key, val in value.items()))


def _from_ellipsis(_value: EllipsisType, _element: _ElementConverter) -> Expression:
    from .atomic import Id

    return Id("...")


def _from_ndarray(value: npt.NDArray[Any], element: _ElementConverter) -> Expression:
    from .atomic import Id

    if value.ndim == 0:
        return Id.array(element(value[()]))
    return Id.array(_ndarray_to_list_literal(value, element))


def _ndarray_to_list_literal(
    array: npt.NDArray[Any], element: _ElementConverter
) -> Expression:
    # convert an array with at least one dimension to nested lists, one per dimension
    from .composite import ListLiteral

    if array.ndim == 1:
        return ListLiteral(*_elements(array, element))
    return ListLiteral(
        *(_ndarray_to_list_literal(subarray, element) for subarray in array)
    )


def _from_slice(value: slice, element: _ElementConverter) -> Expression:
    from .atomic import Epsilon
    from .composite import BinaryOperation

    # missing bounds are left empty
    args = [
        Epsilon() if bound is None else element(bound)
        for bound in (value.start, value.stop, value.step)
    ]
    if value.step is not None:
        return BinaryOperation(BinaryOperator.SLICE, *args)
    return BinaryOperation(BinaryOperator.SLICE, args[0], args[1])


# The converters of make_expression, tried in this order: the first entry whose type
# matches the value is used. Each converter accepts the value and a function that
# converts the elements of containers.
_EXPRESSION_CONVERTERS: tuple[
    tuple[type | tuple[type, ...], Callable[[Any, _ElementConverter], Expression]], ...
] = (
    (HasExpressionRepr, _from_expression_repr),
    (np.generic, _from_numpy_scalar),
    ((bool, int, float, complex, str, bytes), _from_literal),
    (type(None), _from_none),
    (list, _from_list),
    (tuple, _from_tuple),
    (set, _from_set),
    (frozenset, _from_frozenset),
    (dict, _from_dict),
    (EllipsisType, _from_ellipsis),
    (np.ndarray, _from_ndarray),
    (slice, _from_slice),
)


def freeze(expression: Expression) -> FrozenExpression:
    """
    Freeze an expression.

    Equivalent to ``FrozenExpression(expression)``.

    :param expression: the expression to freeze
    :return: the resulting frozen expression
    """
    return FrozenExpression(expression)


#
# Expression alias
#


@inheritdoc(match="See superclass.")
class ExpressionAlias(Expression):
    """
    An alias pointing to another expression, and representing that expression.

    Useful for substituting subexpressions of expressions without having to reconstruct
    the surrounding expression.

    When comparing or hashing expressions, an expression alias transparently defers to
    the expression it represents, hence expressions containing aliases are
    indistinguishable from their non-aliased counterparts.
    """

    def __init__(self, expression: Expression) -> None:
        """
        :param expression: the expression referred to by this alias
        """
        super().__init__()
        self._expression = expression

    @property
    def expression_(self) -> Expression:
        """
        The expression represented by this alias; may be set to a new expression.
        """
        return self._expression

    @expression_.setter
    def expression_(self, expression: Expression) -> None:
        """
        Set the expression represented by this alias.

        :param expression: the expression to be set
        """
        self._expression = expression

    @property
    def precedence_(self) -> int:
        """See superclass."""
        return self.expression_.precedence_

    @property
    def subexpressions_(self) -> tuple[Expression, ...]:
        """See superclass."""
        return (self._expression,)

    def hash_(self) -> int:
        """See superclass."""
        return self.expression_.hash_()

    def _eq_same_type(self, other: ExpressionAlias) -> bool:
        return self._expression.eq_(other._expression)


__tracker.validate()
