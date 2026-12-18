"""Promo code formulas, for example "subtotal * 0.05 + 100". Evaluated without eval()."""
import ast
import operator

BINARY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
UNARY = {ast.USub: operator.neg, ast.UAdd: operator.pos}
VARIABLES = ("subtotal", "quantity")


def evaluate(formula, **variables):
    """Returns the formula's value. Raises ValueError for anything but + - * / numbers and variables."""
    try:
        tree = ast.parse(formula.strip(), mode="eval")
    except SyntaxError:
        raise ValueError("formula is not valid: %s" % formula)
    return _walk(tree.body, variables)


def _walk(node, variables):
    if (
        isinstance(node, ast.Constant)
        and isinstance(node.value, (int, float, complex))
        and not isinstance(node.value, bool)
    ):
        return node.value
    if isinstance(node, ast.Name):
        if node.id not in VARIABLES or node.id not in variables:
            raise ValueError("unknown variable: %s" % node.id)
        return variables[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in BINARY:
        return BINARY[type(node.op)](_walk(node.left, variables), _walk(node.right, variables))
    if isinstance(node, ast.UnaryOp) and type(node.op) in UNARY:
        return UNARY[type(node.op)](_walk(node.operand, variables))
    raise ValueError("unsupported expression: %s" % type(node).__name__)
