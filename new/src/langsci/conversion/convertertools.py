"""
Tools for the conversion of docx/odt into tex
"""

import re
import os
import shutil
import subprocess
import uuid
import codecs
from pathlib import Path

from langsci.bib import bibtools

from langsci.conversion.converter_helpers import (
    yanks,
    explicitreplacements,
    authorchars,
    yearchars,
    bogus_styles,
)

WD = "/tmp"
lspskeletond = os.path.join(os.path.dirname(__file__), "skeleton")  # the LangSci LaTeX skeleton of the package, without fonts (formerly /home/doc2tex/skeletonbase)
wwwdir = "/var/www/wlport"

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


# pylint: disable=anomalous-backslash-in-string,consider-using-f-string
def convert(fn, wd=WD, tmpdir=False):
    """
    Convert a file in docx, doc or odt format to tex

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
    return Document(newcommands, newenvironments, newpackages, newcounters, text)


PAPER_PREAMBLE = r"""\documentclass[output=paper]{langscibook}
\author{Authorname\orcid{}\affiliation{}}
\title{Title}
\abstract{Abstract}
\IfFileExists{../localcommands.tex}{
  \addbibresource{../localbibliography.bib}
  \input{../localpackages}
  \input{../localcommands} 
  \input{../localhyphenation} 
  \ifdefined\togglepaper\togglepaper[1]\fi%%chapternumber (the class of 2024/12 has no \togglepaper: the paper is compiled without it)
}{}

\begin{document}
\maketitle 
%\shorttitlerunninghead{}%%use this for an abridged title in the page headers
"""
PAPER_POSTAMBLE = """
\\sloppy\\printbibliography[heading=subbibliography,notkeyword=this]
\\end{document}"""


def paper(text, title="Title", bibliography=True):
    """`text` as a chapter of an edited volume: a document of its own, `\\documentclass[output=paper]{langscibook}`, that finds
    the commands and packages of the project in the directory above (`\\IfFileExists{../localcommands.tex}`). `title` must be
    LaTeX (escaped). `bibliography=False` leaves out `\\printbibliography` (a text without citations needs no biber run)."""
    postamble = PAPER_POSTAMBLE if bibliography else "\n\\end{document}"
    return PAPER_PREAMBLE.replace("\\title{Title}", "\\title{%s}" % title, 1) + text + postamble


def write_project_zip(chapter, skeletondir, outdir, workdir, original="", commands="", packages="", counters="", paper_chapter=False):
    """A zip archive of the skeleton project with `chapter` as `chapters/filename.tex` (what Overleaf opens), moved to `outdir`.

    The skeleton is copied to workdir/skeleton; `commands`, `packages` and `counters` are appended to its `localcommands.tex`,
    `localpackages.tex` and `localcounters.tex`, `original` is kept as `chapters/filenameorig.tex` (where there is one).
    `paper_chapter`: the chapter is a document of its own (`paper()`), so `main.tex` takes it with `\\includepaper`, which skips its
    preamble, instead of `\\include`.
    Returns the name of the archive without the suffix (a random uuid).
    """
    localskeletond = os.path.join(workdir, "skeleton")
    try:
        shutil.rmtree(localskeletond)
    except OSError:
        pass
    shutil.copytree(skeletondir, localskeletond)
    os.makedirs(os.path.join(localskeletond, "chapters"), exist_ok=True)

    def skeletonfile(name):
        return os.path.join(localskeletond, name)

    for name, text in (("localcommands.tex", commands), ("localpackages.tex", packages), ("localcounters.tex", counters)):
        with codecs.open(skeletonfile(name), "a", encoding="utf-8") as local:
            local.write(text)
    with codecs.open(skeletonfile("chapters/filename.tex"), "w", encoding="utf-8") as content:
        content.write(chapter)
    if original:
        with codecs.open(skeletonfile("chapters/filenameorig.tex"), "w", encoding="utf-8") as contentorig:
            contentorig.write(original)
    if paper_chapter:
        with codecs.open(skeletonfile("main.tex"), "r", encoding="utf-8") as main:
            maintext = main.read()
        with codecs.open(skeletonfile("main.tex"), "w", encoding="utf-8") as main:
            # \includepaper exists only in an edited volume: the option `collection` of the class (as in the edited volumes skeleton)
            maintext = maintext.replace("\\documentclass[output=book]", "\\documentclass[output=book,collection]", 1)
            main.write(maintext.replace("\\include{chapters/filename}", "\\includepaper{chapters/filename}"))
    zipfn = str(uuid.uuid4())
    archive = shutil.make_archive(os.path.join(workdir, zipfn), "zip", localskeletond)
    shutil.move(archive, outdir)
    return zipfn


class Document:
    """A document which contains the text and all definitions of styles, counters
    and required packages
    """

    def __init__(self, commands, environments, packages, counters, text):
        self.commands = commands
        self.environments = environments
        self.packages = packages
        self.counters = counters
        self.text = text
        self.modtext = self.getModtext()
        self.papertext = paper(self.modtext)

    def ziptex(self, skeletondir=lspskeletond, outdir=wwwdir, workdir=WD):
        """prepare a zip archive which includes all the necessary files to compile the project

        Args:
          skeletondir (str): directory with the skeleton project to be copied and filled
          outdir (str): directory the finished zip archive is moved to (e.g. where Overleaf fetches it)
          workdir (str): scratch directory; the skeleton copy is made in workdir/skeleton
        """
        self.zipfn = write_project_zip(
            self.modtext,
            skeletondir,
            outdir,
            workdir,
            original=self.text,
            commands=self.commands + self.environments,
            packages=self.packages,
            counters=self.counters,
        )

    def getModtext(self):
        """postprocess the raw output from the w2l converter"""

        modtext = self.text

        for old, new in explicitreplacements:
            modtext = modtext.replace(old, new)

        for y in yanks:
            modtext = modtext.replace(y, "")
        modtext = unescape_w2l_unicode(modtext)
        # remove marked up white space and punctuation
        modtext = re.sub("\\text(it|bf|sc)\\{([ \\.,]*)\\}", "\2", modtext)
        # remove explicit table widths
        for old, new in [
            (r"m\{-?[0-9.]+(in|cm)\}", "X"),
            (r"X\|", "X"),
            (r"\|X", "X"),
            (r"\\fontsize\{.*?\}\\selectfont", ""),
        ]:
            modtext = re.sub(old, new, modtext)
        # remove stupid multicolumns and center multicolumns
        for old, new in [
            ("\\multicolumn{1}{l}{}", ""),
            ("\\multicolumn{1}{l}", ""),
            ("}{X}{", "}{c}{"),
        ]:
            modtext = modtext.replace(old, new)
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

        for old, new in [
            # collapse newlines
            ("\n*\\\\\\\\\n*", "\\\\\\\\\n"),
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

        # subexamples
        for old, new in [
            ("\n *a. ", "\n% \\ea\n%\\gll \n%    \n%\\glt \n"),
            ("\n *b. ", "%\\ex\n%\\gll \\\\\n%    \\\\\n%\\glt \n%\\z\n"),
            ("\n *c. ", "%\\ex\n%\\gll \\\\\n%    \\\\\n%\\glt \n%\\z\n"),
            ("\n *d. ", "%\\ex\n%\\gll \\\\\n%    \\\\\n%\\glt \n%\\z\n"),
            (r"\newline", r"\\"),
        ]:
            modtext = modtext.replace(old, new)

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
            ("Table ([0-9]+)", "\\\\tabref{tab:key:\\1}"),
            (
                "\nFigure ([0-9]+)[\\.:] *(.*?)\n",
                r"\\begin{figure}\n\\caption{\2}\n\\label{fig:key:\1}\n\\end{figure}",
            ),
            ("Figure ([0-9]+)", "\\\\figref{fig:key:\\1}"),
            (r"Section ([0-9\.]*[0-9])", "\\\\sectref{sec:key:\\1}"),
            (r"§ *([0-9\.]*[0-9])", "\\\\sectref{sec:key:\\1}"),
            (r" \(([0-9][0-9]?[0-9]?[a-h]?)\)", " \\\\REF{ex:key:\\1}"),
            ("\\\\(begin|end){minipage}.*?\n", ""),
            ("\\\\begin{figure}\\[h\\]", "\\\\begin{figure}"),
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

        modtext = modtext.replace("begin{tabular}", "begin{tabularx}{\\textwidth}")
        modtext = modtext.replace("end{tabular}", "end{tabularx}")
        modtext = modtext.replace("\\hhline", "%\\hhline%%replace by cmidrule")

        modtext = re.sub(r"\\setcounter{[^}]+\}\{0\}", "", modtext)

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

        modtext = re.sub(r"""\n+\\z""", r"\n\\z", modtext)
        modtext = re.sub("""\n\n+""", r"\n\n", modtext)

        # merge useless chains of formatting
        modtext = re.sub("(\\\\textbf\\{[^}]+)\\}\\\\textbf\\{", "\\1", modtext)
        modtext = re.sub("(\\\\textit\\{[^}]+)\\}\\\\textit\\{", "\\1", modtext)
        modtext = re.sub("(\\\\texttt\\{[^}]+)\\}\\\\texttt\\{", "\\1", modtext)
        modtext = re.sub("(\\\\emph\\{[^}]+)\\}\\\\emph\\{", "\\1", modtext)

        # remove all textits from sourcelines
        i = 1
        while i != 0:
            modtext, i = re.subn(r"(\\gll.*)\\textit", r"\1", modtext)

        # bold and smallcaps are used in example environments, so we want them to
        # enclose only minimal words
        for s in ("textbf", "textsc"):
            i = 1
            while i != 0:
                modtext, i = re.subn(
                    r"\\%s\{([^\}]+) " % s, r"\\%s{\1} \\%s{" % (s, s), modtext
                )
        for old, new in [
            (
                "\\\\includegraphics\\[.*?width=\\\\textwidth\\]\\{",
                r"%please move the includegraphics inside the {figure} environment\n\
%%\\includegraphics[width=\\textwidth]{figures/",
            ),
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

        modtext = re.sub(f"\\\\(begin|end){('|'.join(bogus_styles))}", "", modtext)

        for old, new in [
            (
                "\\begin{itemize}\n\\item \\begin{styleLangSciEnumerated}\n",
                "\\begin{enumerate}\n\\item ",
            ),
            ("\\end{styleLangSciEnumerated}\n\\end{itemize}", "\\end{enumerate}"),
            ("\\begin{styleLangSciEnumerated}", ""),
            ("\\end{styleLangSciEnumerated}", ""),
            ("\n\n\\item", "\n\\item"),
            ("\n\n\\end", "\n\\end"),
            ("\n\n\\gll", "\n\\gll"),
            ("\n\n\\lsptoprule", "\n\\lsptoprule"),
            ("\n\n\n\\ea", "\n\n\\ea"),
            (r"\section{ ", r"\section{"),
            (r"\section{}", ""),
            (
                r"\z",
                r"\z % you might need an extra \z if this is the last of several subexamples",
            ),
            ("XX}", "XX}\n"),  # extra line after table start
            (r"\textbf{References}", "References"),
            (r"\section{References}", "References"),
            (r"\chapter{References}", "References"),
        ]:
            modtext = modtext.replace(old,new)
        bibliography = ""
        a = re.compile("\n\\s*References\\s*\n").split(modtext)
        if len(a) == 2:
            modtext = a[0]
            refs = a[1].split("\n")
            bibliography = "\n".join([bibtools.Record(r).bibstring for r in refs])

        return (
            modtext
            + "\n\\begin{verbatim}%%move bib entries to  localbibliography.bib\n"
            + bibliography
            + "\\end{verbatim}"
        )
