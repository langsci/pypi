"""The web application uses the public subpackages of langsci that its tools are made of, and nothing of the press (catalog, services, ...)."""

import ast
from pathlib import Path

ALLOWED = {"bib", "latex", "conversion", "elan", "flex", "igt"}
PACKAGE = Path(__file__).resolve().parents[1] / "src" / "langsci_web"


def test_langsci_web_imports_only_the_subpackages_of_its_tools():
    found = set()
    for path in PACKAGE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module] if isinstance(node, ast.ImportFrom) else []
            for name in names:
                parts = (name or "").split(".")
                if parts[0] == "langsci" and len(parts) > 1:
                    found.add(parts[1])
    assert found <= ALLOWED, sorted(found - ALLOWED)
