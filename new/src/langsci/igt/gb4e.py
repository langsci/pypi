"""The examples of an ELAN file as LaTeX for the `langsci-gb4e` package."""

import re
from collections.abc import Sequence

from langsci.igt.examples import Example

OUTPUT_TYPES = ("examples", "lines", "columns", "pages", "translation")

# characters per table or page before a new one is started
CHARACTERS_PER_COLUMNS_TABLE = 1700
CHARACTERS_PER_PAGE = 3500

# what the body of the output type `lines` needs besides the package: the standalone document defines it, and so does a project that
# takes the body as a chapter (langsci_web.worker)
VERNTRANS = r"\newcommand{\verntrans}[2]{\parbox[t]{.45\textwidth}{#1}\qquad\parbox[t]{.45\textwidth}{#2}\medskip\par}"

PREAMBLE = r"""\documentclass{scrartcl}
\usepackage{libertine}
\usepackage{langsci-gb4e}
\examplesitalics
\renewcommand{\exfont}{\itshape}
""" + VERNTRANS + r"""
%s
\begin{document}
%s
"""

END_DOCUMENT = "\\end{document}"

_TABLE_HEAD = "\\begin{tabular}{p{.45\\textwidth}@{\\qquad\\qquad}p{.45\\textwidth}}\n"


_ESCAPES = {
    "\\": "{\\textbackslash}",
    "_": "\\_",
    "&": "\\&",
    "#": "\\#",
    "$": "\\$",
    "%": "\\%",
    "{": "\\{",
    "}": "\\}",
    "^": "\\^{}",
    "~": "{\\textasciitilde}",
    "`": "{\\textasciigrave}",
}
_SPECIAL = re.compile("[" + re.escape("".join(_ESCAPES)) + "]")


def _relax_empty_cells(text: str) -> str:
    """An empty word between two tabs gets `{\\relax}`, or gb4e would skip it when aligning."""
    return text.replace("\t\t", "\t{\\relax}\t")


def escape_latex(text: str, no_spaces: bool = False) -> str:
    """Escape the characters that LaTeX treats specially (in one pass, so nothing is escaped twice); tabs between
    words stay tabs. With `no_spaces` a space becomes `\\_` (gb4e aligns on spaces, so a gloss word has none)."""
    result = _relax_empty_cells(_SPECIAL.sub(lambda match: _ESCAPES[match.group(0)], text))
    if no_spaces:
        result = result.replace(" ", "\\_")
    return result


def latex_quotation_marks(text: str) -> str:
    """Straight double quotes to LaTeX quotation marks."""
    result = re.sub(r'"(?=\B)', "''", text)
    return re.sub(r'(?<=\B)"', "``", result)


def _vernacular_words(vernacular: str) -> str:
    """The tab-separated words, escaped; a word with a space is put into braces so that gb4e takes it as one."""
    words = [("{%s}" if " " in word else "%s") % escape_latex(word) for word in vernacular.split("\t")]
    return _relax_empty_cells("\t".join(words))


def _small_caps(gloss: str) -> str:
    """Runs of two or more capitals (grammatical glosses) in small capitals."""
    for match in sorted(re.findall("([A-Z][A-Z]+)", gloss), key=len, reverse=True):
        gloss = gloss.replace(match, "\\textsc{%s}" % match.lower())
    return gloss


def _chunked(vernaculars: list[str], translations: list[str], limit: int) -> list[tuple[list[str], list[str]]]:
    """Split the sentences into chunks that stay below `limit` characters in the vernacular and in the translation."""
    chunks: list[tuple[list[str], list[str]]] = []
    vernacular_cell: list[str] = []
    translation_cell: list[str] = []
    vernacular_count = translation_count = 0
    for vernacular, translation in zip(vernaculars, translations):
        vernacular_count += len(vernacular)
        translation_count += len(translation)
        if (vernacular_count > limit or translation_count > limit) and vernacular_cell:
            chunks.append((vernacular_cell, translation_cell))
            vernacular_cell, translation_cell = [], []
            vernacular_count, translation_count = len(vernacular), len(translation)
        vernacular_cell.append(vernacular)
        translation_cell.append(translation)
    chunks.append((vernacular_cell, translation_cell))
    return chunks


def to_tex(
    examples: Sequence[Example],
    title: str = "",
    output_type: str = "examples",
    orthographic_line: bool = True,
    standalone: bool = True,
) -> str:
    """LaTeX source for the examples.

    `output_type`: `examples` (a numbered gb4e example per sentence), `lines` (vernacular and translation side by
    side), `columns` (the same in tables of two columns), `pages` (vernacular and translation on alternating pages),
    `translation` (only the translations). `orthographic_line=False` leaves out the line with the primary text.
    `standalone` adds the preamble and `\\end{document}`.
    """
    if output_type not in OUTPUT_TYPES:
        raise ValueError(f"output_type must be one of {', '.join(OUTPUT_TYPES)}, not {output_type!r}")
    result = PREAMBLE % ("\\title{%s}\\date{}" % escape_latex(title), "\\maketitle") if standalone else ""
    vernaculars: list[str] = []
    translations: list[str] = []
    for example in examples:
        analyzed = bool(example.analyzed_word.strip())
        primary_text = latex_quotation_marks(escape_latex(example.primary_text)) if orthographic_line or not analyzed else "%"
        # a sentence without analysis (no gloss) has only its text: that is its "vernacular" line
        vernacular = _vernacular_words(example.analyzed_word.strip()) if analyzed else latex_quotation_marks(escape_latex(example.primary_text))
        gloss = _small_caps(escape_latex(example.gloss, no_spaces=True))
        if gloss.startswith("\t"):
            gloss = "{\\relax}" + gloss
        comment = latex_quotation_marks(escape_latex(example.comment))
        translation = latex_quotation_marks(escape_latex(example.translation))
        if output_type == "examples":
            footnote = "\\footnote{%s}" % comment if comment else ""
            result += f"\\ea\\label{{ex:{example.id}}}\n{primary_text}\\\\\n"
            if analyzed:
                result += f"\\gll {vernacular}\\\\\n     {gloss}\\\\\n"
            result += f"\\glt `{translation}'{footnote}\n\\z\n\n"
        elif output_type == "lines":
            result += "\\verntrans{%s}{%s}\n" % (vernacular, translation)
        else:
            vernaculars.append(vernacular)
            translations.append(translation)
    if output_type == "columns":
        for vernacular_cell, translation_cell in _chunked(vernaculars, translations, CHARACTERS_PER_COLUMNS_TABLE):
            result += _TABLE_HEAD + "\n".join(vernacular_cell) + "\n&\n" + "\n".join(translation_cell)
            result += "\n\\end{tabular}\\medskip\n\n"
    elif output_type == "pages":
        for vernacular_cell, translation_cell in _chunked(vernaculars, translations, CHARACTERS_PER_PAGE):
            result += "\n".join(vernacular_cell) + "\\newpage\n" + "\n".join(translation_cell) + "\\newpage\n"
    elif output_type == "translation":
        result += "\n".join(translations)
    if standalone:
        result += END_DOCUMENT
    return result
