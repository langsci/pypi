"""Convert a docx/doc/odt file to tex.

usage: doc2tex filename.odt

Writes temporig.tex (raw conversion), temp.tex (postprocessed) and chapter.tex
(wrapped in a chapter skeleton) to the current directory.

Characters outside the BMP that w2l writes as surrogate halves cannot be stored as UTF-8; each
such half is replaced by UNICODESURROGATE876534 in temp.tex and chapter.tex, to be fixed by hand.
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

    # lone Unicode surrogates have been replaced by UNICODESURROGATE876534 in doc.modtext
    out2 = codecs.open("temp.tex", "w", "utf-8")
    out2.write(doc.modtext)
    out2.close()

    out3 = codecs.open("chapter.tex", "w", "utf-8")
    out3.write(doc.papertext)
    out3.close()
