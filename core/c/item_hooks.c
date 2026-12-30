/* item_hooks.c - the only file that knows an Item is a Python object.
 *
 * WHY THIS FILE EXISTS
 * The other C files work with `Item`, a plain void pointer. When they need to compare
 * two items or hold on to one, they call a function here, and this file asks Python.
 *
 * Reference counting: Python deletes an object when nobody holds it any more. If a C
 * structure stores an object it must say so (item_keep), and say when it is finished
 * (item_drop). Forgetting keep = crash later; forgetting drop = memory leak. */
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <stdarg.h>
#include "rf.h"

#define PY(x) ((PyObject *)(x))

/* calloc = malloc + fill with zeros, so new pointers start as NULL and counters as 0. */
void *rf_alloc(size_t bytes)
{
    void *p = calloc(1, bytes ? bytes : 1);
    if (!p) Py_FatalError("railfix core: out of memory");
    return p;
}

Item item_keep(Item x) { Py_XINCREF(PY(x)); return x; }
void item_drop(Item x) { Py_XDECREF(PY(x)); }
int item_less(Item a, Item b) { return PyObject_RichCompareBool(PY(a), PY(b), Py_LT); }
int item_equal(Item a, Item b) { return PyObject_RichCompareBool(PY(a), PY(b), Py_EQ); }

/* Choose the hash by the key's type. The hash functions themselves are ours, in hash_table.c. */
int item_hash(Item item, uint64_t *h)
{
    PyObject *x = PY(item);
    if (PyUnicode_Check(x)) {
        Py_ssize_t n;
        const char *s = PyUnicode_AsUTF8AndSize(x, &n);
        if (!s) return -1;
        *h = fnv1a(s, (long)n);
    } else if (PyBool_Check(x)) {
        *h = mix64((x == Py_True) + 0x9E3779B97F4A7C15ULL);
    } else if (PyLong_Check(x)) {
        *h = mix64(PyLong_AsUnsignedLongLongMask(x));
    } else if (x == Py_None) {
        *h = 0x5BD1E995;
    } else if (PyTuple_Check(x)) {
        /* A tuple such as (train, date, class): mix the hashes of its parts, in order. */
        uint64_t acc = 0x345678, part;
        for (Py_ssize_t i = 0; i < PyTuple_GET_SIZE(x); i++) {
            if (item_hash(PyTuple_GET_ITEM(x, i), &part) < 0) return -1;
            acc = mix64(acc ^ part);
        }
        *h = acc;
    } else {
        PyErr_Format(PyExc_TypeError, "unhashable key type for HashTable: %s", Py_TYPE(x)->tp_name);
        return -1;
    }
    return 0;
}

/* Call a Python function from C, e.g. the heap's key function. */
Item item_apply(Item fn, Item x) { return fn ? PyObject_CallOneArg(PY(fn), PY(x)) : item_keep(x); }

int item_test(Item pred, Item x)
{
    PyObject *r = item_apply(pred, x);
    if (!r) return -1;
    int yes = PyObject_IsTrue(r);
    Py_DECREF(r);
    return yes;
}

/* conversions ----------------------------------------------------------------- */
Item item_int(long long v) { return PyLong_FromLongLong(v); }
long long item_as_int(Item x) { return PyLong_AsLongLong(PY(x)); }
Item item_bool(int v) { return PyBool_FromLong(v); }
Item item_str(const char *s) { return PyUnicode_FromString(s); }
Item item_str_n(const char *s, long n) { return PyUnicode_FromStringAndSize(s, n); }

const char *item_cstr(Item x)
{
    const char *s = PyUnicode_AsUTF8(PY(x));
    return s ? s : "";
}

Item item_text(Item x) { return x ? (Item)PyObject_Str(PY(x)) : item_keep(Py_None); }

Item item_label(Item fn, Item x)
{
    Item k = item_apply(fn, x);
    if (!k) return NULL;
    Item s = item_text(k);
    item_drop(k);
    return s;
}

static int is_scalar(PyObject *x)
{
    return x == Py_None || PyLong_Check(x) || PyFloat_Check(x) || PyUnicode_Check(x);
}

Item item_plain(Item x)
{
    if (!x) return NULL;
    return is_scalar(PY(x)) ? item_keep(x) : item_text(x);
}

Item item_plain_deep(Item x)
{
    if (!x || !PyTuple_Check(PY(x))) return item_plain(x);
    PyObject *out = PyList_New(0);
    for (Py_ssize_t i = 0; out && i < PyTuple_GET_SIZE(PY(x)); i++) {
        PyObject *v = item_plain_deep(PyTuple_GET_ITEM(PY(x), i));
        if (v) PyList_Append(out, v);
        Py_XDECREF(v);
    }
    return out;
}

Item item_build(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    PyObject *r = Py_VaBuildValue(fmt, ap);
    va_end(ap);
    return r;
}

Item item_field(Item record, const char *name) { return PyMapping_GetItemString(PY(record), name); }

/* lists and maps ---------------------------------------------------------------- */
Item list_new(void) { return PyList_New(0); }
void list_add(Item list, Item x) { if (x) PyList_Append(PY(list), PY(x)); }

void list_emit(Item list, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    PyObject *r = Py_VaBuildValue(fmt, ap);
    va_end(ap);
    list_add(list, r);
    Py_XDECREF(r);
}

Item list_at(Item list, long i) { return PyList_GetItem(PY(list), i); }
long list_len(Item list) { return (long)PyList_Size(PY(list)); }
int item_contains(Item box, Item x) { return PySequence_Contains(PY(box), PY(x)); }
Item item_lookup(Item map, Item key) { return PyObject_GetItem(PY(map), PY(key)); }

/* numbers ------------------------------------------------------------------------- */
int item_number(Item x, Number *out)
{
    if (PyLong_Check(PY(x))) {
        int over = 0;
        out->i = PyLong_AsLongLongAndOverflow(PY(x), &over);
        if (!over) {
            out->is_int = 1;
            out->d = (double)out->i;
            return failed() ? -1 : 0;
        }
    }
    out->is_int = 0;
    out->i = 0;
    out->d = PyFloat_AsDouble(PY(x));
    return failed() ? -1 : 0;
}

Item number_item(Number n) { return n.is_int ? PyLong_FromLongLong(n.i) : PyFloat_FromDouble(n.d); }

/* errors --------------------------------------------------------------------------- */
/* Which Python exception to raise for each error kind; filled in by the core .py files at start-up. */
static PyObject *error_class[FAIL_KINDS];

void set_error_class(int kind, Item cls)
{
    Item old = error_class[kind];
    error_class[kind] = item_keep(cls);
    item_drop(old);
}

/* Record the error. Python raises it as an exception when the C function returns. */
int fail(int kind, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    PyErr_FormatV(error_class[kind] ? error_class[kind] : PyExc_RuntimeError, fmt, ap);
    va_end(ap);
    return -1;
}

int fail_key(Item key) { PyErr_SetObject(PyExc_KeyError, PY(key)); return -1; }
int failed(void) { return PyErr_Occurred() != NULL; }

/* tracing ---------------------------------------------------------------------------- */
void trace_step(Tracer t, const char *op, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    PyObject *data = Py_VaBuildValue(fmt, ap);      /* a dict of the step's details */
    va_end(ap);
    PyObject *step = data ? PyObject_GetAttrString(PY(t), "step") : NULL;
    PyObject *args = step ? Py_BuildValue("(s)", op) : NULL;
    PyObject *r = args ? PyObject_Call(step, args, data) : NULL;
    Py_XDECREF(r);
    Py_XDECREF(args);
    Py_XDECREF(step);
    Py_XDECREF(data);
}

void trace_count(Tracer t, const char *name)
{
    PyObject *r = PyObject_CallMethod(PY(t), "count", "s", name);
    Py_XDECREF(r);
}
