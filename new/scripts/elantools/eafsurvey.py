"""Survey a directory of ELAN files: what do the tools find in them? Prints the counts, optionally writes one CSV row per file.

    python eafsurvey.py DIR [--recursive] [--languages en,es | any] [--csv survey.csv]

By default the language of the translations is not detected (`--languages any`): the linguistic type of a tier decides. Logic: `langsci.elan.survey`.
"""

import argparse
import sys

from langsci.elan.survey import CRASH, summary, survey, write_csv


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("directory")
    parser.add_argument("--recursive", action="store_true", help="also the subdirectories")
    parser.add_argument("--languages", default="any", help="ISO 639-1 codes of the translation languages, or any (no detection; default)")
    parser.add_argument("--csv", help="write one row per file to this file")
    arguments = parser.parse_args(argv)
    languages = None if arguments.languages == "any" else [code.strip() for code in arguments.languages.split(",") if code.strip()]
    reports = survey(arguments.directory, arguments.recursive, languages)
    if not reports:
        parser.error(f"no .eaf files in {arguments.directory}")
    print(summary(reports))
    if arguments.csv:
        write_csv(reports, arguments.csv)
    crashed = [r for r in reports if r.category == CRASH]
    for report in crashed[:10]:
        print(f"CRASH {report.name}: {report.crash}", file=sys.stderr)
    return 1 if crashed else 0


if __name__ == "__main__":
    sys.exit(main())
