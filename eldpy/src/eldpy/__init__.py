"""Glossed examples from ELAN (`.eaf`) and FLEx (`.flextext`) files.

    from eldpy import ElanFile, to_csv, to_tex

    eaf = ElanFile("text.eaf")
    eaf.populate(major_languages=("en",))
    rows = eaf.examples()                    # a list of Example, the columns of the CLDF table examples.csv
    open("examples.csv", "w", encoding="utf-8").write(to_csv(rows))
    open("examples.tex", "w", encoding="utf-8").write(to_tex(rows, output_type="examples"))

    from eldpy import read_examples          # FLEx text export
    rows = read_examples("texts.flextext")

The code is the one of the press package `langsci` (`langsci.elan`, `langsci.flex`, `langsci.igt`); this package is
the name under which it is published for people who know eldpy. The commands `eaf2cldf` and `flex2cldf` come with `langsci`.
"""

from langsci.elan import ADDITIONAL_LANGUAGES, ElanError, ElanFile, languages_from_text
from langsci.flex import FlexError, analyze_word, read_examples, surface_text
from langsci.igt import OUTPUT_TYPES, Example, lgr_conformance, to_csv, to_tex

__all__ = [
    "ADDITIONAL_LANGUAGES",
    "OUTPUT_TYPES",
    "ElanError",
    "ElanFile",
    "Example",
    "FlexError",
    "analyze_word",
    "languages_from_text",
    "lgr_conformance",
    "read_examples",
    "surface_text",
    "to_csv",
    "to_tex",
]
