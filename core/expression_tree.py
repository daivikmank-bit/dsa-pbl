"""Fare formulas: infix -> postfix with a stack, then an expression tree.
C code: core/c/expression_tree.c

1. tokenize("max(min_fare, km * rate) + gst * km")
2. to_postfix(tokens)  (shunting-yard, operator stack)  -> ["min_fare", "km", "rate", "*", "max", ...]
3. ExpressionTree.from_postfix(postfix)  (operand stack builds the tree)
4. tree.evaluate(env)  (post-order recursion) and tree.breakdown(env)
5. tree.to_prefix()  (pre-order) and evaluate_prefix(prefix, env): scan the
   prefix form right to left with an operand stack; each operator pops its
   arguments. The fare panel checks both evaluations give the same total.

Operators: + - * / ^ (^ is right-associative), unary minus, parentheses,
and functions max(a, b), min(a, b), round(a), ceil(a).

| Step                 | Time | Space |
| -------------------- | ---- | ----- |
| tokenize             | O(n) | O(n)  |
| to_postfix           | O(n) | O(n)  |
| from_postfix         | O(n) | O(n)  |
| evaluate / to_infix  | O(n) | O(h)  |
| to_prefix            | O(n) | O(n)  |
| evaluate_prefix      | O(n) | O(n)  |
"""

from core._lib import FORMULA, fill, lib, on
from core.tracer import tracer_or_null


class FormulaError(ValueError):
    pass


lib.set_error_class(FORMULA, FormulaError)


def tokenize(text):
    return fill(lib.expr_tokenize, text)


def to_postfix(tokens, tracer=None):
    """Shunting-yard with a stack of operators. O(n)."""
    tokens = tokenize(tokens) if isinstance(tokens, str) else list(tokens)
    out = []
    lib.expr_to_postfix(tokens, out, on(tracer_or_null(tracer)))
    return out


def evaluate_prefix(prefix, env, tracer=None):
    """Evaluate a prefix (Polish) token list with an operand stack. O(n).

    Scan right to left: an operand is pushed; an operator pops its arguments
    (the first popped is its first argument) and pushes the result.
    """
    return lib.expr_eval_prefix(list(prefix), env, on(tracer_or_null(tracer)))


class ExpressionTree:
    _c = None

    def __init__(self, postfix, tracer=None):
        """Operand stack: operators pop their arguments and push a new node. O(n)."""
        self._c = lib.expr_from_postfix(list(postfix))
        self.tracer = tracer_or_null(tracer)

    def __del__(self, _free=lib.expr_free):
        _free(self._c)

    @classmethod
    def from_infix(cls, text, tracer=None):
        return cls(to_postfix(text, tracer), tracer)

    @classmethod
    def from_postfix(cls, postfix, tracer=None):
        return cls(postfix, tracer)

    def variables(self):
        return fill(lib.expr_variables, self._c)

    def evaluate(self, env):
        """Post-order evaluation; every node keeps its value for the breakdown."""
        return lib.expr_evaluate(self._c, env, on(self.tracer))

    def to_prefix(self):
        """Pre-order walk (recursive): operator first, then its arguments. O(n)."""
        return fill(lib.expr_to_prefix, self._c)

    def to_infix(self):
        """Infix with only the brackets precedence needs."""
        return "".join(fill(lib.expr_infix, self._c))

    def breakdown(self, env):
        """The top-level terms joined by + (each with its value) and the total.

        For "base + reservation + tatkal * surcharge" this gives three lines
        for the fare panel.
        """
        total = self.evaluate(env)
        return {"total": total, "terms": [{"term": "".join(t), "value": v} for t, v in fill(lib.expr_terms, self._c)]}

    def snapshot(self):
        return {"type": "tree", "kind": "expression", "infix": self.to_infix(),
                "root": lib.expr_describe(self._c)}
