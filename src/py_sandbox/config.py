"""Default configuration constants for the sandbox executor."""

DEFAULT_TIMEOUT_SECONDS = 30
DEFAULT_MEMORY_LIMIT_MB = 256
DEFAULT_OUTPUT_LIMIT_BYTES = 65536  # 64KB

# Allowed dunder attributes (all others are blocked by AST validator)
ALLOWED_DUNDER_ATTRS = frozenset({
    "__name__", "__len__", "__str__", "__repr__",
    "__init__", "__eq__", "__hash__", "__doc__",
})

# Blocked module names — import of these is rejected by AST validator
BLOCKED_MODULES = frozenset({
    "os", "sys", "subprocess", "socket", "http", "urllib",
    "ctypes", "pickle", "marshal", "shelve", "io", "pathlib",
    "tempfile", "shutil", "signal", "threading", "multiprocessing",
    "importlib", "ast", "code", "codeop", "runpy", "glob",
    "socketserver", "xmlrpc", "asyncio", "select", "mmap",
    "resource", "fcntl", "pty", "tty", "termios", "winreg",
})

# Blocked builtin function names — calls to these are rejected by AST validator
BLOCKED_BUILTIN_CALLS = frozenset({
    "exec", "eval", "compile", "open", "input",
    "__import__", "globals", "locals", "dir", "vars",
    "getattr", "setattr", "delattr", "breakpoint",
    "exit", "quit", "help", "license",
})

# Blocked names that should never appear as identifiers
BLOCKED_NAMES = frozenset({
    "__builtins__", "__class__", "__subclasses__", "__bases__",
    "__mro__", "__globals__", "__code__", "__func__",
})