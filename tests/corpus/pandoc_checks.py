"""Checks of converted LaTeX that do not compare with a reference: what must never appear (T2) and how close two conversions are (T3).

See history/notes/pandoc_strategy.md, section 9. Used by `pandoc_run.py` (the corpus) and by the tests of the pandoc backend.
"""

import re
import unicodedata

from langsci.conversion.markup import _REFERENCE_HEADING, LATEST_REFERENCE_START
from langsci.conversion.w2l import GREEK_MATH
from langsci.latex.accents import latex_to_unicode

# one entry per kind of defect: a pattern that must not occur in the converted text
NEVER = {
    "w2l style environment": r"\\begin\{style",
    "textstyle": r"\\textstyle",
    "unrepresentable character": r"\[[0-9A-Fa-f]{3,4}\?\]",
    "tightlist": r"\\tightlist",
    "texorpdfstring": r"\\texorpdfstring",
    "hypertarget": r"\\hypertarget",
    "calc column width": r"\\real\{",
    "longtable": r"\\begin\{longtable\}",
    "hline": r"\\hline",
    "paragraph column": r"\{[^{}]*\b[pm]\{[0-9.]+(cm|in|pt)\}",
    "minipage": r"\\begin\{minipage\}",
    "fontsize": r"\\fontsize\{",
    "ligature quotes": r"``|''",
    "w2l warning": r"\[Warning:",
}


def problems(tex: str) -> list[str]:
    """T2: the defects in `tex` (empty: clean)."""
    found = [f"{name}: {len(re.findall(pattern, tex))}" for name, pattern in NEVER.items() if re.search(pattern, tex)]
    body = re.sub(r"\\begin\{verbatim\}.*?\\end\{verbatim\}", "", tex, flags=re.S)  # the bibliography block is not LaTeX
    body = re.sub(r"\\verb\|[^|]*\||(?m:^%.*$)", "", body)
    plain = body.replace("\\\\", "").replace("\\{", "").replace("\\}", "")  # a line break before a brace (`\\}`) is not an escaped brace
    if plain.count("{") != plain.count("}"):
        found.append("braces do not balance")
    begins = sorted(re.findall(r"\\begin\{(\w+\*?)\}", body))
    ends = sorted(re.findall(r"\\end\{(\w+\*?)\}", body))
    if begins != ends:
        found.append(f"begin/end differ: {sorted(set(begins) ^ set(ends))}")
    for table in re.finditer(r"\\begin\{tabularx\}.*?\\end\{tabularx\}", body, flags=re.S):
        for row in re.split(r"\\\\\s*\n", table.group(0)):
            if "\\\\" in row.replace("\\\\newline", "") and not re.search(r"\\(?:ea|gll|glt|z)\b", row):  # examples in table cells are left as they are (decision 14)
                found.append("a \\\\ inside a table cell")
                break
    return found



def words(tex: str) -> list[str]:
    """The words of the text of a converted document: no comments, no commands, no environment names (w2l writes `\\begin{styleparagraph}`), no bibliography
    (the verbatim block, or what follows a line `References`: one route moves the list, the other may not), lower case. Accent commands become characters
    (`ba\\c{l}ay` is one word, as in the other route), keys of `\\label`/`\\ref`/`\\REF`/... are no words (`bkm:Ref445900201` is a LibreOffice bookmark name)."""
    text = tex.split("\\begin{verbatim}%%move bib entries")[0]
    text = re.split(r"(?mi)^\s*\{*(?:\\\w+\*?\{)*\s*(?:\\[a-z]+\s+)*(?:references|referencias|bibliography|references cited|literature cited)\s*\}*\s*$", text)[0]  # w2l: `{References}` in a style environment, `\section{\bfseries References}`, `\textsf{\textbf{Referencias}}`
    headings = [m for m in _REFERENCE_HEADING.finditer(text) if m.start() >= LATEST_REFERENCE_START * len(text)]  # the rule of `markup.reference_list`: a list that one route left in the text
    if headings:
        text = text[: headings[-1].start()]
    text = re.sub(r"(?<!\\)%.*", "", text)
    text = re.sub(r"\\(?:begin\{(?:tabular|tabularx|longtable)\*?\}(?:\{[^{}]*\}){1,2}|multicolumn\{[^}]*\}\{[^}]*\}|cmidrule(?:\([^)]*\))?\{[^}]*\})", " ", text)  # column specs and spans are no words
    text = re.sub(r"\\(?:begin|end)\{[^}]*\}", " ", text)
    text = re.sub(r"\\(?:label|[A-Za-z]*(?:ref|REF))(?![A-Za-z])\{[^}]*\}", " ", text)  # a command whose name ends in ref: \ref, \REF, \tabref; not \textstylereferencetext{...}
    text = unicodedata.normalize("NFC", latex_to_unicode(text))
    text = re.sub(r"\\(?:textit|textbf|textsc|textsf|textrm|textmd|textup|textsl|texttt|emph|uline|underline|textnormal|text|textstyle[A-Za-z]*)(?![A-Za-z])", "", text)  # `t\uline{e}nnis` is one word; `\textstyleX` is w2l's character style
    text = re.sub(r"\\([A-Za-z]+)(?=\}|\{\})", lambda m: GREEK_MATH.get(m.group(1), " "), text)  # `{\textasciigrave}speak`, `\textquotesingle{}hab`: without this the braces go and `\textasciigravespeak` is one unknown command
    text = re.sub(r"[{}]", "", text)
    text = re.sub(r"\\([A-Za-z]+)(?![A-Za-z])", lambda m: GREEK_MATH.get(m.group(1), " "), text)  # `$\mu$` of the old route is the letter, as in the new one
    text = re.sub(r"[\u0300-\u036f\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff]", "", text.lower())  # what has no precomposed form (ʊ́) is compared without its mark: w2l loses such diacritics on IPA letters (its own warning), the new route keeps them
    return re.findall(r"\w+", text)


def ngrams(sequence: list[str], n: int = 5) -> set[tuple[str, ...]]:
    return {tuple(sequence[i : i + n]) for i in range(len(sequence) - n + 1)}


def agreement(new: str, old: str) -> tuple[float, float]:
    """T3: (recall, precision) of the word 5-grams of `new` against `old`: the share of the old text that the new one has, and of the new that the old one has."""
    a, b = ngrams(words(new)), ngrams(words(old))
    if not a or not b:
        return (1.0, 1.0) if a == b else (0.0, 0.0)
    both = len(a & b)
    return both / len(b), both / len(a)
