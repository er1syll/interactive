import math

import pytest

from app.assessment.expressions import ExpressionError, evaluate, names_used


def test_arithmetic_and_constants():
    assert evaluate("2*pi*sqrt(L/g)", {"L": 1.0, "g": 9.81}) == pytest.approx(
        2 * math.pi * math.sqrt(1 / 9.81)
    )
    assert evaluate("-(3 + 4) ** 2 % 5", {}) == pytest.approx(-((3 + 4) ** 2) % 5)


def test_env_helpers_can_be_called():
    env = {"T0": 2.0, "T_exact_at": lambda angle: 2.0 * (1 + angle / 1000)}
    assert evaluate("100*(T_exact_at(90)/T0 - 1)", env) == pytest.approx(9.0)


def test_names_used():
    assert names_used("100*(T_exact_at(90)/T0 - 1)") == {"T_exact_at", "T0"}


@pytest.mark.parametrize(
    "expr",
    [
        "__import__('os').system('true')",  # call of a non-whitelisted function
        "().__class__",  # attribute access
        "[1, 2][0]",  # subscripts / lists
        "lambda: 1",
        "1 if L else 2",
        "L < 2",
        "sqrt(x=4)",  # keyword arguments
        "True + 1",
        "'abc'",
    ],
)
def test_disallowed_constructs(expr):
    with pytest.raises(ExpressionError):
        evaluate(expr, {"L": 1.0})


@pytest.mark.parametrize(
    "expr",
    ["unknown + 1", "nope(1)", "T_exact_at + 1", "1 / 0", "sqrt(-1)", "log(0)", "10.0 ** 400"],
)
def test_errors_when_value_cannot_be_computed(expr):
    with pytest.raises(ExpressionError):
        evaluate(expr, {"T_exact_at": lambda angle: angle})


def test_huge_integer_power_is_not_computed_exactly():
    # Numbers become floats, so this overflows quickly instead of hanging.
    with pytest.raises(ExpressionError):
        evaluate("9 ** 9 ** 9", {})


def test_syntax_errors_and_length_limit():
    with pytest.raises(ExpressionError):
        evaluate("2 * (L", {"L": 1.0})
    with pytest.raises(ExpressionError):
        evaluate("1+" * 300 + "1", {})
