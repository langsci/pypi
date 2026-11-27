"""Transitive closure of the Wikidata subclass relation (P279).

Reads `superclasses.json` (written by `langsci.imtvault.wikidatagraph`) from the working
directory and writes `closure.csv` with one line `ancestor<TAB>distance<TAB>descendant` per
pair, sorted, for distance > 0. `langsci.imtvault.named_entities` reads that file.

The Wikidata ontology contains loops (a function is a subclass of a graph is a subclass of a
function, ...). Loops that are known and harmless are listed in `KNOWN_LOOPS`: the walk
does not enter these nodes as ancestors. Any *other* loop stops the run with
`OntologyLoopError`, so that a new loop is looked at by a human instead of being cut silently.
"""

import json

# nodes that loop back to themselves in their line of descendency: function, graph, multigraph, ...
KNOWN_LOOPS = [
    "Q141488",
    "Q11348",
    "Q2642629",
    "Q43229",
    "Q131265",
    "Q18957",
    "Q1387659",
    "Q2386338",
    "Q327333",
    "Q2659904",
    "Q895526",
    "Q536351",
    "Q211364",
    "Q17736",
    "Q147638",
    "Q8162",
    "Q2553138",
    "Q134219",
    "Q2041172",
    "Q1047213",
    "Q806750",
    "Q837171",
    "Q1643989",
    "Q820655",
    "Q84230",
    "Q178",
]

TREE_FILE = "superclasses.json"
CLOSURE_FILE = "closure.csv"


class OntologyLoopError(ValueError):
    """A subclass loop which is not listed in KNOWN_LOOPS"""


def closure(tree, knownloops=KNOWN_LOOPS):
    """Return the sorted list of (ancestor, distance, descendant), distance > 0.

    `tree` maps a Wikidata ID to `{"p279s": [parent IDs] or None, ...}`; every parent
    has to be a key of `tree` too. `distance` is the length of a path from descendant up
    to ancestor; a pair reachable by paths of different length appears once per length.
    """
    store = set()

    def process(branch):
        # branch holds the leaf on the right; towards the root we add ancestors on the left
        ego = branch[0]
        if ego == "novalue":  # wptools uses this string rather than None
            return
        for i, descendent in enumerate(branch):
            store.add((ego, i, descendent))
        parents = tree[ego]["p279s"]
        if parents is None:
            return
        for parent in parents:
            if parent:
                if parent in knownloops:
                    continue
                if parent in branch:
                    raise OntologyLoopError(
                        f"loop detected at {parent}: {' -> '.join(list(reversed(branch)) + [parent])}"
                    )
                process([parent] + branch)

    for leaf in tree:
        process([leaf])
    return sorted(line for line in store if line[1] > 0)


def main():
    with open(TREE_FILE, encoding="utf-8") as treefile:
        tree = json.load(treefile)
    with open(CLOSURE_FILE, "w", encoding="utf-8") as out:
        for line in closure(tree):
            out.write("%s\t%s\t%s\n" % line)


if __name__ == "__main__":
    main()
