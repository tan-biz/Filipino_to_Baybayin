"""Check that the Flet UI calls the service facade instead of security internals."""

from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
UI_FILE = ROOT / "flet_app.py"
FORBIDDEN_PREFIXES = ("app.auth", "app.db", "app.rbac")


def imports_from(source: str) -> set[str]:
    """Return absolute module names imported by a Python source file."""
    tree = ast.parse(source)
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
            if node.module == "app":
                found.update(f"app.{alias.name}" for alias in node.names)
    return found


def main() -> int:
    """Check the UI-to-service dependency boundary and report its result."""
    modules = imports_from(UI_FILE.read_text(encoding="utf-8"))
    violations = sorted(
        module
        for module in modules
        if any(module == prefix or module.startswith(prefix + ".") for prefix in FORBIDDEN_PREFIXES)
    )
    if violations:
        print("Layer check FAILED: flet_app.py imports security/database internals:")
        for module in violations:
            print(f"  - {module}")
        return 1
    if "app.services" not in modules:
        print("Layer check FAILED: flet_app.py does not import the service facade.")
        return 1
    print("Layer check PASSED: flet_app.py uses app.services and has no direct auth, DB, or RBAC imports.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
