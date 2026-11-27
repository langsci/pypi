"""Reading an ELAN annotation file (`.eaf`): its glossed sentences.

ELAN stores annotations in tiers. A *time-aligned* annotation (`ALIGNABLE_ANNOTATION`) has a start and an end; a
*reference* annotation (`REF_ANNOTATION`) belongs to an annotation of another tier. A typical glossed text has a
transcription tier of time-aligned sentences, a translation and a comment tier that refer to them, a word tier that
refers to the sentences, and a gloss tier that refers to the words. The tiers are recognised by the name of their
*linguistic type* (`tiertypes`), not by their position in the hierarchy.
"""

import logging
from collections import defaultdict
from collections.abc import Iterator, Sequence
from os import PathLike
from typing import NamedTuple

from lxml import etree

from langsci.elan import tiers
from langsci.elan.error import ElanError
from langsci.elan.tiertypes import tier_types
from langsci.igt.examples import Example

log = logging.getLogger(__name__)

# a transcription tier with so few words per annotation holds words, not sentences
WORD_LIKE_WORDS_PER_ANNOTATION = 1.2


class Annotation(NamedTuple):
    """An annotation of a tier: its ID, the annotation it refers to (None if time-aligned), the annotation that
    its text continues (ELAN's `PREVIOUS_ANNOTATION`) and its text."""

    id_: str
    parent_id: str | None
    previous_id: str | None
    text: str | None


def _required(element, name: str) -> str:
    try:
        return element.attrib[name]
    except KeyError as exc:
        raise ElanError(f"<{element.tag}> without the attribute {name}") from exc


def _text(element, missing: str | None = None) -> str | None:
    """The text of the ANNOTATION_VALUE below `element`; `missing` if there is no such element."""
    value = element.find(".//ANNOTATION_VALUE")
    return missing if value is None else value.text


def _annotation(element) -> Annotation:
    alignable = element.find(".//ALIGNABLE_ANNOTATION")
    if alignable is not None:
        return Annotation(_required(alignable, "ANNOTATION_ID"), None, None, _text(element, ""))
    reference = element.find(".//REF_ANNOTATION")
    if reference is None:
        raise ElanError("an <ANNOTATION> without ALIGNABLE_ANNOTATION or REF_ANNOTATION")
    return Annotation(
        _required(reference, "ANNOTATION_ID"),
        _required(reference, "ANNOTATION_REF"),
        reference.attrib.get("PREVIOUS_ANNOTATION"),
        _text(element, ""),
    )


def _words_with_ids(tier) -> list[tuple[str, str]]:
    """`(annotation ID, text)` for every annotation of a tier; reference annotations come first."""
    result = []
    for element in tier.findall(".//REF_ANNOTATION") + tier.findall(".//ALIGNABLE_ANNOTATION"):
        value = element.find(".//ANNOTATION_VALUE")
        text = "" if value is None or value.text is None else value.text.strip()
        result.append((_required(element, "ANNOTATION_ID"), text))
    return result


def _parse(path: str):
    # untrusted uploads: no entities (billion laughs, local files), no network, no huge text nodes
    parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False, load_dtd=False)
    try:
        tree = etree.parse(path, parser)
    except (etree.XMLSyntaxError, OSError) as exc:
        raise ElanError(f"{path} cannot be read as XML: {exc}") from exc
    if tree.getroot().tag != "ANNOTATION_DOCUMENT":
        raise ElanError(f"{path} is not an ELAN file (root element <{tree.getroot().tag}>)")
    return tree.getroot()


def _timeslotted_ancestors(references: dict[str, str], alignable: set[str]) -> dict[str, str]:
    """For every reference annotation, the time-aligned annotation at the top of its chain of parents."""
    result = {}
    for start in references:
        seen = {start}
        current = start
        while True:
            parent = references[current]
            if parent in alignable:
                result[start] = parent
                break
            if parent not in references or parent in seen:
                log.warning("annotation %s has no time-aligned ancestor", start)
                break
            seen.add(parent)
            current = parent
    return result


class ElanFile:
    """The glossed sentences of one ELAN file.

        eaf = ElanFile("text.eaf")
        eaf.populate()
        rows = eaf.examples()

    Raises `ElanError` if the file is not an ELAN document. After `populate()` the attributes hold what was found:

    - `transcriptions`: `{linguistic_type: {tier_id: [(annotation_id, text), ...]}}`;
    - `translations` and `comments`: `{linguistic_type: {tier_id: {annotation_id_of_the_parent: text}}}`;
    - `glossed_sentences`: see `langsci.elan.tiers`.
    """

    def __init__(self, path: str | PathLike):
        self.path = str(path)
        self.root = _parse(self.path)
        self.transcriptions: dict[str, dict[str, list[tuple[str, str]]]] = {}
        self.translations: dict[str, dict[str, dict[str, str]]] = {}
        self.comments: dict[str, dict[str, dict[str, str]]] = {}
        self.glossed_sentences: dict[str, dict[str, list]] = {}
        self.tiers_used: dict[str, list[str]] = {}  # set by examples(): the TIER_IDs the rows come from, by kind
        self._parents = {tier.attrib.get("TIER_ID"): tier.attrib.get("PARENT_REF") for tier in self.root.findall("TIER")}
        self._tier_elements = {tier.attrib.get("TIER_ID"): tier for tier in self.root.findall("TIER")}
        try:
            self._references = {
                _required(element, "ANNOTATION_ID"): _required(element, "ANNOTATION_REF")
                for element in self.root.iter("REF_ANNOTATION")
            }
            alignable = {_required(element, "ANNOTATION_ID") for element in self.root.iter("ALIGNABLE_ANNOTATION")}
        except ElanError as exc:
            raise ElanError(f"{self.path}: {exc}") from exc
        self._ancestors = _timeslotted_ancestors(self._references, alignable)
        self._children: dict[str, list[str]] = defaultdict(list)
        for annotation_id, ancestor in self._ancestors.items():
            self._children[ancestor].append(annotation_id)

    def _tiers(self, candidates: Sequence[str]) -> Iterator[tuple[str, object, str]]:
        """`(linguistic type, tier, tier ID)` for the tiers of the given types, in the order of the types."""
        by_type = defaultdict(list)
        for tier in self.root.findall("TIER"):
            by_type[tier.attrib.get("LINGUISTIC_TYPE_REF")].append(tier)
        for candidate in candidates:
            for tier in by_type.get(candidate, ()):
                try:
                    yield candidate, tier, _required(tier, "TIER_ID")
                except ElanError as exc:
                    raise ElanError(f"{self.path}: {exc}") from exc

    def tier_overview(self) -> list[tuple[str, str]]:
        """`(TIER_ID, linguistic type)` of every tier in the order of the file: what to look at when no tier is recognised."""
        return [
            (tier.attrib.get("TIER_ID", ""), tier.attrib.get("LINGUISTIC_TYPE_REF", "")) for tier in self.root.findall("TIER")
        ]

    def populate(
        self,
        transcription_types: Sequence[str] | None = None,
        translation_types: Sequence[str] | None = None,
        gloss_types: Sequence[str] | None = None,
        comment_types: Sequence[str] | None = None,
        major_languages: Sequence[str] | None = ("en",),
    ) -> None:
        """Find the tiers. The types default to `tiertypes.tier_types(kind)`.

        `major_languages` (ISO 639-1 codes) are the languages of the translations: a translation tier must be in
        one of them, and a transcription tier in one of them is not a transcription of the language described.
        `None` switches the language detection off: the linguistic type alone decides (for text in which no language
        can be detected, such as the test files without their words, and for a fully deterministic result).
        """
        self.populate_transcriptions(transcription_types, major_languages)
        self.populate_translations(translation_types, major_languages)
        self.populate_glosses(gloss_types)
        self.populate_comments(comment_types)

    def populate_transcriptions(
        self, types: Sequence[str] | None = None, major_languages: Sequence[str] | None = ("en",)
    ) -> None:
        found: dict[str, dict[str, list[tuple[str, str]]]] = defaultdict(dict)
        for linguistic_type, tier, tier_id in self._tiers(types or tier_types("transcription")):
            with_ids = _words_with_ids(tier)
            words = [text for _, text in with_ids]
            if not words or tiers.is_id_tier(words):
                continue
            if major_languages is not None and tiers.is_major_language(words, major_languages):
                continue
            found[linguistic_type][tier_id] = with_ids
        if found:
            self.transcriptions = dict(found)

    def populate_translations(
        self, types: Sequence[str] | None = None, major_languages: Sequence[str] | None = ("en",)
    ) -> None:
        found: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)
        for linguistic_type, tier, tier_id in self._tiers(types or tier_types("translation")):
            words = [text for _, text in _words_with_ids(tier)]
            # annotators sometimes put the language described into a translation tier: discard that
            if not words or (major_languages is not None and not tiers.is_major_language(words, major_languages)):
                continue
            if not tiers.has_minimal_translation_length(words, tier_id):
                continue
            found[linguistic_type][tier_id] = self._by_parent(tier, words)
        if found:
            self.translations = dict(found)

    def populate_comments(self, types: Sequence[str] | None = None) -> None:
        found: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)
        for linguistic_type, tier, tier_id in self._tiers(types or tier_types("comment")):
            words = [text for _, text in _words_with_ids(tier)]
            if words:
                found[linguistic_type][tier_id] = self._by_parent(tier, words)
        if found:
            self.comments = dict(found)

    @staticmethod
    def _by_parent(tier, words: list[str]) -> dict[str, str]:
        """The texts of a tier of reference annotations, by the annotation they refer to. (`words` has the
        reference annotations first, in the order of the tier.)"""
        references = [_required(element, "ANNOTATION_REF") for element in tier.findall(".//REF_ANNOTATION")]
        return dict(zip(references, words))

    def populate_glosses(self, types: Sequence[str] | None = None) -> None:
        words = {}
        for element in self.root.iter("REF_ANNOTATION"):
            words[element.attrib["ANNOTATION_ID"]] = _text(element)
        found: dict[str, dict[str, list]] = {}
        for linguistic_type, tier, tier_id in self._tiers(types or tier_types("gloss")):
            annotations = [_annotation(element) for element in tier.findall(".//ANNOTATION")]
            found.setdefault(linguistic_type, {})[tier_id] = tiers.glossed_sentences(annotations, self._ancestors, words)
        self.glossed_sentences = found

    def _tier_depth(self, tier_id: str) -> int:
        depth, seen = 0, set()
        while self._parents.get(tier_id) and tier_id not in seen:
            seen.add(tier_id)
            tier_id = self._parents[tier_id]
            depth += 1
        return depth

    def _sentence_tier(self, translation_id: str | None = None) -> tuple[str | None, list[tuple[str, str]]]:
        """The tier whose annotations are taken as the sentences when sentences without glosses are wanted: **the tier that the
        translation tier hangs under** (the maintainer's rule), if it has text that is not just numbers; otherwise (no
        translation, or the parent is an ID tier) a recognised transcription tier: one that looks like sentences (more than
        1.2 words per annotation on average) before one that looks like words, then the one closest to the root of the tier
        hierarchy, then the one with most text."""
        parent = self._parents.get(translation_id) if translation_id else None
        element = self._tier_elements.get(parent)
        if element is not None:
            with_ids = _words_with_ids(element)
            texts = [text for _, text in with_ids]
            if any(text.strip() for text in texts) and not tiers.is_id_tier(texts):
                return parent, with_ids
        best: tuple[int, int, int] | None = None
        chosen: tuple[str | None, list[tuple[str, str]]] = (None, [])
        for tiers_of_type in self.transcriptions.values():
            for tier_id, with_ids in tiers_of_type.items():
                texts = [text for _, text in with_ids if text.strip()]
                words = sum(len(text.split()) for text in texts) / len(texts) if texts else 0
                key = (words <= WORD_LIKE_WORDS_PER_ANNOTATION, self._tier_depth(tier_id), -sum(len(text) for text in texts))
                if best is None or key < best:
                    best, chosen = key, (tier_id, with_ids)
        return chosen

    def examples(self, gloss_tier: str | None = None, include_unglossed: bool = False) -> list[Example]:
        """The glossed sentences as rows. Call `populate()` first.

        If there are several gloss tiers, `gloss_tier` (a TIER_ID) names the one to take; by default it is the
        one whose glosses vary most (a tier of repeated glosses is a tier of parts of speech or the like). Without a
        gloss tier the result is empty. Afterwards `tiers_used` says which tiers the rows come from.

        With `include_unglossed` the sentences that have no gloss are rows as well, with empty `analyzed_word`, `gloss` and
        `lgr_conformance`: the sentences are the annotations of the transcription tier that is closest to the root of the
        hierarchy (`tiers_used["sentence"]`), in their order; a glossed row stands in for its sentence.
        """
        transcriptions = {
            annotation_id: text
            for tiers_of_type in self.transcriptions.values()
            for with_ids in tiers_of_type.values()
            for annotation_id, text in with_ids
        }
        translation_id, translations = tiers.retain_translation_tier(self.translations)
        comment_id, comments = tiers.retain_comment_tier(self.comments)
        gloss_id, glossed = tiers.retain_gloss_tier(self.glossed_sentences, gloss_tier)
        rows = []
        for sentence in glossed:
            row = tiers.example(sentence, transcriptions, self._children, translations, comments)
            if row is not None:
                rows.append(row)
        sentence_id = None
        if include_unglossed:
            sentence_id, sentence_tier = self._sentence_tier(translation_id)
            glossed_rows: dict[str, Example] = {}
            for row in rows:
                glossed_rows.setdefault(row.id, row)
            merged, used = [], set()
            for annotation_id, text in sentence_tier:
                row = glossed_rows.get(annotation_id)
                if row is not None:
                    used.add(annotation_id)
                else:
                    row = tiers.unglossed_example(annotation_id, text, translations, comments)
                if row is not None:
                    merged.append(row)
            rows = merged + [row for row in rows if row.id not in used]  # glossed rows of another unit than the sentence tier's
        self.tiers_used = {
            "transcription": [tier_id for tiers_of_type in self.transcriptions.values() for tier_id in tiers_of_type],
            "translation": [translation_id] if translation_id else [],
            "gloss": [gloss_id] if gloss_id else [],
            "comment": [comment_id] if comment_id else [],
        }
        if sentence_id:
            self.tiers_used["sentence"] = [sentence_id]
        return rows
