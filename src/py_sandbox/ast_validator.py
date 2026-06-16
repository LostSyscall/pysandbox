"""AST validation engine — rejects dangerous code patterns before execution."""

import ast
from dataclasses import dataclass
from .config import BLOCKED_MODULES, BLOCKED_BUILTIN_CALLS, BLOCKED_NAMES, ALLOWED_DUNDER_ATTRS


@dataclass
class ValidationResult:
    accepted: bool
    error: str | None = None


def validate(code: str) -> ValidationResult:
    """Validate Python code by walking its AST tree.

    Returns ValidationResult(accepted=True) if code is safe,
    or ValidationResult(accepted=False, error=msg) if a dangerous pattern is found.
    """
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return ValidationResult(accepted=False, error=f"Syntax error: {e}")

    for node in ast.walk(tree):
        # 1. Check import statements
        if isinstance(node, ast.Import):
            # ast.Import: "import X, Y" → node.names list of aliases
            for alias in node.names:
                top_level = alias.name.split(".")[0]
                if top_level in BLOCKED_MODULES:
                    return ValidationResult(
                        accepted=False,
                        error=f"Import of module '{top_level}' is not allowed in sandbox",
                    )

        if isinstance(node, ast.ImportFrom):
            # Block all relative imports — sandbox code is not part of a package
            if node.level > 0:
                return ValidationResult(
                    accepted=False,
                    error="Relative imports are not allowed in sandbox",
                )
            # ast.ImportFrom: "from X import Y" → node.module is the source module
            module_name = node.module or ""
            top_level = module_name.split(".")[0]
            if top_level in BLOCKED_MODULES or module_name in BLOCKED_MODULES:
                return ValidationResult(
                    accepted=False,
                    error=f"Import from module '{top_level}' is not allowed in sandbox",
                )
            # Also check individual imported names
            for alias in node.names:
                if alias.name in BLOCKED_NAMES or alias.name in BLOCKED_BUILTIN_CALLS or alias.name in BLOCKED_MODULES:
                    return ValidationResult(
                        accepted=False,
                        error=f"Import of '{alias.name}' is not allowed in sandbox",
                    )

        # 2. Check function calls — block dangerous builtins and calls on blocked modules
        if isinstance(node, ast.Call):
            func_name = _get_call_name(node)
            if func_name in BLOCKED_BUILTIN_CALLS:
                return ValidationResult(
                    accepted=False,
                    error=f"Call to '{func_name}' is not allowed in sandbox",
                )
            # Block calls on blocked module references (defense-in-depth)
            # e.g., "os.system()" — "os" is a blocked module prefix
            if "." in func_name:
                top_level = func_name.split(".")[0]
                if top_level in BLOCKED_MODULES:
                    return ValidationResult(
                        accepted=False,
                        error=f"Call to '{func_name}' on blocked module '{top_level}' is not allowed in sandbox",
                    )
            # Block type() with 3 args (dynamic class creation)
            if func_name == "type" and len(node.args) == 3:
                return ValidationResult(
                    accepted=False,
                    error="'type' with 3 arguments (dynamic class creation) is not allowed in sandbox",
                )

        # 3. Check attribute access on __dunder__ names
        if isinstance(node, ast.Attribute):
            attr = node.attr
            if attr.startswith("__") and attr.endswith("__") and attr not in ALLOWED_DUNDER_ATTRS:
                return ValidationResult(
                    accepted=False,
                    error=f"Attribute access on '{attr}' is not allowed in sandbox (dunder escape prevention)",
                )

        # 4. Check name identifiers — block dangerous names used as variables/lookups
        if isinstance(node, ast.Name):
            if node.id in BLOCKED_NAMES:
                return ValidationResult(
                    accepted=False,
                    error=f"Use of '{node.id}' is not allowed in sandbox",
                )

        # 5. Check string constants — block blocked dunder names used as string arguments
        # Prevents hasattr(obj, "__class__") style bypasses
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            s = node.value
            if s in BLOCKED_NAMES or (s.startswith("__") and s.endswith("__") and s not in ALLOWED_DUNDER_ATTRS):
                return ValidationResult(
                    accepted=False,
                    error=f"Reference to '{s}' in string literal is not allowed in sandbox",
                )

    return ValidationResult(accepted=True)


def _get_call_name(node: ast.Call) -> str:
    """Extract the function name from a Call node, building qualified names for attribute chains."""
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        # Build qualified name for attribute chains, e.g. os.system → "os.system"
        parts = []
        current = func
        while isinstance(current, ast.Attribute):
            parts.append(current.attr)
            current = current.value
        if isinstance(current, ast.Name):
            parts.append(current.id)
        return ".".join(reversed(parts))
    return ""