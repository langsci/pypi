"""Glossed sentences from ELAN files: what the web service does at /eaf2cldf, on the command line.

usage: eaf2cldf FILE.eaf [FILE.eaf ...] [--out DIR] [--languages en,es | any] [--gloss-tier TIER_ID] [--unglossed]
                [--latex examples|lines|columns|pages|translation] [--no-primary-text] [--standalone] [--title TITLE]

For every file `<name>.csv` (the CLDF table `examples.csv`) and `<name>.tex` (for the langsci-gb4e package) are written to DIR (default:
the current directory). `--languages` are the languages of the translations (ISO 639-1; `additional`: English, Portuguese, Russian,
Indonesian, Chinese and Arabic; `any`: no language detection, the linguistic type of a tier alone decides). Sentences without a gloss are left out unless `--unglossed` is given: then they are rows with empty analyzed
words and glosses. A file that cannot be read is reported and the others are converted; the exit status is then 1.
"""

import argparse
import sys
from pathlib import Path

from langsci.cli._examples import add_output_arguments, run
from langsci.elan import ElanError, ElanFile, languages_from_text
from langsci.igt import Example


def _types(text: str) -> list[str] | None:
    names = [name.strip() for name in text.split(",") if name.strip()]
    return names or None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Glossed sentences from ELAN files as a CLDF table and as LaTeX")
    parser.add_argument("files", nargs="+", metavar="FILE.eaf")
    parser.add_argument("--languages", default="en", help="languages of the translations: ISO 639-1 codes separated by commas, or additional (en, pt, ru, id, zh, ar), or any (no detection) (default: en)")
    parser.add_argument("--gloss-tier", default=None, metavar="TIER_ID", help="the gloss tier to use (default: the one with the most varied glosses)")
    parser.add_argument("--unglossed", action="store_true", help="also the sentences without a gloss, with empty analyzed words and glosses")
    for kind in ("transcription", "translation", "gloss", "comment"):
        parser.add_argument(f"--{kind}-types", default="", metavar="TYPES", help=f"linguistic types of the {kind} tiers, separated by commas (default: the known ones)")
    add_output_arguments(parser)
    arguments = parser.parse_args(argv)
    languages = languages_from_text(arguments.languages)

    def read(path: Path) -> list[Example]:
        eaf = ElanFile(path)
        eaf.populate(
            transcription_types=_types(arguments.transcription_types),
            translation_types=_types(arguments.translation_types),
            gloss_types=_types(arguments.gloss_types),
            comment_types=_types(arguments.comment_types),
            major_languages=languages,
        )
        return eaf.examples(arguments.gloss_tier, include_unglossed=arguments.unglossed)

    return run(arguments, arguments.files, read, (ElanError,))


if __name__ == "__main__":
    sys.exit(main())
