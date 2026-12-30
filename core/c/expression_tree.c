/* expression_tree.c - fare formulas (Labs 1, 2 and 8).
 *
 *     tokenize  ->  to_postfix (operator stack)  ->  expression tree (operand stack)
 *     tree -> prefix form, and evaluation of a prefix expression with a stack
 *
 * Operators + - * / ^ (^ is right-associative), unary minus ("neg"), brackets,
 * and max(a, b), min(a, b), round(a), ceil(a). Every step is O(n). */
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include "rf.h"

/* plain ASCII, whatever the system language is (isalpha() depends on it) */
static int is_digit(int c) { return c >= '0' && c <= '9'; }
static int is_letter(int c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); }

/* ---- tokens ---------------------------------------------------------------------- */
/* EXAMPLE USED BELOW:  a + b * c
 *   tokens    a  +  b  *  c
 *   postfix   a b c * +          (Lab 1)
 *   tree          +              (Lab 8)
 *               a   *
 *                  b c
 *   prefix    + a * b c          (Lab 2) */
static int one_of(const char *tok, const char *const *set)
{
    for (; *set; set++)
        if (strcmp(tok, *set) == 0) return 1;
    return 0;
}

static int is_operator(const char *tok)
{
    static const char *const set[] = {"+", "-", "*", "/", "^", "neg", NULL};
    return one_of(tok, set);
}

static int is_function(const char *tok)
{
    static const char *const set[] = {"max", "min", "round", "ceil", NULL};
    return one_of(tok, set);
}

static int is(const char *tok, const char *what) { return strcmp(tok, what) == 0; }
static int is_number(const char *tok) { return is_digit(tok[0]) || tok[0] == '.'; }

/* binding strength of an operator; 99 for operands and function calls */
static int precedence(const char *tok)
{
    if (is(tok, "+") || is(tok, "-")) return 1;
    if (is(tok, "*") || is(tok, "/")) return 2;
    if (is(tok, "^")) return 3;
    if (is(tok, "neg")) return 4;
    return 99;
}

static int arity(const char *tok) { return is(tok, "neg") || is(tok, "round") || is(tok, "ceil") ? 1 : 2; }

/* Cut the text into numbers, names, operators and brackets. Spaces are skipped. */
int expr_tokenize(Item text, Item out)
{
    const char *s = item_cstr(text);
    int after_value = 0;           /* tells binary minus from unary */
    if (failed()) return -1;
    while (*s) {
        unsigned char ch = (unsigned char)*s;
        long n = 1;
        if (strchr(" \t\r\n\v\f", ch)) {
            s++;
            continue;
        }
        if (is_digit(ch) || ch == '.') {
            int dots = 0, digits = 0;
            for (n = 0; is_digit(s[n]) || s[n] == '.'; n++) s[n] == '.' ? dots++ : digits++;
            if (dots > 1 || !digits) return fail(FAIL_FORMULA, "bad number '%.*s'", (int)n, s);
            after_value = 1;
        } else if (is_letter(ch) || ch == '_') {
            while ((is_letter(s[n]) || is_digit(s[n])) || s[n] == '_') n++;
            after_value = 1;
        } else if (strchr("+-*/^(),", ch)) {
            /* A minus after a value subtracts (a - b); anywhere else it negates (-a, 3 * -a). */
            if (ch == '-' && !after_value) {
                list_emit(out, "s", "neg");
                s++;
                continue;
            }
            after_value = ch == ')';
        } else {
            while (((unsigned char)s[n] & 0xC0) == 0x80) n++;      /* rest of a UTF-8 character */
            char bad[8] = {0};
            memcpy(bad, s, n < 7 ? n : 7);
            return fail(FAIL_FORMULA, "unexpected character '%s'", bad);
        }
        Item tok = item_str_n(s, n);
        list_add(out, tok);
        item_drop(tok);
        s += n;
    }
    return 0;
}

/* ---- infix -> postfix (shunting-yard) ------------------------------------------------ */
static const char *top_of(Stack *ops) { return ops->top ? item_cstr(ops->data[ops->top - 1]) : ""; }

/* pop operators to the output until "(" is on top; 0 if there is no "(" */
static int pop_to_bracket(Stack *ops, Item out)
{
    while (ops->top && !is(top_of(ops), "(")) list_add(out, stack_take(ops));
    return ops->top > 0;
}

static Item copy_of(Item list)
{
    Item c = list_new();
    for (long i = 0; i < list_len(list); i++) list_add(c, list_at(list, i));
    return c;
}

static Item stack_list(Stack *s)
{
    Item c = list_new();
    for (long i = 0; i < s->top; i++) list_add(c, s->data[i]);
    return c;
}

/* Lab 1. Read left to right:
 *   operand   -> straight to the output
 *   operator  -> first pop stacked operators that bind tighter (or equally, unless
 *                right-associative), then push this one
 *   (         -> push
 *   )         -> pop to the output until the matching (
 * At the end, pop whatever is left. For a + b * c: * binds tighter than +, so + waits
 * on the stack and comes out last. */
int expr_to_postfix(Item tokens, Item out, Tracer t)
{
    Stack *ops = stack_new(8);
    const char *error = NULL;
    for (long k = 0; k < list_len(tokens) && !error; k++) {
        Item item = list_at(tokens, k);
        const char *tok = item_cstr(item);
        if (is_function(tok) || is(tok, "neg") || is(tok, "(")) {
            stack_put(ops, item);
        } else if (is_operator(tok)) {
            int p = precedence(tok), right = is(tok, "^");
            while (is_operator(top_of(ops))) {
                int q = precedence(top_of(ops));
                /* Equal precedence: a - b - c must pop, giving (a - b) - c. But 2 ^ 3 ^ 2 must not
                 * pop, giving 2 ^ (3 ^ 2), so ^ stops here. */
                if (q < p || (q == p && right)) break;
                list_add(out, stack_take(ops));
            }
            stack_put(ops, item);
        } else if (is(tok, ",")) {
            if (!pop_to_bracket(ops, out)) error = "comma outside a function call";
        } else if (is(tok, ")")) {
            if (!pop_to_bracket(ops, out)) {
                error = "unbalanced ')'";
            } else {
                stack_take(ops);                              /* the "(" */
                /* That bracket closed a function call such as max( ... ), so the function comes out now. */
                if (is_function(top_of(ops))) list_add(out, stack_take(ops));
            }
        } else {
            list_add(out, item);                              /* number or variable */
        }
        if (!error)
            STEP(t, "token", "{s:O,s:N,s:N}", "token", item, "output", copy_of(out), "stack", stack_list(ops));
    }
    while (ops->top && !error) {
        Item item = stack_take(ops);
        if (is(item_cstr(item), "(")) error = "unbalanced '('";
        else list_add(out, item);
    }
    stack_free_raw(ops);
    if (error) return fail(FAIL_FORMULA, "%s", error);
    STEP(t, "done", "{s:N}", "output", copy_of(out));
    return failed() ? -1 : 0;
}

/* ---- arithmetic ------------------------------------------------------------------------
 * Whole numbers stay whole (3 * 4 is 12, not 12.0) unless they no longer fit. */
static Number whole(long long i) { return (Number){1, i, (double)i}; }
static Number real(double d) { return (Number){0, 0, d}; }

static int to_whole(double d, Number *out)
{
    if (!(fabs(d) < 9.2e18)) return fail(FAIL_FORMULA, "number too large");
    *out = whole((long long)d);
    return 0;
}

/* a ^ b. Whole numbers use square-and-multiply: 2^10 needs about 4 rounds, not 10. */
static int power(Number a, Number b, Number *out)
{
    if (a.is_int && b.is_int && b.i >= 0) {
        long long r = 1, base = a.i;
        int over = 0;
        for (long long e = b.i; e && !over; e >>= 1) {        /* square and multiply */
            if (e & 1) over |= __builtin_mul_overflow(r, base, &r);
            if (e > 1) over |= __builtin_mul_overflow(base, base, &base);
        }
        *out = over ? real(pow(a.d, b.d)) : whole(r);
        return 0;
    }
    if (a.d == 0 && b.d < 0) return fail(FAIL_FORMULA, "division by zero");
    if (a.d < 0 && floor(b.d) != b.d) return fail(FAIL_FORMULA, "root of a negative number");
    *out = real(pow(a.d, b.d));
    return 0;
}

/* Do one operation. __builtin_*_overflow reports if a whole-number result does not fit. */
static int apply_op(const char *tok, const Number *a, Number *out)
{
    int both = a[0].is_int && (arity(tok) == 1 || a[1].is_int);
    long long r;
    if (is(tok, "+")) {
        *out = both && !__builtin_add_overflow(a[0].i, a[1].i, &r) ? whole(r) : real(a[0].d + a[1].d);
    } else if (is(tok, "-")) {
        *out = both && !__builtin_sub_overflow(a[0].i, a[1].i, &r) ? whole(r) : real(a[0].d - a[1].d);
    } else if (is(tok, "*")) {
        *out = both && !__builtin_mul_overflow(a[0].i, a[1].i, &r) ? whole(r) : real(a[0].d * a[1].d);
    } else if (is(tok, "/")) {
        if (a[1].d == 0) return fail(FAIL_FORMULA, "division by zero");
        *out = real(a[0].d / a[1].d);
    } else if (is(tok, "^")) {
        return power(a[0], a[1], out);
    } else if (is(tok, "neg")) {
        *out = both && !__builtin_sub_overflow(0LL, a[0].i, &r) ? whole(r) : real(-a[0].d);
    } else if (is(tok, "max")) {
        *out = (both ? a[0].i >= a[1].i : a[0].d >= a[1].d) ? a[0] : a[1];
    } else if (is(tok, "min")) {
        *out = (both ? a[0].i <= a[1].i : a[0].d <= a[1].d) ? a[0] : a[1];
    } else if (is(tok, "round")) {
        return to_whole(floor(a[0].d + 0.5), out);
    } else {
        if (a[0].is_int) *out = a[0];
        else return to_whole(ceil(a[0].d), out);
    }
    return 0;
}

/* a number token, or a variable's value from env */
static int operand(Item item, Item env, Number *out)
{
    const char *tok = item_cstr(item);
    if (is_number(tok)) {
        *out = real(strtod(tok, NULL));
        return 0;
    }
    int known = item_contains(env, item);
    if (known < 0) return -1;
    if (!known) return fail(FAIL_FORMULA, "no value for '%s'", tok);
    Item v = item_lookup(env, item);
    if (!v) return -1;
    int bad = item_number(v, out);
    item_drop(v);
    return bad;
}

/* ---- evaluation of a prefix expression ----------------------------------------------------
 * Scan right to left: push operands; an operator pops its arguments (first popped =
 * first argument) and pushes the result.
 *
 * Lab 2, for + a * b c, reading from the right:
 *   c -> push,  b -> push,  * -> pop b and c, push b*c,  a -> push,
 *   + -> pop a and b*c, push the answer. One value must be left at the end. */
Item expr_eval_prefix(Item prefix, Item env, Tracer t)
{
    long n = list_len(prefix), top = 0;
    int ok = 1;
    Number *st = rf_alloc(n * sizeof *st);                    /* operand stack */
    for (long k = n - 1; k >= 0 && ok; k--) {
        Item item = list_at(prefix, k);
        const char *tok = item_cstr(item);
        Number v = whole(0);
        if (is_operator(tok) || is_function(tok)) {
            int args = arity(tok);
            if (top < args) {
                fail(FAIL_FORMULA, "'%s' is missing an operand", tok);
                ok = 0;
                break;
            }
            Number a[2] = {st[top - 1], args == 2 ? st[top - 2] : whole(0)};
            top -= args;
            ok = apply_op(tok, a, &v) == 0;
            if (ok && t) {
                Item shown = list_new();
                for (int i = 0; i < args; i++) list_emit(shown, "N", number_item(a[i]));
                STEP(t, "apply", "{s:O,s:N,s:N,s:l}", "token", item, "args", shown,
                     "value", number_item(v), "depth", top);
            }
        } else {
            ok = operand(item, env, &v) == 0;
            if (ok) STEP(t, "push", "{s:O,s:N,s:l}", "token", item, "value", number_item(v), "depth", top);
        }
        st[top++] = v;
    }
    if (ok && top != 1) {
        fail(FAIL_FORMULA, "prefix expression does not reduce to one value");
        ok = 0;
    }
    Item result = ok ? number_item(st[0]) : NULL;
    free(st);
    return result;
}

/* ---- the tree -------------------------------------------------------------------------------- */
/* Leaf: a number or variable, nargs = 0. Inner node: an operator with 1 or 2 arguments. */
typedef struct Expr { Item token; long id; int nargs, has_value; struct Expr *arg[2]; Number value; } Expr;
typedef struct { Expr *nodes, *root; long n; } ExprTree;      /* nodes live in one block */

void expr_free(ExprTree *t)
{
    if (!t) return;
    for (long i = 0; i < t->n; i++) item_drop(t->nodes[i].token);
    free(t->nodes);
    free(t);
}

/* operands are pushed; an operator pops its arguments and pushes a new node
 *
 * Lab 8: like evaluating postfix, but the stack holds nodes instead of numbers. For
 * a b c * +:  * takes c and b as children, then + takes that node and a. */
ExprTree *expr_from_postfix(Item postfix)
{
    ExprTree *t = rf_alloc(sizeof *t);
    t->n = list_len(postfix);
    t->nodes = rf_alloc(t->n * sizeof(Expr));
    Stack *st = stack_new(8);
    for (long i = 0; i < t->n && !failed(); i++) {
        Expr *e = &t->nodes[i];
        e->token = item_keep(list_at(postfix, i));
        e->id = i + 1;
        const char *tok = item_cstr(e->token);
        if (is_operator(tok) || is_function(tok)) {
            e->nargs = arity(tok);
            if (st->top < e->nargs) {
                fail(FAIL_FORMULA, "'%s' is missing an operand", tok);
                break;
            }
            /* The top of the stack is the LAST argument, so fill arg[] from the end. */
            for (int k = e->nargs - 1; k >= 0; k--) e->arg[k] = stack_take(st);
        }
        stack_put(st, e);
    }
    if (!failed() && st->top != 1) fail(FAIL_FORMULA, "formula does not reduce to one value");
    if (!failed()) t->root = stack_take(st);
    stack_free_raw(st);
    if (failed()) { expr_free(t); return NULL; }
    return t;
}

/* post-order; every node keeps its value for the breakdown
 * The children must be known before the operator can be applied: that is postorder. */
static int eval(Expr *e, Item env, Tracer t)
{
    Number a[2] = {whole(0), whole(0)};
    for (int k = 0; k < e->nargs; k++) {
        if (eval(e->arg[k], env, t) < 0) return -1;
        a[k] = e->arg[k]->value;
    }
    int bad = e->nargs ? apply_op(item_cstr(e->token), a, &e->value) : operand(e->token, env, &e->value);
    if (bad) return -1;
    e->has_value = 1;
    STEP(t, "eval", "{s:l,s:O,s:N}", "node", e->id, "token", e->token, "value", number_item(e->value));
    return 0;
}

Item expr_evaluate(ExprTree *t, Item env, Tracer tr)
{
    return eval(t->root, env, tr) < 0 ? NULL : number_item(t->root->value);
}

/* pre-order: operator first, then its arguments */
void expr_to_prefix(ExprTree *t, Item out)
{
    Stack *st = stack_new(8);
    stack_put(st, t->root);
    while (st->top) {
        Expr *e = stack_take(st);
        list_add(out, e->token);
        for (int k = e->nargs - 1; k >= 0; k--) stack_put(st, e->arg[k]);
    }
    stack_free_raw(st);
}

static void variables(Expr *e, Item out)
{
    if (!e->nargs && !is_number(item_cstr(e->token)) && !item_contains(out, e->token)) list_add(out, e->token);
    for (int k = 0; k < e->nargs; k++) variables(e->arg[k], out);
}

void expr_variables(ExprTree *t, Item out) { variables(t->root, out); }

/* sprintf into new memory */
static char *join(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(NULL, 0, fmt, ap);
    va_end(ap);
    char *s = rf_alloc(n + 1);
    va_start(ap, fmt);
    vsnprintf(s, n + 1, fmt, ap);
    va_end(ap);
    return s;
}

/* infix with only the brackets precedence needs; the caller frees the text
 * Tree back to readable text, for the fare panel. */
static char *infix(Expr *e)
{
    const char *tok = item_cstr(e->token);
    char *l, *r = NULL, *out;
    if (!e->nargs) return join("%s", tok);
    l = infix(e->arg[0]);
    if (e->nargs == 2) r = infix(e->arg[1]);
    if (is_function(tok)) {
        out = r ? join("%s(%s, %s)", tok, l, r) : join("%s(%s)", tok, l);
    } else if (is(tok, "neg")) {
        out = join(e->arg[0]->nargs ? "-(%s)" : "-%s", l);
    } else {
        const char *rt = item_cstr(e->arg[1]->token);
        int p = precedence(tok), lp = precedence(item_cstr(e->arg[0]->token)), rp = precedence(rt);
        /* (a ^ b) ^ c keeps its brackets; a - (b - c) and a / (b * c) keep theirs */
        int same_ok = (is(tok, "+") || is(tok, "*")) && is(rt, tok);
        int lb = lp < p || (lp == p && is(tok, "^"));
        int rb = rp < p || (rp == p && !is(tok, "^") && !same_ok);
        out = join("%s%s%s %s %s%s%s", lb ? "(" : "", l, lb ? ")" : "", tok, rb ? "(" : "", r, rb ? ")" : "");
    }
    free(l);
    free(r);
    return out;
}

static Item infix_item(Expr *e)
{
    char *s = infix(e);
    Item out = item_str(s);
    free(s);
    return out;
}

Item expr_infix(ExprTree *t) { return infix_item(t->root); }

/* the top-level terms joined by +, as (infix, value) */
static void terms(Expr *e, Item out)
{
    if (is(item_cstr(e->token), "+")) {
        terms(e->arg[0], out);
        terms(e->arg[1], out);
    } else {
        list_emit(out, "(NN)", infix_item(e), number_item(e->value));
    }
}

void expr_terms(ExprTree *t, Item out) { terms(t->root, out); }

static Item describe(Expr *e)
{
    Item kids = list_new();
    for (int k = 0; k < e->nargs; k++) list_emit(kids, "N", describe(e->arg[k]));
    return item_build("{s:l,s:O,s:N,s:N}", "id", e->id, "label", e->token,
                      "value", e->has_value ? number_item(e->value) : item_text(NULL), "children", kids);
}

Item expr_describe(ExprTree *t) { return describe(t->root); }
