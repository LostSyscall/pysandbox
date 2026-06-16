"""Tests for AST validator — the primary security gate."""

import pytest
from py_sandbox.ast_validator import validate


class TestBlockedImports:
    def test_import_os(self):
        r = validate("import os")
        assert not r.accepted
        assert "os" in r.error

    def test_import_sys(self):
        r = validate("import sys")
        assert not r.accepted
        assert "sys" in r.error

    def test_import_subprocess(self):
        r = validate("import subprocess")
        assert not r.accepted

    def test_from_os_import_path(self):
        r = validate("from os import path")
        assert not r.accepted
        assert "os" in r.error

    def test_from_os_import_system(self):
        r = validate("from os import system")
        assert not r.accepted

    def test_import_ctypes(self):
        r = validate("import ctypes")
        assert not r.accepted

    def test_import_pickle(self):
        r = validate("import pickle")
        assert not r.accepted

    def test_import_socket(self):
        r = validate("import socket")
        assert not r.accepted

    def test_relative_import_blocked(self):
        r = validate("from . import os")
        assert not r.accepted
        assert "Relative" in r.error or "relative" in r.error

    def test_relative_import_sys_blocked(self):
        r = validate("from .. import sys")
        assert not r.accepted

    def test_from_import_blocked_module_as_name(self):
        r = validate("from collections import os")
        assert not r.accepted
        assert "os" in r.error


class TestAllowedImports:
    def test_import_math(self):
        r = validate("import math")
        assert r.accepted

    def test_import_json(self):
        r = validate("import json")
        assert r.accepted

    def test_import_datetime(self):
        r = validate("import datetime")
        assert r.accepted

    def test_from_collections_import_counter(self):
        r = validate("from collections import Counter")
        assert r.accepted


class TestBlockedBuiltinCalls:
    def test_exec(self):
        r = validate("exec('print(1)')")
        assert not r.accepted
        assert "exec" in r.error

    def test_eval(self):
        r = validate("eval('1+2')")
        assert not r.accepted
        assert "eval" in r.error

    def test_compile(self):
        r = validate("compile('1+2', '', 'eval')")
        assert not r.accepted

    def test_open(self):
        r = validate("open('/etc/passwd')")
        assert not r.accepted

    def test_getattr(self):
        r = validate("getattr(obj, 'secret')")
        assert not r.accepted
        assert "getattr" in r.error

    def test_globals(self):
        r = validate("globals()")
        assert not r.accepted

    def test_dir(self):
        r = validate("dir()")
        assert not r.accepted

    def test_blocked_module_method_call(self):
        r = validate("os.system('echo test')")
        assert not r.accepted
        assert "os" in r.error

    def test_blocked_module_attr_chain_call(self):
        r = validate("subprocess.Popen(['ls'])")
        assert not r.accepted
        assert "subprocess" in r.error


class TestBlockedDunderAttributes:
    def test_class_attribute(self):
        r = validate("x.__class__")
        assert not r.accepted
        assert "__class__" in r.error

    def test_subclasses(self):
        r = validate("''.__class__.__base__.__subclasses__()")
        assert not r.accepted
        assert "__class__" in r.error or "__subclasses__" in r.error

    def test_builtins_access(self):
        r = validate("__builtins__")
        assert not r.accepted
        assert "__builtins__" in r.error

    def test_globals_attribute(self):
        r = validate("func.__globals__")
        assert not r.accepted

    def test_allowed_dunder_name(self):
        r = validate("x.__name__")
        assert r.accepted

    def test_allowed_dunder_len(self):
        r = validate("x.__len__()")
        assert r.accepted

    def test_blocked_dunder_in_string_literal(self):
        r = validate("hasattr(obj, '__class__')")
        assert not r.accepted
        assert "__class__" in r.error

    def test_blocked_dunder_in_string_literal_globals(self):
        r = validate("hasattr(func, '__globals__')")
        assert not r.accepted
        assert "__globals__" in r.error

    def test_allowed_dunder_in_string_literal(self):
        r = validate("hasattr(obj, '__name__')")
        assert r.accepted


class TestBlockedTypeCreation:
    def test_type_with_three_args(self):
        r = validate("type('X', (object,), {'__init__': lambda self: None})")
        assert not r.accepted
        assert "type" in r.error


class TestSafeCode:
    def test_simple_addition(self):
        r = validate("x = 1 + 2")
        assert r.accepted

    def test_list_comprehension(self):
        r = validate("[x**2 for x in range(10)]")
        assert r.accepted

    def test_function_definition(self):
        r = validate("def add(a, b): return a + b")
        assert r.accepted

    def test_print_statement(self):
        r = validate("print('hello')")
        assert r.accepted

    def test_json_usage(self):
        r = validate("import json; json.dumps({'key': 'value'})")
        assert r.accepted

    def test_syntax_error(self):
        r = validate("def :")
        assert not r.accepted
        assert "Syntax error" in r.error