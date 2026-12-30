/* rf.h - RailFix core: hand-written data structures in C.
 *
 * The structures store `Item`s: void pointers to values they do not look
 * inside. Everything they need to know about an Item (which is smaller? are
 * these equal? what is its hash?) is asked through the item_* hooks below, the
 * same idea as the compar function of qsort(). Only item_hooks.c knows that an
 * Item is really a Python object; no other file includes Python.h.
 *
 * Ownership: a structure calls item_keep() on every Item it stores and
 * item_drop() when it lets go. Functions that return an Item hand the caller
 * one reference of its own.
 *
 * Errors: functions return -1 / NULL after calling fail(); the Python wrapper
 * raises the matching exception.
 */
#ifndef RF_H
#define RF_H

#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>

typedef void *Item;
typedef void *Tracer;                 /* records steps for the UI; NULL = off */

/* ---- hooks (item_hooks.c) ------------------------------------------------ */
void *rf_alloc(size_t bytes);         /* zeroed memory; stops the program if none is left */
Item item_keep(Item x);
void item_drop(Item x);
int  item_less(Item a, Item b);       /* a < b : 1 / 0, -1 on error */
int  item_equal(Item a, Item b);      /* a == b: 1 / 0, -1 on error */
int  item_hash(Item x, uint64_t *h);  /* 0, or -1 if x cannot be a key */
Item item_apply(Item fn, Item x);     /* fn(x); x itself when fn is NULL */
int  item_test(Item pred, Item x);    /* pred(x) as 1 / 0, -1 on error */

Item item_int(long long v);
long long item_as_int(Item x);
Item item_bool(int v);
Item item_str(const char *s);
Item item_str_n(const char *s, long n);
const char *item_cstr(Item x);        /* text of a string Item ("" on error) */
Item item_text(Item x);               /* str(x); None for NULL */
Item item_label(Item fn, Item x);     /* str(fn(x)) */
Item item_plain(Item x);              /* x if it is a number / string, else str(x) */
Item item_plain_deep(Item x);         /* same, but tuples become lists */
Item item_build(const char *fmt, ...);/* nested value from a format, see Py_BuildValue */
Item item_field(Item record, const char *name);

Item list_new(void);
void list_add(Item list, Item x);
void list_emit(Item list, const char *fmt, ...);
Item list_at(Item list, long i);      /* borrowed */
long list_len(Item list);
int  item_contains(Item box, Item x);
Item item_lookup(Item map, Item key);

typedef struct { int is_int; long long i; double d; } Number;
int  item_number(Item x, Number *out);
Item number_item(Number n);

enum { FAIL_VALUE, FAIL_INDEX, FAIL_KEY, FAIL_ASSERT,
       FAIL_STACK_EMPTY, FAIL_QUEUE_EMPTY, FAIL_QUEUE_FULL, FAIL_HEAP_EMPTY, FAIL_FORMULA,
       FAIL_KINDS };
int  fail(int kind, const char *fmt, ...);   /* always returns -1 */
int  fail_key(Item key);                     /* KeyError(key) */
int  failed(void);                           /* 1 if an error is waiting to be raised */

void trace_step(Tracer t, const char *op, const char *fmt, ...);
void trace_count(Tracer t, const char *name);
/* arguments are not even evaluated when tracing is off */
#define STEP(t, ...)   do { if (t) trace_step((t), __VA_ARGS__); } while (0)
#define COUNT(t, name) do { if (t) trace_count((t), (name)); } while (0)

/* ---- stack.c --------------------------------------------------------------- */
/* data = the array, top = number of items, cap = how many fit before it must grow */
typedef struct { void **data; long top, cap; } Stack;
Stack *stack_new(long capacity);
void   stack_put(Stack *s, void *x);          /* plain pointers: used inside other structures */
void  *stack_take(Stack *s);
void   stack_free_raw(Stack *s);

/* ---- queue.c --------------------------------------------------------------- */
/* tail->next is the head; there is no separate head pointer */
typedef struct QNode { void *value; struct QNode *next; } QNode;
typedef struct { QNode *tail; long size, capacity; Item key; } Queue;   /* capacity 0 = unbounded */
Queue *queue_new(long capacity, Item key);
void   queue_link(Queue *q, void *x);         /* plain pointers */
void  *queue_unlink(Queue *q);
void   queue_free_raw(Queue *q);
long   queue_enqueue(Queue *q, Item x, Tracer t);
Item   queue_dequeue(Queue *q, Tracer t);
int    queue_is_full(Queue *q);
void   queue_front(Queue *q, long k, Item out);
void   queue_free(Queue *q);

/* ---- hash_table.c ------------------------------------------------------------ */
/* one slot: its key, value, the key's full hash, and EMPTY / USED / DELETED */
typedef struct { Item key, value; uint64_t hash; int state; } Slot;
typedef struct { Slot *slots; long cap, size, tombstones, resizes; int linear; } Hash;
uint64_t fnv1a(const char *s, long n);
uint64_t mix64(uint64_t x);
Hash *hash_new(long capacity, int linear);
void  hash_free(Hash *h);
int   hash_put(Hash *h, Item key, Item value, Tracer t);
Item  hash_get(Hash *h, Item key, Item fallback, Tracer t);
int   hash_contains(Hash *h, Item key, Tracer t);

/* ---- binary_node.c: shared by the BST and the zone tree ------------------------ */
/* one node of a binary tree: a key, a value, two children */
typedef struct BinNode { Item key, value; struct BinNode *left, *right; } BinNode;
/* a function to run on each node during a traversal */
typedef void (*Visit)(BinNode *n, Item out);
void bin_preorder(BinNode *root, Visit visit, Item out);
void bin_inorder(BinNode *root, Visit visit, Item out);
void bin_postorder(BinNode *root, Visit visit, Item out);
void bin_levelorder(BinNode *root, Visit visit, Item out);
long bin_height(BinNode *root);
long bin_count_leaves(BinNode *root);

#endif
