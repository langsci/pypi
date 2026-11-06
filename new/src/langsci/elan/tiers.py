"""Deciding which tiers of an ELAN file are what, and building the rows. Plain data in, plain data out.

The data structures (all produced by `langsci.elan.eaf.ElanFile`):

- a *word list with IDs*: `[(annotation_id, text), ...]` of one tier;
- *translations*: `{linguistic_type: {tier_id: {annotation_id_of_the_parent: text}}}`;
- *glossed sentences*: `{linguistic_type: {tier_id: [{sentence_id: [[word, gloss], ...]}, ...]}}`, where the
  sentence ID is the time-aligned ancestor of the gloss annotations.
"""

import logging
import re
from collections.abc import Mapping, Sequence
from typing import Any

from langdetect import DetectorFactory, detect_langs
from langdetect.lang_detect_exception import LangDetectException

from langsci.igt.examples import Example, lgr_conformance

log = logging.getLogger(__name__)

# a tier counts as being in a language of wider communication above this probability
LANGDETECT_THRESHOLD = 0.95
# a translation tier has at least this many words per annotation on average
MINIMUM_TRANSLATION_WORDS = 1.5

NOT_RETRIEVED_PRIMARY_TEXT = "PRIMARY TEXT NOT RETRIEVED"
NOT_RETRIEVED_TRANSLATION = "TRANSLATION NOT RETRIEVED"

# the translation languages of the option "additional": English, Portuguese, Russian, Indonesian, Chinese (both variants that
# langdetect has) and Arabic
ADDITIONAL_LANGUAGES = ("en", "pt", "ru", "id", "zh-cn", "zh-tw", "ar")

_seeded = False


def languages_from_text(text: str) -> tuple[str, ...] | None:
    """The translation languages named in a command line or form field: ISO 639-1 codes (as `langdetect` has them) separated by
    commas or spaces, `additional` (`ADDITIONAL_LANGUAGES`), or `any` (None: no language detection). Empty: English."""
    codes = [code.strip().lower() for code in text.replace(";", ",").replace(" ", ",").split(",") if code.strip()]
    if codes == ["any"]:
        return None
    if codes == ["additional"]:
        return ADDITIONAL_LANGUAGES
    return tuple(codes) or ("en",)


def is_id_tier(words: Sequence[str]) -> bool:
    """A tier of running numbers or file-name-plus-number IDs. `words` must not be empty.

    At least three digits at the end are required for the first two annotations because some tone languages
    write two-digit tone numbers ("ma24ma52").
    """
    def looks_like_id(word: str) -> bool:
        return bool(re.search("[0-9]{3}$", word) or re.match("[0-9]+", word))

    return len(words) > 1 and looks_like_id(words[0]) and looks_like_id(words[1])


def is_major_language(words: Sequence[str], languages: Sequence[str]) -> bool:
    """Is the text of the tier in one of `languages` (ISO 639-1 codes) with a probability above 95 %?

    `langdetect` is randomised; it is seeded once so that the same file always gives the same answer.
    """
    global _seeded
    if not _seeded:
        DetectorFactory.seed = 0
        _seeded = True
    try:
        top = detect_langs(" ".join(words))[0]
    except LangDetectException:
        return False  # no detectable language: not a language of wider communication
    if top.prob <= LANGDETECT_THRESHOLD:
        log.info("language %s only at %.2f for %r", top.lang, top.prob, " ".join(words)[:100])
        return False
    return top.lang in languages


# scripts that are written without spaces between words: kana, CJK ideographs, Thai
_UNSPACED = re.compile("[\u0e00-\u0e7f\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]")


def word_count(text: str) -> int:
    """The number of words of an annotation: the tokens between spaces, and for Chinese, Japanese and Thai (no spaces) two
    characters count as a word."""
    count = 0
    for token in text.split():
        unspaced = len(_UNSPACED.findall(token))
        count += max(1, unspaced // 2) if unspaced else 1
    return count


def has_minimal_translation_length(words: Sequence[str], tier_id: str) -> bool:
    """Very short annotations are typically not translations but something else (tags, numbers)."""
    average = sum(word_count(word) for word in words) / len(words)
    if average < MINIMUM_TRANSLATION_WORDS:
        log.warning("tier %s has too short annotations (%.2f words on average) to be a translation", tier_id, average)
        return False
    return True


def increment_key(annotation_id: str | None) -> str | None:
    """The ID that follows `annotation_id` ("a12" -> "a13"); None if it has not the form a(n*)<number>."""
    match = re.match("(a)(n*)([0-9]+)", annotation_id or "")
    if not match:
        return None
    return f"{match.group(1)}{match.group(2)}{int(match.group(3)) + 1}"


def retain_translation_tier(
    translations: Mapping[str, Mapping[str, dict[str, str]]],
) -> tuple[str | None, dict[str, str]]:
    """`(tier ID, tier)` of the translation tier with most characters (the last one if there is a tie); `(None, {})` if there is none."""
    best_id: str | None = None
    best: dict[str, str] = {}
    best_count = 0
    for tiers_of_type in translations.values():
        for tier_id, tier in tiers_of_type.items():
            count = sum(len(text) for text in tier.values())
            if count >= best_count:
                best_count = count
                best_id, best = tier_id, tier
                log.info("retaining translation tier %s (%d characters)", tier_id, count)
    return best_id, best


def retain_comment_tier(comments: Mapping[str, Mapping[str, dict[str, str]]]) -> tuple[str | None, dict[str, str]]:
    """`(tier ID, tier)` of the last comment tier of the last linguistic type; `(None, {})` if there is none."""
    for tiers_of_type in reversed(list(comments.values())):
        for tier_id, tier in reversed(list(tiers_of_type.items())):
            return tier_id, tier
    return None, {}


def retain_gloss_tier(
    glossed: Mapping[str, Mapping[str, list[dict[str, list[list[Any]]]]]], tier_name: str | None = None
) -> tuple[str | None, list[dict[str, list[list[Any]]]]]:
    """`(tier ID, sentences)` of the gloss tier called `tier_name`; without a name, of the one with the highest ratio of
    distinct glosses. A tier with no gloss (ratio 0) is never chosen; `(None, [])` if there is none."""
    best_ratio = 0.0
    best_id: str | None = None
    best: list[dict[str, list[list[Any]]]] = []
    for tiers_of_type in glossed.values():
        for tier_id, sentences in tiers_of_type.items():
            if tier_name and tier_id == tier_name:
                return tier_id, sentences
            all_glosses = [pair[1] for sentence in sentences for pairs in sentence.values() for pair in pairs]
            ratio = len(set(all_glosses)) / len(all_glosses) if all_glosses else 0
            if ratio > best_ratio:
                best_ratio = ratio
                best_id, best = tier_id, sentences
    return best_id, best


def glossed_sentences(
    annotations: Sequence[Any], ancestors: Mapping[str, str], words: Mapping[str, str | None]
) -> list[dict[str, list[list[Any]]]]:
    """Group the annotations of a gloss tier by the time-aligned sentence they belong to.

    `annotations` have `id_`, `parent_id` (the word annotation a gloss refers to), `previous_id` and `text`;
    `ancestors` maps an annotation ID to its time-aligned ancestor; `words` maps the ID of a word annotation to its
    text. An annotation with a `previous_id` continues the gloss of the preceding word (ELAN splits long glosses).
    """
    result: list[dict[str, list[list[Any]]]] = []
    current: dict[str, list[list[Any]]] = {}
    current_id = None
    for annotation in annotations:
        sentence_id = ancestors.get(annotation.id_)
        gloss = annotation.text
        if annotation.previous_id is not None:
            try:
                current[sentence_id][-1][1] += gloss
            except TypeError:
                pass
            except KeyError:
                log.warning("gloss continues a word that does not exist (%s)", sentence_id)
            continue
        word = words.get(annotation.parent_id, "")
        if sentence_id != current_id:
            if current_id:
                result.append(current)
            current_id = sentence_id
            current = {sentence_id: [[word, gloss]]}
        else:
            try:
                current[sentence_id].append([word, gloss])
            except KeyError:
                log.warning("gloss without a sentence (%s)", annotation.id_)
    result.append(current)
    return result


def _lookup(table: Mapping[str, str], annotation_id: str) -> str | None:
    """`table[annotation_id]`, else the entry of the next ID: annotators' tools number a sentence and its
    translation one apart."""
    if annotation_id in table:
        return table[annotation_id]
    following = increment_key(annotation_id)
    return table.get(following) if following else None


def _primary_text(
    transcriptions: Mapping[str, str], sentence_id: str, children: Mapping[str, Sequence[str]]
) -> str | None:
    text = _lookup(transcriptions, sentence_id)
    if text is not None:
        return text
    # a tier that depends on the time-aligned annotation may carry the text
    for child in children.get(sentence_id, ()):
        text = transcriptions.get(child)
        if text:
            return text
    return None


def example(
    sentence: Mapping[str, Sequence[Sequence[Any]]],
    transcriptions: Mapping[str, str],
    children: Mapping[str, Sequence[str]],
    translations: Mapping[str, str],
    comments: Mapping[str, str],
) -> Example | None:
    """One row for a glossed sentence, or None if there is nothing in it."""
    if not sentence:
        return None
    sentence_id, pairs = list(sentence.items())[-1]
    if sentence_id is None:
        log.warning("glossed words with no time-aligned sentence were left out")
        return None
    vernaculars: list[str] = []
    glosses: list[str] = []
    for word, gloss in pairs:
        if not (word or "").strip() and not (gloss or "").strip():
            continue  # an empty word with an empty gloss is a gap in the annotation, not a word (eldpy issue 22)
        vernaculars.append("" if word is None else word)
        glosses.append("" if gloss is None else gloss)
    primary = _primary_text(transcriptions, sentence_id, children)
    translation = _lookup(translations, sentence_id)
    row = Example(
        sentence_id,
        NOT_RETRIEVED_PRIMARY_TEXT if primary is None else primary,
        "\t".join(vernaculars),
        "\t".join(glosses),
        NOT_RETRIEVED_TRANSLATION if translation is None else translation,
        comments.get(sentence_id, ""),
        lgr_conformance(vernaculars, glosses),
    )
    if "".join(row[1:4]).strip() == "":
        return None
    return row


def unglossed_example(
    sentence_id: str, text: str | None, translations: Mapping[str, str], comments: Mapping[str, str]
) -> Example | None:
    """One row for a sentence that has no gloss: its text, translation and comment, empty analyzed words and glosses and no
    alignment (`lgr_conformance` is empty). None if the sentence has no text."""
    primary = (text or "").strip()
    if not primary:
        return None
    translation = _lookup(translations, sentence_id)
    return Example(
        sentence_id,
        primary,
        "",
        "",
        NOT_RETRIEVED_TRANSLATION if translation is None else translation,
        comments.get(sentence_id, ""),
        "",
    )
