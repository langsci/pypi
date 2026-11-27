"""The w2l backend: runs Writer2LaTeX and repairs what it writes.

`run` makes the raw conversion; the functions below are the repairs of w2l's output (macros, wrappers, environments named
after styles, list and table definitions). They disappear with w2l; a test per repair says that it stays away from the
output of a backend that does not need it. Code moved unchanged from `convertertools`.
"""

# pylint: disable=anomalous-backslash-in-string,consider-using-f-string
import re
import subprocess
from pathlib import Path

from langsci.conversion.converter import RawConversion
from langsci.conversion.converter_helpers import bogus_styles, explicitreplacements, yanks
from langsci.latex.accents import latex_to_unicode

SURROGATE_MARKER = "UNICODESURROGATE"

# w2l writes characters it cannot represent as [XXX?] or [XXXX?] (hex code point or UTF-16 unit).
# A character outside the BMP is written as two such units, a high (D800-DBFF) followed by
# a low (DC00-DFFF) surrogate.
_W2L_ESCAPE = re.compile(
    r"\[(?P<high>[Dd][89ABab][0-9A-Fa-f]{2})\?\]\[(?P<low>[Dd][C-Fc-f][0-9A-Fa-f]{2})\?\]"
    r"|\[(?P<code>[0-9A-Fa-f]{3,4})\?\]"
)


def _unescape_w2l(m: re.Match) -> str:
    if m.group("high"):
        high, low = int(m.group("high"), 16), int(m.group("low"), 16)
        return chr(0x10000 + ((high - 0xD800) << 10) + (low - 0xDC00))
    code = m.group("code")
    if len(code) == 4 and code[0] in "EeFf":
        return m.group(0)  # private use area is left alone on purpose
    if 0xD800 <= int(code, 16) <= 0xDFFF:
        # a lone surrogate cannot be encoded; mark it with its code so it can be found and fixed
        return SURROGATE_MARKER + code.upper()
    return chr(int(code, 16))


def unescape_w2l_unicode(text: str) -> str:
    """Replace w2l's [XXXX?] escapes by the characters they stand for.

    A high and a low surrogate in a row become the one character outside the BMP they encode.
    A lone surrogate half is replaced by SURROGATE_MARKER followed by its code,
    e.g. UNICODESURROGATED83D.
    """
    return _W2L_ESCAPE.sub(_unescape_w2l, text)


def run(fn, wd, tmpdir=False):
    """Convert a file in docx, doc or odt format to raw tex (see `RawConversion`)

    The working directory of the calling process is not changed. soffice (docx, doc) runs in tmpdir,
    which defaults to the directory of fn, and writes the odt there; w2l runs in wd. The tex file is
    written next to the odt.
    """
    source = Path(fn)
    if tmpdir is False:
        tmpdir = source.parent.absolute()
    if source.suffix in (".docx", ".doc"):
        subprocess.run(
            ["soffice", "--convert-to", "odt", "--outdir", str(tmpdir), str(source)],
            cwd=tmpdir,
            check=False,
        )
        odtfn = Path(tmpdir) / (source.stem + ".odt")
    elif source.suffix == ".odt":
        odtfn = Path(wd) / source
    else:
        raise ValueError
    texfn = odtfn.with_suffix(".tex")
    w2loptions = (
        "-clean",
        "-wrap_lines_after=0",
        "-multilingual=false",
        # floats
        "-simple_table_limit=10",
        "-use_supertabular=false",
        "-float_tables=false",
        "-float_figures=false",
        "-use_caption=true",
        r"-image_options=width=\textwidth",
        # "use_colortbl=true",
        # "original_image_size=true",
        # input
        "-inputencoding=utf8",
        "-use_tipa=false",
        "-use_bibtex=true",
        "-ignore_empty_paragraphs=true",
        "-ignore_double_spaces=false",
        # formatting
        "-formatting=convert_most",
        "-use_color=false",
        "-page_formatting=ignore_all",
        "-use_hyperref=true",
        # "-no_preamble=true"
    )
    subprocess.run(["w2l", *w2loptions, str(odtfn), str(texfn)], cwd=wd, check=False)
    with open(texfn, encoding="utf-8") as w2l:
        w2lcontent = w2l.read()
    ipacharcodes = "251 25B 26A 254 28A? 259 268 289".split()
    ipaset = [r"\[%s\?\]" % char for char in ipacharcodes]
    IPACHARS = re.compile(f"({'|'.join(ipaset)})")
    found_ipa_chars = sorted(set(IPACHARS.findall(w2lcontent)))  # sorted: reproducible output
    warning = ""
    if found_ipa_chars:
        warning = f"% ATTENTION: Diacritics on the following phonetic\
 characters might have been lost during conversion: {{{', '.join(map(repr, found_ipa_chars))}}}\n"
    preamble, text = w2lcontent.split(r"\begin{document}")
    text = warning + text.split(r"\end{document}")[0]
    preamble = preamble.split("\n")
    newcommands = "\n".join(
        [
            l
            for l in preamble
            if l.startswith("\\newcommand")
            and "@" not in l
            and "writerlist" not in l
            and "labellistLi" not in l
            and "textsubscript" not in l
        ]
    )  # or l.startswith('\\renewcommand')])
    # replace all definitions of new environments by {}{}
    newenvironments = "\n".join(
        [
            "%s}{}{}" % l.split("}")[0]
            for l in preamble
            if l.startswith("\\newenvironment") and "listLi" not in l
        ]
    )  # or l.startswith('\\renewcommand')])
    newpackages = "\n".join(
        [
            l
            for l in preamble
            if l.startswith("\\usepackage")
            and "fontenc" not in l
            and "inputenc" not in l
        ]
    )
    newcounters = "\n".join(
        [l for l in preamble if l.startswith("\\newcounter")]
        + ["\\newcounter{itemize}"]
    )
    return RawConversion(newcommands, newenvironments, newpackages, newcounters, text)


class W2lConverter:
    """Backend: Writer2LaTeX (needs `w2l`, and `soffice` for docx and doc)."""

    name = "w2l"
    layers = ("w2l", "shared")      # which steps of `convertertools.STEPS` its output needs

    def convert(self, fn, wd, tmpdir=False, key=None):
        return run(fn, wd, tmpdir)


# Greek letters as w2l writes them in math mode (`$\beta $`): the inverse of the Greek part of w2l's own table, writer2latex/latex/i18n/symbols.xml (in writer2latex.jar).
# w2l has no command for the capital letters that look like Latin ones (they stay characters), so every capital the input had is a capital here and every small letter a small one.
# Two characters share a command in w2l: `\varphi` is U+03C6 or U+03D5 and `\varsigma` U+03C2 or U+03DB; the first is taken.
# Epsilon is the letter shaped like a reversed 3 (U+03B5, maintainer): w2l writes it `\varepsilon`, and `\epsilon` (U+03F5, the lunate form) becomes the same letter.
GREEK_MATH = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε", "zeta": "ζ", "eta": "η", "theta": "θ", "vartheta": "ϑ", "iota": "ι",
    "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ", "pi": "π", "varpi": "ϖ", "rho": "ρ", "varrho": "ϱ", "sigma": "σ", "varsigma": "ς", "tau": "τ",
    "upsilon": "υ", "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π", "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
}
_GREEK_MATH = re.compile(r"\$\s*((?:\\(?:" + "|".join(GREEK_MATH) + r")(?![A-Za-z])\s*)+)\$")  # `$\mu \mu $` is two letters


def replace_w2l_macros(modtext):
    """The accent commands w2l writes (`\\c{l}`, `\\^c`, `\\'{a}`, ...) as characters (`langsci.latex.accents.latex_to_unicode`: Unicode is what the other backend writes
    and what LangSci books use), then the Greek letters in math mode (`GREEK_MATH`), then the other macros of `explicitreplacements`."""
    modtext = re.sub(r"(\\['`^\"~=.])\\([ij])(?=[A-Za-z])", r"{\1\\\2}", modtext)  # w2l writes `form\=\ica` for formīca: not TeX, but a name `\ica` would not be read as `\i` + ca
    modtext = latex_to_unicode(modtext)
    modtext = _GREEK_MATH.sub(lambda m: "".join(GREEK_MATH[name] for name in re.findall(r"\\([A-Za-z]+)", m.group(1))), modtext)
    for old, new in explicitreplacements:
        modtext = modtext.replace(old, new)
    return modtext


def drop_w2l_cruft(modtext):
    """Paragraph and table wrappers (`yanks`), `[XXXX?]` escapes."""
    for y in yanks:
        modtext = modtext.replace(y, "")
    modtext = unescape_w2l_unicode(modtext)
    return modtext


def drop_empty_formatting(modtext):
    """Marked up white space and punctuation."""
    # remove marked up white space and punctuation
    modtext = re.sub("\\text(it|bf|sc)\\{([ \\.,]*)\\}", "\2", modtext)
    return modtext


def lean_table_columns(modtext):
    """Explicit table widths."""
    # remove explicit table widths
    for old, new in [
        (r"m\{-?[0-9.]+(in|cm)\}", "X"),
        (r"X\|", "X"),
        (r"\|X", "X"),
        (r"\\fontsize\{.*?\}\\selectfont", ""),
    ]:
        modtext = re.sub(old, new, modtext)
    return modtext


def simplify_multicolumns(modtext):
    """Stupid multicolumns, centred multicolumns."""
    # remove stupid multicolumns and center multicolumns
    for old, new in [
        ("\\multicolumn{1}{l}{}", ""),
        ("\\multicolumn{1}{l}", ""),
        ("}{X}{", "}{c}{"),
    ]:
        modtext = modtext.replace(old, new)
    return modtext


def style_environments_to_sections(modtext):
    """Environments named after Open Office styles: sections and headings; table cells in one row."""
    # remove stupid Open Office styles
    for old, new in [
        (
            "\\\\begin\\{styleLangSciSectioni\\}\n+(.*?)\n+\\\\end\\{styleLangSciSectioni\\}",
            r"\\section{\1}",
        ),
        (
            "\\\\begin\\{styleLangSciSectionii\\}\n+(.*?)\n+\\\\end\\{styleLangSciSectionii\\}",
            r"\\subsection{\1}",
        ),
        (
            "\\\\begin\\{styleLangSciSectioniii\\}\n+(.*?)\n+\\\\end\\{styleLangSciSectioniii\\}",
            r"\\subsubsection{\1}",
        ),
        (
            "\\\\begin\\{styleLangSciSectioniv\\}\n+(.*?)\n+\\\\end\\{styleLangSciSectioniv\\}",
            r"\\subsubsubsection{\1}",
        ),
        (
            "\\\\begin\\{stylelsSectioni\\}\n+(.*?)\n+\\\\end\\{stylelsSectioni\\}",
            r"\\section{\1}",
        ),
        (
            "\\\\begin\\{stylelsSectionii\\}\n+(.*?)\n+\\\\end\\{stylelsSectionii\\}",
            r"\\subsection{\1}",
        ),
        (
            "\\\\begin\\{stylelsSectioniii\\}\n+(.*?)\n+\\\\end\\{stylelsSectioniii\\}",
            r"\\subsubsection{\1}",
        ),
        (
            "\\\\begin\\{stylelsSectioniv\\}\n+(.*?)\n+\\\\end\\{stylelsSectioniv\\}",
            r"\\subsubsubsection{\1}",
        ),
        (
            r"\\begin\{styleHeadingi}\n+(.*?)\n+\\end\{styleHeadingi\}",
            r"\\chapter{\1}",
        ),
        (
            "\\\\begin\\{styleHeadingii\\}\n+(.*?)\n+\\\\end\\{styleHeadingii\\}",
            r"\\section{\1}",
        ),
        (
            "\\\\begin\\{styleHeadingiii\\}\n+(.*?)\n+\\\\end\\{styleHeadingiii}",
            r"\\subsubsection{\1}",
        ),
        (
            "\\\\begin\\{styleHeadingiv\\}\n+(.*?)\n+\\\\end\\{styleHeadingiv}",
            r"\\subsubsection{\1}",
        ),
        # remove explicit shorttitle for sections
        (
            "\\\\(sub)*section(\\[.*?\\])\\{(\\text[bfmd][bfmd])\\?(.*)\\}",
            "\\\1section{\\4}",
        ),
        # move explict section number to end of line and comment out
        (r"section\{([0-9\.]+ )(.*)", r"section{\2 %\1/"),
        (r"section\[.*?\]", "section"),
        # table cells in one row
        ("[\n ]*&[ \n]*", " & "),
    ]:
        modtext = re.sub(old, new, modtext)
    modtext = modtext.replace(r"\ &", r"\&")
    return modtext


def collapse_row_breaks(modtext):
    """Collapse newlines around row ends."""
    for old, new in [
        # collapse newlines
        ("\n*\\\\\\\\\n*", "\\\\\\\\\n"),
    ]:
        modtext = re.sub(old, new, modtext)
    return modtext


def newline_to_row_break(modtext):
    """`\newline` -> `\\`."""
    for old, new in [
        (r"\newline", r"\\"),
    ]:
        modtext = modtext.replace(old, new)
    return modtext


def drop_frames_and_float_placement(modtext):
    """minipage, figure[h]."""
    for old, new in [
        ("\\\\(begin|end){minipage}.*?\n", ""),
        ("\\\\begin{figure}\\[h\\]", "\\\\begin{figure}"),
    ]:
        modtext = re.sub(old, new, modtext)
    return modtext


def hhline(modtext):
    """hhline: a comment."""
    modtext = modtext.replace("\\hhline", "%\\hhline%%replace by cmidrule")
    return modtext


def drop_setcounter(modtext):
    """w2l counters."""
    modtext = re.sub(r"\\setcounter{[^}]+\}\{0\}", "", modtext)
    return modtext


def word_lists_to_itemize(modtext):
    """w2l list environments of the Word numbering definitions."""
    modtext = re.sub("""listWWNum[ivxlc]+level[ivxlc]+""", "itemize", modtext)
    for old, new in [
        ("\\begin{listLFOiileveli}\n\\item", ""),
        ("\\begin{listLFOiilevelii}\n\\item", ""),
        ("\\begin{listLFOiileveliii}\n\\item", ""),
        ("\\end{listLFOiileveli}", ""),
        ("\\end{listLFOiilevelii}", ""),
        ("\\end{listLFOiileveliii}", ""),
    ]:
        modtext = modtext.replace(old, new)
    modtext = re.sub("""listL[FO]*[ivxlc]+level[ivxlc]+""", "itemize", modtext)

    modtext = modtext.replace(
        "& \\begin{itemize}\n\\item", "& \n%%\\begin{itemize}\\item\n"
    )
    modtext = modtext.replace("\\end{itemize}\\\\\n", "\\\\\n%%\\end{itemize}\n")
    modtext = modtext.replace("& \\end{itemize}", "& %%\\end{itemize}\n")
    return modtext


def merge_formatting_chains(modtext):
    """One run per formatting change."""
    # merge useless chains of formatting
    modtext = re.sub("(\\\\textbf\\{[^}]+)\\}\\\\textbf\\{", "\\1", modtext)
    modtext = re.sub("(\\\\textit\\{[^}]+)\\}\\\\textit\\{", "\\1", modtext)
    modtext = re.sub("(\\\\texttt\\{[^}]+)\\}\\\\texttt\\{", "\\1", modtext)
    modtext = re.sub("(\\\\emph\\{[^}]+)\\}\\\\emph\\{", "\\1", modtext)
    return modtext


def list_footnote_and_spacing_cleanup(modtext):
    """Itemize cleanup, footnotes, spaces at the edges of formatting commands, empty tablehead, duplicated section names."""
    for old, new in [
        ("\\\\item *\n+", r"\\item "),
        (
            r"\\begin{itemize}\n\\item *(\\section{.*?})\n\\end{itemize}",
            r"\1",
        ),
        (
            r"\\begin{itemize}\n\\item \\begin{itemize}\n\\item (\\subsection{.*?})\n\
\\end{itemize}\n\\end{itemize}",
            r"\1",
        ),
        (
            r"\\begin{itemize}\n\\item *(\\section{.*?})\n\n\\begin{itemize}\n\
\\item (\\subsection{.*?})\n\\end{itemize}\n\\end{itemize}",
            r"\1\n\2",
        ),
        ("\\\\footnote\\{ +", "\\\\footnote{"),
        # put spaces on right side of formatting
        # right
        (" +\\}", "} "),
        # left
        ("\\\\text(it|bf|sc|tt|up|rm)\\{ +", " \\\\text\\1{"),
        ("\\\\text(it|bf|sc|tt|up|rm)\\{([!?\\(\\)\\[\\]\\.\\,\\>]*)\\}", "\\2"),
        (r"\\tablefirsthead\{\}\n\n\\tabletail\{\}\n\\tablelasttail\{\}", ""),
        # duplicated section names
        (r"(chapter|section|paragraph)\[.*?\](\{.*\}.*)", r"\1\2"),
    ]:
        modtext = re.sub(old, new, modtext)
    return modtext


def drop_style_environments(modtext):
    """Environments named after bogus styles."""
    modtext = re.sub(f"\\\\(begin|end){('|'.join(bogus_styles))}", "", modtext)
    return modtext


def enumerate_styles(modtext):
    """LangSciEnumerated."""
    for old, new in [
        (
            "\\begin{itemize}\n\\item \\begin{styleLangSciEnumerated}\n",
            "\\begin{enumerate}\n\\item ",
        ),
        ("\\end{styleLangSciEnumerated}\n\\end{itemize}", "\\end{enumerate}"),
        ("\\begin{styleLangSciEnumerated}", ""),
        ("\\end{styleLangSciEnumerated}", ""),
    ]:
        modtext = modtext.replace(old, new)
    return modtext


def empty_sections(modtext):
    """`\section{ ` and `\section{}`."""
    for old, new in [
        (r"\section{ ", r"\section{"),
        (r"\section{}", ""),
    ]:
        modtext = modtext.replace(old, new)
    return modtext


def includegraphics(modtext):
    """The includegraphics of a figure that w2l writes (a file name only): a comment and the figures/ path."""
    for old, new in [
        (
            "\\\\includegraphics\\[.*?width=\\\\textwidth\\]\\{",
            r"%please move the includegraphics inside the {figure} environment\n\
%%\\includegraphics[width=\\textwidth]{figures/",
        ),
    ]:
        modtext = re.sub(old, new, modtext)
    return modtext
