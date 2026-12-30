/* expression_tree.c - fare formulas (Labs 1, 2 and 8).
 *
 * Example:    a + b * c
 *   tokens    a  +  b  *  c
 *   postfix   a b c * +          (Lab 1: infix to postfix with a stack)
 *   tree          +              (Lab 8: expression tree)
 *               a   *
 *                  b c
 *   prefix    + a * b c          (Lab 2: evaluate a prefix expression)
 *
 * Operators + - * / ^, unary minus (written "neg"), brackets, and the functions
 * max(a, b), min(a, b), round(a), ceil(a). Every step is O(n). */
#include <math.h>
#include <string.h>
#include "rf.h"

/* ---- tokens -------------------------------------------------------------------- */
static int is(const char *a, const char *b) { return strcmp(a, b) == 0; }
static int is_digit(char c) { return c >= '0' && c <= '9'; }
static int is_letter(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'; }

static int is_operator(const char *tok)
{
    return is(tok, "+") || is(tok, "-") || is(tok, "*") || is(tok, "/") || is(tok, "^") || is(tok, "neg");
}

static int is_function(const char *tok)
{
    return is(tok, "max") || is(tok, "min") || is(tok, "round") || is(tok, "ceil");
}

static int is_number(const char *tok) { return is_digit(tok[0]) || tok[0] == '.'; }

/* Higher = binds tighter. Operands and functions are never split, so they get 99. */
static int precedence(const char *tok)
{
    if (is(tok, "+") || is(tok, "-")) return 1;
    if (is(tok, "*") || is(tok, "/")) return 2;
    if (is(tok, "^")) return 3;
    if (is(tok, "neg")) return 4;
    return 99;
}

/* How many arguments an operator or function takes. */
static int arity(const char *tok)
{
    if (is(tok, "neg") || is(tok, "round") || is(tok, "ceil")) return 1;
    return 2;
}

/* Cut the text into tokens. s points at the current character, n = length of the token. */
int expr_tokenize(Item text, Item out)
{
    const char *s = item_cstr(text);
    int after_value = 0;                    /* was the last token a value or ")"? */
    if (failed()) return -1;
    while (*s != '\0') {
        long n = 1;
        if (*s == ' ' || *s == '\t' || *s == '\n' || *s == '\r') {
            s++;
            continue;
        }
        if (is_digit(*s) || *s == '.') {                    /* a number */
            int dots = 0;
            n = 0;
            while (is_digit(s[n]) || s[n] == '.') {
                if (s[n] == '.') dots++;
                n++;
            }
            if (dots > 1 || dots == n) return fail(FAIL_FORMULA, "bad number '%.*s'", (int)n, s);
            after_value = 1;
        } else if (is_letter(*s)) {                         /* a name */
            while (is_letter(s[n]) || is_digit(s[n])) n++;
            after_value = 1;
        } else if (*s == '-' && !after_value) {             /* -a, not b - a */
            list_emit(out, "s", "neg");
            s++;
            continue;
        } else if (strchr("+-*/^(),", *s) != NULL) {        /* an operator or bracket */
            after_value = (*s == ')');
        } else {
            while ((s[n] & 0xC0) == 0x80) n++;      /* a symbol like the rupee sign is several bytes */
            return fail(FAIL_FORMULA, "unexpected character '%.*s'", (int)n, s);
        }
        Item tok = item_str_n(s, n);
        list_add(out, tok);
        item_drop(tok);
        s += n;
    }
    return 0;
}

/* ---- Lab 1: infix to postfix ------------------------------------------------------ */
/* Text on top of the operator stack, "" if it is empty. */
static const char *top_of(Stack *ops)
{
    if (ops->top == 0) return "";
    return item_cstr(ops->data[ops->top - 1]);
}

/* Pop to the output until "(" is on top. Returns 0 if there is no "(". */
static int pop_to_bracket(Stack *ops, Item out)
{
    while (ops->top > 0 && !is(top_of(ops), "(")) list_add(out, stack_take(ops));
    return ops->top > 0;
}

/* Copies for the step-by-step replay. */
static Item copy_list(Item list)
{
    Item copy = list_new();
    for (long i = 0; i < list_len(list); i++) list_add(copy, list_at(list, i));
    return copy;
}

static Item copy_stack(Stack *s)
{
    Item copy = list_new();
    for (long i = 0; i < s->top; i++) list_add(copy, s->data[i]);
    return copy;
}

/* Should the operator on the stack come out before `tok` goes in?
 * Yes if it binds tighter. If equal: a - b - c means (a - b) - c, so yes;
 * but 2 ^ 3 ^ 2 means 2 ^ (3 ^ 2), so not for ^. */
static int comes_first(const char *on_stack, const char *tok)
{
    if (!is_operator(on_stack)) return 0;
    if (precedence(on_stack) > precedence(tok)) return 1;
    return precedence(on_stack) == precedence(tok) && !is(tok, "^");
}

/* operand -> output;  operator -> pop those that come first, then push;
 * ( -> push;  ) -> pop until (;  at the end pop everything. */
static int to_postfix(Item tokens, Item out, Stack *ops, Tracer t)
{
    for (long k = 0; k < list_len(tokens); k++) {
        Item item = list_at(tokens, k);
        const char *tok = item_cstr(item);
        if (is_function(tok) || is(tok, "neg") || is(tok, "(")) {
            stack_put(ops, item);
        } else if (is_operator(tok)) {
            while (comes_first(top_of(ops), tok)) list_add(out, stack_take(ops));
            stack_put(ops, item);
        } else if (is(tok, ",")) {
            if (!pop_to_bracket(ops, out)) return fail(FAIL_FORMULA, "comma outside a function call");
        } else if (is(tok, ")")) {
            if (!pop_to_bracket(ops, out)) return fail(FAIL_FORMULA, "unbalanced ')'");
            stack_take(ops);                                /* throw away the "(" */
            if (is_function(top_of(ops))) list_add(out, stack_take(ops));   /* end of max( ... ) */
        } else {
            list_add(out, item);                            /* number or variable */
        }
        STEP(t, "token", "{s:O,s:N,s:N}", "token", item, "output", copy_list(out), "stack", copy_stack(ops));
    }
    while (ops->top > 0) {
        Item item = stack_take(ops);
        if (is(item_cstr(item), "(")) return fail(FAIL_FORMULA, "unbalanced '('");
        list_add(out, item);
    }
    STEP(t, "done", "{s:N}", "output", copy_list(out));
    return 0;
}

int expr_to_postfix(Item tokens, Item out, Tracer t)
{
    Stack *ops = stack_new(8);
    int result = to_postfix(tokens, out, ops, t);
    stack_free_raw(ops);
    return result;
}

/* ---- arithmetic -------------------------------------------------------------------- */
/* Do one operation on a (and b). Returns 0, or -1 on error. */
static int apply_op(const char *tok, double a, double b, double *result)
{
    if (is(tok, "+")) *result = a + b;
    else if (is(tok, "-")) *result = a - b;
    else if (is(tok, "*")) *result = a * b;
    else if (is(tok, "/")) {
        if (b == 0) return fail(FAIL_FORMULA, "division by zero");
        *result = a / b;
    }
    else if (is(tok, "^")) *result = pow(a, b);
    else if (is(tok, "neg")) *result = -a;
    else if (is(tok, "max")) *result = fmax(a, b);
    else if (is(tok, "min")) *result = fmin(a, b);
    else if (is(tok, "round")) *result = floor(a + 0.5);
    else *result = ceil(a);
    if (!isfinite(*result)) return fail(FAIL_FORMULA, "'%s' has no usable result", tok);
    return 0;
}

/* The value of a number token, or of a variable looked up in env. */
static int operand(Item item, Item env, double *result)
{
    const char *tok = item_cstr(item);
    if (is_number(tok)) {
        *result = strtod(tok, NULL);
        return 0;
    }
    int known = item_contains(env, item);
    if (known < 0) return -1;
    if (!known) return fail(FAIL_FORMULA, "no value for '%s'", tok);
    Item v = item_lookup(env, item);
    if (v == NULL) return -1;
    int status = item_as_double(v, result);
    item_drop(v);
    return status;
}

/* ---- Lab 2: evaluate a prefix expression --------------------------------------------- */
/* Read from right to left. For + a * b c:
 *   c -> push,  b -> push,  * -> pop b and c, push b*c,  a -> push,
 *   + -> pop a and b*c, push the answer. One value must be left. */
static int eval_prefix(Item prefix, Item env, double *st, Tracer t)
{
    long top = 0;                           /* st[] is the operand stack */
    for (long k = list_len(prefix) - 1; k >= 0; k--) {
        Item item = list_at(prefix, k);
        const char *tok = item_cstr(item);
        double result = 0;
        if (is_operator(tok) || is_function(tok)) {
            int args = arity(tok);
            if (top < args) return fail(FAIL_FORMULA, "'%s' is missing an operand", tok);
            double a = st[--top];           /* first popped = first argument */
            double b = 0;
            if (args == 2) b = st[--top];
            if (apply_op(tok, a, b, &result) < 0) return -1;
            if (args == 2)
                STEP(t, "apply", "{s:O,s:[NN],s:N,s:l}", "token", item,
                     "args", item_double(a), item_double(b), "value", item_double(result), "depth", top);
            else
                STEP(t, "apply", "{s:O,s:[N],s:N,s:l}", "token", item,
                     "args", item_double(a), "value", item_double(result), "depth", top);
        } else {
            if (operand(item, env, &result) < 0) return -1;
            STEP(t, "push", "{s:O,s:N,s:l}", "token", item, "value", item_double(result), "depth", top);
        }
        st[top++] = result;
    }
    if (top != 1) return fail(FAIL_FORMULA, "prefix expression does not reduce to one value");
    return 0;
}

Item expr_eval_prefix(Item prefix, Item env, Tracer t)
{
    double *st = rf_alloc((list_len(prefix) + 1) * sizeof(double));
    Item answer = NULL;
    if (eval_prefix(prefix, env, st, t) == 0) answer = item_double(st[0]);
    free(st);
    return answer;
}

/* ---- Lab 8: expression tree ------------------------------------------------------------ */
typedef struct Expr {
    Item token;             /* operator, function, number or variable */
    long id;
    double value;           /* filled in by evaluate */
    int has_value;
    struct Expr *left;      /* first argument, NULL for a leaf */
    struct Expr *right;     /* second argument, NULL if there is only one */
} Expr;

static void free_node(Expr *e)
{
    if (e == NULL) return;
    free_node(e->left);
    free_node(e->right);
    item_drop(e->token);
    free(e);
}

void expr_free(Expr *root) { free_node(root); }

/* Like evaluating postfix, but the stack holds nodes, not numbers. For a b c * +:
 * * takes c and b as children, then + takes that node and a.
 * The last argument is on top of the stack, so the right child is popped first. */
static int build(Item postfix, Stack *st)
{
    for (long i = 0; i < list_len(postfix); i++) {
        Item item = list_at(postfix, i);
        const char *tok = item_cstr(item);
        int args = 0;
        if (is_operator(tok) || is_function(tok)) args = arity(tok);
        if (st->top < args) return fail(FAIL_FORMULA, "'%s' is missing an operand", tok);
        Expr *e = rf_alloc(sizeof(Expr));
        e->token = item_keep(item);
        e->id = i + 1;
        if (args == 2) e->right = stack_take(st);
        if (args >= 1) e->left = stack_take(st);
        stack_put(st, e);
    }
    if (failed()) return -1;
    if (st->top != 1) return fail(FAIL_FORMULA, "formula does not reduce to one value");
    return 0;
}

Expr *expr_from_postfix(Item postfix)
{
    Stack *st = stack_new(8);
    Expr *root = NULL;
    if (build(postfix, st) == 0) root = stack_take(st);
    while (st->top > 0) free_node(stack_take(st));          /* left over after an error */
    stack_free_raw(st);
    return root;
}

/* Postorder: work out the children first, then this node. */
static int eval(Expr *e, Item env, Tracer t)
{
    if (e->left == NULL) {
        if (operand(e->token, env, &e->value) < 0) return -1;
    } else {
        double b = 0;
        if (eval(e->left, env, t) < 0) return -1;
        if (e->right != NULL) {
            if (eval(e->right, env, t) < 0) return -1;
            b = e->right->value;
        }
        if (apply_op(item_cstr(e->token), e->left->value, b, &e->value) < 0) return -1;
    }
    e->has_value = 1;
    STEP(t, "eval", "{s:l,s:O,s:N}", "node", e->id, "token", e->token, "value", item_double(e->value));
    return 0;
}

Item expr_evaluate(Expr *root, Item env, Tracer t)
{
    if (eval(root, env, t) < 0) return NULL;
    return item_double(root->value);
}

/* Preorder gives the prefix form: operator first, then its arguments. */
void expr_to_prefix(Expr *e, Item out)
{
    if (e == NULL) return;
    list_add(out, e->token);
    expr_to_prefix(e->left, out);
    expr_to_prefix(e->right, out);
}

/* The variables used, each once. */
void expr_variables(Expr *e, Item out)
{
    if (e == NULL) return;
    if (e->left == NULL && !is_number(item_cstr(e->token)) && !item_contains(out, e->token))
        list_add(out, e->token);
    expr_variables(e->left, out);
    expr_variables(e->right, out);
}

/* ---- tree back to infix text -------------------------------------------------------------- */
/* Does this argument of `parent` need brackets around it? */
static int needs_brackets(const char *parent, Expr *arg, int is_right)
{
    const char *tok = item_cstr(arg->token);
    if (precedence(tok) != precedence(parent)) return precedence(tok) < precedence(parent);
    if (!is_right) return is(parent, "^");                  /* (a ^ b) ^ c */
    if (is(parent, "^")) return 0;                          /* a ^ b ^ c */
    if (is(parent, tok) && (is(parent, "+") || is(parent, "*"))) return 0;     /* a + b + c */
    return 1;                                               /* a - (b - c) */
}

/* Add the pieces of the text to the list `out`; Python joins them. */
static void infix(Expr *e, Item out);

static void infix_arg(Expr *arg, int brackets, Item out)
{
    if (brackets) list_emit(out, "s", "(");
    infix(arg, out);
    if (brackets) list_emit(out, "s", ")");
}

static void infix(Expr *e, Item out)
{
    const char *tok = item_cstr(e->token);
    if (e->left == NULL) {                                  /* number or variable */
        list_add(out, e->token);
    } else if (is_function(tok)) {                          /* max(a, b) */
        list_emit(out, "s", tok);
        list_emit(out, "s", "(");
        infix(e->left, out);
        if (e->right != NULL) {
            list_emit(out, "s", ", ");
            infix(e->right, out);
        }
        list_emit(out, "s", ")");
    } else if (is(tok, "neg")) {                            /* -a or -(a + b) */
        list_emit(out, "s", "-");
        infix_arg(e->left, e->left->left != NULL, out);
    } else {                                                /* a + b */
        infix_arg(e->left, needs_brackets(tok, e->left, 0), out);
        list_emit(out, "s", " ");
        list_emit(out, "s", tok);
        list_emit(out, "s", " ");
        infix_arg(e->right, needs_brackets(tok, e->right, 1), out);
    }
}

void expr_infix(Expr *root, Item out) { infix(root, out); }

/* The parts joined by + at the top of the formula, as (text pieces, value).
 * They become the lines of the fare panel. */
void expr_terms(Expr *e, Item out)
{
    if (is(item_cstr(e->token), "+")) {
        expr_terms(e->left, out);
        expr_terms(e->right, out);
        return;
    }
    Item text = list_new();
    infix(e, text);
    list_emit(out, "(NN)", text, item_double(e->value));
}

/* The whole tree as nested records, for the picture. */
Item expr_describe(Expr *e)
{
    Item children = list_new();
    Item value;
    if (e->left != NULL) list_emit(children, "N", expr_describe(e->left));
    if (e->right != NULL) list_emit(children, "N", expr_describe(e->right));
    if (e->has_value) value = item_double(e->value);
    else value = item_text(NULL);                           /* None: not evaluated yet */
    return item_build("{s:l,s:O,s:N,s:N}", "id", e->id, "label", e->token,
                      "value", value, "children", children);
}
