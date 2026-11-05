"""The Markdown files of new/ do not point at files that are not there (a moved file is found here, not by a reader)."""

import re
from pathlib import Path

import pytest

NEW = Path(__file__).resolve().parents[1]
ROOT = NEW.parent
MARKDOWN = [NEW / "README.md", *sorted((NEW / "docs").glob("*.md")), NEW / "scripts" / "README.md"]


@pytest.mark.parametrize("document", MARKDOWN, ids=lambda p: str(p.relative_to(NEW)))
def test_links_between_documents_resolve(document):
    text = document.read_text(encoding="utf-8")
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if target.startswith(("http://", "https://", "#", "mailto:")):
            continue
        path = target.split("#")[0]
        assert (document.parent / path).exists(), f"{document.name}: the link {target} points nowhere"


@pytest.mark.parametrize("document", MARKDOWN, ids=lambda p: str(p.relative_to(NEW)))
def test_paths_named_in_a_document_exist(document):
    text = document.read_text(encoding="utf-8")
    for path in re.findall(r"`((?:new|notes)/[A-Za-z0-9_./-]+?)[`:]", text):
        path = path.rstrip(".,")
        if path.endswith("/") or "<" in path:
            path = path.rstrip("/")
        assert (ROOT / path).exists(), f"{document.name}: `{path}` does not exist"
