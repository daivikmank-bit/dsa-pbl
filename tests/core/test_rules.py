"""Project rules for core/: no library data structures or built-in sorting."""

import pathlib
import re

CORE = pathlib.Path(__file__).resolve().parents[2] / "core"

BANNED = [
    (re.compile(r"^\s*(import|from)\s+(heapq|bisect|collections|sortedcontainers|queue)\b", re.M),
     "library data structure import"),
    (re.compile(r"\bsorted\s*\("), "built-in sorted()"),
    (re.compile(r"\.sort\s*\("), "built-in list.sort()"),
]


def test_core_uses_no_library_structures():
    problems = []
    for path in CORE.glob("*.py"):
        text = path.read_text()
        for pattern, why in BANNED:
            for m in pattern.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                problems.append(f"{path.name}:{line}: {why}")
    assert not problems, "\n".join(problems)


def test_every_core_class_has_snapshot():
    import importlib
    import inspect

    missing = []
    for path in CORE.glob("*.py"):
        if path.stem in ("__init__", "tracer", "sorting"):
            continue
        mod = importlib.import_module(f"core.{path.stem}")
        for name, cls in inspect.getmembers(mod, inspect.isclass):
            if cls.__module__ != mod.__name__ or name.startswith("_"):
                continue
            # plain node/edge records and helpers are drawn by their owning structure
            if issubclass(cls, Exception) or name.endswith(("Node", "Edge")) or name in ("SlidingWindowLimiter",):
                continue
            if not hasattr(cls, "snapshot"):
                missing.append(f"{path.stem}.{name}")
    assert not missing, missing
