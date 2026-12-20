"""Sorting and searching: recursive merge sort, binary search, lower/upper bound.

| Function                         | Time        | Space    |
| -------------------------------- | ----------- | -------- |
| merge_sort(items, key, reverse)  | O(n log n)  | O(n)     |  stable
| binary_search(arr, x, key)       | O(log n)    | O(1)     |
| lower_bound(arr, x, key)         | O(log n)    | O(1)     |
| upper_bound(arr, x, key)         | O(log n)    | O(1)     |
"""

from core.tracer import tracer_or_null


def merge_sort(items, key=None, reverse=False, tracer=None):
    """Return a new list sorted by key. Stable. O(n log n)."""
    key = key or (lambda x: x)
    t = tracer_or_null(tracer)
    a = [None] * len(items)
    for i in range(len(items)):
        a[i] = items[i]
    if len(a) < 2:
        return a
    buf = [None] * len(a)
    _sort(a, buf, 0, len(a), key, reverse, t, 0)
    return a


def _sort(a, buf, lo, hi, key, reverse, t, depth):
    if hi - lo < 2:
        return
    mid = (lo + hi) // 2
    t.step("split", lo=lo, mid=mid, hi=hi - 1, depth=depth)
    _sort(a, buf, lo, mid, key, reverse, t, depth + 1)
    _sort(a, buf, mid, hi, key, reverse, t, depth + 1)
    i, j, k = lo, mid, lo
    while i < mid and j < hi:
        t.count("comparisons")
        ki, kj = key(a[i]), key(a[j])
        # take from the right only when strictly before: keeps the sort stable
        take_right = (kj > ki) if reverse else (kj < ki)
        if take_right:
            buf[k] = a[j]
            j += 1
        else:
            buf[k] = a[i]
            i += 1
        k += 1
    while i < mid:
        buf[k] = a[i]
        i, k = i + 1, k + 1
    while j < hi:
        buf[k] = a[j]
        j, k = j + 1, k + 1
    for m in range(lo, hi):
        a[m] = buf[m]
    t.step("merge", lo=lo, hi=hi - 1, depth=depth)


def lower_bound(arr, x, key=None, tracer=None):
    """First index i with key(arr[i]) >= x (len(arr) if none). arr sorted by key."""
    key = key or (lambda v: v)
    t = tracer_or_null(tracer)
    lo, hi = 0, len(arr)
    while lo < hi:
        mid = (lo + hi) // 2
        t.count("comparisons")
        t.step("probe", lo=lo, mid=mid, hi=hi - 1)
        if key(arr[mid]) < x:
            lo = mid + 1
        else:
            hi = mid
    return lo


def upper_bound(arr, x, key=None, tracer=None):
    """First index i with key(arr[i]) > x."""
    key = key or (lambda v: v)
    t = tracer_or_null(tracer)
    lo, hi = 0, len(arr)
    while lo < hi:
        mid = (lo + hi) // 2
        t.count("comparisons")
        if key(arr[mid]) <= x:
            lo = mid + 1
        else:
            hi = mid
    return lo


def binary_search(arr, x, key=None, tracer=None):
    """Index of an element whose key equals x, or -1. O(log n)."""
    key = key or (lambda v: v)
    i = lower_bound(arr, x, key, tracer)
    if i < len(arr) and key(arr[i]) == x:
        return i
    return -1
