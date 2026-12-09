# Copyright (C) 2019-2026 Boston Consulting Group

"""
Native classes, enhanced with mixin class :class:`.HasExpressionRepr`.
"""

from __future__ import annotations

import logging
from typing import Generic, TypeVar

from typing_extensions import TypeVarTuple

from pytools.api import inheritdoc
from pytools.expression import Expression, HasExpressionRepr
from pytools.expression.atomic import Id
from pytools.expression.composite import (
    DictLiteral,
    ListLiteral,
    SetLiteral,
    TupleLiteral,
)

log = logging.getLogger(__name__)

__all__ = [
    "DictWithExpressionRepr",
    "ListWithExpressionRepr",
    "SetWithExpressionRepr",
    "TupleWithExpressionRepr",
]

#
# Type variables
#

T = TypeVar("T")
Ts = TypeVarTuple("Ts")
KT = TypeVar("KT")
VT = TypeVar("VT")


#
# Classes
#


@inheritdoc(match="See superclass.")
class ListWithExpressionRepr(HasExpressionRepr, list[T], Generic[T]):
    """
    A list that formats its string representation as an expression.
    """

    def to_expression(self) -> Expression:
        """See superclass."""
        return ListLiteral(*self)


@inheritdoc(match="See superclass.")
class TupleWithExpressionRepr(HasExpressionRepr, tuple[*Ts], Generic[*Ts]):
    """
    A tuple that formats its string representation as an expression.
    """

    __slots__ = ()

    def to_expression(self) -> Expression:
        """See superclass."""
        return TupleLiteral(*self)


@inheritdoc(match="See superclass.")
class SetWithExpressionRepr(HasExpressionRepr, set[T], Generic[T]):
    """
    A set that formats its string representation as an expression.
    """

    def to_expression(self) -> Expression:
        """See superclass."""
        return SetLiteral(*self) if self else Id(set)()


@inheritdoc(match="See superclass.")
class DictWithExpressionRepr(HasExpressionRepr, dict[KT, VT], Generic[KT, VT]):
    """
    A dictionary that formats its string representation as an expression.
    """

    def to_expression(self) -> Expression:
        """See superclass."""
        return DictLiteral(*self.items())
