"""The shared LangSci layer: text-level markup of the converted LaTeX that does not depend on which program made it.

Citations (citep, citet, ...), the skeleton of examples (gb4e), captions and references, table rules, tabularx, the
reference list. Each step takes the text and returns it; `langsci.conversion.convertertools.STEPS` puts them in order
with the repairs of the converter (`langsci.conversion.w2l`). Code moved unchanged from `Document.getModtext`.
"""

# pylint: disable=anomalous-backslash-in-string,consider-using-f-string
import re

from langsci.bib import bibtools
from langsci.conversion.converter_helpers import authorchars as _authorchars
from langsci.conversion.converter_helpers import yearchars as _yearchars
from langsci.latex.texpatterns import not_an_author_lookahead

# "In 1999", "November 2000": a capitalised word before a year that is no author's name is not a citation (`langsci.latex.texpatterns.CAPITALISED_BEFORE_YEAR`).
# An author name starts at the beginning of a word (`ISO 17100` is not the author `SO`) and a year is not the beginning of a longer number (`17100` is not `1710`).
authorchars = r"(?<!\w)" + not_an_author_lookahead() + _authorchars
yearchars = _yearchars + r"(?![0-9])"


def citations_and_examples(modtext):
    """Citations (citep, citet, ...) and the skeleton of an example for a number in parentheses."""
    for old, new in [
        # bib
        (
            fr"\(({authorchars}) +et al\.?  +({yearchars}): *([0-9,-]+)\)",
            r"\\citep[\3]{\1EtAl\2}",
        ),
        (fr"\(({authorchars}) +({yearchars}): *([0-9,-]+)\)", r"\\citep[\3]{\1\2}"),
        (fr"\(({authorchars}) +et al\.? +({yearchars})\)", r"\\citep{\1EtAl\2}"),
        (fr"\(({authorchars}) +({yearchars})\)", r"\\citep{\1\2}"),
        # citet
        (
            fr"({authorchars}) +et al.? +\(({yearchars}): *([0-9,-]+)\)",
            r"\\citet[\3]{\1EtAl\2}",
        ),
        (fr"({authorchars}) +\(({yearchars}): *([0-9,-]+)\)", r"\\citet[\3]{\1\2}"),
        (fr"({authorchars}) +et al.? +\(({yearchars})\)", r"\\citet{\1EtAl\2}"),
        (fr"({authorchars}) +\(({yearchars})\)", r"\\citet{\1\2}"),
        # citegen
        (
            fr"({authorchars}) +et al\.?]['’]s +\(({yearchars})\)",
            r"\\citegen{\1EtAl\2}",
        ),
        (fr"({authorchars})['’]s +\(({yearchars})\)", r"\\citegen{\1\2}"),
        # citeapo
        (
            fr"({authorchars}) +et al\.?]['’] +\(({yearchars})\)",
            r"\\citeapo{\1EtAl\2}",
        ),
        (fr"({authorchars})['’] +\(({yearchars})\)", r"\\citeapo{\1\2}"),
        # catch all citealt
        (f"({authorchars}) +({yearchars})", r"\\citealt{\1\2}"),
        (fr"({authorchars}) et al\.? +({yearchars})", r"\\citealt{\1EtAl\2}"),
        # integrate ampersands
        (r"(%s) \\& \\citet{" % authorchars, r"\\citet{\1"),
        (r"(%s) and \\citet{" % authorchars, r"\\citet{\1"),
        (r"(%s) \\& \\citealt{" % authorchars, r"\\citealt{\1"),
        (r"(%s) and \\citealt{" % authorchars, r"\\citealt{\1"),
        # Smith (2000, 2001)
        (
            rf"({authorchars})\(({yearchars}), *({yearchars})\)",
            r"\\citet{\1\2,\1\3}",
        ),
        # Smith 2000, 2001
        (
            r"\\citealt{(%s),(%s)}[,;] (%s)" % (authorchars, yearchars, yearchars),
            r"\\citealt{\1\2,\1\3}",
        ),
        # condense chains of citations
        (r"(\\citealt{%s)\}[,;] \\citealt{" % authorchars, "\1,"),
        (r"(\\citet{%s)\}[,;] \\citealt{" % authorchars, "\1,"),
        # examples
        ("\n\\(\\)", r"\n\\ea \n \\gll \\\\\n   \\\\\n \\glt\n\\z\n\n"),
        # (n) at the start of a line: an example number of up to three digits (a year in parentheses, "(1999) showed", is not one)
        (
            "\n\\(([0-9]{1,3})\\)",
            r"""\n\\ea%\1
    \\label{ex:key:\1}
    \\gll \\\\
         \\\\
    \\glt
    \\z

        """,
        ),
        (
            r"\\label\{(bkm:Ref[0-9]+)\}\(\)",
            r"""\n\\ea%\1
    \\label{\1}
    \\gll \\\\
         \\\\
    \\glt
    \\z

        """,
        ),
    ]:
        modtext = re.sub(old, new, modtext)
    return modtext


def subexamples(modtext):
    """Sub-examples a., b., ... commented out."""
    # subexamples
    for old, new in [
        ("\n *a. ", "\n% \\ea\n%\\gll \n%    \n%\\glt \n"),
        ("\n *b. ", "%\\ex\n%\\gll \\\\\n%    \\\\\n%\\glt \n%\\z\n"),
        ("\n *c. ", "%\\ex\n%\\gll \\\\\n%    \\\\\n%\\glt \n%\\z\n"),
        ("\n *d. ", "%\\ex\n%\\gll \\\\\n%    \\\\\n%\\glt \n%\\z\n"),
    ]:
        modtext = modtext.replace(old, new)
    return modtext


def captions_and_references(modtext):
    """Table and figure captions, Table N, Figure N, Section N, (n)."""
    for old, new in [
        (
            "\n\\\\textit{Table ([0-9]+)[\\.:] *(.*?)}\n",
            r"%%please move \\begin{table} just above \\\\begin{tabular . \n\\begin{table}\n\\caption{\2}\n\\label{tab:key:\1}\n\\end{table}",
        ),
        (
            "\nTable ([0-9]+)[\\.:] *(.*?) *\n",
            r"%%please move \\begin{table} just above \\begin{tabular\n\\begin{table}\n\
\\caption{\2}\n\\label{tab:key:\1}\n\\end{table}",
        ),
        # do not add } after tabular
        (r"Table[ ~\u00a0]([0-9]+)", "\\\\tabref{tab:key:\\1}"),
        (
            "\nFigure ([0-9]+)[\\.:] *(.*?)\n",
            r"\\begin{figure}\n\\caption{\2}\n\\label{fig:key:\1}\n\\end{figure}",
        ),
        (r"Figure[ ~\u00a0]([0-9]+)", "\\\\figref{fig:key:\\1}"),
        (r"Section[ ~\u00a0]([0-9\.]*[0-9])", "\\\\sectref{sec:key:\\1}"),   # pandoc writes a non-breaking space as ~
        (r"§[ ~\u00a0]*([0-9\.]*[0-9])", "\\\\sectref{sec:key:\\1}"),
        (r" \(([0-9][0-9]?[0-9]?[a-h]?)\)", " \\\\REF{ex:key:\\1}"),
    ]:
        modtext = re.sub(old, new, modtext)
    return modtext


def table_rules(modtext):
    """`\lsptoprule` and `\lspbottomrule` around a tabular."""
    for old, new in [
        (
            "(begin\\{tabular\\}[^\n]*)",
            r"""\1\n
\\lsptoprule""",
        ),
        (
            r"\\end{tabular}\n*",
            r"""\\lspbottomrule
\\end{tabular}\n""",
        ),
    ]:
        modtext = re.sub(old, new, modtext)
    return modtext


def tabularx(modtext):
    """tabular -> tabularx{\textwidth}."""
    modtext = modtext.replace("begin{tabular}", "begin{tabularx}{\\textwidth}")
    modtext = modtext.replace("end{tabular}", "end{tabularx}")
    return modtext


def blank_line_hygiene_1(modtext):
    """Blank lines before \z, collapsed blank lines."""
    modtext = re.sub(r"""\n+\\z""", r"\n\\z", modtext)
    modtext = re.sub("""\n\n+""", r"\n\n", modtext)
    return modtext


def no_italics_in_gloss_lines(modtext):
    """No \textit in \gll lines (gb4e)."""
    # remove all textits from sourcelines
    i = 1
    while i != 0:
        modtext, i = re.subn(r"(\\gll.*)\\textit", r"\1", modtext)
    return modtext


def bold_and_small_caps_per_word(modtext):
    """\textbf and \textsc around single words (gb4e alignment)."""
    # bold and smallcaps are used in example environments, so we want them to
    # enclose only minimal words
    for s in ("textbf", "textsc"):
        i = 1
        while i != 0:
            modtext, i = re.subn(
                r"\\%s\{([^\}]+) " % s, r"\\%s{\1} \\%s{" % (s, s), modtext
            )
    return modtext


def blank_line_hygiene_2(modtext):
    """Blank lines around \item, \end, \gll, \lsptoprule, \ea."""
    for old, new in [
        ("\n\n\\item", "\n\\item"),
        ("\n\n\\end", "\n\\end"),
        ("\n\n\\gll", "\n\\gll"),
        ("\n\n\\lsptoprule", "\n\\lsptoprule"),
        ("\n\n\n\\ea", "\n\n\\ea"),
    ]:
        modtext = modtext.replace(old, new)
    return modtext


def example_hints_and_references_heading(modtext):
    """The hint at \z, an empty line after a table start, the References heading."""
    for old, new in [
        (
            r"\z",
            r"\z % you might need an extra \z if this is the last of several subexamples",
        ),
        ("XX}", "XX}\n"),  # extra line after table start
        (r"\textbf{References}", "References"),
        (r"\section{References}", "References"),
        (r"\chapter{References}", "References"),
    ]:
        modtext = modtext.replace(old, new)
    return modtext


_REFERENCE_WORDS = (
    "references|reference list|references cited|bibliography|works cited|literature cited|literature|"
    "referencias|bibliograf[ií]a|refer[eê]ncias|r[eé]f[eé]rences|bibliographie|literatur|literaturverzeichnis"
)
# A line that is only the heading of the reference list, in the forms the converters give it (all optional parts are in the order in which they occur):
# a numbered heading that became a list item (`\begin{enumerate}\item References\end{enumerate}`), a section command, `\textbf{}`, a number, a colon or full stop; or the
# heading glued to the first entry (`ReferencesAhonen, A. K.`: a capital follows at once), as an EndNote list gives it in docx.
_REFERENCE_HEADING = re.compile(
    r"(?mi)^[ \t]*(?:\\begin\{enumerate\}\s*)?(?:\\item[ \t]+)?"
    r"(?:\\phantomsection\s*)?(?:\\label\{[^}]*\}\s*)?(?:\{\}\s*)?"
    r"(?:\\(?:(?:sub)*section|paragraph|chapter)\*?\{)?(?:\\text(?:bf|it|sc)\{)*"
    r"(?:[0-9.]+[ \t]+)?"
    r"(?:" + _REFERENCE_WORDS + r")"
    r"[ \t]*[:.]?\}*(?:\\label\{[^}]*\})?[ \t]*(?:\s*\\end\{enumerate\})?"
    r"(?:[ \t]*$|(?-i:(?=[A-ZÀ-ÖØ-Þ])))"
)
_EMPTY_HEADING = re.compile(r"\\(?:sub)*section\*?\{\}\s*$")
LATEST_REFERENCE_START = 0.6  # the list is in the last 40% of the text
_QUOTE_OPENER = re.compile(r"\\begin\{quote\}\s*$")
_QUOTE_LINE = re.compile(r"\s*\\(?:begin|end)\{quote\}\s*")


def _without_quote_lines(lines):
    """Word indents reference lists: pandoc reads that as block quotes, and the heading is inside one. The lines `\\begin{quote}` and `\\end{quote}` are no part of a reference."""
    return [line for line in lines if not _QUOTE_LINE.fullmatch(line)]


def reference_list(modtext):
    """The reference list after the heading References as bibtex entries in a verbatim block.

    A line `References` splits the text as before (once). Otherwise the heading is looked for liberally (`_REFERENCE_HEADING`: section commands, list items, other
    languages, glued to the first entry) and the last one in the last 40% of the text is taken: a heading further up is an ordinary section or an appendix."""
    bibliography = ""
    a = re.compile("\n\\s*References\\s*\n").split(modtext)
    if len(a) == 2:
        modtext = _QUOTE_OPENER.sub("", a[0])
        refs = _without_quote_lines(a[1].split("\n"))
        bibliography = "\n".join([bibtools.Record(r).bibstring for r in refs])
    else:
        headings = [m for m in _REFERENCE_HEADING.finditer(modtext) if m.start() >= LATEST_REFERENCE_START * len(modtext)]
        if headings:
            heading = headings[-1]
            refs = _without_quote_lines(modtext[heading.end():].split("\n"))
            modtext = _EMPTY_HEADING.sub("", _QUOTE_OPENER.sub("", modtext[: heading.start()]))
            bibliography = "\n".join([bibtools.Record(r).bibstring for r in refs])

    return (
        modtext
        + "\n\\begin{verbatim}%%move bib entries to  localbibliography.bib\n"
        + bibliography
        + "\\end{verbatim}"
    )
