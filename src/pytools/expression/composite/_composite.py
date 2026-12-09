# Copyright (C) 2019-2026 Boston Consulting Group

"""
Implementation of :mod:`pytools.expression` and subpackages.
"""

from __future__ import annotations

import itertools
import logging
from abc import ABCMeta
from typing import Any, TypeVar, cast

from .base import (
    DictEntry,
    KeywordArgument,
    LambdaDefinition,
)
from pytools.api import AllTracker, inheritdoc
from pytools.expression import Expression, ExpressionAlias, make_expression
from pytools.expression.atomic import Epsilon, Id
from pytools.expression.base import (
    BracketPair,
    CollectionLiteral,
    InfixExpression,
    Invocation,
    Operation,
    SimplePrefixExpression,
)
from pytools.expression.operator import BinaryOperator, UnaryOperator

log = logging.getLogger(__name__)


#
# Exported names
#

__all__ = [
    "Attr",
    "BinaryOperation",
    "Call",
    "DictLiteral",
    "Index",
    "Lambda",
    "ListLiteral",
    "SetLiteral",
    "TupleLiteral",
    "UnaryOperation",
]

#
# Type variables
#

T = TypeVar("T")
T_Literal = TypeVar("T_Literal", bool, int, float, complex, str, bytes)


#
# Ensure all symbols introduced below are included in __all__
#

__tracker = AllTracker(globals())


#
# Class definitions
#


#
# Bracketed expressions
#


class ListLiteral(CollectionLiteral):
    """
    A list expression.
    """

    def __init__(self, *elements: Any) -> None:
        """
        :param elements: the list elements
        """
        super().__init__(brackets=BracketPair.SQUARE, elements=elements)


class TupleLiteral(CollectionLiteral):
    """
    A tuple expression.
    """

    def __init__(self, *elements: Any) -> None:
        """
        :param elements: the tuple elements
        """
        super().__init__(brackets=BracketPair.ROUND, elements=elements)


class SetLiteral(CollectionLiteral):
    """
    A set expression.
    """

    def __init__(self, *elements: Any) -> None:
        """
        :param elements: the set elements
        """
        if not elements:
            msg = "set literals must have at least one element"
            raise TypeError(msg)
        super().__init__(brackets=BracketPair.CURLY, elements=elements)


class DictLiteral(CollectionLiteral):
    """
    A dictionary expression.
    """

    def __init__(self, *args: tuple[Any, Any], **kwargs: Any) -> None:
        """
        :param args: dictionary entries as tuples ``(key, value)``
        :param kwargs: dictionary entries as keyword arguments
        """  # noqa: D205
        super().__init__(
            brackets=BracketPair.CURLY,
            elements=(
                DictEntry(key, value)
                for key, value in itertools.chain(args, kwargs.items())
            ),
        )


#
# Operations
#


@inheritdoc(match="See superclass.")
class UnaryOperation(SimplePrefixExpression, Operation, metaclass=ABCMeta):
    """
    A unary operation.
    """

    def __init__(self, operator: UnaryOperator, operand: object) -> None:
        """
        :param operator: the unary operator
        :param operand: the operand
        """  # noqa: D205
        super().__init__(prefix=Epsilon(), body=operand)
        self._operator = operator

    @property
    def separator_(self) -> str:
        """See superclass."""
        return self._operator.symbol

    @property
    def operator_(self) -> UnaryOperator:
        """See superclass."""
        return self._operator

    @property
    def operands_(self) -> tuple[Expression, ...]:
        """See superclass."""
        return self.subexpressions_

    @property
    def precedence_(self) -> int:
        """See superclass."""
        return self._operator.precedence


@inheritdoc(match="See superclass.")
class BinaryOperation(InfixExpression, Operation):
    """
    A operation with two or more operands.
    """

    def __init__(self, operator: BinaryOperator, *operands: Any) -> None:
        """
        :param operator: the binary operator applied by this operation
        :param operands: the operands applied to the binary operator
        """  # noqa: D205
        super().__init__()
        if not isinstance(operator, BinaryOperator):
            msg = f"arg operator={operator} must be an BinaryOperator"
            raise TypeError(msg)

        # a binary operation needs at least two operands
        if len(operands) < 2:  # noqa: PLR2004
            msg = "operation requires at least two operands"
            raise ValueError(msg)

        operands_expr: tuple[Expression, ...] = tuple(
            make_expression(operand) for operand in operands
        )

        first_operand = operands_expr[0]

        if (
            isinstance(first_operand, BinaryOperation)
            and first_operand.operator_ == operator
        ):
            # if first operand has the same operator, we flatten the operand
            # noinspection PyUnresolvedReferences
            operands_expr = (*first_operand.operands_, *operands_expr[1:])

        self._operator = operator
        self._operands = operands_expr

    @property
    def operator_(self) -> BinaryOperator:
        """See superclass."""
        return self._operator

    @property
    def operands_(self) -> tuple[Expression, ...]:
        """See superclass."""
        return self._operands

    @property
    def infix_(self) -> BinaryOperator:
        """See superclass."""
        return self._operator

    @property
    def precedence_(self) -> int:
        """See superclass."""
        return self.infix_.precedence

    def _flattened_operands(self) -> tuple[Expression, ...]:
        operands = self.operands_
        first_operand = operands[0]

        while isinstance(first_operand, ExpressionAlias):
            first_operand = first_operand.expression_

            if (
                isinstance(first_operand, BinaryOperation)
                and first_operand.operator_ == self.operator_
            ):
                # the operand is a BinaryOperation too, so this accesses a private
                # method of the same class
                return (
                    # see the comment above: the operand is a BinaryOperation
                    *first_operand._flattened_operands(),  # noqa: SLF001
                    *operands[1:],
                )

        return operands

    def _eq_same_type(self, other: BinaryOperation) -> bool:
        if self.operator_ == other.operator_:
            self_operands_ = self._flattened_operands()
            other_operands_ = other._flattened_operands()
            return len(self_operands_) == len(other_operands_) and all(
                a.eq_(b) for a, b in zip(self_operands_, other_operands_, strict=True)
            )
        return False


#
# Invocations
#


class Call(Invocation):
    """
    A call expression.
    """

    def __init__(self, callee: object, *args: Any, **kwargs: Any) -> None:
        """
        :param callee: the expression representing the object being called
        :param args: the positional argument(s) of the call
        :param kwargs: the keyword arguments of the call
        """  # noqa: D205
        super().__init__(
            prefix=callee,
            brackets=BracketPair.ROUND,
            args=(
                *args,
                *(KeywordArgument(name, item) for name, item in kwargs.items()),
            ),
        )

    @property
    def callee_(self) -> Expression:
        """
        The expression being called; identical with the prefix of this expression.
        """
        return self.prefix_


class Index(Invocation):
    """
    An indexing operation.
    """

    def __init__(self, collection: object, key: object) -> None:
        """
        :param collection: the collection to be indexed
        :param key: the index key
        """  # noqa: D205
        keys = key if isinstance(key, tuple) else (key,)
        super().__init__(prefix=collection, brackets=BracketPair.SQUARE, args=keys)

    @property
    def collection_(self) -> Expression:
        """
        The collection to be indexed; same as :attr:`prefix_`.
        """
        return self.prefix_


#
# Lambda
#


@inheritdoc(match="See superclass.")
class Lambda(SimplePrefixExpression):
    """
    A lambda expression.
    """

    _PRECEDENCE = UnaryOperator.LAMBDA.precedence

    def __init__(self, *params: Id, body: object) -> None:
        """
        :param params: the parameters of the lambda expression
        :param body: the body of the lambda expression
        """  # noqa: D205
        super().__init__(prefix=Epsilon(), body=LambdaDefinition(*params, body=body))
        self._has_params = len(params) > 0

    @property
    def precedence_(self) -> int:
        """See superclass."""
        return Lambda._PRECEDENCE

    @property
    def separator_(self) -> str:
        """See superclass."""
        if self._has_params:
            return f"{UnaryOperator.LAMBDA.symbol} "
        return UnaryOperator.LAMBDA.symbol


#
# Attr
#


class Attr(BinaryOperation):
    """
    The ``….…`` ("dot") operation to reference an attribute of an object.
    """

    def __init__(self, obj: object, attribute: Id | str) -> None:
        """
        :param obj: the object whose attribute is referenced
        :param attribute: the name of the attribute being referenced
        """  # noqa: D205
        if isinstance(attribute, str):
            attribute = Id(attribute)
        elif not isinstance(attribute, cast("type", Id)):
            msg = "arg attribute must be a string or an Identifier"
            raise TypeError(msg)

        if isinstance(obj, Attr):
            sub = obj.subexpressions_
            super().__init__(BinaryOperator.DOT, sub[0], *(sub[1:]), attribute)
        else:
            super().__init__(BinaryOperator.DOT, obj, attribute)


__tracker.validate()
