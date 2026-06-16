"""Sandbox worker — runs inside the subprocess with restricted builtins.

This script receives a JSON envelope via stdin, sets up a restricted
execution environment, runs the user code, and writes results to stdout.
"""

import json
import sys
import io
import traceback
import builtins as _original_builtins

from py_sandbox.builtin_policy import get_safe_builtins, IMPORT_WHITELIST


def main():
    # Read configuration envelope from stdin
    envelope = json.loads(sys.stdin.read())
    code = envelope["code"]
    inspect_vars = envelope.get("inspect_variables", [])
    output_limit = envelope.get("output_limit_bytes", 65536)

    # Set up restricted builtins
    safe_builtins = get_safe_builtins()

    # Install custom __import__ that enforces the whitelist
    _original_import = _original_builtins.__import__

    def _restricted_import(name, *args, **kwargs):
        top_level = name.split(".")[0]
        if top_level not in IMPORT_WHITELIST and name not in IMPORT_WHITELIST:
            raise ImportError(f"Module '{name}' is not allowed in sandbox")
        return _original_import(name, *args, **kwargs)

    safe_builtins["__import__"] = _restricted_import

    # Create the execution namespace
    namespace = {"__builtins__": safe_builtins}

    # Capture stdout into a StringIO buffer
    # Save the real pipe stdout write method BEFORE modifying
    _real_stdout_write = sys.stdout.write
    captured_stdout = io.StringIO()
    total_bytes = 0
    truncated = False

    def _limited_write(text):
        nonlocal total_bytes, truncated
        if truncated:
            return len(text)
        total_bytes += len(text.encode("utf-8", errors="replace"))
        if total_bytes > output_limit:
            truncated = True
            captured_stdout.write("[OUTPUT TRUNCATED: exceeded limit]\n")
            return len(text)
        captured_stdout.write(text)
        return len(text)

    # Redirect sys.stdout.write so print() goes to our capture buffer
    sys.stdout.write = _limited_write

    # Execute the code
    error = None
    try:
        exec(code, namespace)
    except Exception:
        error = traceback.format_exc()

    # Restore stdout to the real pipe
    sys.stdout.write = _real_stdout_write

    # Collect requested variables
    variables = {}
    for var_name in inspect_vars:
        if var_name in namespace and not var_name.startswith("_"):
            try:
                variables[var_name] = _serialize_value(namespace[var_name])
            except Exception:
                variables[var_name] = {"__repr__": repr(namespace[var_name])}

    # Write result as JSON to the real stdout pipe (the one Popen connected)
    result = {
        "stdout": captured_stdout.getvalue(),
        "stderr": "",
        "return_code": 0 if error is None else 1,
        "error": error,
        "output_truncated": truncated,
        "variables": variables,
    }

    _real_stdout_write(json.dumps(result, ensure_ascii=False))
    _real_stdout_write("\n__SANDBOX_RESULT_END__\n")
    sys.stdout.flush()


def _serialize_value(value):
    """Serialize a Python value to a JSON-safe representation."""
    if isinstance(value, (int, float, str, bool, type(None))):
        return value
    if isinstance(value, (list, tuple)):
        return [_serialize_value(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _serialize_value(v) for k, v in value.items()}
    if isinstance(value, set):
        return [_serialize_value(v) for v in sorted(value, key=repr)]
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    r = repr(value)
    if len(r) > 500:
        r = r[:500] + "...[truncated]"
    return {"__repr__": r}


if __name__ == "__main__":
    main()