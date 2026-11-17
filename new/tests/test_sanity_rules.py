"""One positive and one negative example per sanity rule.

The tables are keyed by the rule's pattern, and test_every_rule_has_examples fails
when a rule is added to (or removed from) TexFile/BibFile without a matching row.
`flagged` is a line the rule must report, `clean` a line it must not report.
"""

import pytest

from langsci.latex.sanity import BibFile, TexFile

TEX_ANTI = {
    r" et al.": ("Smith et al. found it", r"Smith \citet{a} found it"),
    r"setfont": (r"\setfont{x}", r"\textbf{x}"),
    r"\\(small|scriptsize|footnotesize)": (r"\small text", "a small text"),
    r"([Tt]able|[Ff]igure|[Ss]ection|[Pp]art|[Cc]hapter\() *\\ref": (r"see Table \ref{t}", r"see \tabref{t}"),
    r" \\footnote": ("text \\footnote{a}", "text\\footnote{a}"),
    r"\[[0-9]+,[0-9]+\]": ("see [12,34]", "see [12, 34]"),
    r"\([^)]+\\cite[pt][^)]+\)": (r"(see \citet{a} here)", r"see \citet{a} here"),
    "([0-9]+-[0-9]+)": ("pages 12-14", "pages 12--14"),
    r"[0-9]+ *ff": ("pages 12ff", "12 pages"),
    r"[^-]---[^-]": ("a---b", "a -- b"),
    r"tabular.*\|": (r"\begin{tabular}{l|l}", r"\begin{tabular}{ll}"),
    r"\\hline": (r"\hline", r"\midrule"),
    r"\\gl[lt] *[a-z].*[\.?!] *\\\\ *$": (r"\gll this is it. \\", r"\gll This is it. \\"),
    r"\\glt * ``": (r"\glt ``Good''", r"\glt `Good'"),
    "SECTION": (r"\section{Methods And Data}", r"\section{Methods and data}"),
    r"[ (][12][8901][0-9][0-9][^0-9]": ("in 2001 we", "in 3001 we"),
    r"(?<!\\)[A-Z]{3,}.*\\\\": (r"ABC gloss \\", r"\textsc{abc} gloss \\"),
    r"(?<![0-9])[?!;\.,][A-Z]": ("end.Next", "end. Next"),
    r"\\textsuperscript\{w\}": (r"\textsuperscript{w}", r"\textsuperscript{2}"),
    r"\\textsuperscript\{j\}": (r"\textsuperscript{j}", r"\textsuperscript{2}"),
    r"\\textsuperscript\{h\}": (r"\textsuperscript{h}", r"\textsuperscript{2}"),
    r"\\textipa": (r"\textipa{a}", r"\textbf{a}"),
    r"\\(underline|uline|ul)\{": (r"\underline{x}", r"\emph{x}"),
    "QUOTE": ("\\begin{quote} 'Hello'", "\\begin{quote}Hello"),
    r"\\begin\{tabular\}\[c\]\{l\}": (r"\begin{tabular}[c]{l}", r"\begin{tabular}{l}"),
    r"\\begin\{minipage\}": (r"\begin{minipage}{5cm}", r"\begin{center}"),
    r"\\vspace": (r"\vspace{2mm}", "space"),
    r"\\hspace": (r"\hspace{2mm}", "space"),
    r"\\(newpage|pagebreak|clearpage|FloatBarrier)": (r"\newpage", "page"),
    r"{table}\[[hH!]+\]": (r"\begin{table}[h]", r"\begin{table}"),
    r"{figure}\[[hH!]+\]": (r"\begin{figure}[H]", r"\begin{figure}"),
    r"\[hbtp\]": (r"\begin{table}[hbtp]", r"\begin{table}"),
    r"\[htbp\]": (r"\begin{table}[htbp]", r"\begin{table}"),
    r"\\centering": (r"\centering", "centered"),
}

TEX_POSNEG = {
    (r"\\[sub]*section\{", r"\\label"): (r"\section{Intro}", r"\section{Intro}\label{s:intro}"),
    (r"\\gll\W+[A-Z]", r"[\.?!][ }]*\\\\ *$"): (r"\gll Das ist gut \\", r"\gll Das ist gut. \\"),
    (r"\\glt\W+[A-Z]", r"[\.?!][}\\]*['’”ʼ]"): (r"\glt `Good'", r"\glt `Good.'"),
}

BIB_ANTI = {
    r"[Aa]ddress\s*=.*[,/&] *[^ ]": ("address = {Berlin, Germany},", "address = {Berlin},"),
    r"[Aa]ddress\s*=.* and .*": ("address = {Berlin and Paris},", "address = {Berlin},"),
    r"([Bb]ook)?[Tt]itle\s*=\s*(?!{{.*}} *,? *$)(?!.*}} *,? *$).*?(?:---|--|–|—|:) +(?<!{)[a-zA-Z]+": (
        "title = {Grammar: a study},",
        "title = {Grammar of Swahili},",
    ),
    r"([Aa]uthor|[Ee]ditor)\s*=.*(?<=(and|AND|..[,{]))\s*[A-Z]\..*": (
        "author = {Smith, John and K. Doe},",
        "author = {Smith, John and Doe, Jane},",
    ),
    r"([Aa]uthor|[Ee]ditor)\s*=.* et al": ("author = {Smith, John et al.},", "author = {Smith, John},"),
    r"([Aa]uthor|[Ee]ditor)\s*=.*&.*": ("author = {Smith, John & Doe, Jane},", "author = {Smith, John and Doe, Jane},"),
    r"([Bb]ook)?[Tt]itle\s*=(.* )?[IVXLCDM]*[IVX]+[IVXLCDM]*[\.,\) ]": (
        "title = {Part II of the book},",
        "title = {Swahili grammar},",
    ),
    r"\.[A-Z]": ("author = {Smith, J.K.},", "author = {Smith, J. K.},"),
    r"([Aa]uthor|[Ee]ditor)\s*=\s*[{\"]\s*[A-Z]\.\s+.*": ("author = {J. Smith},", "author = {Smith, John},"),
    r"(.*)\s+-\s+(\w+)": ("title = {a - b},", "title = {a -- b},"),
    r"[Ss]eries\s*=\s*[{\"]\s*[a-z].*": ("series = {studies in X},", "series = {Studies in X},"),
    r'[Ss]eries\s*=\s*[{"]\s*[A-Z][^\s]*(?:\s+[a-z0-9(][^\s]*)+\s*[}"]\s*,?\s*$': (
        "series = {Studies in language},",
        "series = {Studies in Language},",
    ),
    r"[Jj]ournal\s*=\s*[{\"][a-z].*": ("journal = {journal of X},", "journal = {Journal of X},"),
    r'[Jj]ournal\s*=\s*[{"]\s*[A-Z][^\s]*(?:\s+[a-z0-9(][^\s]*)+\s*[}"]\s*,?\s*$': (
        "journal = {Journal of language},",
        "journal = {Journal of Language},",
    ),
    r"([Bb]ook)?[Tt]itle\s*=.*(?<!\w)\{*[Vv]\}*(?:olume|ol\.?)\}*\s+[IVXLCDM0-9\{\}]+\s*[\}\)\",]?\s*$": (
        "title = {Grammar, Volume 2},",
        "title = {Grammar},",
    ),
    r"([Bb]ooktitle|[Tt]itle|[Ss]eries|[Jj]ournal)\s*=\s*[\"\{].*[,:;\-–—]\s*[\"\}]\s*,?\s*$": (
        "title = {Grammar of Swahili:},",
        "title = {Grammar of Swahili},",
    ),
    r"([Vv]olume|[Nn]umber|[Pp]ages|[Yy]ear|[Aa]ddress|[Pp]ublisher|[Ss]chool|[Aa]uthor|[Ee]ditor|[Tt]ype|[Hh]owpublished|[Nn]ote|[Aa]ddendum)\s*=\s*[\"\{].*[,:;\-–—]\s*[\"\}]\s*,?\s*$": (
        "publisher = {Brill,},",
        "publisher = {Brill},",
    ),
}


# the quote rule has a long character class; take its key from the class instead of copying it
_QUOTE = next(p for p, _ in TexFile.antipatterns if p.startswith("quote}"))
TEX_ANTI[_QUOTE] = TEX_ANTI.pop("QUOTE")
# so has the section rule (the capital and lower case letters of all scripts)
_SECTION = next(p for p, _ in TexFile.antipatterns if p.startswith(r"\\(?:sub)*section"))
TEX_ANTI[_SECTION] = TEX_ANTI.pop("SECTION")


def reported(cls, tmp_path, line: str) -> set[str]:
    path = tmp_path / "f.tex"
    path.write_text(line + "\n", encoding="utf-8")
    f = cls(str(path))
    f.check()
    return {e.msg for e in f.errors}


def test_every_rule_has_examples():
    assert set(TEX_ANTI) == {p for p, _ in TexFile.antipatterns}
    assert set(TEX_POSNEG) == {(p, n) for p, n, _ in TexFile.posnegpatterns}
    assert set(BIB_ANTI) == {p for p, _ in BibFile.antipatterns}
    assert list(BibFile.posnegpatterns) == []


SECTION_MSG = "Only capitalize this if it is a proper noun"


@pytest.mark.parametrize(
    "line",
    [
        r"\section{Upper case first letter}",
        r"\section{Upper case first letter}\label{sec:UpperCase}",
        r"\subsection{Upper case first letter}\label{s:Intro}",
        r"\section{Introduction}",
        r"\section*{DNA}",
        r"\section{The DP}",
        r"\section{Verbs in the DP and VP}",
        r"\section{Über die wörter}",
        r"\section{Wörter und ÄRGER}",
    ],
)
def test_the_first_letter_of_a_section_title_labels_and_short_titles_are_not_reported(tmp_path, line):
    assert SECTION_MSG not in reported(TexFile, tmp_path, line)


@pytest.mark.parametrize(
    "line",
    [
        r"\section{Upper Case first letter}",
        r"\section{Notes on Kagayanen}",
        r"\subsubsection{Notes on the DP and Kagayanen}",
        r"\subsection*{A theory of Time}",
        r"\section{Über die Wörter und Ärger}",  # Ä is a capital
        "\\section{Wörter und A\u0308rger}",  # A + combining diaeresis
        r"\section{Mots et Éléments}",
        r"\section{Слова и Звуки}",
    ],
)
def test_a_capital_in_a_later_word_of_a_section_title_is_reported(tmp_path, line):
    assert SECTION_MSG in reported(TexFile, tmp_path, line)


def _cases(table, rules, cls):
    msgs = {r[0] if len(r) == 2 else (r[0], r[1]): r[-1] for r in rules}
    for key, (flagged, clean) in table.items():
        yield pytest.param(cls, flagged, clean, msgs[key], id=f"{cls.__name__}:{str(key)[:40]}")


RULE_CASES = [
    *_cases(TEX_ANTI, TexFile.antipatterns, TexFile),
    *_cases(TEX_POSNEG, TexFile.posnegpatterns, TexFile),
    *_cases(BIB_ANTI, BibFile.antipatterns, BibFile),
]


@pytest.mark.parametrize("cls,flagged,clean,msg", RULE_CASES)
def test_rule_flags_and_spares(cls, flagged, clean, msg, tmp_path):
    assert msg in reported(cls, tmp_path, flagged)
    assert msg not in reported(cls, tmp_path, clean)


def test_chk_marks_line_as_correct(tmp_path):
    assert reported(TexFile, tmp_path, r"\small text \chk") == set()


def test_comments_are_not_checked(tmp_path):
    assert reported(TexFile, tmp_path, r"fine % \small text") == set()
    assert r"Please consider whether changing font sizes manually is really a good idea here" in reported(
        TexFile, tmp_path, r"fine \% \small text"
    )


def test_bib_number_field_is_checked(tmp_path):
    msg = dict(BibFile.antipatterns)[next(p for p, _ in BibFile.antipatterns if "[Nn]umber" in p)]
    assert msg in reported(BibFile, tmp_path, "number = {12;},")
    assert msg not in reported(BibFile, tmp_path, "number = {12},")
