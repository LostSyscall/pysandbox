"""Sandbox executor orchestrator — ties AST validation, subprocess spawn, and output capture."""

import json
import os
import sys
import subprocess
from dataclasses import dataclass, asdict

from .ast_validator import validate, ValidationResult
from .platform_utils import (
    get_preexec_fn,
    try_create_windows_job,
    ResourceWatchdog,
)
from .config import (
    DEFAULT_TIMEOUT_SECONDS,
    DEFAULT_MEMORY_LIMIT_MB,
    DEFAULT_OUTPUT_LIMIT_BYTES,
)


@dataclass
class ExecutionResult:
    stdout: str
    stderr: str
    return_code: int
    timeout: bool = False
    memory_exceeded: bool = False
    output_truncated: bool = False
    error: str | None = None
    variables: dict | None = None


def execute(
    code: str,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    memory_limit_mb: int = DEFAULT_MEMORY_LIMIT_MB,
    output_limit_bytes: int = DEFAULT_OUTPUT_LIMIT_BYTES,
    inspect_variables: list[str] | None = None,
) -> dict:
    """Execute Python code in a sandboxed subprocess.

    Returns a dict with stdout, stderr, return_code, timeout, memory_exceeded,
    output_truncated, error, and variables.
    """
    # Phase 1: AST validation
    validation = validate(code)
    if not validation.accepted:
        return asdict(ExecutionResult(
            stdout="", stderr="", return_code=-1,
            error=validation.error,
        ))

    # Phase 2: Spawn subprocess with resource limits
    worker_path = os.path.join(os.path.dirname(__file__), "sandbox_worker.py")
    envelope = json.dumps({
        "code": code,
        "timeout_seconds": timeout_seconds,
        "memory_limit_mb": memory_limit_mb,
        "output_limit_bytes": output_limit_bytes,
        "inspect_variables": inspect_variables or [],
    })

    job = None
    popen_kwargs = {
        "stdin": subprocess.PIPE,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
    }

    # Platform-specific setup
    if sys.platform == "win32":
        # Windows: try Job Object (best-effort), watchdog is primary enforcement
        job = try_create_windows_job(memory_limit_mb, timeout_seconds)
        # Don't use CREATE_NEW_PROCESS_GROUP — it can interfere with Job Object assignment
    else:
        # Unix: use preexec_fn for setrlimit
        popen_kwargs["preexec_fn"] = get_preexec_fn(memory_limit_mb, timeout_seconds)

    # Spawn the subprocess
    # Use the same Python interpreter as the parent
    python_exe = sys.executable
    proc = subprocess.Popen(
        [python_exe, worker_path],
        **popen_kwargs,
    )

    # Assign to Job Object on Windows
    if job is not None:
        try:
            job.assign_process(proc.pid)
        except OSError:
            pass  # Best effort — watchdog is the fallback

    # Phase 3: Start resource watchdog
    watchdog = ResourceWatchdog(proc.pid, memory_limit_mb, timeout_seconds)
    watchdog.start()

    # Phase 4: Send envelope and capture output
    result = ExecutionResult(stdout="", stderr="", return_code=-1)

    try:
        stdout_data, stderr_data = proc.communicate(
            input=envelope.encode("utf-8"),
            timeout=timeout_seconds + 5,  # Extra buffer beyond sandbox timeout
        )
        result.return_code = proc.returncode

    except subprocess.TimeoutExpired:
        result.timeout = True
        proc.kill()
        try:
            stdout_data, stderr_data = proc.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            stdout_data, stderr_data = b"", b""

    except Exception as e:
        result.error = f"Executor error: {e}"
        proc.kill()
        stdout_data, stderr_data = b"", b""

    finally:
        # Stop watchdog BEFORE checking its state (ensures thread has set _killed/_reason)
        watchdog.stop()
        if job is not None:
            job.close()

    # Check if watchdog killed the process (after thread has been joined)
    if watchdog.killed:
        if watchdog.reason == "timeout":
            result.timeout = True
        elif watchdog.reason == "memory_exceeded":
            result.memory_exceeded = True

    # Parse the result JSON from sandbox_worker output
    stdout_text = stdout_data.decode("utf-8", errors="replace")
    stderr_text = stderr_data.decode("utf-8", errors="replace")

    marker = "__SANDBOX_RESULT_END__"
    if marker in stdout_text:
        json_part = stdout_text[:stdout_text.index(marker)].strip()
        try:
            worker_result = json.loads(json_part)
            result.stdout = worker_result.get("stdout", "")
            result.stderr = stderr_text + worker_result.get("stderr", "")
            result.error = worker_result.get("error")
            result.output_truncated = worker_result.get("output_truncated", False) or result.output_truncated
            result.variables = worker_result.get("variables")
            result.return_code = worker_result.get("return_code", result.return_code)
        except json.JSONDecodeError:
            result.stdout = stdout_text
            result.stderr = stderr_text
    else:
        result.stdout = stdout_text
        result.stderr = stderr_text

    return asdict(result)