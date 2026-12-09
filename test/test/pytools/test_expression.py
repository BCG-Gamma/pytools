# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for module pytools.expression.
"""

import logging

import numpy as np
import pytest

from pytools.expression import (
    Expression,
    HasExpressionRepr,
    freeze,
    make_expression,
)
from pytools.expression.atomic import Epsilon, Id, Lit
from pytools.expression.composite import (
    BinaryOperation,
    Call,
    DictLiteral,
    Lambda,
    ListLiteral,
    SetLiteral,
    TupleLiteral,
    UnaryOperation,
)
from pytools.expression.formatter import PythonExpressionFormatter
from pytools.expression.formatter._python import InfixForm, TextualForm
from pytools.expression.operator import BinaryOperator, UnaryOperator

log = logging.getLogger(__name__)


def test_base_import() -> None:
    """
    Test if the expression base package can be imported without errors.
    """
    # the test is meant to fail on its own if the import fails
    from pytools.expression import base  # noqa: PLC0415

    assert base.AtomicExpression is not None


def test_expression_formatting() -> None:
    """
    Basic formatting tests.
    """
    # expression 1

    e = Call(Id.f, (1 | Lit(2)) >> Lit("x") % Id.x, abc=-Lit(5))

    expr_1 = e * (e + e + e - e * e)
    form_1 = TextualForm.from_expression(expr_1)
    repr_1 = PythonExpressionFormatter(single_line=True).to_text(expr_1)
    assert len(form_1) == len(repr_1), f"length of {repr_1}"

    assert (
        str(expr_1)
        == """\
(
    f((1 | 2) >> 'x' % x, abc=-5)
    * (
        f((1 | 2) >> 'x' % x, abc=-5)
        + f((1 | 2) >> 'x' % x, abc=-5)
        + f((1 | 2) >> 'x' % x, abc=-5)
        - f((1 | 2) >> 'x' % x, abc=-5) * f((1 | 2) >> 'x' % x, abc=-5)
    )
)"""
    )

    # expression 2, generated with from_value

    expr_2 = make_expression([1, 2, {3: 4, 5: e}])
    assert str(expr_2) == "[1, 2, {3: 4, 5: f((1 | 2) >> 'x' % x, abc=-5)}]"

    # expression 3

    expr_3 = Id.g(param=(e, e + e, ~(e * e + e)))
    assert (
        str(expr_3)
        == """\
g(
    param=(
        f((1 | 2) >> 'x' % x, abc=-5),
        f((1 | 2) >> 'x' % x, abc=-5) + f((1 | 2) >> 'x' % x, abc=-5),
        ~(
            f((1 | 2) >> 'x' % x, abc=-5) * f((1 | 2) >> 'x' % x, abc=-5)
            + f((1 | 2) >> 'x' % x, abc=-5)
        )
    )
)"""
    )

    expr_4 = Lambda(body=e)
    assert repr(expr_4) == "lambda : f((1 | 2) >> 'x' % x, abc=-5)"

    expr_5 = Lambda(Id.x, body=e)(Lit(5))
    assert repr(expr_5) == "(lambda x: f((1 | 2) >> 'x' % x, abc=-5))(5)"

    expr_6 = Lambda(Id.x, Id.y, body=e)(Lit(5), 6)
    assert repr(expr_6) == "(lambda x, y: f((1 | 2) >> 'x' % x, abc=-5))(5, 6)"


def test_expression_repr_html() -> None:
    """
    Test the HTML representation of an expression, as shown in notebooks.

    It must equal the plain text representation wrapped in a ``<pre>`` element, so that
    the layout of long expressions is identical in both.
    """
    # create an expression
    e = Call(Id.f, (1 | Lit(2)) >> Lit("x") % Id.x, abc=-Lit(5))
    expr = e * (e + e + e - e * e)

    # create the expected representations
    expected_formatted_expression = """(
    f((1 | 2) >> 'x' % x, abc=-5)
    * (
        f((1 | 2) >> 'x' % x, abc=-5)
        + f((1 | 2) >> 'x' % x, abc=-5)
        + f((1 | 2) >> 'x' % x, abc=-5)
        - f((1 | 2) >> 'x' % x, abc=-5) * f((1 | 2) >> 'x' % x, abc=-5)
    )
)"""
    # test if the string representation is generated as expected
    assert str(expr) == expected_formatted_expression

    # test if the html representation is generated as expected
    assert expr._repr_html_() == f"<pre>{expected_formatted_expression}\n</pre>\n"


def test_expression() -> None:
    """
    Test the textual form of each type of expression against its expected string.

    One table covers all expression types, including the empty and minimal variants of
    containers and slices, which are special cases in the formatter. For each entry, the
    length predicted by the textual form and the output of the single-line formatter are
    checked, since layout decisions rely on the predicted length matching the rendered
    length.
    """
    lit_5 = Lit(5)
    lit_abc = Lit("abc")
    expressions: list[tuple[Expression, str]] = [
        (lit_5, "5"),
        (lit_abc, "'abc'"),
        (Id.xx, "xx"),
        (Call(Id("func"), lit_5, lit_abc), "func(5, 'abc')"),
        (ListLiteral(lit_5, lit_abc, Id.xx), "[5, 'abc', xx]"),
        (SetLiteral(lit_5, lit_abc, Id.xx), "{5, 'abc', xx}"),
        (TupleLiteral(lit_5, lit_abc, Id.xx), "(5, 'abc', xx)"),
        (DictLiteral(**{"5": lit_abc, "x": lit_5}), "{'5': 'abc', 'x': 5}"),
        (DictLiteral((lit_5, lit_abc), (Id.xx, lit_5)), "{5: 'abc', xx: 5}"),
        (BinaryOperation(BinaryOperator.ADD, lit_5, lit_abc, Id.xx), "5 + 'abc' + xx"),
        (Call(Id("func")), "func()"),
        (ListLiteral(), "[]"),
        (SetLiteral(1), "{1}"),
        (TupleLiteral(), "()"),
        (TupleLiteral(lit_5), "(5,)"),
        (TupleLiteral(TupleLiteral(lit_5)), "((5,),)"),
        (TupleLiteral(TupleLiteral(lit_5, lit_abc)), "((5, 'abc'),)"),
        (ListLiteral(TupleLiteral(lit_5)), "[(5,)]"),
        (DictLiteral(), "{}"),
        (Id.xx.isalpha(), "xx.isalpha()"),
        (Id.xx[:], "xx[:]"),
        (Id.xx[::1], "xx[::1]"),
        (Id.xx[2::3, 1], "xx[2::3, 1]"),
        (Id.xx[4:], "xx[4:]"),
    ]

    for expression, expected_str in expressions:
        representation = TextualForm.from_expression(expression)
        assert len(representation) == len(expected_str), f"length of {representation}"
        assert str(representation) == expected_str
        assert len(
            PythonExpressionFormatter(single_line=True).to_text(expression)
        ) == len(expected_str)

    with pytest.raises(
        TypeError, match=r"^set literals must have at least one element$"
    ):
        # Set literals must have at least one element
        SetLiteral()


def test_expression_single_element_tuple() -> None:
    """
    Test that a tuple with a single element is rendered with a trailing comma.

    Without the comma, the result would be a parenthesized expression instead of a
    tuple, both in single-line and in multi-line output.
    """
    single_line = PythonExpressionFormatter(single_line=True)
    multi_line = PythonExpressionFormatter(max_width=6)

    expression = make_expression((1,))
    assert single_line.to_text(expression) == "(1,)"
    assert multi_line.to_text(expression) == "(1,)"

    expression = make_expression(("abcdef",))
    assert single_line.to_text(expression) == "('abcdef',)"
    assert multi_line.to_text(expression) == "(\n    'abcdef',\n)"

    expression = make_expression(((1,),))
    assert single_line.to_text(expression) == "((1,),)"
    assert multi_line.to_text(expression) == "(\n    (\n        1,\n    ),\n)"

    # the rendered text evaluates to the original value
    for value in [(1,), ("abcdef",), ((1,),), ((1, 2),), ([(3,)],)]:
        for formatter in (single_line, multi_line):
            # eval is the point of the test; the input is a literal defined in the test
            assert eval(formatter.to_text(make_expression(value))) == value  # noqa: S307


def test_expression_setting() -> None:
    """
    Test that expressions cannot be modified, except for private attributes.

    Reading a public attribute creates a new expression (``x.attr``), so assigning to
    public attributes or to indices, or deleting them, must fail instead of silently
    doing something else. Names with a leading underscore do not create expressions, so
    that internal state can be stored on an expression.
    """
    x = Id.x

    # we cannot assign by index
    with pytest.raises(TypeError):
        x[5] = 7

    # we cannot delete by index
    with pytest.raises(TypeError):
        del x[5]

    # we do not get an Attr expression for names with leading "_"
    with pytest.raises(AttributeError):
        # the test checks the behavior of private names
        x._private_a(3)  # noqa: SLF001

    # ... but we can assign private fields to the expression
    x._private_b = 3  # noqa: SLF001
    # see above
    assert x._private_b == 3  # noqa: SLF001

    # we cannot assign values to public fields
    with pytest.raises(TypeError):
        x.public = 3


def test_comparison_expressions() -> None:
    """
    Test the two meanings of comparison operators on expressions.

    On plain expressions the operators build new expressions, so ``x == y`` is an
    expression and not a bool. On frozen expressions they compare structurally and
    return a bool, which is what assertions and dictionary keys need. The mixed cases
    check that a frozen and a plain expression are never considered equal.
    """
    x, y = Id.x, Id.y

    assert repr(x == y) == "x == y"
    assert repr(x != y) == "x != y"
    assert repr(x > y) == "x > y"
    assert repr(x >= y) == "x >= y"
    assert repr(x < y) == "x < y"
    assert repr(x <= y) == "x <= y"

    assert freeze(x) != freeze(y)
    assert freeze(x) != freeze(y)  # NOSONAR

    a: Expression = make_expression([(x + (y * 3)), {freeze(y): x}])
    a_copy: Expression = make_expression([(x + (y * 3)), {freeze(y): x}])
    assert isinstance(a == a_copy, Expression)
    assert isinstance(freeze(a) == a_copy, bool)
    assert freeze(a) == freeze(a_copy)
    assert freeze(a) != a_copy
    assert freeze(a) != (a_copy + 1)


def test_make_expression() -> None:
    """
    Test that Python values are converted to the matching expressions.

    Each built-in container type maps to its literal expression. Empty sets and frozen
    sets have no literal form, so they must map to a call of the type. Results are
    compared in frozen form, as that is the structural equality of expressions.
    """
    assert freeze(make_expression([1, 2, 3])) == freeze(
        ListLiteral(Lit(1), Lit(2), Lit(3))
    )
    assert freeze(make_expression((1, 2, 3))) == freeze(
        TupleLiteral(Lit(1), Lit(2), Lit(3))
    )
    assert freeze(make_expression({1, 2, 3})) == freeze(
        SetLiteral(Lit(1), Lit(2), Lit(3))
    )
    assert freeze(make_expression(set())) == freeze(Id(set)())
    assert freeze(make_expression({1: 2, 3: 4})) == freeze(
        DictLiteral((Lit(1), Lit(2)), (Lit(3), Lit(4)))
    )
    assert freeze(make_expression({"a": 2, "b": 4})) == freeze(
        DictLiteral((Lit("a"), Lit(2)), (Lit("b"), Lit(4)))
    )
    assert freeze(make_expression(frozenset({1, 2, 3}))) == freeze(
        Id(frozenset)(Lit(1), Lit(2), Lit(3))
    )
    assert freeze(make_expression([1, 2, ...])) == freeze(
        ListLiteral(Lit(1), Lit(2), Ellipsis)
    )


def test_make_expression_literals() -> None:
    """
    Test that strings, numbers and bytes become literals holding the very same object.

    Booleans are not a special case, and nor are subclasses of the literal types.
    """

    class _Text(str):
        __slots__ = ()

    for value in ["text", "", 3, 2.5, True, b"x", 1 + 2j, _Text("x")]:
        expression = make_expression(value)
        assert isinstance(expression, Lit)
        assert expression.value_ is value


def test_make_expression_none() -> None:
    """
    Test that ``None`` becomes an identifier, as it is not a valid literal.
    """
    assert freeze(make_expression(None)) == freeze(Id("None"))
    assert freeze(make_expression([None])) == freeze(ListLiteral(Id("None")))


def test_make_expression_numpy_scalars() -> None:
    """
    Test that numpy scalars become literals holding the equivalent Python values.

    Not all numpy scalars are instances of the Python types they resemble, e.g.,
    ``np.int64`` is not an ``int``.
    """
    for value, expected in [
        (np.int64(5), 5),
        (np.int32(5), 5),
        (np.float32(1.5), 1.5),
        (np.float64(1.5), 1.5),
        (np.True_, True),
        (np.complex128(1 + 2j), 1 + 2j),
        (np.str_("x"), "x"),
        (np.bytes_(b"x"), b"x"),
    ]:
        expression = make_expression(value)
        assert isinstance(expression, Lit)
        assert expression.value_ == expected
        assert type(expression.value_) in (bool, int, float, complex, str, bytes)


class _Unsupported:
    """
    An object that has no expression representation.
    """

    def __repr__(self) -> str:
        return "<unsupported>"


class _EmptyName:
    """
    An object that has an empty name, so it cannot be converted to an identifier.
    """

    __name__ = ""

    def __repr__(self) -> str:
        return "<empty name>"


def test_make_expression_unsupported() -> None:
    """
    Test that objects without an expression representation are rendered by their repr.

    These are unnamed objects that are neither literals, nor containers, nor
    expressions, including objects that have an empty name. They are converted to
    literals that are rendered using their repr, also as elements of containers.
    """
    formatter = PythonExpressionFormatter(single_line=True)

    for value, expected in [
        (_Unsupported(), "<unsupported>"),
        (_EmptyName(), "<empty name>"),
        (range(3), "range(0, 3)"),
        ([1, _Unsupported()], "[1, <unsupported>]"),
        ((_Unsupported(),), "(<unsupported>,)"),
        ({"key": _Unsupported()}, "{'key': <unsupported>}"),
    ]:
        expression = make_expression(value)
        assert formatter.to_text(expression) == expected


@pytest.mark.parametrize(
    "value",
    [
        object(),
        _Unsupported(),
        _EmptyName(),
        range(3),
        [1, _Unsupported()],
        (1, [_Unsupported()]),
        {_Unsupported()},
        frozenset({_Unsupported()}),
        {"key": _Unsupported()},
        {_Unsupported(): 1},
        np.array([_Unsupported()], dtype=object),
        np.array([[_Unsupported()]], dtype=object),
        np.array(_Unsupported(), dtype=object),
        slice(1, _Unsupported()),
    ],
)
def test_make_expression_strict(value: object) -> None:
    """
    Test that strict conversion rejects objects without an expression representation.

    The objects are rejected also if they are elements of containers, dictionary keys
    or values, elements of arrays, or bounds of slices.
    """
    with pytest.raises(TypeError, match="cannot convert an object of type"):
        make_expression(value, strict=True)


def test_make_expression_strict_supported() -> None:
    """
    Test that strict conversion gives the same result for supported values.
    """
    for value in [
        1,
        "a",
        None,
        ...,
        np.int64(3),
        [1, (2, {3})],
        {"a": [1, 2], 5: None},
        np.array([[1, 2], [3, 4]]),
        np.array(5),
        slice(1, 2, 3),
        int,
        Id.x + 1,
    ]:
        assert freeze(make_expression(value, strict=True)) == freeze(
            make_expression(value)
        )


def test_make_expression_expressions() -> None:
    """
    Test that expressions and objects with an expression representation pass through.
    """
    expression = Id.x + 1
    assert make_expression(expression) is expression

    class _HasRepr(HasExpressionRepr):
        def to_expression(self) -> Expression:
            return Id.custom(1)

    assert freeze(make_expression(_HasRepr())) == freeze(Id.custom(1))


def test_make_expression_nested() -> None:
    """
    Test that the elements of containers are converted recursively.
    """
    assert freeze(make_expression([1, [2, (3,)], {"a": {4}}])) == freeze(
        ListLiteral(
            Lit(1),
            ListLiteral(Lit(2), TupleLiteral(Lit(3))),
            DictLiteral((Lit("a"), SetLiteral(Lit(4)))),
        )
    )

    # expressions in containers are kept as they are
    assert freeze(make_expression([Id.x, 1])) == freeze(ListLiteral(Id.x, Lit(1)))

    # empty containers
    assert freeze(make_expression([])) == freeze(ListLiteral())
    assert freeze(make_expression(())) == freeze(TupleLiteral())
    assert freeze(make_expression({})) == freeze(DictLiteral())
    assert freeze(make_expression(frozenset())) == freeze(Id(frozenset)())


def test_make_expression_numpy() -> None:
    """
    Test that numpy arrays become ``array(...)`` calls with nested lists.

    Arrays without dimensions are passed on as their single value, one-dimensional
    arrays become lists, and the rows of higher-dimensional arrays are converted
    recursively.
    """
    assert freeze(make_expression(np.array(5))) == freeze(Id.array(5))
    assert freeze(make_expression(np.array([1, 2]))) == freeze(
        Id.array(ListLiteral(Lit(1), Lit(2)))
    )
    assert freeze(make_expression(np.array([[1, 2], [3, 4]]))) == freeze(
        Id.array(ListLiteral(ListLiteral(Lit(1), Lit(2)), ListLiteral(Lit(3), Lit(4))))
    )
    assert freeze(make_expression(np.array([]))) == freeze(Id.array(ListLiteral()))


def test_make_expression_slices() -> None:
    """
    Test that slices become slice operations, with missing bounds left empty.

    A step is only included if the slice has one.
    """
    slice_ = BinaryOperator.SLICE
    assert freeze(make_expression(slice(1, 2))) == freeze(
        BinaryOperation(slice_, Lit(1), Lit(2))
    )
    assert freeze(make_expression(slice(1, 2, 3))) == freeze(
        BinaryOperation(slice_, Lit(1), Lit(2), Lit(3))
    )
    assert freeze(make_expression(slice(None, 3))) == freeze(
        BinaryOperation(slice_, Epsilon(), Lit(3))
    )
    assert freeze(make_expression(slice(1, None))) == freeze(
        BinaryOperation(slice_, Lit(1), Epsilon())
    )
    assert freeze(make_expression(slice(None))) == freeze(
        BinaryOperation(slice_, Epsilon(), Epsilon())
    )
    assert freeze(make_expression(slice(None, None, 2))) == freeze(
        BinaryOperation(slice_, Epsilon(), Epsilon(), Lit(2))
    )


def test_make_expression_names() -> None:
    """
    Test that the ellipsis and named objects become identifiers.

    Named objects are classes and functions, whether built in or user-defined.
    """
    assert freeze(make_expression(...)) == freeze(Id("..."))

    def _function() -> None:
        pass

    for named in [len, int, _function, make_expression]:
        assert freeze(make_expression(named)) == freeze(Id(named))


def test_expression_operators() -> None:
    """
    Test that every Python operator builds the matching operation.

    The operator enum members are easy to mix up, so each binary and unary operator is
    checked against the operation that is expected to result from it.
    """
    a, b = Id.a, Id.b
    assert freeze(a + b) == freeze(BinaryOperation(BinaryOperator.ADD, a, b))
    assert freeze(a - b) == freeze(BinaryOperation(BinaryOperator.SUB, a, b))
    assert freeze(a * b) == freeze(BinaryOperation(BinaryOperator.MUL, a, b))
    assert freeze(a @ b) == freeze(BinaryOperation(BinaryOperator.MATMUL, a, b))
    assert freeze(a / b) == freeze(BinaryOperation(BinaryOperator.DIV, a, b))
    assert freeze(a // b) == freeze(BinaryOperation(BinaryOperator.FLOOR_DIV, a, b))
    assert freeze(a % b) == freeze(BinaryOperation(BinaryOperator.MOD, a, b))
    assert freeze(a**b) == freeze(BinaryOperation(BinaryOperator.POW, a, b))
    assert freeze(a << b) == freeze(BinaryOperation(BinaryOperator.LSHIFT, a, b))
    assert freeze(a >> b) == freeze(BinaryOperation(BinaryOperator.RSHIFT, a, b))
    assert freeze(a & b) == freeze(BinaryOperation(BinaryOperator.AND_BITWISE, a, b))
    assert freeze(a ^ b) == freeze(BinaryOperation(BinaryOperator.XOR_BITWISE, a, b))
    assert freeze(a | b) == freeze(BinaryOperation(BinaryOperator.OR_BITWISE, a, b))
    assert freeze(-a) == freeze(UnaryOperation(UnaryOperator.NEG, operand=a))
    assert freeze(+a) == freeze(UnaryOperation(UnaryOperator.POS, operand=a))
    assert freeze(~a) == freeze(UnaryOperation(UnaryOperator.INVERT, operand=a))


def test_operator_precedence() -> None:
    """
    Test that parentheses are inserted only where they are needed.

    Operators of equal precedence are left-associative, so redundant parentheses must be
    dropped there and kept on the right. Explicitly parenthesised and unparenthesised
    Python source produces the same expression tree, so both must produce the same text.
    """
    a, b, c = Id.a, Id.b, Id.c
    assert str(a + b + c) == "a + b + c"
    assert str((a + b) + c) == "a + b + c"
    assert str(a + (b + c)) == "a + (b + c)"
    assert str(a / b / c) == "a / b / c"
    assert str((a / b) / c) == "a / b / c"
    assert str(a / (b / c)) == "a / (b / c)"
    assert str(a * b + c) == "a * b + c"
    assert str((a * b) + c) == "a * b + c"
    assert str(a * (b + c)) == "a * (b + c)"
    assert str(a + b * c) == "a + b * c"
    assert str((a + b) * c) == "(a + b) * c"
    assert str(a + (b * c)) == "a + b * c"


def test_infix_form_padding() -> None:
    """
    Test that infix forms reject unknown padding modes.
    """
    with pytest.raises(ValueError, match=r"arg infix_padding must be one of"):
        InfixForm(infix="+", infix_padding="invalid")
