# Copyright (C) 2019-2026 Boston Consulting Group

"""
String representations of expressions.
"""

from __future__ import annotations

import logging
from abc import ABCMeta, abstractmethod
from dataclasses import dataclass
from typing import Any, Final, NamedTuple

from typing_extensions import override

from pytools.api import AllTracker, inheritdoc
from pytools.expression import Expression, ExpressionAlias, ExpressionFormatter
from pytools.expression.atomic import Epsilon
from pytools.expression.base import (
    AtomicExpression,
    BracketPair,
    BracketedExpression,
    InfixExpression,
    PrefixExpression,
)
from pytools.expression.composite import TupleLiteral
from pytools.expression.operator import BinaryOperator

log = logging.getLogger(__name__)

__all__ = ["PythonExpressionFormatter"]


#
# Private helper classes
#


class FormattingConfig(NamedTuple):
    """
    The parameters to use for formatting an expression.
    """

    max_width: int = 80
    """maximum line width"""
    indent_width: int = 4
    """number of spaces in one indentation"""
    single_line: bool = False
    """if ``True``, always produce a single line regardless of width"""


@dataclass
class IndentedLine:
    """
    An indented line of text.
    """

    #: the number of indentation levels
    indent: int
    #: the text in this line
    text: str

    def prepend(self, text: str) -> IndentedLine:
        """
        Add the given text to the start of this indented line.

        :param text: the text to add
        :return: a copy of this indented line, with the text added
        """
        return IndentedLine(indent=self.indent, text=text + self.text)

    def append(self, text: str) -> IndentedLine:
        """
        Add the given text to the end of this indented line.

        :param text: the text to add
        :return: a copy of this indented line, with the text added
        """
        return IndentedLine(indent=self.indent, text=self.text + text)

    def __add__(self, other: str) -> IndentedLine:
        return self.append(text=other)

    def __radd__(self, other: str) -> IndentedLine:
        return self.prepend(text=other)

    def __len__(self) -> int:
        return len(self.text)


class TextualForm:
    """
    A hierarchical textual representation of an expression.
    """

    #: the default formatting configuration for rendering textual forms
    DEFAULT_FORMAT = FormattingConfig()

    @staticmethod
    def from_expression(expression: Expression) -> TextualForm:
        """
        Generate a textual form for the given expression.

        :param expression: the expression to be transformed
        :return: the resulting textual form
        """
        if expression is Epsilon():
            return EMPTY_FORM
        if isinstance(expression, AtomicExpression):
            return AtomicForm(expression)
        if isinstance(expression, BracketedExpression):
            return BracketedForm.from_bracketed_expression(expression)
        if isinstance(expression, InfixExpression):
            return InfixForm.from_infix_expression(expression)
        if isinstance(expression, PrefixExpression):
            return PrefixForm.from_prefix_expression(expression)
        if isinstance(expression, ExpressionAlias):
            return TextualForm.from_expression(expression.expression_)
        msg = f"unknown expression type: {type(expression)}"
        raise TypeError(msg)

    @property
    def needs_multi_line_encapsulation(self) -> bool:
        """
        If ``True``, enclose this form in brackets when rendered across multiple lines.
        """
        return False

    def to_text(self, config: FormattingConfig = DEFAULT_FORMAT) -> str:
        """
        Render this textual form as a string.

        :param config: the formatting configuration to use
        :return: the resulting string
        """
        if config.single_line:
            return self.to_single_line()

        def _spacing(indent: int) -> str:
            return " " * (config.indent_width * indent)

        return "\n".join(
            f"{_spacing(line.indent)}{line.text}"
            for line in self.to_lines(config=config)
        )

    @abstractmethod
    def to_lines(
        self,
        config: FormattingConfig,
        indent: int = 0,
        leading_characters: int = 0,
        trailing_characters: int = 0,
    ) -> list[IndentedLine]:
        """
        Generate a list of indented lines from this textual form.

        :param config: the rendering configuration
        :param indent: the indentation level to use as a starting point
        :param leading_characters: space to reserve in the first line for leading
            characters (needed to determine whether maximum width has been exceeded)
        :param trailing_characters: space to reserve in the last line for trailing
            characters (needed to determine whether maximum width has been exceeded)
        :return: a list of indented lines generated from this textual form
        """

    @abstractmethod
    def to_single_line(self) -> str:
        """
        Convert this representation to a single-line string.

        :return: the resulting string
        """

    def encapsulate(
        self, *, condition: bool = True, single_line: bool = True
    ) -> TextualForm:
        """
        Return this form encapsulated in round parentheses.

        :param condition: if ``False``, do not encapsulate this form
        :param single_line: if ``False``, render the encapsulation only when the form
            is rendered across multiple lines
        :return: the resulting form depending on the condition
        """
        return (
            BracketedForm(
                brackets=BracketPair.ROUND, subform=self, single_line=single_line
            )
            if condition
            else self
        )

    @abstractmethod
    def __len__(self) -> int:
        pass

    def __repr__(self) -> str:
        return self.to_text()


class EmptyForm(TextualForm):
    """
    An empty form representing the _epsilon_ expression.
    """

    @override
    def to_lines(
        self,
        config: FormattingConfig,
        indent: int = 0,
        leading_characters: int = 0,
        trailing_characters: int = 0,
    ) -> list[IndentedLine]:
        """See superclass."""
        return []

    to_lines.__doc__ = TextualForm.to_lines.__doc__

    def to_single_line(self) -> str:
        """See superclass."""
        return ""

    to_single_line.__doc__ = TextualForm.to_single_line.__doc__

    def __len__(self) -> int:
        """See superclass."""
        return 0


EMPTY_FORM = EmptyForm()


class AtomicForm(TextualForm):
    """
    A textual representation of an atomic expression.
    """

    def __init__(self, expression: AtomicExpression[Any]) -> None:
        self.text = expression.text_

    @override
    def to_lines(
        self,
        config: FormattingConfig,
        indent: int = 0,
        leading_characters: int = 0,
        trailing_characters: int = 0,
    ) -> list[IndentedLine]:
        """See superclass."""
        return [IndentedLine(indent=indent, text=self.to_single_line())]

    to_lines.__doc__ = TextualForm.to_lines.__doc__

    def to_single_line(self) -> str:
        """See superclass."""
        return self.text

    to_single_line.__doc__ = TextualForm.to_single_line.__doc__

    def __len__(self) -> int:
        return len(self.text)


@inheritdoc(match="""See superclass.""")
class ComplexForm(TextualForm, metaclass=ABCMeta):
    """
    Base class of non-atomic forms.
    """

    def __init__(self, length: int) -> None:
        """
        :param length: the length of the single-line representation of this form
        """
        self._len = length

    def to_lines(
        self,
        config: FormattingConfig,
        indent: int = 0,
        leading_characters: int = 0,
        trailing_characters: int = 0,
    ) -> list[IndentedLine]:
        """See superclass."""
        if (
            leading_characters
            + len(self)
            + indent * config.indent_width
            + trailing_characters
            > config.max_width
        ):
            return self.to_multiple_lines(
                config=config,
                indent=indent,
                leading_characters=leading_characters,
                trailing_characters=trailing_characters,
            )
        return [IndentedLine(indent=indent, text=self.to_single_line())]

    @abstractmethod
    def to_multiple_lines(
        self,
        config: FormattingConfig,
        indent: int,
        leading_characters: int,
        trailing_characters: int,
    ) -> list[IndentedLine]:
        """
        Convert this representation to multiple lines.

        :param config: the formatting configuration to use
        :param indent: global indent of this expression
        :param leading_characters: leading space to reserve in first line
        :param trailing_characters: trailing space to reserve in last line
        :return: resulting lines
        """

    def __len__(self) -> int:
        return self._len


@inheritdoc(match="""See superclass.""")
class BracketedForm(ComplexForm):
    """
    A hierarchical textual representation of a complex expression.
    """

    def __init__(
        self,
        brackets: BracketPair,
        subform: TextualForm,
        *,
        single_line: bool = True,
        trailing_comma: bool = False,
    ) -> None:
        """
        :param brackets: the brackets surrounding the subform(s)
        :param subform: the subform to be bracketed
        :param single_line: if ``False``, do not render the brackets in single-line
            output
        :param trailing_comma: if ``True``, add a comma after the subform, as required
            for tuples with a single element
        """  # noqa: D205
        super().__init__(
            length=(
                (len(brackets.opening) + len(brackets.closing)) if single_line else 0
            )
            + len(subform)
            + (1 if trailing_comma else 0)
        )

        self.brackets = brackets
        self.subform = subform
        self.single_line = single_line
        self.trailing_comma = trailing_comma

    @staticmethod
    def from_bracketed_expression(expression: BracketedExpression) -> BracketedForm:
        """
        Make a bracketed from for the given bracketed expression.

        :param expression: the bracketed expression to convert
        :return: the resulting bracketed form
        """
        return BracketedForm(
            brackets=expression.brackets_,
            subform=TextualForm.from_expression(expression.subexpression_),
            # a tuple with a single element needs a comma to distinguish it from a
            # parenthesized expression
            trailing_comma=(
                isinstance(expression, TupleLiteral) and len(expression.elements_) == 1
            ),
        )

    def to_single_line(self) -> str:
        """See superclass."""
        subform_text = self.subform.to_single_line()
        if self.trailing_comma:
            subform_text += ","
        if self.single_line:
            # render the brackets only when they are visible in single-line forms
            return f"{self.brackets.opening}{subform_text}{self.brackets.closing}"
        return subform_text

    @override
    def to_multiple_lines(
        self,
        config: FormattingConfig,
        indent: int,
        leading_characters: int,
        trailing_characters: int,
    ) -> list[IndentedLine]:
        """See superclass."""
        subform_lines = self.subform.to_lines(
            config=config,
            indent=indent + 1,
            leading_characters=0,
            trailing_characters=1 if self.trailing_comma else 0,
        )
        if self.trailing_comma:
            subform_lines[-1] = subform_lines[-1].append(",")
        return [
            IndentedLine(indent=indent, text=self.brackets.opening),
            *subform_lines,
            IndentedLine(indent=indent, text=self.brackets.closing),
        ]


@inheritdoc(match="""See superclass.""")
class PrefixForm(ComplexForm):
    """
    A hierarchical textual representation of a complex expression.
    """

    def __init__(self, prefix: TextualForm, separator: str, body: TextualForm) -> None:
        """
        :param prefix: the prefix form
        :param separator: characters separating the prefix from the subform
        :param body: the body form
        """  # noqa: D205
        super().__init__(length=len(prefix) + len(separator) + len(body))

        self.prefix = prefix
        self.separator = separator
        self.body = body

    @staticmethod
    def from_prefix_expression(expression: PrefixExpression) -> TextualForm:
        """
        Create a prefixed form from the given prefix expression.

        :param expression: the prefix expression for which to create a prefixed form
        """
        prefix = expression.prefix_
        prefix_form = TextualForm.from_expression(prefix).encapsulate(
            condition=prefix.precedence_ < expression.precedence_
        )

        body = expression.body_
        encapsulate_body = body.precedence_ < expression.precedence_
        body_form = TextualForm.from_expression(body)

        body_form = body_form.encapsulate(
            condition=encapsulate_body or body_form.needs_multi_line_encapsulation,
            single_line=encapsulate_body,
        )

        separator = expression.separator_
        if len(prefix_form) and separator[:1].isalpha():
            separator = " " + separator
        if len(body_form) and separator[-1:].isalpha():
            separator += " "

        return PrefixForm(prefix=prefix_form, separator=separator, body=body_form)

    @property
    def needs_multi_line_encapsulation(self) -> bool:
        """See superclass."""
        return self.prefix.needs_multi_line_encapsulation

    def to_single_line(self) -> str:
        """See superclass."""
        return (
            self.prefix.to_single_line() + self.separator + self.body.to_single_line()
        )

    def to_multiple_lines(
        self,
        config: FormattingConfig,
        indent: int,
        leading_characters: int,
        trailing_characters: int,
    ) -> list[IndentedLine]:
        """See superclass."""
        prefix_lines: list[IndentedLine] = self.prefix.to_lines(
            config=config,
            indent=indent,
            leading_characters=leading_characters,
            trailing_characters=0,
        )

        separator = self.separator

        subform_lines = self.body.to_lines(
            config=config,
            indent=indent,
            leading_characters=(len(prefix_lines[-1]) if prefix_lines else 0)
            + len(separator),
            trailing_characters=trailing_characters,
        )

        if prefix_lines:
            subform_lines[0] = prefix_lines[-1] + separator + subform_lines[0].text
        else:
            subform_lines[0] = separator + subform_lines[0]

        return prefix_lines[:-1] + subform_lines


@inheritdoc(match="""See superclass.""")
class InfixForm(ComplexForm):
    """
    A hierarchical textual representation of a complex expression.
    """

    PADDING_NONE = "none"
    PADDING_RIGHT = "right"
    PADDING_BOTH = "both"

    __PADDING_SPACES: Final = {PADDING_NONE: 0, PADDING_RIGHT: 1, PADDING_BOTH: 2}

    def __init__(
        self,
        infix: str = "",
        infix_padding: str = PADDING_BOTH,
        subforms: tuple[TextualForm, ...] = (),
    ) -> None:
        """
        :param infix: the infix operator separating the subforms
        :param infix_padding: the padding mode for the infix operator
        :param subforms: the subforms
        """  # noqa: D205
        if infix_padding not in InfixForm.__PADDING_SPACES:
            msg = (
                f"arg infix_padding must be one of "
                f"{', '.join(map(repr, InfixForm.__PADDING_SPACES))}, "
                f"but is {infix_padding!r}"
            )
            raise ValueError(msg)

        if infix_padding is InfixForm.PADDING_RIGHT:
            subforms = tuple(
                subform.encapsulate(
                    condition=isinstance(subform, InfixForm), single_line=False
                )
                for subform in subforms
            )

        super().__init__(
            length=(
                sum(len(inner_representation) for inner_representation in subforms)
                + max(len(subforms) - 1, 0)
                * (len(infix) + (InfixForm.__PADDING_SPACES[infix_padding]))
            )
        )

        self.infix = infix
        self.infix_padding = infix_padding
        self.subforms = subforms

    @staticmethod
    def from_infix_expression(expression: InfixExpression) -> TextualForm:
        """
        Create a infix form from the given infix expression.

        :param expression: the infix expression to render the text from
        :return: the resulting textual form
        """
        subexpressions = expression.subexpressions_
        n_subexpressions = len(subexpressions)
        if n_subexpressions == 1:
            return TextualForm.from_expression(subexpressions[0])

        last_subexpression = n_subexpressions - 1
        subforms = tuple(
            TextualForm.from_expression(subexpression).encapsulate(
                condition=(
                    subexpression.precedence_ < expression.precedence_
                    if pos == 0
                    else (
                        subexpression.precedence_ <= expression.precedence_
                        and (
                            # a trailing prefix expression with an empty prefix does
                            # not need to be encapsulated (e.g., unary operators)
                            pos < last_subexpression
                            or not (
                                isinstance(subexpression, PrefixExpression)
                                and subexpression.prefix_ is Epsilon()
                            )
                        )
                    )
                )
            )
            for pos, subexpression in enumerate(subexpressions)
        )

        infix = expression.infix_

        infix_padding = (
            InfixForm.PADDING_RIGHT
            if infix in [BinaryOperator.COMMA, BinaryOperator.COLON]
            else (
                InfixForm.PADDING_NONE
                if infix
                in [BinaryOperator.DOT, BinaryOperator.SLICE, BinaryOperator.NONE]
                else InfixForm.PADDING_BOTH
            )
        )

        return InfixForm(
            infix=infix.symbol, infix_padding=infix_padding, subforms=subforms
        )

    @property
    def needs_multi_line_encapsulation(self) -> bool:
        """See superclass."""
        return True

    def to_single_line(self) -> str:
        """See superclass."""
        if self.infix:
            infix_padding = self.infix_padding
            if infix_padding is InfixForm.PADDING_NONE:
                infix = self.infix
            elif infix_padding is InfixForm.PADDING_RIGHT:
                infix = f"{self.infix} "
            else:
                # PADDING_BOTH; all other padding modes are rejected by the constructor
                infix = f" {self.infix} "
        else:
            infix = ""

        return infix.join(subform.to_single_line() for subform in self.subforms)

    def to_multiple_lines(
        self,
        config: FormattingConfig,
        indent: int,
        leading_characters: int,
        trailing_characters: int,
    ) -> list[IndentedLine]:
        """See superclass."""
        subforms: tuple[TextualForm, ...] = self.subforms

        result: list[IndentedLine] = []

        if len(subforms) == 1:
            result.extend(
                subforms[0].to_lines(
                    config=config,
                    indent=indent,
                    leading_characters=leading_characters,
                    trailing_characters=trailing_characters,
                )
            )

        else:
            last_idx = len(subforms) - 1
            infix = self.infix

            lines: list[IndentedLine]

            if self.infix_padding is InfixForm.PADDING_RIGHT:
                len_infix = len(infix)
                for idx, inner_representation in enumerate(subforms):
                    lines = inner_representation.to_lines(
                        config=config,
                        indent=indent,
                        leading_characters=(leading_characters if idx == 0 else 0),
                        trailing_characters=(
                            len_infix if idx < last_idx else trailing_characters
                        ),
                    )

                    if idx != last_idx:
                        # append infix to last line,
                        # except we're in the last representation
                        lines[-1] += infix

                    result.extend(lines)
            else:
                if self.infix_padding is InfixForm.PADDING_BOTH:
                    infix += " "

                len_infix = len(infix)
                for idx, inner_representation in enumerate(subforms):
                    lines = inner_representation.to_lines(
                        config=config,
                        indent=indent,
                        leading_characters=(
                            leading_characters if idx == 0 else len_infix
                        ),
                        trailing_characters=(
                            trailing_characters if idx == last_idx else 0
                        ),
                    )
                    if idx != 0:
                        # prepend infix to first line,
                        # except we're in the first representation
                        if lines:
                            lines[0] = infix + lines[0]
                        else:
                            lines = [IndentedLine(indent=indent, text=infix)]

                    result.extend(lines)

        return result


#
# Public classes
#

__tracker = AllTracker(globals())


@inheritdoc(match="""See superclass.""")
class PythonExpressionFormatter(ExpressionFormatter):
    """
    Formats expression objects as Python expressions, in line with the `black` style.
    """

    def __init__(
        self,
        max_width: int = 80,
        indent_width: int = 4,
        *,
        single_line: bool = False,
    ) -> None:
        """
        :param max_width: the maximum line width (ignored when enforcing single-line
            text (default: 80)
        :param indent_width: the width of one indentation in spaces (default: 4)
        :param single_line: if ``False``, include line breaks to keep the width within
            maximum bounds (default: ``False``)
        """  # noqa: D205
        self._config = FormattingConfig(
            max_width=max_width, indent_width=indent_width, single_line=single_line
        )

    def to_text(self, expression: Expression) -> str:
        """See superclass."""
        form = TextualForm.from_expression(expression)

        # if the outermost form needs multiline encapsulation, do it
        form = form.encapsulate(
            condition=form.needs_multi_line_encapsulation, single_line=False
        )

        return form.to_text(self._config)


__tracker.validate()
