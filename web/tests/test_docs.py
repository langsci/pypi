"""The Markdown files of web/ do not point at files that are not there (a moved file is found here, not by a reader)."""

import re
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
MARKDOWN = [WEB / "README.md", *sorted((WEB / "docs").glob("*.md"))]


@pytest.mark.parametrize("document", MARKDOWN, ids=lambda p: str(p.relative_to(WEB)))
def test_links_between_documents_resolve(document):
    for target in re.findall(r"\]\(([^)\s]+)\)", document.read_text(encoding="utf-8")):
        if target.startswith(("http://", "https://", "#", "mailto:")):
            continue
        assert (document.parent / target.split("#")[0]).exists(), f"{document.name}: the link {target} points nowhere"


@pytest.mark.parametrize("document", MARKDOWN, ids=lambda p: str(p.relative_to(WEB)))
def test_paths_named_in_a_document_exist(document):
    for path in re.findall(r"`((?:new|web|eldpy|notes)/[A-Za-z0-9_./-]+?)[`:]", document.read_text(encoding="utf-8")):
        path = path.rstrip(".,").rstrip("/")
        if "<" in path or "*" in path:
            continue
        assert (ROOT / path).exists(), f"{document.name}: `{path}` does not exist"
