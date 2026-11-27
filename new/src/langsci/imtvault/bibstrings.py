"""The `bibstring` of an example: the BibTeX record of the source that the example cites.

An example in a book of the press cites its source with a key (`\\cite{wackernagel:walkden:etal:ed:20}`), an example from a CLDF table
names it in `Source` (`michaelis:maurer:etal:22[71-98]`). The key alone says nothing to a reader of IMTVault. The bibliography of the
book (`localbibliography.bib` in the repository `github.com/langsci/ID`) or of the dataset (`sources.bib`) has the record; it goes through
`langsci.bib.bibtools.Record`, the normalisation of `normalizebib` (so the capitals of names in titles are protected: `{English}`), and the
result is the `bibstring` of the example. The former key of a record that the normalisation renamed (`ids = {...}`) still finds it.

**A key means something in one bibliography only**: `Smith2000` is another work in every book. The bibliography is therefore always the one of the
book (or the dataset, or the contribution) that the example comes from; keys of different bibliographies are never put in one index.

    >>> bibliography = records("@book{Doe2003,\\n author = {Doe, Jane},\\n title = {Studies in Kiswahili},\\n year = {2003}\\n}")[0]
    >>> lookup("Doe2003[17-19]", bibliography)[0].splitlines()[0]
    '@book{Doe2003,'

Normalising a bibliography of 2000 records takes seconds, and the same books are read again at every run. `read_bibliography` keeps the
result in a JSON file (`name.json` in the cache directory) together with the SHA-256 of the bibliography and of the code that made the
bibstrings (`langsci.bib.bibtools`, `bibpatterns`, `bibnouns`, `langsci.latex.accents`): the file is used as long as neither has changed, and
made again when the bibliography is edited or a noun is added to `bibnouns`.
"""

import contextlib
import hashlib
import io
import json
import re
from functools import cache
from pathlib import Path

from langsci.bib import bibnouns, bibpatterns, bibtools
from langsci.latex import accents

NON_ENTRIES = {"string", "comment", "preamble"}
PAGES = re.compile(r"\[[^\]]*\]")


@cache
def code_hash() -> str:
    """SHA-256 of the modules that make a bibstring; the cache of bibstrings is only valid for the code that made it."""
    digest = hashlib.sha256()
    for module in (bibtools, bibpatterns, bibnouns, accents):
        digest.update(Path(module.__file__).read_bytes())
    return digest.hexdigest()


def records(text: str) -> tuple[dict[str, str], int]:
    """`(key -> normalised BibTeX record, number of records that could not be parsed)` of a bibliography.

    Every current key and every former key (`ids`) names the record; for a key that occurs twice the first record counts, and the current key
    of a record wins over the former key of another. Entries
    that are not records (`@string`, `@comment`, `@preamble`) are left out, and so are records whose fields cannot be parsed (there is no guessing)."""
    pieces = re.split("\n *@", text)
    first = pieces[0]
    if first.lstrip().startswith("@"):  # no preamble: the file starts with a record (the same rule as `bibtools.normalize`)
        pieces[0] = first.lstrip()[1:]
    else:
        pieces = pieces[1:]
    seen, index, former, unparsed = {}, {}, {}, 0
    for piece in pieces:
        with contextlib.redirect_stdout(io.StringIO()):  # the Record reports what it cannot parse on stdout
            record = bibtools.Record(piece, bibtexformat=True, keys=seen)
            bibtex = record.bibtex()
        entry_type = getattr(record, "typ", "").lstrip("@")
        key = getattr(record, "key", None)
        if not key or entry_type in NON_ENTRIES:
            continue
        if record.unparsed:
            unparsed += 1
            continue
        index.setdefault(key, bibtex)
        for old in record.fields.get("ids", "")[1:-1].split(","):
            if old.strip():
                former.setdefault(old.strip(), bibtex)
    for old, bibtex in former.items():  # a former key never takes the place of the current key of another record
        index.setdefault(old, bibtex)
    return index, unparsed


BIBLIOGRAPHY_NAMES = re.compile(r"\\bibliography\{([^}]*)\}|\\addbibresource(?:\[[^\]]*\])?\{([^}]*)\}")


def bibliography_files(book_dir) -> list[Path]:
    """The bibliography files of the book in `book_dir`: its `localbibliography.bib`, and without that the files that `main.tex` names
    (`\\bibliography{a,b}`, `\\addbibresource{c.bib}`; the suffix may be missing, the path is relative to `book_dir`) and that exist.
    An ID whose bibliography has another name still has one; an empty list: it has none."""
    book_dir = Path(book_dir)
    local = book_dir / "localbibliography.bib"
    if local.exists():
        return [local]
    try:
        tex = (book_dir / "main.tex").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    tex = "\n".join(line.split("%")[0] for line in tex.splitlines())  # a commented-out \bibliography is no bibliography
    files = []
    for found in BIBLIOGRAPHY_NAMES.finditer(tex):
        for name in (found.group(1) or found.group(2)).split(","):
            name = name.strip()
            if name:
                path = book_dir / (name if name.endswith(".bib") else name + ".bib")
                if path.exists() and path not in files:
                    files.append(path)
    return files


def read_bibliography(path, cache_dir=None, name=None) -> dict[str, str]:
    """`records` of the file `path` (or of the files of a list, read as one bibliography), from `cache_dir/<name>.json` if that is valid.

    The cache is valid if the SHA-256 of the file and `code_hash()` are those it was made with; otherwise it is made again. A key is only a key
    within one bibliography (`Smith2000` is another work in every book), so every bibliography has a cache file of its own: the callers
    that know the book name it by its number (`name="98"`); without a name it is the stem of the file and a hash of its full path
    (`sources-1a2b3c4d`), so that two `sources.bib` of two datasets never share a file."""
    paths = [Path(path)] if isinstance(path, (str, Path)) else [Path(p) for p in path]  # several files of one book are one bibliography
    text = "\n\n".join(p.read_text(encoding="utf-8", errors="replace") for p in paths)
    path = paths[0]
    bibliography_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    name = name or f"{path.stem}-{hashlib.sha256(str(path.resolve()).encode('utf-8')).hexdigest()[:8]}"
    cache_file = Path(cache_dir) / f"{name}.json" if cache_dir else None
    if cache_file is not None and cache_file.exists():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if cached["bibliography_sha256"] == bibliography_hash and cached["code_sha256"] == code_hash():
                return cached["records"]
        except (ValueError, KeyError, TypeError):
            pass  # a damaged cache is made again
    index, unparsed = records(text)
    if unparsed:
        print(f"{path}: {unparsed} records could not be parsed and are not in the bibstrings")
    if cache_file is not None:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(
            json.dumps(
                {"bibliography_sha256": bibliography_hash, "code_sha256": code_hash(), "records": index},
                ensure_ascii=False,
                indent=1,
                sort_keys=True,
            ),
            encoding="utf-8",
        )
    return index


def cited_keys(citation) -> list[str]:
    """The keys in a citation: `a:b:20[71-98]` is `a:b:20`, `a:20, b:21` and `a:20;b:21` are two keys."""
    if not citation:
        return []
    return [key.strip() for key in re.split(r"[,;]", PAGES.sub("", citation)) if key.strip()]


def lookup(citation, bibliography) -> tuple[str | None, list[str]]:
    """`(the records of the keys of citation, joined by a blank line; None if there is none, the keys that the bibliography does not have)`."""
    found, missing = [], []
    for key in cited_keys(citation):
        if key in bibliography:
            if bibliography[key] not in found:
                found.append(bibliography[key])
        else:
            missing.append(key)
    return ("\n\n".join(found) if found else None), missing


def attach(example, bibliography, missing=None):
    """Give `example` (a `gll`) the `bibstring` of its `citation`; the keys that are not in `bibliography` are added to the set `missing`."""
    if not bibliography:
        return
    text, absent = lookup(getattr(example, "citation", None), bibliography)
    if text is not None:
        example.bibstring = text
    if missing is not None:
        missing.update(absent)
