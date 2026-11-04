"""One positive and one negative example per sanity rule.

The tables are keyed by the rule's pattern, and test_every_rule_has_examples fails
when a rule is added to (or removed from) TexFile/BibFile without a matching row.
`flagged` is a line the rule must report (None: the rule cannot report anything today, see
TEX_BUGS), `clean` a line it must not report. The BUG tables hold the intended input of rules
whose regex is broken; they are strict xfails, so fixing a regex makes the test fail until the
entry is moved into the main table.
"""

import pytest

from langsci.latex.sanity import BibFile, TexFile

TEX_ANTI = {
    r" et al.": ("Smith et al. found it", r"Smith \citet{a} found it"),
    r"setfont": (r"\setfont{x}", r"\textbf{x}"),
    r"\\(small|scriptsize|footnotesize)": (r"\small text", "a small text"),
    r"([Tt]able|[Ff]igure|[Ss]ection|[Pp]art|[Cc]hapter\() *\\ref": (r"see Table \ref{t}", r"see \tabref{t}"),
    " \\footnote": (None, "text\\footnote{a}"),
    r"\[[0-9]+,[0-9]+\]": ("see [12,34]", "see [12, 34]"),
    r"\([^)]+\\cite[pt][^)]+\)": (r"(see \citet{a} here)", r"see \citet{a} here"),
    "([0-9]+-[0-9]+)": ("pages 12-14", "pages 12--14"),
    r"[0-9]+ *ff": ("pages 12ff", "12 pages"),
    r"[^-]---[^-]": ("a---b", "a -- b"),
    r"tabular.*\|": (r"\begin{tabular}{l|l}", r"\begin{tabular}{ll}"),
    r"\\hline": (r"\hline", r"\midrule"),
    r"\\gl[lt] *[a-z].*[\.?!] *\\\\ *$": (r"\gll this is it. \\", r"\gll This is it. \\"),
    r"\\glt * ``": (r"\glt ``Good''", r"\glt `Good'"),
    r"\\section.*[A-Z].*[A-Z].*": (r"\section{Methods And Data}", r"\section{Methods and data}"),
    r"\\s[ubs]+ection.*[A-Z].*[A-Z].*": (r"\subsection{Methods And Data}", r"\subsection{Methods and data}"),
    r"[ (][12][8901][0-9][0-9][^0-9]": ("in 2001 we", "in 3001 we"),
    r"(?<!\\)[A-Z]{3,}.*\\\\": (r"ABC gloss \\", r"\textsc{abc} gloss \\"),
    r"(?<![0-9])[?!;\.,][A-Z]": ("end.Next", "end. Next"),
    r"\\textsuperscript\{w\}": (r"\textsuperscript{w}", r"\textsuperscript{2}"),
    r"\\textsuperscript\{j\}": (r"\textsuperscript{j}", r"\textsuperscript{2}"),
    r"\\textsuperscript\{h\}": (r"\textsuperscript{h}", r"\textsuperscript{2}"),
    r"\\texttipa": (r"\texttipa{a}", "a"),
    r"\\(underline|uline|ul)\{": (r"\underline{x}", r"\emph{x}"),
    "QUOTE": ("\\begin{quote} 'Hello'", "\\begin{quote}Hello"),
    r"\\begin\{tabular\}[c]\{l\}": (None, r"\begin{tabular}{l}"),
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

# BUG rows (flagged is None above): the regex does not match the construct its message is about.
#  - " \footnote" is a normal string, so \f is a form feed and the rule never fires
#  - r"\[sub]*section\{" starts with an escaped "[", so section lines without \label are never reported
#  - the nested-table pattern [c] is a character class matching "c", not the optional argument "[c]"
#  - \texttipa is not a tipa command (it is \textipa)
TEX_BUGS = {
    " \\footnote": "text \\footnote{a}",
    r"\\begin\{tabular\}[c]\{l\}": r"\begin{tabular}[c]{l}",
    r"\\texttipa": r"\textipa{a}",
    (r"\[sub]*section\{", r"\label"): r"\section{Intro}",
}

TEX_POSNEG = {
    (r"\[sub]*section\{", r"\label"): (None, r"\section{Intro}\label{s:intro}"),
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
    r"([Vv]olume|[Nn}umber|[Pp]ages|[Yy]ear|[Aa]ddress|[Pp]ublisher|[Ss]chool|[Aa]uthor|[Ee]ditor|[Tt]ype|[Hh]owpublished|[Nn]ote|[Aa]ddendum)\s*=\s*[\"\{].*[,:;\-–—]\s*[\"\}]\s*,?\s*$": (
        "publisher = {Brill,},",
        "publisher = {Brill},",
    ),
}

# BUG: "[Nn}umber|[Pp]" is one character class, so a trailing separator in number = {..} is
# not reported (pages works only because the class contains "p").
_NUMBER_RULE = next(p for p, _ in BibFile.antipatterns if p.startswith("([Vv]olume|[Nn}umber"))
BIB_ANTI_BUGS = {_NUMBER_RULE: "number = {12;},"}

# the quote rule has a long character class; take its key from the class instead of copying it
_QUOTE = next(p for p, _ in TexFile.antipatterns if p.startswith("quote}"))
TEX_ANTI[_QUOTE] = TEX_ANTI.pop("QUOTE")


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
    if flagged is not None:
        assert msg in reported(cls, tmp_path, flagged)
    assert msg not in reported(cls, tmp_path, clean)


def _tex_msg(key):
    for rule in (*TexFile.antipatterns, *TexFile.posnegpatterns):
        if (rule[0] if len(rule) == 2 else rule[:2]) == key:
            return rule[-1]
    raise KeyError(key)


@pytest.mark.xfail(strict=True, reason="BUG: regex does not match the construct its message is about")
@pytest.mark.parametrize("key,line", TEX_BUGS.items(), ids=str)
def test_tex_rule_bugs(key, line, tmp_path):
    assert _tex_msg(key) in reported(TexFile, tmp_path, line)


@pytest.mark.xfail(strict=True, reason="BUG: broken character class, number is never checked")
@pytest.mark.parametrize("pattern,line", BIB_ANTI_BUGS.items())
def test_bib_rule_bugs(pattern, line, tmp_path):
    msg = dict(BibFile.antipatterns)[pattern]
    assert msg in reported(BibFile, tmp_path, line)


def test_chk_marks_line_as_correct(tmp_path):
    assert reported(TexFile, tmp_path, r"\small text \chk") == set()


def test_comments_are_not_checked(tmp_path):
    assert reported(TexFile, tmp_path, r"fine % \small text") == set()
    assert r"Please consider whether changing font sizes manually is really a good idea here" in reported(
        TexFile, tmp_path, r"fine \% \small text"
    )
