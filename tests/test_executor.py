"""Tests for the executor — end-to-end integration tests."""

import pytest
import sys

# Only run if we can spawn subprocesses (skip in constrained environments)
pytestmark = pytest.mark.skipif(
    sys.platform == "unknown",
    reason="Cannot spawn subprocesses in this environment",
)


class TestSafeExecution:
    def test_simple_print(self):
        from py_sandbox.executor import execute
        result = execute("print('hello world')")
        assert result["return_code"] == 0
        assert "hello world" in result["stdout"]

    def test_math_computation(self):
        from py_sandbox.executor import execute
        result = execute("import math; print(math.sqrt(16))")
        assert result["return_code"] == 0
        assert "4" in result["stdout"]

    def test_variable_inspection(self):
        from py_sandbox.executor import execute
        result = execute("x = 42; y = [1, 2, 3]", inspect_variables=["x", "y"])
        assert result["return_code"] == 0
        assert result["variables"]["x"] == 42
        assert result["variables"]["y"] == [1, 2, 3]


class TestBlockedExecution:
    def test_import_os_blocked(self):
        from py_sandbox.executor import execute
        result = execute("import os; os.system('echo test')")
        assert result["return_code"] == -1
        assert "os" in result["error"]

    def test_exec_blocked(self):
        from py_sandbox.executor import execute
        result = execute("exec('print(1)')")
        assert result["return_code"] == -1
        assert "exec" in result["error"]

    def test_dunder_escape_blocked(self):
        from py_sandbox.executor import execute
        result = execute("''.__class__.__base__.__subclasses__()")
        assert result["return_code"] == -1
        # Could be caught at __class__, __base__, or __subclasses__
        assert any(name in result["error"] for name in ("__class__", "__base__", "__subclasses__"))


class TestResourceLimits:
    def test_timeout(self):
        from py_sandbox.executor import execute
        result = execute("while True: pass", timeout_seconds=2)
        assert result["timeout"] is True

    @pytest.mark.skipif(
        sys.platform == "win32",
        reason="Windows Job Object memory limit may not enforce on all configurations; watchdog detects as timeout instead",
    )
    def test_memory_limit(self):
        from py_sandbox.executor import execute
        # Sustained allocation loop that should exceed 16MB limit
        # psutil watchdog should detect the violation
        result = execute(
            "x = []\nfor _ in range(500):\n    x.append('A' * 65536)\n",
            memory_limit_mb=16,
            timeout_seconds=15,
        )
        assert result["memory_exceeded"] is True or result["return_code"] != 0