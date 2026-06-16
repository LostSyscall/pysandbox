"""Safe builtins dictionary and import whitelist for the sandbox worker."""

import builtins as _builtins

# Names that are allowed in the restricted __builtins__ dict
SAFE_BUILTIN_NAMES = frozenset({
    # Arithmetic and comparison
    "abs", "all", "any", "bin", "bool", "chr", "complex", "divmod",
    "float", "hex", "int", "max", "min", "oct", "ord", "pow", "round",
    "sum", "sorted", "reversed", "enumerate", "zip", "range", "len",
    # Types and containers
    "dict", "frozenset", "list", "set", "str", "tuple", "bytes", "bytearray",
    # Identity and type checking
    "isinstance", "issubclass", "type", "callable", "id", "hash",
    # String formatting
    "format", "repr", "ascii", "print",
    # Iteration
    "iter", "next", "map", "filter",
    # Exceptions (limited set)
    "Exception", "TypeError", "ValueError", "KeyError", "IndexError",
    "StopIteration", "RuntimeError", "ZeroDivisionError", "AttributeError",
    "NotImplementedError", "OverflowError",
    # Object utilities
    "super", "property", "staticmethod", "classmethod", "object",
    # Constants
    "True", "False", "None",
})

# Modules that can be imported inside the sandbox
IMPORT_WHITELIST = frozenset({
    "math", "cmath", "decimal", "fractions", "statistics",
    "json", "re", "string", "textwrap", "unicodedata",
    "datetime", "calendar",
    "collections", "itertools", "functools", "operator",
    "enum", "dataclasses", "typing", "copy",
    "hashlib", "base64", "random", "pprint",
    "difflib", "uuid", "struct",
})


def get_safe_builtins() -> dict:
    """Build a restricted builtins dict from the real builtins module."""
    safe = {}
    for name in SAFE_BUILTIN_NAMES:
        if hasattr(_builtins, name):
            safe[name] = getattr(_builtins, name)
    return safe