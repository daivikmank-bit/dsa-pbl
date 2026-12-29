"""Fare formulas: infix -> postfix with a stack, then an expression tree.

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

import math

from core.stack import Stack, StackEmpty
from core.tracer import tracer_or_null

RIGHT_ASSOC = ("^", "neg")
OPERATORS = ("+", "-", "*", "/", "^", "neg")
FUNCTIONS = ("max", "min", "round", "ceil")


def precedence(tok):
    """Binding strength of an operator; 99 for operands and function calls."""
    if tok in ("+", "-"):
        return 1
    if tok in ("*", "/"):
        return 2
    if tok == "^":
        return 3
    if tok == "neg":
        return 4
    return 99


def arity(tok):
    if tok in ("neg", "round", "ceil"):
        return 1
    return 2


class FormulaError(ValueError):
    pass


def tokenize(text):
    tokens, i, n = [], 0, len(text)
    prev = None  # previous token, to tell unary from binary minus
    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
            continue
        if ch.isdigit() or ch == ".":
            j = i
            while j < n and (text[j].isdigit() or text[j] == "."):
                j += 1
            tok = text[i:j]
            try:
                float(tok)
            except ValueError:
                raise FormulaError(f"bad number {tok!r}")
            tokens.append(tok)
            i = j
        elif ch.isalpha() or ch == "_":
            j = i
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            tokens.append(text[i:j])
            i = j
        elif ch in "+-*/^(),":
            if ch == "-" and (prev is None or prev in OPERATORS or prev in ("(", ",")):
                tokens.append("neg")
            else:
                tokens.append(ch)
            i += 1
        else:
            raise FormulaError(f"unexpected character {ch!r}")
        prev = tokens[-1]
    return tokens


def apply_op(tok, a):
    """Apply one operator or function to its evaluated arguments."""
    if tok == "+":
        return a[0] + a[1]
    if tok == "-":
        return a[0] - a[1]
    if tok == "*":
        return a[0] * a[1]
    if tok == "/":
        if a[1] == 0:
            raise FormulaError("division by zero")
        return a[0] / a[1]
    if tok == "^":
        return a[0] ** a[1]
    if tok == "neg":
        return -a[0]
    if tok == "max":
        return a[0] if a[0] >= a[1] else a[1]
    if tok == "min":
        return a[0] if a[0] <= a[1] else a[1]
    if tok == "round":
        return math.floor(a[0] + 0.5)
    if tok == "ceil":
        return math.ceil(a[0])
    raise FormulaError(f"unknown operator {tok!r}")


def evaluate_prefix(prefix, env, tracer=None):
    """Evaluate a prefix (Polish) token list with an operand stack. O(n).

    Scan right to left: an operand is pushed; an operator pops its arguments
    (the first popped is its first argument) and pushes the result.
    """
    t = tracer_or_null(tracer)
    st = Stack()
    for k in range(len(prefix) - 1, -1, -1):
        tok = prefix[k]
        if tok in OPERATORS or tok in FUNCTIONS:
            n_args = arity(tok)
            try:
                args = [st.pop() for _ in range(n_args)]
            except StackEmpty:
                raise FormulaError(f"{tok!r} is missing an operand")
            v = apply_op(tok, args)
            t.step("apply", token=tok, args=args, value=v, depth=len(st))
        else:
            if _is_number(tok):
                v = float(tok)
            elif tok in env:
                v = env[tok]
            else:
                raise FormulaError(f"no value for {tok!r}")
            t.step("push", token=tok, value=v, depth=len(st))
        st.push(v)
    if len(st) != 1:
        raise FormulaError("prefix expression does not reduce to one value")
    return st.pop()


def _is_number(tok):
    return tok[0].isdigit() or tok[0] == "."


def to_postfix(tokens, tracer=None):
    """Shunting-yard with a Stack of operators. O(n)."""
    t = tracer_or_null(tracer)
    if isinstance(tokens, str):
        tokens = tokenize(tokens)
    out, ops = [], Stack(label=str)
    for tok in tokens:
        if tok in FUNCTIONS:
            ops.push(tok)
        elif tok == "neg":
            ops.push(tok)
        elif tok in OPERATORS:
            while not ops.is_empty():
                top = ops.peek()
                if top in OPERATORS and (
                    precedence(top) > precedence(tok)
                    or (precedence(top) == precedence(tok) and tok not in RIGHT_ASSOC)
                ):
                    out.append(ops.pop())
                else:
                    break
            ops.push(tok)
        elif tok == "(":
            ops.push(tok)
        elif tok == ",":
            while not ops.is_empty() and ops.peek() != "(":
                out.append(ops.pop())
            if ops.is_empty():
                raise FormulaError("comma outside a function call")
        elif tok == ")":
            while not ops.is_empty() and ops.peek() != "(":
                out.append(ops.pop())
            if ops.is_empty():
                raise FormulaError("unbalanced ')'")
            ops.pop()  # the "("
            if not ops.is_empty() and ops.peek() in FUNCTIONS:
                out.append(ops.pop())
        else:
            out.append(tok)  # number or variable
        t.step("token", token=tok, output=list(out), stack=ops.to_list())
    while not ops.is_empty():
        top = ops.pop()
        if top == "(":
            raise FormulaError("unbalanced '('")
        out.append(top)
    t.step("done", output=list(out))
    return out


class ExprNode:
    __slots__ = ("token", "children", "value", "id")

    def __init__(self, token, children, node_id):
        self.token = token
        self.children = children
        self.value = None
        self.id = node_id


class ExpressionTree:
    def __init__(self, root, tracer=None):
        self.root = root
        self.tracer = tracer_or_null(tracer)

    @classmethod
    def from_infix(cls, text, tracer=None):
        return cls.from_postfix(to_postfix(tokenize(text), tracer), tracer)

    @classmethod
    def from_postfix(cls, postfix, tracer=None):
        """Operand stack: operators pop their arguments and push a new node. O(n)."""
        st = Stack()
        nid = 0
        for tok in postfix:
            nid += 1
            if tok in OPERATORS or tok in FUNCTIONS:
                n_args = arity(tok)
                args = [None] * n_args
                try:
                    for k in range(n_args - 1, -1, -1):
                        args[k] = st.pop()
                except StackEmpty:
                    raise FormulaError(f"{tok!r} is missing an operand")
                st.push(ExprNode(tok, args, nid))
            else:
                st.push(ExprNode(tok, [], nid))
        if len(st) != 1:
            raise FormulaError("formula does not reduce to one value")
        return cls(st.pop(), tracer)

    def variables(self):
        out = []
        self._vars(self.root, out)
        return out

    def _vars(self, n, out):
        if not n.children and not _is_number(n.token) and n.token not in out:
            out.append(n.token)
        for c in n.children:
            self._vars(c, out)

    def evaluate(self, env):
        """Post-order evaluation; every node keeps its value for the breakdown."""
        return self._eval(self.root, env)

    def _eval(self, n, env):
        tok = n.token
        if not n.children:
            if _is_number(tok):
                v = float(tok)
            else:
                if tok not in env:
                    raise FormulaError(f"no value for {tok!r}")
                v = env[tok]
        else:
            v = apply_op(tok, [self._eval(c, env) for c in n.children])
        n.value = v
        self.tracer.step("eval", node=n.id, token=tok, value=v)
        return v

    def to_prefix(self):
        """Pre-order walk (explicit stack): operator first, then its arguments. O(n)."""
        out, st = [], Stack()
        st.push(self.root)
        while not st.is_empty():
            n = st.pop()
            out.append(n.token)
            for k in range(len(n.children) - 1, -1, -1):
                st.push(n.children[k])
        return out

    def to_infix(self, node=None):
        """Infix with only the brackets precedence needs."""
        return self._infix(node or self.root)

    def _infix(self, n):
        tok = n.token
        if not n.children:
            return tok
        if tok in FUNCTIONS:
            return f"{tok}({', '.join(self._infix(c) for c in n.children)})"
        if tok == "neg":
            inner = self._infix(n.children[0])
            return f"-{inner}" if not n.children[0].children else f"-({inner})"
        p = precedence(tok)
        left, right = n.children
        ls, rs = self._infix(left), self._infix(right)
        lp, rp = precedence(left.token), precedence(right.token)
        # (a ^ b) ^ c keeps its brackets; a - (b - c) and a / (b * c) keep theirs
        if lp < p or (lp == p and tok == "^"):
            ls = f"({ls})"
        if rp < p or (rp == p and tok != "^" and not (tok in ("+", "*") and right.token == tok)):
            rs = f"({rs})"
        return f"{ls} {tok} {rs}"

    def breakdown(self, env):
        """The top-level terms joined by + (each with its value) and the total.

        For "base + reservation + tatkal * surcharge" this gives three lines
        for the fare panel.
        """
        total = self.evaluate(env)
        terms = []
        self._terms(self.root, terms)
        return {"total": total, "terms": [{"term": self.to_infix(t), "value": t.value} for t in terms]}

    def _terms(self, n, out):
        if n.token == "+":
            self._terms(n.children[0], out)
            self._terms(n.children[1], out)
        else:
            out.append(n)

    def snapshot(self):
        def build(n):
            return {"id": n.id, "label": n.token, "value": n.value,
                    "children": [build(c) for c in n.children]}

        return {"type": "tree", "kind": "expression", "infix": self.to_infix(), "root": build(self.root)}
