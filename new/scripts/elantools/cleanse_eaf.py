#!/usr/bin/env python3
"""Remove the linguistic text from ELAN files (.eaf) so that their structure can be shared.

    python3 cleanse_eaf.py INPUT_DIR OUTPUT_DIR [--salt SECRET | --empty] [--keep-metadata] [--recursive]

Every `*.eaf` in INPUT_DIR is read and written to OUTPUT_DIR under the same name (INPUT_DIR is never changed).
All elements and attributes stay: tiers, linguistic types, time slots, annotation IDs and references. Only the text of
the annotations (`<ANNOTATION_VALUE>`) changes. Three ways to change it:

- **masking** (default): every letter becomes `x` (capitals `X`), every digit `0`, combining marks (diacritics)
  disappear; spaces, tabs, hyphens, equal signs, dots, brackets and other punctuation stay.
  `sha-da-yiłkaah 1.SG-OBJ` becomes `xxx-xx-xxxxxxx 0.XX-XXX`: the number and the length of words and the
  morpheme boundaries are kept, the words are not.
- **salted hashing** (`--salt SECRET`): the same, but every word keeps its *identity*: each run of letters and digits
  (a word, or a morpheme between hyphens) is replaced by letters derived from HMAC-SHA256 of the word with the secret.
  The same word gives the same letters everywhere, in every file cleansed with the same secret, so repetitions,
  glosses that recur (`SG` is `qx` everywhere) and the variety of a tier survive. Length, capitalisation (first
  letter, all capitals) and punctuation are kept, digits become `0`.
  The secret is what protects the words: anyone who knows it can hash a word list of the language and look the words
  up. Keep it to yourself and do not send it along with the files (nobody can find it from the files). Words of one
  or two letters can collide. Recommended if the files are to be shown to others, for example to a language model.
- **`--empty`**: the text is removed completely.

What remains visible in the first two: word lengths, punctuation, symbols, capitalisation, and (hashing) which words
are the same.

Names and paths are removed as well (`--keep-metadata` keeps them): the attributes AUTHOR, ANNOTATOR, MEDIA_URL,
RELATIVE_MEDIA_URL, EXTRACTED_FROM and URL are emptied, and so is the text of `<PROPERTY>` elements (unless it is a
number, e.g. lastUsedAnnotationId) and of `<DESCRIPTION>` elements. The participants of a file become P1, P2, ... in
the order of their first tier (per file); where a participant's name stands as a separate word in a tier name
(`tx@Mary` becomes `tx@P1`, `Mary_phrase` becomes `P1_phrase`), it is replaced as well, and the PARENT_REFs follow. Other
tier names (check that no tier is named after a person in another way) and the values of controlled vocabularies
(`<CVE_VALUE>`) are not changed; file names are the same as in INPUT_DIR.
With `--recursive` the files in subdirectories are cleansed too, into the same subdirectories.

A cleansed file is checked before it is written: it must have exactly the elements and attributes of the original, and
only `x`, `X`, `0` (masking) or ASCII letters and `0` (hashing) may be left in the annotations. A file that cannot be
read (not XML) is reported and skipped; the exit code is then 1.

Needs only Python 3.8 or later and its standard library.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import re
import string
import sys
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Callable

ET.register_namespace("xsi", "http://www.w3.org/2001/XMLSchema-instance")

METADATA_ATTRIBUTES = ("AUTHOR", "ANNOTATOR", "MEDIA_URL", "RELATIVE_MEDIA_URL", "EXTRACTED_FROM", "URL")
PARTICIPANT_ATTRIBUTES = ("PARTICIPANT", "TIER_ID", "PARENT_REF")  # renamed together, see _pseudonymize_participants
METADATA_TEXT_ELEMENTS = ("PROPERTY", "DESCRIPTION")
WORD_CATEGORIES = "LNM"  # letters, numbers, combining marks

Transform = Callable[[str], str]


def _is_upper(character: str) -> bool:
    return unicodedata.category(character) in ("Lu", "Lt")


def mask(text: str) -> str:
    """Letters to x (capitals X), digits to 0, combining marks dropped; everything else unchanged."""
    result = []
    for character in text:
        category = unicodedata.category(character)
        if category[0] == "L":
            result.append("X" if _is_upper(character) else "x")
        elif category[0] == "N":
            result.append("0")
        elif category[0] != "M":
            result.append(character)
    return "".join(result)


def hasher(salt: str) -> Transform:
    """A function that replaces every word by letters derived from the salted hash of the word."""
    key = salt.encode("utf-8")

    def letters(word: str, count: int) -> str:
        normalized = unicodedata.normalize("NFC", word).casefold().encode("utf-8")
        stream = b"".join(hmac.new(key, normalized + bytes([block]), hashlib.sha256).digest() for block in range(count // 32 + 1))
        return "".join(string.ascii_lowercase[stream[index] % 26] for index in range(count))

    def replace(word: str) -> str:
        shape = [character for character in word if unicodedata.category(character)[0] in "LN"]
        hashed = letters(word, len(shape))
        result = []
        for character, letter in zip(shape, hashed):
            if unicodedata.category(character)[0] == "N":
                result.append("0")
            else:
                result.append(letter.upper() if _is_upper(character) else letter)
        return "".join(result)

    def transform(text: str) -> str:
        result = []
        word = []
        for character in unicodedata.normalize("NFC", text) + "\0":  # the sentinel ends the last word
            if unicodedata.category(character)[0] in WORD_CATEGORIES:
                word.append(character)
                continue
            if word:
                result.append(replace("".join(word)))
                word = []
            result.append(character)
        return "".join(result[:-1])

    return transform


def _empty(_: str) -> str:
    return ""


def _pseudonymize_participants(root: ET.Element) -> None:
    """The participants become P1, P2, ... in the order of their first tier. Where the name of a participant of the
    file stands as a separate word in a tier name (`tx@Mary`, `Mary_phrase`) it is replaced as well, and the PARENT_REFs
    follow the renamed tiers."""
    aliases: dict[str, str] = {}
    for tier in root.iter("TIER"):
        name = tier.get("PARTICIPANT")
        if name and name.strip():
            tier.set("PARTICIPANT", aliases.setdefault(name, f"P{len(aliases) + 1}"))
    if not aliases:
        return
    word = "|".join(r"(?<![^\W_])%s(?![^\W_])" % re.escape(name) for name in sorted(aliases, key=len, reverse=True))
    pattern = re.compile(word)
    renamed: dict[str, str] = {}
    for tier in root.iter("TIER"):
        old = tier.get("TIER_ID", "")
        new = pattern.sub(lambda match: aliases[match.group(0)], old)
        if new != old:
            renamed[old] = new
            tier.set("TIER_ID", new)
    for tier in root.iter("TIER"):
        if tier.get("PARENT_REF") in renamed:
            tier.set("PARENT_REF", renamed[tier.get("PARENT_REF")])


def cleanse(root: ET.Element, transform: Transform, metadata: bool = True) -> None:
    """Change the tree in place as described in the module docstring."""
    if metadata:
        _pseudonymize_participants(root)
    for element in root.iter():
        if element.tag == "ANNOTATION_VALUE":
            element.text = transform(element.text or "")
        elif metadata and element.tag in METADATA_TEXT_ELEMENTS:
            if not re.fullmatch(r"[0-9]*", (element.text or "").strip()):
                element.text = ""
        if metadata:
            for name in METADATA_ATTRIBUTES:
                if name in element.attrib:
                    element.set(name, "")


def verify(original: ET.Element, cleansed: ET.Element, allowed: str, metadata: bool) -> None:
    """Raise ValueError unless `cleansed` has the structure of `original` and, in the annotations, only `allowed`
    characters among its letters, digits and marks."""
    before_elements, after_elements = list(original.iter()), list(cleansed.iter())
    if len(before_elements) != len(after_elements):
        raise ValueError("the number of elements changed")
    for before, after in zip(before_elements, after_elements):
        if before.tag != after.tag or list(before.attrib) != list(after.attrib):
            raise ValueError(f"the element or the attributes of <{before.tag}> changed")
        for name in before.attrib:
            if before.attrib[name] != after.attrib[name] and not (metadata and name in METADATA_ATTRIBUTES + PARTICIPANT_ATTRIBUTES):
                raise ValueError(f"the attribute {name} of <{before.tag}> changed")
        if before.tail != after.tail:
            raise ValueError("whitespace between elements changed")
        if before.tag == "ANNOTATION_VALUE":
            left = {c for c in after.text or "" if unicodedata.category(c)[0] in WORD_CATEGORIES} - set(allowed)
            if left:
                raise ValueError(f"characters of the original text left in an annotation: {''.join(sorted(left))}")
        elif before.text != after.text and not (metadata and before.tag in METADATA_TEXT_ELEMENTS):
            raise ValueError(f"the text of <{before.tag}> changed")
    if metadata:  # the tiers must still point to the same parents under their new names
        tiers = list(zip(original.iter("TIER"), cleansed.iter("TIER")))
        new_ids = {before.get("TIER_ID"): after.get("TIER_ID") for before, after in tiers}
        if len(set(new_ids.values())) != len(new_ids):
            raise ValueError("two tiers got the same name")
        for before, after in tiers:
            parent = before.get("PARENT_REF")
            if parent is not None and after.get("PARENT_REF") != new_ids.get(parent, parent):
                raise ValueError(f"the parent of tier {before.get('TIER_ID')} changed")


def _parse(path: Path) -> ET.ElementTree:
    return ET.parse(path, ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True)))


def cleanse_file(source: Path, target: Path, transform: Transform, allowed: str, metadata: bool = True) -> int:
    """Write the cleansed copy of `source` to `target`; return the number of annotation values."""
    tree = _parse(source)
    original = _parse(source).getroot()
    cleanse(tree.getroot(), transform, metadata)
    verify(original, tree.getroot(), allowed, metadata)
    target.parent.mkdir(parents=True, exist_ok=True)
    tree.write(target, encoding="utf-8", xml_declaration=True)
    return sum(1 for _ in tree.getroot().iter("ANNOTATION_VALUE"))


def find_files(directory: Path, recursive: bool) -> list[Path]:
    paths = directory.glob("**/*" if recursive else "*")
    return sorted(path for path in paths if path.is_file() and path.suffix.lower() == ".eaf")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("input_dir", type=Path)
    parser.add_argument("output_dir", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--salt", help="replace every word by letters derived from its salted hash (keep the salt secret)")
    mode.add_argument("--empty", action="store_true", help="remove the text completely instead of masking it")
    parser.add_argument("--keep-metadata", action="store_true", help="do not empty names and paths (see the docstring)")
    parser.add_argument("--recursive", action="store_true", help="also cleanse the files in subdirectories")
    arguments = parser.parse_args(argv)
    if arguments.salt is not None and not arguments.salt:
        parser.error("the salt must not be empty")
    source = arguments.input_dir.resolve()
    target = arguments.output_dir.resolve()
    if not source.is_dir():
        parser.error(f"{arguments.input_dir} is not a directory")
    if target == source or source in target.parents or target in source.parents:
        parser.error("OUTPUT_DIR must be a different directory, outside of INPUT_DIR and not above it")
    if arguments.empty:
        transform, allowed = _empty, ""
    elif arguments.salt is not None:
        transform, allowed = hasher(arguments.salt), string.ascii_letters + "0"
    else:
        transform, allowed = mask, "xX0"
    files = find_files(source, arguments.recursive)
    if not files:
        parser.error(f"no .eaf files in {arguments.input_dir}")
    failed = []
    annotations = 0
    for path in files:
        try:
            annotations += cleanse_file(path, target / path.relative_to(source), transform, allowed, not arguments.keep_metadata)
        except (ET.ParseError, ValueError, OSError) as error:
            failed.append(path)
            print(f"NOT WRITTEN {path}: {error}", file=sys.stderr)
    print(f"{len(files) - len(failed)} of {len(files)} files cleansed ({annotations} annotations) -> {target}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
