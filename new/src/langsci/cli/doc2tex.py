"""Convert a docx/doc/odt file to tex.

usage: doc2tex filename.odt

Writes temporig.tex (raw conversion), temp.tex (postprocessed) and chapter.tex
(wrapped in a chapter skeleton) to the current directory.
"""

import codecs
import os
import sys

from langsci.conversion.convertertools import convert


def main() -> None:
    filename = sys.argv[1]
    currentworkingdirectory = os.getcwd()
    doc = convert(filename, tmpdir=currentworkingdirectory, wd=currentworkingdirectory)

    out1 = codecs.open("temporig.tex", "w", "utf-8")
    out1.write(doc.text)
    out1.close()

    out2 = codecs.open("temp.tex", "w", "utf-8")

    try:
        out2.write(doc.modtext)
        out2.close()
    except UnicodeEncodeError as e:
        print(f"Unicode problem in position {e.start}: {repr(doc.modtext[e.start-30:e.start+30])}")
        print("Please fix this in the input file")
        sys.exit()

    out3 = codecs.open("chapter.tex", "w", "utf-8")
    out3.write(doc.papertext)
    out3.close()
