"""Convert a docx/doc/odt file to tex.

usage: doc2tex [--converter {w2l,pandoc}] [--key KEY] filename.odt

Writes temporig.tex (raw conversion), temp.tex (postprocessed) and chapter.tex
(wrapped in a chapter skeleton) to the current directory; with the pandoc converter also the pictures
in figures/. The converter is pandoc unless given (--converter w2l: Writer2LaTeX, odt only, Java). KEY is the author key of labels and picture
names (pandoc; derived from the document if not given). Styles that the converter does not know and similar
notes are printed to standard error.

Characters outside the BMP, which w2l writes as pairs of surrogate halves, are restored. A lone
surrogate half cannot be stored as UTF-8; it is replaced by UNICODESURROGATE plus its hex code
(e.g. UNICODESURROGATED83D) in temp.tex and chapter.tex, to be fixed by hand.
"""

import argparse
import codecs
import os
import subprocess
import sys

from langsci.conversion.convertertools import CONVERTERS, convert
from langsci.conversion.pandoc import ProgramMissing


def main() -> None:
    parser = argparse.ArgumentParser(prog="doc2tex", description="Convert a docx, doc or odt file to tex.")
    parser.add_argument("filename")
    parser.add_argument("--converter", choices=sorted(CONVERTERS), default="pandoc", help="the program that reads the file (default: %(default)s)")
    parser.add_argument("--key", help="author key of labels and picture names (pandoc converter; default: derived from the document)")
    arguments = parser.parse_args()
    currentworkingdirectory = os.getcwd()
    try:
        doc = convert(arguments.filename, tmpdir=currentworkingdirectory, wd=currentworkingdirectory, converter=arguments.converter, key=arguments.key)
    except ProgramMissing as error:
        sys.exit(f"doc2tex: cannot convert {arguments.filename}: {error}")
    except (RuntimeError, ValueError, subprocess.TimeoutExpired) as error:  # a damaged or password-protected file: not supported, by choice
        sys.exit(f"doc2tex: cannot convert {arguments.filename}: {error}\n(damaged and password-protected files are not supported)")
    for line in doc.report:
        print(line, file=sys.stderr)

    out1 = codecs.open("temporig.tex", "w", "utf-8")
    out1.write(doc.text)
    out1.close()

    out2 = codecs.open("temp.tex", "w", "utf-8")
    out2.write(doc.modtext)
    out2.close()

    out3 = codecs.open("chapter.tex", "w", "utf-8")
    out3.write(doc.papertext)
    out3.close()
