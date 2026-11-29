"""Exact arithmetic for N: the AI model never does maths itself (it gets numbers wrong), it calls this.

Only numbers, + - * / // % **, brackets and a few functions are allowed: it reads the expression as maths,
never runs it as code, so a model or a sneaky email can't make it do anything else.
"""
import ast
import math
import operator

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
       ast.USub: operator.neg, ast.UAdd: operator.pos}
FUNCS = {"sqrt": math.sqrt, "round": round, "abs": abs, "floor": math.floor, "ceil": math.ceil,
         "log10": math.log10, "ln": math.log, "sin": math.sin, "cos": math.cos, "tan": math.tan}
NAMES = {"pi": math.pi, "e": math.e}


def _eval(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("exponent too large")
        return OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCS and not node.keywords:
        return FUNCS[node.func.id](*[_eval(a) for a in node.args])
    if isinstance(node, ast.Name) and node.id in NAMES:
        return NAMES[node.id]
    raise ValueError("only numbers, + - * / // % **, brackets and sqrt/round/abs/floor/ceil/log10/ln/sin/cos/tan")


def calculate(expression):
    """'2400 * 15 / 100' -> '360'. Accepts × ÷ and a trailing % on a number (15% = 0.15)."""
    expr = str(expression).replace("×", "*").replace("÷", "/").replace("^", "**").replace(",", "")
    expr = __import__("re").sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100)", expr)
    if len(expr) > 200:
        raise ValueError("expression too long")
    value = _eval(ast.parse(expr, mode="eval").body)
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        value = int(value)
    return f"{expression} = {round(value, 10) if isinstance(value, float) else value}"
