"""Builds and loads the C library behind core/ (sources in core/c/).

The first import compiles core/c/*.c with the system C compiler and keeps the result
in core/c/build/; it is rebuilt whenever a source file is newer. Each core/*.py module is
a thin wrapper: it holds a pointer to the C structure and calls the functions declared here.
"""

import ctypes
import os
import pathlib
import subprocess
import sys
import sysconfig

SRC = pathlib.Path(__file__).resolve().parent / "c"
LIB = SRC / "build" / f"librailfix-{sys.implementation.cache_tag}-{sysconfig.get_platform()}.so"


def _build():
    """Compile every .c file into one shared library."""
    LIB.parent.mkdir(exist_ok=True)
    tmp = LIB.with_name(f"{LIB.name}.{os.getpid()}.tmp")   # swapped in whole, so two builds cannot clash
    cmd = [os.environ.get("CC", "cc"), "-std=gnu11", "-O2", "-Wall", "-fPIC", "-shared"]
    if sys.platform == "darwin":
        cmd += ["-undefined", "dynamic_lookup"]             # Python's own symbols are found at load time
    cmd += [f"-I{sysconfig.get_paths()['include']}", *map(str, SRC.glob("*.c")), "-o", str(tmp), "-lm"]
    try:
        done = subprocess.run(cmd, capture_output=True, text=True)
    except FileNotFoundError:
        raise RuntimeError("RailFix core is written in C and needs a C compiler (gcc or clang). "
                           "macOS: xcode-select --install. Linux: install gcc and python3-dev.") from None
    if done.returncode:
        raise RuntimeError(f"compiling core/c failed:\n{done.stderr}")
    os.replace(tmp, LIB)


def _stale():
    if not LIB.exists():
        return True
    built = LIB.stat().st_mtime
    return any(p.stat().st_mtime > built for p in SRC.glob("*.[ch]"))


if _stale():
    _build()
lib = ctypes.PyDLL(str(LIB))    # PyDLL: an error set by the C code is raised here as an exception

# result:arguments.  p = pointer (None = NULL), o = Python object, i = long, h = 64-bit hash, v = nothing
_TYPES = {"p": ctypes.c_void_p, "o": ctypes.py_object, "i": ctypes.c_long, "c": ctypes.c_int,
          "h": ctypes.c_uint64, "v": None}
_SIGNATURES = """
set_error_class v:co

stack_new p:i            stack_free v:p           stack_push v:popp        stack_pop o:ppp
stack_peek o:p           stack_clear v:p          stack_len i:p            stack_capacity i:p
stack_items v:po

queue_new p:ip           queue_free v:p           queue_enqueue i:pop      queue_try_enqueue c:pop
queue_dequeue o:pp       queue_peek o:pc          queue_remove o:pppp      queue_position i:po
queue_front v:pio        queue_len i:p            queue_is_full c:p        queue_tail p:p
qnode_next p:p           qnode_value o:p          limiter_allow c:poop

route_new p:p            route_free v:p           route_append p:pop       route_insert_after p:ppop
route_remove o:ppp       route_find p:pop         route_index_of i:po      route_slice c:pooop
route_values v:pco       route_labels v:po        route_len i:p            route_head p:p
route_tail p:p           rnode_next p:p           rnode_prev p:p           rnode_id i:p
rnode_value o:p

bits_new p:i             bits_free v:p            bits_get c:pi            bits_set_range c:piip
bits_clear_range c:piip  bits_any_in c:piip       bits_all_in c:pii        bits_count i:p
bits_free_gap i:pii      bits_copy p:p            bits_string o:p

matrix_new p:iio         matrix_free v:p          matrix_get o:piip        matrix_set c:piiop
matrix_row c:piop        matrix_fill v:po

seg_new p:ip             seg_free v:p             seg_range_add c:piiip    seg_query_max i:piip
seg_query_min i:piip     seg_check c:p            seg_node_max i:pi        seg_node_lazy i:pi

hash_new p:ic            hash_free v:p            hash_put c:poop          hash_get o:poop
hash_contains c:pop      hash_delete o:popp       hash_items v:pco         hash_probe_path i:poo
hash_probe_slot i:poi    hash_longest_probe i:p   hash_describe_slot o:pi  hash_len i:p
hash_capacity i:p        hash_tombstones i:p      hash_resizes i:p         hash_key h:o

heap_new p:cp            heap_free v:p            heap_push i:popp         heap_pop o:ppp
heap_peek o:p            heap_pushpop o:pop       heap_decrease_key i:piopp  heap_remove_at o:pipp
heap_index_where i:po    heap_heapify c:pop       heap_len i:p             heap_items v:po
heap_check c:p           heap_sort c:opcop

bin_height i:p           bin_count_leaves i:p     bin_rows v:pio

bst_new p:               bst_free v:p             bst_insert c:poop        bst_search o:poop
bst_contains c:pop       bst_delete o:pop         bst_range c:pooop        bst_edge o:pc
bst_nearest o:pocp       bst_build_balanced c:poop  bst_walk v:pco         bst_root p:p
bst_len i:p

tree_new p:ooo           tree_free v:p            tree_find p:pop          tree_add_child p:ppooop
tree_count i:p           tree_detach v:pp         tree_preorder v:pio      tree_levelorder v:po
tree_walk v:pco          tree_root p:p            tree_len i:p             tnode_parent p:p
tnode_left p:p           tnode_right p:p          tnode_id o:p             tnode_label o:p
tnode_data o:p

graph_new p:             graph_free v:p           graph_find i:po          graph_add_vertex i:poo
graph_link v:piio        graph_neighbours c:pio   graph_has_edge c:pii     graph_edges v:pco
graph_len i:p            graph_key o:pi           graph_data o:pi          graph_keys v:po
graph_bfs i:piipoop      graph_components i:ppop

post_new p:ip            post_free v:p            post_inbox p:po          post_send v:po
post_deliver c:pop       post_outbox p:p          post_recipients i:p

seat_search c:ooopipoiiopp

expr_tokenize c:oo       expr_to_postfix c:oop    expr_eval_prefix o:oop   expr_free v:p
expr_from_postfix p:o    expr_evaluate o:pop      expr_to_prefix v:po      expr_variables v:po
expr_infix v:po          expr_terms v:po          expr_describe o:p
"""


def _declare():
    words = _SIGNATURES.split()
    for name, sig in zip(words[::2], words[1::2]):
        res, args = sig.split(":")
        fn = getattr(lib, name)
        fn.restype = _TYPES[res]
        fn.argtypes = [_TYPES[a] for a in args]


_declare()

# the error kinds of rf.h, in order (the last five are registered by the modules that own them)
VALUE, INDEX, KEY, ASSERT, STACK_EMPTY, QUEUE_EMPTY, QUEUE_FULL, HEAP_EMPTY, FORMULA = range(9)
for _kind, _cls in ((VALUE, ValueError), (INDEX, IndexError), (KEY, KeyError), (ASSERT, AssertionError)):
    lib.set_error_class(_kind, _cls)


def ref(obj):
    """Address of an object for an optional argument; None becomes NULL. The caller keeps obj alive."""
    return None if obj is None else id(obj)


def on(tracer):
    """The tracer as an argument: NULL when it is switched off, so the C code skips all tracing."""
    return id(tracer) if tracer.enabled else None


def fill(fn, *args):
    """Call a C function whose last argument is an output list and return that list."""
    out = []
    fn(*args, out)
    return out


def plain(v):
    """JSON-safe value for snapshots."""
    return v if isinstance(v, (int, float, str, bool)) or v is None else str(v)
