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
    r"\\(caption|chapter|(sub)*section|(sub)?paragraph)\*?(\[[^\]\n]*\])?\{(?:[^{}\n]|\{[^{}\n]*\})*\\footnote": (r"\caption{A map\footnote{Source.}}", r"\caption{A map}\footnote{Source.}"),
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


DASH_MSG = "Please use -- for ranges instead of -"
TRIPLE_MSG = "Use -- with spaces rather than ---"
YEAR_MSG = "Please check whether this should be part of a bibliographic reference"


@pytest.mark.parametrize(
    "text",
    [
        r"\cline{2-3}",
        r"\cline{1-2} \cline{4-5}",
        r"\cmidrule(lr){2-3}",
        r"\cmidrule{2-3}",
        r"\label{ex:1-2}",
        r"\section{Methods}\label{sec:2-1}",
        r"\ref{tab:2-3} and \tabref{tab:2-3} and \REF{ex:1-2}",
        r"\includegraphics[width=5cm]{figures/map-2-3.png}",
        r"\citet{Smith1999-2000}",
        "\\begin{tikzpicture}\n\\draw (0,0) -- (1-2,3);\n\\end{tikzpicture}",
        "\\begin{tikzpicture}\n\\begin{axis}[xlabel=x]\n\\addplot coordinates {(1-2,3)};\n\\end{axis}\n\\draw (1-2,0) --- (3,4);\n\\end{tikzpicture}",
        "\\begin{axis}\n\\addplot coordinates {(1-2,3)};\n\\end{axis}",
    ],
)
def test_the_dash_rule_is_not_applied_to_labels_clines_file_names_and_tikz_code(tmp_path, text):
    assert reported(TexFile, tmp_path, text) & {DASH_MSG, TRIPLE_MSG} == set()


@pytest.mark.parametrize(
    "text",
    [
        r"pages 12-14",
        r"pages 12-14 \label{ex:1-2}",  # the label is spared, the prose is not
        r"\cline{2-3} on pages 12-14",
        r"\citet[12-14]{Smith1999}",  # the page range in the optional argument is prose
        "\\begin{tikzpicture}\n\\draw (0,0) -- (1,1);\n\\end{tikzpicture}\nsee pages 12-14",  # after the environment
        "\\begin{tikzpicture}\n\\end{tikzpicture}\n\\begin{tabular}{ll}\n12-14\n\\end{tabular}",
    ],
)
def test_the_dash_rule_still_applies_to_prose_next_to_those(tmp_path, text):
    assert DASH_MSG in reported(TexFile, tmp_path, text)


PUNCTUATION_MSG = "Please use a space after punctuation (or use smallcaps in abbreviations)"


@pytest.mark.parametrize(
    "text",
    [
        r"Yoshiko Arimoto\orcid{https://orcid.org/0000-0003-0987-8613}\affiliation{Chiba Institute of Technology} and",
        r"see \href{https://example.org/a-1-2}{the page} and \url{https://example.org/1-2}",
        r"see https://example.org/1-2 for details",
    ],
)
def test_the_dash_rule_is_not_applied_to_urls(tmp_path, text):
    assert DASH_MSG not in reported(TexFile, tmp_path, text)


@pytest.mark.parametrize(
    "text",
    [
        r"\citet{Pierrehumbert.Pierrehumbert1990} advanced another profound critique",
        r"as the $F_b$ for each utterance \citep{Mixdorff2000,Narusawa2002a,Fujisaki.Hirose1984}",
        "as the $F_b$ for each utterance \\citep{Mixdorff2000,Narusawa2002a\n,Fujisaki.Hirose1984a,Sun.Chen2001}",  # the keys are broken over lines
        "as the $F_b$ for each utterance \\citep{Mixdorff2000,Narusawa2002a,\nFujisaki.Hirose1984a,Sun.Chen2001} and more",
        "as the $F_b$ for each utterance \\citep{Mixdorff2000,Narusawa2002a,Fujisaki.Hirose1984a,Sun.Chen2001",
        r"\begin{tikzpicture}" + "\n" + r"\node at (0,0) {a,B};" + "\n" + r"\end{tikzpicture}",
    ],
)
def test_the_punctuation_rule_is_not_applied_to_citation_keys_and_code(tmp_path, text):
    assert PUNCTUATION_MSG not in reported(TexFile, tmp_path, text)


@pytest.mark.parametrize(
    "text",
    [
        r"the end.Next \citep{Smith1999}",
        "\\citep{Smith1999,\nJones2000} the end.Next",  # the keys end on the second line, the prose after them is checked
        r"\citep[see][12]{a} the end.Next",
    ],
)
def test_the_punctuation_rule_still_applies_to_prose_next_to_citations(tmp_path, text):
    assert PUNCTUATION_MSG in reported(TexFile, tmp_path, text)


@pytest.mark.parametrize(
    "text",
    [
        "In 1999 he moved.",
        "He moved in November 2000 to Berlin.",
        "(In 1999) he moved.",
        "(November 2000) was cold.",
        "Seit 2000 wohnt er hier.",
        "Im Dezember 2000 zog er um.",
        "Depuis 1999 il habite ici.",
        "En 1999 se mud\u00f3.",
        "Windows 2000 and Office 2003",
        "From 1999 until 2001",
        "Since 1999 he lived there; January 2001 was cold.",
    ],
)
def test_a_year_after_a_capitalised_word_that_is_no_author_is_not_questioned(tmp_path, text):
    assert YEAR_MSG not in reported(TexFile, tmp_path, text)


@pytest.mark.parametrize(
    "text",
    [
        "As Smith 1999 says",
        "Inge 1999 says",  # In is a whole word only
        "As Winter 1999 says",  # a surname that is also a word: not on the list
        "As May 2000 says",
        "in 2001 we",
        "In 1999 and Smith 2001 agree",  # the second year is still reported
        "Smith (1999)",
    ],
)
def test_other_years_are_still_questioned(tmp_path, text):
    assert YEAR_MSG in reported(TexFile, tmp_path, text)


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
