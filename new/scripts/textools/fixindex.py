import sys

from langsci.latex.indextools import processfile

if __name__ == "__main__":
    """
    Fix the file main._dx in place (the original is kept as main._dx.bak), where the underscore
    represents an index type given in the argument.

    Index types are:
    a: author index
    s: subject index
    l: language index

    Examples:
    > python3 fixindex.py
    fixes the author index only (main.adx, backup main.adx.bak)
    > python3 fixindex.py a
    fixes the author index only (main.adx, backup main.adx.bak)
    > python3 fixindex.py l
    fixes the language index only (main.ldx, backup main.ldx.bak)
    > python3 fixindex.py lsa
    fixes all three index types (main.adx, main.ldx, main.sdx, each with a .bak backup)
    """

    indextypes = "a"
    basename = "main"
    try:
        indextypes = sys.argv[1]
        basename = sys.argv[2]
    except IndexError:
        pass
    for indextype in indextypes:
        processfile("%s.%sdx" % (basename, indextype))
