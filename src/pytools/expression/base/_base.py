# Copyright (C) 2019-2026 Boston Consulting Group

"""
Implementation of :mod:`pytools.expression` and subpackages.
"""

# PLC0415 (import-outside-top-level) is disabled for this module: the subpackages
# pytools.expression.atomic and .composite import their base classes from this module,
# so the atomic and composite expressions it needs (Id, Epsilon, BinaryOperation)
# cannot be imported at the top of this module without creating a circular import; the
# imports are therefore deferred to the point of use.
# ruff: noqa: PLC0415

from __future__ import annotations

import logging
from abc import ABCMeta, abstractmethod
from collections.abc import Iterable
from typing import Any, Generic, TypeVar

from pytools.api import AllTracker, inheritdoc
from pytools.expression import Expression, HasExpressionRepr, make_expression
from pytools.expression.operator import BinaryOperator, Operator

log = logging.getLogger(__name__)


#
# Exported names
#

__all__ = [
    "AtomicExpression",
    "BracketPair",
    "BracketedExpression",
    "CollectionLiteral",
    "InfixExpression",
    "Invocation",
    "Operation",
    "PrefixExpression",
    "SimplePrefixExpression",
    "SingletonExpression",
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


#
# Atomic expressions
#


@inheritdoc(match="See superclass.")
class AtomicExpression(Expression, Generic[T], metaclass=ABCMeta):
    """
    An atomic expression.

    Atomic expressions include literals and identifiers, and have no subexpressions.
    """

    @property
    def subexpressions_(self) -> tuple[Expression, ...]:
        """
        The subexpressions of this expression.

        An empty tuple, as this expression is atomic.
        """
        return ()

    @property
    @abstractmethod
    def text_(self) -> str:
        """
        The text representing this atomic expression.
        """

    @property
    @abstractmethod
    def value_(self) -> T:
        """
        The underlying value of this atomic expression.
        """

    @property
    def precedence_(self) -> int:
        """See superclass."""
        return BinaryOperator.MAX_PRECEDENCE

    def _eq_same_type(self, other: AtomicExpression[Any]) -> bool:
        # mypy considers the type of this expression Any, not bool
        return self.value_ == other.value_  # type: ignore[no-any-return]

    def hash_(self) -> int:
        """See superclass."""
        return hash((type(self), self.value_))


#
# Complex expressions
#


class SingletonExpression(Expression, metaclass=ABCMeta):
    """
    An expression with a single subexpression.
    """

    @property
    @abstractmethod
    def subexpression_(self) -> Expression:
        """
        The subexpression of this expression.
        """

    @property
    def subexpressions_(self) -> tuple[Expression, ...]:
        """
        A tuple with this expression's subexpression as its only element.
        """
        return (self.subexpression_,)


#
# Bracketed expressions
#


@inheritdoc(match="See superclass.")
class BracketPair(HasExpressionRepr):
    """
    A pair of brackets.
    """

    #: A pair of round brackets.
    ROUND: BracketPair
    #: A pair of square brackets.
    SQUARE: BracketPair
    #: A pair of curly brackets.
    CURLY: BracketPair
    #: A pair of angled brackets.
    ANGLED: BracketPair

    #: The opening bracket.
    opening: str
    #: The closing bracket.
    closing: str

    def __init__(self, opening: str, closing: str) -> None:
        """
        :param opening: the opening bracket
        :param closing: the closing bracket
        """  # noqa: D205
        self.opening = opening
        self.closing = closing

    def to_expression(self) -> Expression:
        """See superclass."""
        from pytools.expression.atomic import Id

        return Id(BracketPair.__name__)(opening=self.opening, closing=self.closing)


BracketPair.ROUND = BracketPair("(", ")")
BracketPair.SQUARE = BracketPair("[", "]")
BracketPair.CURLY = BracketPair("{", "}")
BracketPair.ANGLED = BracketPair("<", ">")


@inheritdoc(match="See superclass.")
class BracketedExpression(SingletonExpression, metaclass=ABCMeta):
    """
    An expression surrounded by brackets.
    """

    def __init__(self, brackets: BracketPair, subexpression: object) -> None:
        """
        :param brackets: the brackets enclosing this expression's subexpressions
        :param subexpression: the subexpression enclosed by brackets
        """  # noqa: D205
        super().__init__()
        self._brackets = brackets
        self._subexpression = make_expression(subexpression)

    @property
    def brackets_(self) -> BracketPair:
        """
        The brackets enclosing this expression's subexpressions.
        """
        return self._brackets

    @property
    def subexpression_(self) -> Expression:
        """
        The subexpression enclosed by the brackets.
        """
        return self._subexpression

    @property
    def precedence_(self) -> int:
        """See superclass."""
        return Operator.MAX_PRECEDENCE

    def hash_(self) -> int:
        """See superclass."""
        return hash((type(self), self.brackets_, self.subexpression_.hash_()))

    def _eq_same_type(self, other: BracketedExpression) -> bool:
        return self.brackets_ == other.brackets_ and self.subexpression_.eq_(
            other.subexpression_
        )


class CollectionLiteral(BracketedExpression):
    """
    A collection literal, e.g., a list, set, tuple, or dictionary.
    """

    _elements: tuple[Expression, ...]

    def __init__(self, brackets: BracketPair, elements: Iterable[Any]) -> None:
        """
        :param brackets: the brackets enclosing the collection
        :param elements: the elements of the collection
        """  # noqa: D205
        from pytools.expression.atomic import Epsilon
        from pytools.expression.composite import BinaryOperation

        elements_tuple: tuple[Expression, ...] = tuple(map(make_expression, elements))

        subexpression: Expression
        if not elements_tuple:
            subexpression = Epsilon()
        elif len(elements_tuple) == 1:
            subexpression = elements_tuple[0]
        else:
            subexpression = BinaryOperation(BinaryOperator.COMMA, *elements_tuple)

        super().__init__(brackets, subexpression)

        self._elements = elements_tuple

    @property
    def subexpression_(self) -> Expression:
        """
        The subexpression representing the element(s) of this collection literal.

        The subexpression is one of the following:

        - an :class:`.Epsilon` expression for an empty collection
        - an arbitrary expression for a collection with a single element
        - a :class:`.BinaryOperation` with a :attr:`.BinaryOperator.COMMA`
          operator for collections with two or more elements
        """
        return super().subexpression_

    @property
    def elements_(self) -> tuple[Expression, ...]:
        """
        The expression(s) representing the elements of this expression.
        """
        return self._elements


#
# Operations
#


@inheritdoc(match="See superclass.")
class Operation(Expression, metaclass=ABCMeta):
    """
    Abstract base class for operation expressions.
    """

    @property
    def subexpressions_(self) -> tuple[Expression, ...]:
        """See superclass."""
        return self.operands_

    @property
    @abstractmethod
    def operator_(self) -> Operator:
        """
        The operator of this operation.
        """

    @property
    @abstractmethod
    def operands_(self) -> tuple[Expression, ...]:
        """
        The operands of this operation; same as :attr:`subexpressions_`.
        """


#
# Prefix expressions
#


@inheritdoc(match="See superclass.")
class PrefixExpression(Expression, metaclass=ABCMeta):
    """
    A prefix expression.

    Combines a prefix and a subexpression, optionally separated by one or more
    characters.
    """

    @property
    @abstractmethod
    def prefix_(self) -> Expression:
        """
        The prefix of this expression.
        """

    @property
    def separator_(self) -> str:
        """
        One or more characters separating the prefix and the subexpression.
        """
        return ""

    @property
    @abstractmethod
    def body_(self) -> Expression:
        """
        The body of this expression.
        """

    @property
    def subexpressions_(self) -> tuple[Expression, ...]:
        """
        A tuple containing the prefix and the body of this expression.
        """
        return self.prefix_, self.body_

    def _eq_same_type(self, other: PrefixExpression) -> bool:
        return self.prefix_.eq_(other.prefix_) and self.body_.eq_(other.body_)

    def hash_(self) -> int:
        """See superclass."""
        return hash(
            (type(self), self.prefix_.hash_(), self.separator_, self.body_.hash_())
        )


@inheritdoc(match="See superclass.")
class SimplePrefixExpression(PrefixExpression, metaclass=ABCMeta):
    """
    An abstract base implementation of simple prefix expressions.
    """

    def __init__(self, prefix: object, body: object) -> None:
        """
        :param prefix: the prefix of the expression
        :param body: the body of the expression
        """  # noqa: D205
        super().__init__()
        self._prefix = make_expression(prefix)
        self._body = make_expression(body)

    @property
    def prefix_(self) -> Expression:
        """See superclass."""
        return self._prefix

    @property
    def body_(self) -> Expression:
        """See superclass."""
        return self._body


@inheritdoc(match="See superclass.")
class Invocation(PrefixExpression):
    """
    An invocation of one expression on another.

    Has the shape ``<expression>(<expression>)`` or ``<expression>[<expression>]``.
    """

    _PRECEDENCE = BinaryOperator.DOT.precedence

    def __init__(
        self, prefix: object, brackets: BracketPair, args: Iterable[Any]
    ) -> None:
        """
        :param prefix: the expression representing the object being invoked
        :param brackets: the brackets surrounding the invocation argument(s)
        :param args: the invocation argument(s); can also be an empty iterable
        """  # noqa: D205
        super().__init__()
        self._prefix = make_expression(prefix)
        self._invocation = CollectionLiteral(brackets=brackets, elements=args)

    @property
    def prefix_(self) -> Expression:
        """See superclass."""
        return self._prefix

    @property
    def body_(self) -> CollectionLiteral:
        """
        The expression representing the arguments enclosed by brackets.
        """
        return self._invocation

    @property
    def precedence_(self) -> int:
        """See superclass."""
        return Invocation._PRECEDENCE


#
# BinaryOperator expressions
#


@inheritdoc(match="See superclass.")
class InfixExpression(Expression, metaclass=ABCMeta):
    """
    An infix expression, separating any number of subexpressions with an infix symbol.
    """

    @property
    @abstractmethod
    def infix_(self) -> BinaryOperator:
        """
        The infix used to separate this expression's subexpressions.
        """

    def hash_(self) -> int:
        """See superclass."""
        return hash(
            (
                type(self),
                self.infix_,
                *(subexpression.hash_() for subexpression in self.subexpressions_),
            )
        )


__tracker.validate()
