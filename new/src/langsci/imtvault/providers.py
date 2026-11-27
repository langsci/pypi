"""What IMTVault knows about each provider of examples: the page of a document (`doc_URL`) and the licence of the examples.

`data/providers.csv` (UTF-8, header row `provider,doc_url,licence`), one row per provider (`langsci`, `glossa`, an INEL corpus, `wals`, ...):

- `doc_url`: the page of the document an example comes from. Some providers have one page per document, the number of the book or article is in
  the URL: a template with `{doc_ID}` (`langsci`, `glossa`). The others have one generic URL, the same for all their records. Empty: not known yet.
- `licence`: the URL of the licence the examples are published under. **Written exactly as the front end of imtvault.org compares it** (the icon is
  chosen by string equality): `https://creativecommons.org/licenses/by/4.0` for CC BY (no slash at the end) and
  `https://creativecommons.org/licenses/by-nc-sa/4.0/` for CC BY-NC-SA (with a slash). Empty: not known yet.

    >>> doc_url("langsci", 98)
    'https://langsci-press.org/catalog/book/98'
    >>> doc_url("wals", 0)
    'https://wals.info/'
    >>> licence("inelselkup")
    'https://creativecommons.org/licenses/by-nc-sa/4.0/'

A provider that is not in the file, or whose cell is empty, has no URL or licence (the functions return None): add it, do not guess.
`spdx(url)` gives the SPDX identifier of a Creative Commons licence URL (`CC-BY-4.0`); the examples carry it as `licence_spdx` next to `licence`.
"""

import csv
import re
from functools import cache
from importlib.resources import files
from typing import NamedTuple


class Provider(NamedTuple):
    doc_url: str  # URL, or a template with {doc_ID}; "" if not known
    licence: str  # URL; "" if not known


@cache
def providers() -> dict[str, Provider]:
    """provider -> `Provider`, from `data/providers.csv`."""
    with files("langsci.imtvault").joinpath("data", "providers.csv").open(encoding="utf-8", newline="") as datafile:
        return {row["provider"]: Provider(row["doc_url"], row["licence"]) for row in csv.DictReader(datafile)}


def doc_urls() -> dict[str, str]:
    """provider -> URL or template, of the providers that have one."""
    return {name: provider.doc_url for name, provider in providers().items() if provider.doc_url}


def doc_url(provider: str, doc_ID, table: dict[str, Provider] | None = None) -> str | None:
    """The URL of document `doc_ID` of `provider`; None if the provider has none (`table`: default `providers()`)."""
    found = (providers() if table is None else table).get(provider)
    return found.doc_url.format(doc_ID=doc_ID) if found is not None and found.doc_url else None


def licence(provider: str, table: dict[str, Provider] | None = None) -> str | None:
    """The licence URL of the examples of `provider`; None if it is not known."""
    found = (providers() if table is None else table).get(provider)
    return found.licence or None if found is not None else None


_CC_LICENCE = re.compile(r"^https?://creativecommons\.org/licenses/(by|by-sa|by-nc|by-nc-sa|by-nd|by-nc-nd)/([0-9]\.[0-9])(?:/.*)?$")
_CC_ZERO = re.compile(r"^https?://creativecommons\.org/publicdomain/zero/1\.0(?:/.*)?$")


def spdx(licence_url: str | None) -> str | None:
    """The SPDX identifier of a Creative Commons licence URL, whatever its form (`http`, a slash at the end, `/deed.de`); None for anything else.

    >>> spdx("https://creativecommons.org/licenses/by/4.0")
    'CC-BY-4.0'
    >>> spdx("https://creativecommons.org/licenses/by-nc-sa/4.0/")
    'CC-BY-NC-SA-4.0'
    >>> spdx("https://creativecommons.org/licenses/by/4.0/deed.de")
    'CC-BY-4.0'
    >>> spdx("https://example.org/licence") is None
    True
    """
    if not licence_url:
        return None
    found = _CC_LICENCE.match(licence_url)
    if found:
        return f"CC-{found.group(1).upper()}-{found.group(2)}"
    return "CC0-1.0" if _CC_ZERO.match(licence_url) else None
