"""CLI entry point for direct sandbox execution (no MCP server)."""

import argparse
import json
import sys

from .executor import execute


def main():
    parser = argparse.ArgumentParser(
        prog="py-sandbox",
        description="Execute Python code in a secure sandbox and print the result as JSON",
    )
    parser.add_argument("code", nargs="?", help="Python code to execute")
    parser.add_argument("-f", "--file", help="Read code from a file")
    parser.add_argument("-t", "--timeout", type=int, default=30, help="Timeout in seconds (default 30, max 60)")
    parser.add_argument("-m", "--memory", type=int, default=256, help="Memory limit in MB (default 256)")
    parser.add_argument("-o", "--output-limit", type=int, default=65536, help="Output limit in bytes (default 65536)")
    parser.add_argument("-v", "--variables", nargs="*", default=None, help="Variable names to inspect after execution")

    args = parser.parse_args()

    if args.file:
        with open(args.file, encoding="utf-8") as f:
            code = f.read()
    elif args.code:
        code = args.code
    else:
        parser.error("Either code string or --file must be provided")

    result = execute(
        code=code,
        timeout_seconds=max(1, min(args.timeout, 60)),
        memory_limit_mb=max(16, min(args.memory, 1024)),
        output_limit_bytes=max(1024, min(args.output_limit, 262144)),
        inspect_variables=args.variables or [],
    )

    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()