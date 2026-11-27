"""Glossed phrases from FLEx text exports (`.flextext`).

FLEx (SIL Fieldworks Language Explorer) exports an interlinear text as XML::

    interlinear-text > paragraphs > paragraph > phrases > phrase > words > word > morphemes > morph

Every element carries `item`s: `<item type="txt" lang="nv">` is the text in the object language, `gls` a gloss or free
translation (in the language of the glosses), `segnum` the number of the phrase, `punct` a punctuation mark. A `morph` has
a `type` (`prefix`, `suffix`, `stem`, `enclitic`, ...). `read_examples` turns each phrase into an `Example`, the same row
as for ELAN files (`langsci.elan`): words and glosses tab separated, morphemes joined by `-` and `=`.

Derived from the conventions of the package `cldflex` (Florian Matter, Apache 2.0): the text of a morph is taken as FLEx
stores it, glosses of affixes get hyphens, clitics are attached with `=`. Unlike `cldflex` nothing needs Glottolog, the number
of a phrase may be in any language or missing, and only `lxml` is needed.
"""

import logging
import re
import unicodedata
from collections import Counter
from os import PathLike

from lxml import etree

from langsci.igt.examples import Example, lgr_conformance

log = logging.getLogger(__name__)

NO_GLOSS = "***"  # what FLEx shows for a morph that has no gloss

# the marks that a morph of this type has in the interlinear line: (before, after)
MARKS = {
    "prefix": ("", "-"),
    "prefixing interfix": ("", "-"),
    "suffix": ("-", ""),
    "suffixing interfix": ("-", ""),
    "infix": ("-", "-"),
    "enclitic": ("=", ""),
    "proclitic": ("", "="),
}


class FlexError(Exception):
    """A file that is not a FLEx text export."""


def _parse(path: str):
    # untrusted uploads: no entities, no network
    parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False, load_dtd=False)
    try:
        root = etree.parse(path, parser).getroot()
    except (etree.XMLSyntaxError, OSError) as exc:
        raise FlexError(f"{path} cannot be read as XML: {exc}") from exc
    if root.tag != "document":
        raise FlexError(f"{path} is not a FLEx text export (root element <{root.tag}>)")
    return root


def _text(item) -> str:
    return "".join(item.itertext())


def _item(element, kind: str, language: str | None) -> str | None:
    """The text of the first direct `item` of that type in that language; if there is none in that language, in any."""
    candidates = [item for item in element.findall("item") if item.get("type") == kind]
    for item in candidates:
        if language is None or item.get("lang") == language:
            return _text(item)
    return _text(candidates[0]) if candidates else None


def _most_common(values) -> str | None:
    counts = Counter(value for value in values if value)
    return counts.most_common(1)[0][0] if counts else None


def _marks(form: str, kind: str) -> tuple[str, str]:
    """The marks (`-` or `=`) that a morph has before and after it: those of its type, and those in its own text (FLEx
    writes the citation form of an affix with its hyphen, and some morphs have no type)."""
    before, after = MARKS.get(kind, ("", ""))
    if form[:1] in ("-", "="):
        before = form[0]
    if form[-1:] in ("-", "="):
        after = form[-1]
    return before, after


def _mark(text: str, before: str, after: str) -> str:
    if not text:
        return text
    if before and not text.startswith(before):
        text = before + text
    if after and not text.endswith(after):
        text += after
    return text


def analyze_word(word, object_language: str | None = None, gloss_language: str | None = None) -> tuple[str, str]:
    """`(form, gloss)` of a `word`: its morphs joined (`sha-da-yiłkaah`, `1.SG.POSS-PL-walk`); without morphs the word's own
    text and gloss."""
    morphs = word.findall("morphemes/morph")
    if not morphs:
        return _item(word, "txt", object_language) or "", _item(word, "gls", gloss_language) or NO_GLOSS
    forms, glosses = [], []
    for morph in morphs:
        kind = morph.get("type") or "root"
        form = _item(morph, "txt", object_language) or ""
        before, after = _marks(form, kind)
        forms.append(_mark(form, before, after))
        glosses.append(_mark(_item(morph, "gls", gloss_language) or NO_GLOSS, before, after))
    return "".join(forms), "".join(glosses)


def _is_punctuation(token: str) -> bool:
    return bool(token) and all(unicodedata.category(character)[0] in "PS" for character in token)


def surface_text(tokens: list[str]) -> str:
    """The words and punctuation of a phrase as running text: punctuation attaches to the word before it, an opening
    quotation mark or bracket to the word after it."""
    result = ""
    attach = True  # no space before the next token
    for token in tokens:
        if _is_punctuation(token):
            opening = unicodedata.category(token[0]) in ("Ps", "Pi")
            result += (" " if opening and result and not result.endswith(" ") else "") + token
            attach = opening
        else:
            result += ("" if attach or not result else " ") + token
            attach = False
    return result.strip()


def _identifier(text, index: int, gloss_language: str | None) -> str:
    title = _item(text, "title-abbreviation", gloss_language) or _item(text, "title", None) or ""
    slug = re.sub(r"[\W_]+", "-", title, flags=re.UNICODE).strip("-")
    return slug or f"text{index}"


def read_examples(path: str | PathLike, object_language: str | None = None, gloss_language: str | None = None) -> list[Example]:
    """One `Example` per phrase of every text in the file. Raises `FlexError` if it is not a FLEx export.

    The languages (the `lang` of the items, e.g. `nv` and `en`) are taken from the file if not given: the most frequent
    language of the texts of the words, and of the glosses of the morphs. The ID of an example is the abbreviation of the
    title of its text (else the title) and the number of the phrase (`segnum`, in whatever language; else counted)."""
    root = _parse(str(path))
    if object_language is None:
        object_language = _most_common(item.get("lang") for item in root.iterfind(".//word/item[@type='txt']")) or _most_common(
            item.get("lang") for item in root.iterfind(".//morph/item[@type='txt']")
        )
    if gloss_language is None:
        gloss_language = _most_common(item.get("lang") for item in root.iterfind(".//morph/item[@type='gls']")) or _most_common(
            item.get("lang") for item in root.iterfind(".//word/item[@type='gls']")
        )
    examples: list[Example] = []
    used: Counter = Counter()
    for index, text in enumerate(root.findall("interlinear-text"), 1):
        text_id = _identifier(text, index, gloss_language)
        phrases = list(text.iter("phrase")) or list(text.iter("paragraph"))
        for count, phrase in enumerate(phrases, 1):
            tokens: list[str] = []
            forms: list[str] = []
            glosses: list[str] = []
            for word in phrase.findall("words/word"):
                for item in word.findall("item"):
                    if item.get("type") in ("txt", "punct") and (object_language is None or item.get("lang") == object_language):
                        tokens.append(_text(item))
                if word.findall("morphemes") or _item(word, "txt", object_language) is not None:
                    form, gloss = analyze_word(word, object_language, gloss_language)
                    if form.strip():
                        forms.append(form)
                        glosses.append(gloss)
            if not forms and not tokens:
                continue
            primary = surface_text(tokens)
            translation = _item(phrase, "gls", gloss_language) or ""
            notes = [_text(item) for item in phrase.findall("item") if item.get("type") == "note" and _text(item).strip()]
            number = _item(phrase, "segnum", gloss_language) or str(count)
            identifier = f"{text_id}-{number}"
            used[identifier] += 1
            if used[identifier] > 1:
                identifier += f"-{used[identifier]}"
            examples.append(
                Example(identifier, primary, "\t".join(forms), "\t".join(glosses), translation.strip(), "; ".join(notes), lgr_conformance(forms, glosses))
            )
    return examples
