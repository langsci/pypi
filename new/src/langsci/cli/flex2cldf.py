"""Glossed phrases from FLEx text exports: what the web service does at /flex2cldf, on the command line.

usage: flex2cldf FILE.flextext [FILE.flextext ...] [--out DIR] [--object-language nv] [--gloss-language en]
                 [--latex examples|lines|columns|pages|translation] [--no-primary-text] [--standalone] [--title TITLE]

For every file `<name>.csv` (the CLDF table `examples.csv`) and `<name>.tex` (for the langsci-gb4e package) are written to DIR (default:
the current directory). The languages (the `lang` of the FLEx items) are found in the file if they are not given. A file that cannot
be read is reported and the others are converted; the exit status is then 1.
"""

import argparse
import sys
from pathlib import Path

from langsci.cli._examples import add_output_arguments, run
from langsci.flex import FlexError, read_examples
from langsci.igt import Example


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Glossed phrases from FLEx text exports as a CLDF table and as LaTeX")
    parser.add_argument("files", nargs="+", metavar="FILE.flextext")
    parser.add_argument("--object-language", default=None, help="the code FLEx uses for the language of the words (default: found in the file)")
    parser.add_argument("--gloss-language", default=None, help="the code FLEx uses for the language of the glosses (default: found in the file)")
    add_output_arguments(parser)
    arguments = parser.parse_args(argv)

    def read(path: Path) -> list[Example]:
        return read_examples(path, arguments.object_language, arguments.gloss_language)

    return run(arguments, arguments.files, read, (FlexError,))


if __name__ == "__main__":
    sys.exit(main())
