"""Glossed phrases from FLEx text exports (`.flextext`), as the rows that `langsci.elan` also produces.

    from langsci.flex import read_examples
    from langsci.igt import to_csv, to_tex

    rows = read_examples("texts.flextext")      # a list of langsci.igt.Example
    open("examples.csv", "w", encoding="utf-8").write(to_csv(rows))

Needs the package `lxml` (extra `flex`).
"""

import logging

from langsci.flex.flextext import FlexError, analyze_word, read_examples, surface_text

__all__ = ["FlexError", "analyze_word", "read_examples", "surface_text"]

logging.getLogger(__name__).addHandler(logging.NullHandler())
