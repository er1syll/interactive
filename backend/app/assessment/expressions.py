"""Safe evaluation of lab-task answer expressions such as ``2*pi*sqrt(L/g)``.

Expressions are written by teachers (and later drafted by AI), so they are never
passed to ``eval``. They are parsed with ``ast`` and only these are allowed:
numbers, + - * / ** %, parentheses, names from the environment (twin parameters
and ``answers_env`` values), the constants ``pi`` and ``e``, and calls to the
whitelisted math functions or to helpers from ``answers_env`` (``T_exact_at(90)``).
"""

from __future__ import annotations

import ast
import math
import operator
from collections.abc import Callable, Mapping
from typing import Any, cast

MAX_LENGTH = 500

FUNCTIONS: dict[str, Callable[..., float]] = {
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "atan2": math.atan2,
    "exp": math.exp,
    "log": math.log,
    "log10": math.log10,
    "abs": abs,
    "min": min,
    "max": max,
    "radians": math.radians,
    "degrees": math.degrees,
}
CONSTANTS: dict[str, float] = {"pi": math.pi, "e": math.e}

_BINARY: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
}
_UNARY: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

Env = Mapping[str, Any]
"""Names available to an expression: numbers or callables returning numbers."""


class ExpressionError(ValueError):
    """The expression is invalid, uses something not allowed, or has no finite value."""


def parse(expr: str) -> ast.Expression:
    if len(expr) > MAX_LENGTH:
        raise ExpressionError(f"expression is longer than {MAX_LENGTH} characters")
    try:
        return ast.parse(expr.strip(), mode="eval")
    except SyntaxError as exc:
        raise ExpressionError(f"syntax error: {exc.msg}") from None


def names_used(expr: str) -> set[str]:
    """Every name the expression refers to, including called functions."""
    return {node.id for node in ast.walk(parse(expr)) if isinstance(node, ast.Name)}


def evaluate(expr: str, env: Env) -> float:
    """Value of ``expr`` with ``env``; raises ExpressionError if it can't be computed."""
    value = _eval(parse(expr).body, env)
    if not math.isfinite(value):
        raise ExpressionError(f"value is not finite: {value}")
    return value


def _eval(node: ast.expr, env: Env) -> float:
    match node:
        case ast.Constant(value=bool()):
            raise ExpressionError("booleans are not allowed")
        case ast.Constant(value=int() | float() as number):
            # Converting to float also prevents huge integer powers like 9**9**9.
            return float(number)
        case ast.Name(id=name):
            return _lookup_number(name, env)
        case ast.BinOp(left=left, op=op, right=right) if type(op) in _BINARY:
            return _apply(_BINARY[type(op)], _eval(left, env), _eval(right, env))
        case ast.UnaryOp(op=op, operand=operand) if type(op) in _UNARY:
            return _UNARY[type(op)](_eval(operand, env))
        case ast.Call(func=ast.Name(id=name), args=args, keywords=[]):
            func = _lookup_function(name, env)
            return _apply(func, *(_eval(arg, env) for arg in args))
        case _:
            raise ExpressionError(f"not allowed in an expression: {ast.unparse(node)!r}")


def _lookup_number(name: str, env: Env) -> float:
    value = env.get(name, CONSTANTS.get(name))
    if value is None:
        raise ExpressionError(f"unknown name {name!r}")
    if callable(value) or isinstance(value, bool) or not isinstance(value, int | float):
        raise ExpressionError(f"{name!r} is not a number")
    return float(value)


def _lookup_function(name: str, env: Env) -> Callable[..., float]:
    func: object = env.get(name, FUNCTIONS.get(name))
    if not callable(func):
        raise ExpressionError(f"unknown function {name!r}")
    return cast(Callable[..., float], func)


def _apply(func: Callable[..., Any], *args: float) -> float:
    try:
        result = func(*args)
    except (ArithmeticError, ValueError, TypeError) as exc:
        raise ExpressionError(f"cannot compute: {exc}") from None
    if isinstance(result, bool) or not isinstance(result, int | float):
        raise ExpressionError("function did not return a number")
    return float(result)
