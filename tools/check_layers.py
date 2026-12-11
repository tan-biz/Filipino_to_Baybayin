import ast
import sys
from pathlib import Path

LAYER_OF_FILE = {
    "flet_app.py": "ui", "app/main.py": "ui",
    "app/services.py": "services",
    "app/auth.py": "security", "app/rbac.py": "security",
    "app/audit.py": "security", "app/crypto.py": "security",
    "app/db.py": "data", "app/api_client.py": "integration",
    "baybayin.py": "domain",
}
LAYER_OF_MODULE = {
    "flet_app": "ui", "app.main": "ui", "app.services": "services",
    "app.auth": "security", "app.rbac": "security",
    "app.audit": "security", "app.crypto": "security",
    "app.db": "data", "baybayin": "domain", "app.api_client": "integration",
}
ALLOWED = {
    "ui": {"services", "domain", "integration"},
    "services": {"security", "data", "domain"},
    "security": {"data"},
    "data": set(),
    "domain": set(),
    "integration": set(),
}


def imported_modules(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield node.lineno, a.name
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module == "app":
                for a in node.names:
                    yield node.lineno, f"app.{a.name}"
            else:
                yield node.lineno, node.module


def main(root):
    root, bad, checked = Path(root), 0, 0
    for rel, layer in LAYER_OF_FILE.items():
        path = root / rel
        if not path.exists():
            continue
        checked += 1
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for line, mod in imported_modules(tree):
            target = LAYER_OF_MODULE.get(mod)
            if target and target != layer and target not in ALLOWED[layer]:
                bad += 1
                print(f"VIOLATION {rel}:{line} [{layer}] imports {mod} [{target}]")
    print(f"Checked {checked} files; {bad} violation(s).")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
