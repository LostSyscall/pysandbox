"""MCP server for the Python sandbox executor."""

try:
    from mcp.server.fastmcp import FastMCP
except ImportError:
    raise ImportError(
        "mcp package is required for MCP server mode. "
        "Install it with: pip install py-sandbox[mcp]"
    )

from py_sandbox.executor import execute

mcp = FastMCP("python-sandbox", host="127.0.0.1", port=9999)


@mcp.tool()
def run_python(
    code: str,
    timeout_seconds: int = 30,
    memory_limit_mb: int = 256,
    output_limit_bytes: int = 65536,
    inspect_variables: list[str] | None = None,
) -> dict:
    """Execute Python code in a secure sandbox.

    Only safe modules (math, json, re, datetime, etc.) are available.
    No file, network, or process access. Resource limits enforced.

    Args:
        code: Python code to execute
        timeout_seconds: Maximum execution time in seconds (default 30, max 60)
        memory_limit_mb: Maximum memory in MB (default 256)
        output_limit_bytes: Maximum output size in bytes (default 65536, max 262144)
        inspect_variables: Variable names to return after execution

    Returns:
        Dict with stdout, stderr, return_code, timeout, memory_exceeded,
        output_truncated, error, and variables
    """
    # Cap timeout to reasonable range
    timeout_seconds = max(1, min(timeout_seconds, 60))
    memory_limit_mb = max(16, min(memory_limit_mb, 1024))
    output_limit_bytes = max(1024, min(output_limit_bytes, 262144))

    return execute(
        code=code,
        timeout_seconds=timeout_seconds,
        memory_limit_mb=memory_limit_mb,
        output_limit_bytes=output_limit_bytes,
        inspect_variables=inspect_variables or [],
    )


def main():
    import sys
    transport = sys.argv[1] if len(sys.argv) > 1 else "stdio"
    mcp.run(transport=transport)


if __name__ == "__main__":
    main()