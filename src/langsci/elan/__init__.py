"""Glossed sentences from ELAN annotation files.

    from langsci.elan import ElanFile
    from langsci.igt import to_csv, to_tex

    eaf = ElanFile("text.eaf")
    eaf.populate(major_languages=("en", "es"))
    rows = eaf.examples()                       # a list of langsci.igt.Example
    open("examples.csv", "w", encoding="utf-8").write(to_csv(rows))
    open("examples.tex", "w", encoding="utf-8").write(to_tex(rows, output_type="examples"))

Needs the packages `lxml` and `langdetect` (extra `elan`). Derived from the package eldpy (S. Nordhoff, MIT).
"""

import logging

from langsci.elan.eaf import ElanFile
from langsci.elan.error import ElanError
from langsci.elan.tiers import ADDITIONAL_LANGUAGES, languages_from_text

__all__ = ["ADDITIONAL_LANGUAGES", "ElanError", "ElanFile", "languages_from_text"]

# a library does not print log records of its own: the application decides (the web worker, a script)
logging.getLogger(__name__).addHandler(logging.NullHandler())
