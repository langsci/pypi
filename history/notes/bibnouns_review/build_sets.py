"""Rebuild history/notes/bibnouns_review/: the sets A, P, B, C, F of the braced strings in title and booktitle of the bib corpus.

    cd /shared/langsci_refactor && .venv/bin/python history/notes/bibnouns_review/build_sets.py

Corpus: /shared/inbox/bib/*.bib and /shared/langsci_refactor/test_input/github_bib/*.bib (files with the same content are counted once; the text is normalised to Unicode NFC first).
Rules (decided with the maintainer, see RESUME.md): only strings of three or more letters; strings with a space ({Optimality Theory}: a phrase
that somebody protected on purpose) are not picked up; whole-title braces, strings with LaTeX commands or formulas are left out.
  A  known in langsci.bib.bibnouns (the string, or every word of it)
  P  a word has a capital after its first letter (isiZulu, ChatGPT): protected by the rule bibtools.protect, no list
  B  common words (every word is met in lower case at least B_MIN times in the corpus), falsely braced
  F  fragments of the old inner-capital rule ({BibT}eX): braced group directly followed by a letter
  D  dropped on purpose (bibnouns.EXCLUDES, reasons in notes/bibnouns_dropped.md): never proposed again
  C  the rest; proposals_by_category.json has the words that are proposed for bibnouns (not added until approved)
"""

import collections
import glob
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

from langsci.bib import bibnouns as BN
from langsci.latex.accents import latex_to_unicode

OUT = Path(__file__).parent
CORPUS = ["/shared/inbox/bib", "/shared/langsci_refactor/test_input/github_bib"]
B_MIN = 15
LISTS = ["CITIES", "GEOGRAPHY", "CALENDAR", "LANGUAGENAMES", "PERSONS", "ORGANISATIONS", "RELIGION", "GERMANWORDS", "EXCLUDES"]
FIELD = re.compile(r"(?<![A-Za-z])(title|booktitle)\s*=\s*\{", re.I)
WORD = re.compile(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*", re.U)


def value_at(t, i):
    depth, j, n = 1, i, len(t)
    while j < n and depth:
        c = t[j]
        if c == "\\":
            j += 2
            continue
        depth += (c == "{") - (c == "}")
        j += 1
    return t[i : j - 1] if depth == 0 else None


def top_groups(v):
    """outermost brace groups of a field value (the group that wraps the whole value is looked through): (list of (start, end, content), the text the positions refer to)"""
    def parse(s):
        nodes, i = [], 0
        while i < len(s):
            c = s[i]
            if c == "\\":
                i += 2
                continue
            if c == "{":
                j, depth = i + 1, 1
                while j < len(s) and depth:
                    if s[j] == "\\":
                        j += 2
                        continue
                    depth += (s[j] == "{") - (s[j] == "}")
                    j += 1
                nodes.append((i, j, s[i + 1 : j - 1]))
                i = j
                continue
            i += 1
        return nodes
    nodes = parse(v)
    if len(nodes) == 1 and nodes[0][0] == 0 and nodes[0][1] == len(v):
        v = nodes[0][2]  # the positions refer to this inner text
        nodes = parse(v)
    return nodes, v


def read_corpus():
    seen, texts = set(), {}
    for d in CORPUS:
        for f in sorted(glob.glob(d + "/*.bib")):
            try:
                t = open(f, encoding="utf-8", errors="replace").read()
            except OSError as e:
                print("unreadable:", f, e)
                continue
            t = unicodedata.normalize("NFC", t)  # one form for every accented letter, as in the lists of bibnouns
            h = hashlib.md5(t.encode()).hexdigest()
            if h in seen:
                continue
            seen.add(h)
            texts[f] = t
    return texts


def main():
    texts = read_corpus()
    print(len(texts), "files")
    values = []
    for f, t in texts.items():
        for m in FIELD.finditer(t):
            v = value_at(t, m.end())
            if v is not None:
                values.append((f, re.sub(r"\s+", " ", v)))
    print(len(values), "title values")
    excluded = set(BN.EXCLUDES)
    known = {}
    for n in LISTS:
        for e in getattr(BN, n):
            known.setdefault(e.strip(), []).append(n)
    lc = collections.Counter()
    for f, v in values:
        for w in WORD.findall(re.sub(r"[{}]", "", latex_to_unicode(v))):
            if w == w.lower():
                lc[w] += 1

    def clean(w):
        return w.strip(".,;:!?()[]'\"’‘“”")

    def toks(s):
        return [clean(x) for w in re.split(r"[\s/–—]+", s) for x in w.split("-") if clean(x)]

    def inner(s):
        return any(any(c.isupper() for c in t[1:]) for t in re.findall(r"\w+", s))

    strings, where, frag, total = collections.Counter(), collections.defaultdict(set), collections.Counter(), collections.Counter()
    for f, v in values:
        nodes, text = top_groups(v)
        for a, b, raw in nodes:
            if "$" in raw:
                continue
            s = re.sub(r"[{}]", "", latex_to_unicode(raw))
            if "\\" in s:
                continue
            s = re.sub(r"\s+", " ", s).strip()
            if " " in s or sum(c.isalpha() for c in s) < 3 or not any(c.isupper() for c in s):
                continue
            strings[s] += 1
            where[s].add(f)
            total[s] += 1
            if b < len(text) and text[b].isalnum():
                frag[s] += 1
    files = {s: len(w) for s, w in where.items()}
    sets = {k: {} for k in "APBCFD"}
    for s, n in strings.items():
        ts = toks(s)
        if s in excluded:
            sets["D"][s] = n
        elif frag[s] >= 0.5 * total[s] and not inner(s):
            sets["F"][s] = n
        elif s in known or (ts and all(x in known for x in ts)):
            sets["A"][s] = n
        elif inner(s):
            sets["P"][s] = n
        elif ts and all(lc[x.lower()] >= B_MIN for x in ts):
            sets["B"][s] = n
        else:
            sets["C"][s] = n
    for k, v in sets.items():
        print(k, len(v), sum(v.values()))

    def tsv(name, rows, header):
        with open(OUT / name, "w", encoding="utf-8") as fh:
            fh.write("\t".join(header) + "\n")
            for r in rows:
                fh.write("\t".join(str(x) for x in r) + "\n")

    proposals = json.loads((OUT / "proposals_by_category.json").read_text(encoding="utf-8"))
    cat_of = {w: c for c, ws in proposals.items() for w in ws if w not in excluded}
    order = lambda S: sorted(S.items(), key=lambda x: (-files[x[0]], -x[1]))
    tsv("set_A_known_in_bibnouns.tsv", [(s, n, files[s], "; ".join(known.get(s, ["(all parts known)"]))) for s, n in order(sets["A"])], ["string", "occurrences", "files", "list"])
    for k, name in (("P", "set_P_inner_capital_rule.tsv"), ("B", "set_B_common_words_falsely_braced.tsv"), ("F", "set_F_fragments_of_old_rule.tsv"), ("D", "set_D_dropped_on_purpose.tsv")):
        tsv(name, [(s, n, files[s]) for s, n in order(sets[k])], ["string", "occurrences", "files"])
    tsv("set_C_remainder.tsv", [(s, n, files[s], cat_of.get(s, "")) for s, n in order(sets["C"])], ["string", "occurrences", "files", "proposed category (blank: not proposed)"])
    top = lambda S, n: ", ".join(f"{s} ({v})" for s, v in sorted(S.items(), key=lambda x: -x[1])[:n])
    md = [f"# Braced strings in title and booktitle of the bib corpus\n\n{len(texts)} files (different content), {len(values)} title/booktitle values, {len(strings)} different braced strings of three or more letters.\n"]
    md.append("| set | what | different strings | occurrences |\n|---|---|---|---|")
    for k, t in (("A", "known in bibnouns"), ("P", "capital after the first letter: rule `bibtools.protect`"), ("B", "common words falsely braced"), ("C", "remainder"), ("F", "fragments of the old inner-capital rule"), ("D", "dropped on purpose (bibnouns.EXCLUDES)")):
        md.append(f"| {k} | {t} | {len(sets[k])} | {sum(sets[k].values())} |")
    md.append("\n## Set B: most frequent\n\n" + top(sets["B"], 120) + "\n")
    md.append("## Set C: proposals for bibnouns (not added)\n")
    for c, ws in sorted(proposals.items()):
        md.append(f"### {c}: {len(ws)}\n\n" + ", ".join(ws) + "\n")
    (OUT / "README.md").write_text("\n".join(md), encoding="utf-8")


if __name__ == "__main__":
    main()
