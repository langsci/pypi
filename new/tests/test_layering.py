"""The LaTeX/BibTeX core must not depend on the press code (catalog, services, imtvault).

Dependencies point one way: press -> core. The web application and the Lucene export
use the press code, nobody who only needs `normalizebib` should have to install requests or bs4.
"""

import ast
from pathlib import Path

import pytest

import langsci

PACKAGE = Path(langsci.__file__).parent

# subpackage -> subpackages of langsci it may import
ALLOWED = {
    "latex": set(),
    "bib": {"latex"},
    "conversion": {"bib", "latex"},
    "cli": {"bib", "latex", "conversion", "elan", "flex", "igt"},
    "resources": set(),
    "igt": set(),
    "elan": {"igt"},
    "flex": {"igt"},
    "catalog": set(),
    "services": {"latex"},
    "_vendor": set(),
    "imtvault": {"_vendor", "catalog", "resources", "services"},
    "web": {"bib", "latex", "conversion", "elan", "flex", "igt"},
    "downloads": {"catalog"},
}


def _imported_subpackages(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"{path}: relative import"
            names = [node.module]
        else:
            continue
        for name in names:
            parts = name.split(".")
            if parts[0] == "langsci" and len(parts) > 1:
                found.add(parts[1])
    return found


@pytest.mark.parametrize("subpackage", sorted(ALLOWED))
def test_subpackage_imports_only_allowed_subpackages(subpackage):
    directory = PACKAGE / subpackage
    assert directory.is_dir()
    for path in directory.rglob("*.py"):
        offending = _imported_subpackages(path) - ALLOWED[subpackage] - {subpackage}
        assert not offending, f"{path.relative_to(PACKAGE)} imports {sorted(offending)}"


def test_every_subpackage_is_covered():
    existing = {p.name for p in PACKAGE.iterdir() if p.is_dir() and (p / "__init__.py").exists()}
    assert existing == set(ALLOWED)
