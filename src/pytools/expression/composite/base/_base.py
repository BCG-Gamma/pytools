# Copyright (C) 2019-2026 Boston Consulting Group

"""
Implementation of :mod:`pytools.expression.composite.base`.
"""

import logging

from pytools.api import AllTracker, inheritdoc
from pytools.expression import Expression
from pytools.expression.atomic import Epsilon, Id
from pytools.expression.base import SimplePrefixExpression
from pytools.expression.operator import BinaryOperator, UnaryOperator

log = logging.getLogger(__name__)


#
# Exported names
#

__all__ = [
    "DictEntry",
    "KeywordArgument",
    "LambdaDefinition",
]


#
# Ensure all symbols introduced below are included in __all__
#

__tracker = AllTracker(globals())


#
# Class definitions
#


@inheritdoc(match="See superclass.")
class KeywordArgument(SimplePrefixExpression):
    """
    A keyword argument, used by functions.
    """

    _PRECEDENCE = BinaryOperator.EQ.precedence

    def __init__(self, name: str, value: object) -> None:
        """
        :param name: the name of the keyword
        :param value: the value for the keyword
        """  # noqa: D205
        super().__init__(prefix=Id(name), body=value)
        self._name = name

    @property
    def name_(self) -> str:
        """
        The name of this keyword argument.
        """
        return self._name

    @property
    def separator_(self) -> str:
        """See superclass."""
        return "="

    @property
    def value_(self) -> Expression:
        """
        The name of this keyword argument.
        """
        return self.body_

    @property
    def precedence_(self) -> int:
        """See superclass."""
        return self._PRECEDENCE


@inheritdoc(match="See superclass.")
class DictEntry(SimplePrefixExpression):
    """
    Two expressions separated by a colon, used in dictionaries.
    """

    _PRECEDENCE = BinaryOperator.COLON.precedence

    def __init__(self, key: object, value: object) -> None:
        """
        :param key: the key of the dictionary entry
        :param value: the value of the dictionary entry
        """  # noqa: D205
        super().__init__(prefix=key, body=value)

    @property
    def key_(self) -> Expression:
        """
        The key of this dictionary entry; identical with the expression prefix.
        """
        return self.prefix_

    @property
    def separator_(self) -> str:
        """A ``:``, followed by a space."""
        return ": "

    @property
    def value_(self) -> Expression:
        """
        The value of this dictionary entry; identical with the expression body.
        """
        return self.body_

    @property
    def precedence_(self) -> int:
        """See superclass."""
        return DictEntry._PRECEDENCE


@inheritdoc(match="See superclass.")
class LambdaDefinition(SimplePrefixExpression):
    """
    Function parameters and body separated by a colon, used inside lambda expressions.
    """

    _PRECEDENCE = UnaryOperator.LAMBDA.precedence

    def __init__(self, *params: Id, body: object) -> None:
        """
        :param params: the parameters of the lambda expression
        :param body: the body of the lambda expression
        """  # noqa: D205
        params_expression: Expression

        if not params:
            params_expression = Epsilon()
        elif len(params) == 1:
            params_expression = params[0]
        else:
            # deferred to avoid a circular import: BinaryOperation is defined in a
            # module that imports this one
            from pytools.expression.composite import BinaryOperation  # noqa: PLC0415

            params_expression = BinaryOperation(BinaryOperator.COMMA, *params)
        super().__init__(prefix=params_expression, body=body)

    @property
    def params_(self) -> Expression:
        """
        The parameters of the lambda expression.
        """
        return self.prefix_

    @property
    def separator_(self) -> str:
        """A ``:``, followed by a space."""
        return ": "

    @property
    def precedence_(self) -> int:
        """See superclass."""
        return LambdaDefinition._PRECEDENCE
