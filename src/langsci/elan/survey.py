"""What does `langsci.elan` find in a directory of ELAN files? For a corpus of unknown quality.

    from langsci.elan.survey import survey, summary, write_csv

    reports = survey("corpus/", major_languages=None)
    print(summary(reports))
    write_csv(reports, "survey.csv")

Every file is read like the web service reads an upload; nothing is written but the CSV. A file that cannot be read is a result (`error`),
not an exception: only a failure of the reader itself (any exception that is not `ElanError`) is reported as `crash`, and that is
a bug. Files with the same content (`sha1`) are counted once in the second column of the summary.
"""

import csv
import hashlib
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from langsci.elan.eaf import ElanFile
from langsci.elan.error import ElanError

KINDS = ("transcription", "translation", "gloss", "comment")

EXAMPLES = "examples found"
EMPTY_GLOSS = "gloss tier found, but it has no text"
NESTED = "no gloss tier recognised, tiers are nested"
FLAT = "no glossing (a transcription and a translation, no deeper tiers)"
UNREADABLE = "not an ELAN file"
CRASH = "crash of the reader"
CATEGORIES = (EXAMPLES, EMPTY_GLOSS, NESTED, FLAT, UNREADABLE, CRASH)


@dataclass
class FileReport:
    name: str
    bytes: int
    sha1: str
    tiers: int = 0
    depth: int = 0  # of the deepest tier below its root tier
    transcription: int = 0  # tiers recognised, by kind
    translation: int = 0
    gloss: int = 0
    comment: int = 0
    examples: int = 0
    with_translation: int = 0
    with_primary_text: int = 0
    morpheme_aligned: int = 0
    seconds: float = 0.0
    error: str = ""
    crash: str = ""
    category: str = field(default="")


def _depth(eaf: ElanFile) -> int:
    parents = {tier.attrib.get("TIER_ID"): tier.attrib.get("PARENT_REF") for tier in eaf.root.findall("TIER")}
    deepest = 0
    for start in parents:
        depth, current, seen = 0, start, set()
        while parents.get(current) and current not in seen:
            seen.add(current)
            current = parents[current]
            depth += 1
        deepest = max(deepest, depth)
    return deepest


def categorize(report: FileReport) -> str:
    if report.crash:
        return CRASH
    if report.error:
        return UNREADABLE
    if report.examples:
        return EXAMPLES
    if report.gloss:
        return EMPTY_GLOSS
    return NESTED if report.depth >= 2 else FLAT


def survey_file(path: str | Path, major_languages: Sequence[str] | None = None) -> FileReport:
    """Read one file and say what was found. `major_languages=None`: no language detection (the default: it is slow, and it
    cannot work on text that was made unreadable on purpose)."""
    path = Path(path)
    data = path.read_bytes()
    report = FileReport(path.name, len(data), hashlib.sha1(data).hexdigest())  # noqa: S324 (a content fingerprint, not security)
    started = time.perf_counter()
    try:
        eaf = ElanFile(path)
        report.tiers = len(eaf.tier_overview())
        report.depth = _depth(eaf)
        eaf.populate(major_languages=major_languages)
        report.transcription = sum(len(tiers) for tiers in eaf.transcriptions.values())
        report.translation = sum(len(tiers) for tiers in eaf.translations.values())
        report.gloss = sum(len(tiers) for tiers in eaf.glossed_sentences.values())
        report.comment = sum(len(tiers) for tiers in eaf.comments.values())
        rows = eaf.examples()
        report.examples = len(rows)
        report.with_translation = sum(1 for row in rows if row.translation != "TRANSLATION NOT RETRIEVED")
        report.with_primary_text = sum(1 for row in rows if row.primary_text != "PRIMARY TEXT NOT RETRIEVED")
        report.morpheme_aligned = sum(1 for row in rows if row.lgr_conformance == "MORPHEME_ALIGNED")
    except ElanError as error:
        report.error = str(error).replace(str(path), "FILE")[:200]
    except Exception as error:  # noqa: BLE001 (this is what the survey is for)
        report.crash = f"{type(error).__name__}: {error}"[:200]
    report.seconds = round(time.perf_counter() - started, 3)
    report.category = categorize(report)
    return report


def survey(directory: str | Path, recursive: bool = False, major_languages: Sequence[str] | None = None) -> list[FileReport]:
    """A report for every `.eaf` file (any case) of the directory, in the order of the names."""
    pattern = "**/*" if recursive else "*"
    paths = sorted(p for p in Path(directory).glob(pattern) if p.is_file() and p.suffix.lower() == ".eaf")
    return [survey_file(path, major_languages) for path in paths]


def summary(reports: Sequence[FileReport]) -> str:
    """The counts of the plan in `history/notes/eaf_investigation_and_plan.md`: by category for all files and for distinct contents."""
    distinct = list({r.sha1: r for r in reports}.values())
    lines = [f"{len(reports)} files, {len(distinct)} distinct contents, {sum(r.bytes for r in reports) / 1e6:.0f} MB", ""]
    lines.append(f"{'':64} {'files':>6} {'%':>6} {'distinct':>9} {'%':>6}")
    all_counts, distinct_counts = Counter(r.category for r in reports), Counter(r.category for r in distinct)
    for category in CATEGORIES:
        if all_counts[category] or category in (EXAMPLES, FLAT, NESTED):
            lines.append(
                f"{category:64} {all_counts[category]:6} {100 * all_counts[category] / max(len(reports), 1):6.1f} "
                f"{distinct_counts[category]:9} {100 * distinct_counts[category] / max(len(distinct), 1):6.1f}"
            )
    found = [r for r in reports if r.examples]
    if found:
        total = sum(r.examples for r in found)
        lines += [
            "",
            f"files with examples: {len(found)}, examples: {total}, "
            f"morpheme-aligned {100 * sum(r.morpheme_aligned for r in found) / total:.1f} %, "
            f"with a translation {100 * sum(r.with_translation for r in found) / total:.1f} %, "
            f"with the primary text {100 * sum(r.with_primary_text for r in found) / total:.1f} %",
        ]
    lines.append("tiers recognised (files with at least one): " + ", ".join(f"{k} {sum(1 for r in reports if getattr(r, k))}" for k in KINDS))
    seconds = sorted(r.seconds for r in reports)
    if seconds:
        lines.append(f"time per file: median {seconds[len(seconds) // 2]:.3f} s, slowest {seconds[-1]:.2f} s")
    return "\n".join(lines)


def write_csv(reports: Sequence[FileReport], path: str | Path) -> None:
    """One row per file with all the fields of `FileReport`."""
    names = [f.name for f in fields(FileReport)]
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=names)
        writer.writeheader()
        writer.writerows(asdict(r) for r in reports)
