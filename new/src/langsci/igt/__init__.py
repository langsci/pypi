"""Interlinear glossed text: the rows that annotation tools yield and what is made of them.

    from langsci.igt import Example, to_csv, to_tex

An `Example` is one glossed sentence (the columns of the CLDF table `examples.csv`). `to_csv` writes them as CSV, `to_tex` as
LaTeX for the `langsci-gb4e` package. The rows come from `langsci.elan` (ELAN files) and `langsci.flex` (FLEx text exports).
Nothing here needs a package that is not in the standard library.
"""

from langsci.igt.examples import Example, lgr_conformance, to_csv
from langsci.igt.gb4e import OUTPUT_TYPES, to_tex

__all__ = ["OUTPUT_TYPES", "Example", "lgr_conformance", "to_csv", "to_tex"]
