"""Tests for builtin policy and import whitelist."""

from py_sandbox.builtin_policy import get_safe_builtins, IMPORT_WHITELIST


class TestSafeBuiltins:
    def test_dangerous_builtins_removed(self):
        builtins = get_safe_builtins()
        for name in ["exec", "eval", "open", "compile", "__import__",
                      "input", "globals", "locals", "dir", "getattr",
                      "setattr", "delattr", "vars", "breakpoint", "exit", "quit",
                      "hasattr"]:
            assert name not in builtins, f"'{name}' should not be in safe builtins"

    def test_safe_builtins_present(self):
        builtins = get_safe_builtins()
        for name in ["len", "range", "print", "int", "str", "dict", "list",
                      "sorted", "enumerate", "isinstance", "True", "False", "None"]:
            assert name in builtins, f"'{name}' should be in safe builtins"


class TestImportWhitelist:
    def test_safe_modules_allowed(self):
        for module in ["math", "json", "re", "datetime", "collections",
                       "itertools", "functools", "hashlib", "base64"]:
            assert module in IMPORT_WHITELIST

    def test_dangerous_modules_not_allowed(self):
        for module in ["os", "sys", "subprocess", "socket", "ctypes",
                       "pickle", "io", "pathlib", "threading"]:
            assert module not in IMPORT_WHITELIST