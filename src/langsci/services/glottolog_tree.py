"""The classification of Glottolog from its Newick tree file: the ancestors of every language, offline.

    python -m langsci.services.glottolog_tree tree_glottolog_newick.txt ancestors.json

`tree_glottolog_newick.txt` is the tree of a Glottolog release (https://glottolog.org/meta/downloads): one family per
tree, every node labelled `'Name [abcd1234]'` (a language may carry its ISO code too: `'Name [abcd1234][abc]'`).
`ancestors` gives, for every node with a glottocode, the families above it, the top family first:

    >>> tree = "('B [bbbb1234]':1,('C [cccc1234]':1)'D [dddd1234]':1)'A [aaaa1234]':1;"
    >>> ancestors(tree)["cccc1234"]
    [('aaaa1234', 'A'), ('dddd1234', 'D')]
    >>> ancestors(tree)["aaaa1234"]
    []

A node without a glottocode in its label is skipped: its children have the same ancestors as if it were not there.
The JSON file maps a glottocode to `[[glottocode, name], ...]`; `langsci.imtvault.fromcldf` reads it (`ancestors.json`).
Nothing outside the standard library is needed (the `newick` package is not).
"""

import argparse
import json
import re
import sys

LABEL = re.compile(r"^(.*) \[([a-z0-9]{4}[0-9]{4})\](?:\[[a-z]{3}\])?$")


class NewickError(ValueError):
    pass


class _Parser:
    def __init__(self, text):
        self.text = text
        self.pos = 0

    def _skip(self):
        while self.pos < len(self.text) and self.text[self.pos].isspace():
            self.pos += 1

    def _peek(self):
        self._skip()
        return self.text[self.pos] if self.pos < len(self.text) else ""

    def trees(self):
        result = []
        while self._peek():
            result.append(self.node())
            if self._peek() != ";":
                raise NewickError(f"';' expected at position {self.pos}")
            self.pos += 1
        return result

    def node(self):
        children = []
        if self._peek() == "(":
            self.pos += 1
            while True:
                children.append(self.node())
                char = self._peek()
                self.pos += 1
                if char == ")":
                    break
                if char != ",":
                    raise NewickError(f"',' or ')' expected at position {self.pos - 1}")
        label = self.label()
        if self._peek() == ":":
            self.pos += 1
            self._skip()
            while self.pos < len(self.text) and self.text[self.pos] in "0123456789.eE+-":
                self.pos += 1
        return label, children

    def label(self):
        if self._peek() == "'":
            self.pos += 1
            parts = []
            while True:
                end = self.text.find("'", self.pos)
                if end < 0:
                    raise NewickError("quoted label without end")
                parts.append(self.text[self.pos : end])
                self.pos = end + 1
                if self.text[self.pos : self.pos + 1] == "'":  # '' is a quote inside the label
                    parts.append("'")
                    self.pos += 1
                else:
                    return "".join(parts)
        start = self.pos
        while self.pos < len(self.text) and self.text[self.pos] not in "(),:;":
            self.pos += 1
        return self.text[start : self.pos].strip()


def parse(text):
    """The trees of a Newick text as `(label, [children])`."""
    return _Parser(text).trees()


def ancestors(text):
    """glottocode -> `[(glottocode, name), ...]`, the families above it, top family first; for every node with a glottocode."""
    result = {}

    def visit(node, above):
        label, children = node
        match = LABEL.match(label)
        if match:
            name, glottocode = match.groups()
            result[glottocode] = list(above)
            above = above + [(glottocode, name)]
        for child in children:
            visit(child, above)

    for tree in parse(text):
        visit(tree, [])
    return result


def read(path):
    """`ancestors` of the Newick file `path`."""
    with open(path, encoding="utf-8") as treefile:
        return ancestors(treefile.read())


def read_json(path):
    """The ancestors from a file written by `main`: glottocode -> `[(glottocode, name), ...]`."""
    with open(path, encoding="utf-8") as jsonfile:
        return {glottocode: [tuple(a) for a in above] for glottocode, above in json.load(jsonfile).items()}


def main(argv=None):
    parser = argparse.ArgumentParser(description="The ancestors of every glottocode from the Newick tree of Glottolog, as JSON.")
    parser.add_argument("tree", help="tree_glottolog_newick.txt")
    parser.add_argument("output", help="the JSON file, e.g. ancestors.json")
    args = parser.parse_args(argv)
    result = read(args.tree)
    with open(args.output, "w", encoding="utf-8") as out:
        json.dump(result, out, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"{len(result)} glottocodes -> {args.output}")


if __name__ == "__main__":
    sys.exit(main())
