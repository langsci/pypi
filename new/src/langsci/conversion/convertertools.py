"""
Tools for the conversion of docx/odt into tex: the converter backends (`CONVERTERS`), the ordered post-processing (`STEPS`),
the `Document` and the project zip. The backends are in `langsci.conversion.w2l`, the shared LangSci layer in `langsci.conversion.markup`.
"""

import re
import os
import shutil
import uuid
import codecs

from langsci.conversion import markup, pandoc, w2l

WD = "/tmp"
lspskeletond = os.path.join(os.path.dirname(__file__), "skeleton")  # the LangSci LaTeX skeleton of the package, without fonts (formerly /home/doc2tex/skeletonbase)
wwwdir = "/var/www/wlport"
W2L_LAYERS = w2l.W2lConverter.layers


CONVERTERS = {converter.name: converter for converter in (w2l.W2lConverter(), pandoc.PandocConverter())}


def convert(fn, wd=WD, tmpdir=False, converter="pandoc", key=None):
    """
    Convert a file in docx, doc or odt format to tex with the backend `converter` (a key of `CONVERTERS`)

    The working directory of the calling process is not changed (see the backend for the programs it runs and where).
    `key`: the author key of labels and picture names (the pandoc backend; without it the key is derived from the document).
    """
    backend = CONVERTERS[converter]
    return Document(**backend.convert(fn, wd, tmpdir, key)._asdict(), layers=backend.layers)


# The post-processing of the converted text, in the order in which it runs. "w2l" steps repair what Writer2LaTeX writes
# and go away with it; "shared" steps are the LangSci layer (`langsci.conversion.markup`) that every backend needs.
# The order is that of the former `Document.getModtext`: some w2l steps depend on shared steps having run before.
STEPS = (
    ("w2l", w2l.replace_w2l_macros),
    ("w2l", w2l.drop_w2l_cruft),
    ("w2l", w2l.drop_empty_formatting),
    ("w2l", w2l.lean_table_columns),
    ("w2l", w2l.simplify_multicolumns),
    ("w2l", w2l.style_environments_to_sections),
    ("w2l", w2l.collapse_row_breaks),
    ("shared", markup.citations_and_examples),
    ("shared", markup.subexamples),
    ("w2l", w2l.newline_to_row_break),
    ("shared", markup.captions_and_references),
    ("w2l", w2l.drop_frames_and_float_placement),
    ("shared", markup.table_rules),
    ("shared", markup.tabularx),
    ("w2l", w2l.hhline),
    ("w2l", w2l.drop_setcounter),
    ("w2l", w2l.word_lists_to_itemize),
    ("shared", markup.blank_line_hygiene_1),
    ("w2l", w2l.merge_formatting_chains),
    ("shared", markup.no_italics_in_gloss_lines),
    ("shared", markup.bold_and_small_caps_per_word),
    ("w2l", w2l.includegraphics),
    ("w2l", w2l.list_footnote_and_spacing_cleanup),
    ("w2l", w2l.drop_style_environments),
    ("w2l", w2l.enumerate_styles),
    ("shared", markup.blank_line_hygiene_2),
    ("w2l", w2l.empty_sections),
    ("shared", markup.example_hints_and_references_heading),
    ("shared", markup.reference_list),
)


def postprocess(text, layers=W2L_LAYERS):
    """`text` after the steps of `STEPS` that belong to `layers`, in order."""
    for layer, step in STEPS:
        if layer in layers:
            text = step(text)
    return text


# The LangSci packages that the text may need and what in the text asks for them. The lines go into chapter.tex commented out: the project
# (`localpackages.tex`) loads them for the whole volume, and a person who compiles the chapter alone removes the `%`.
PACKAGE_TRIGGERS = (
    ("langsci-optional", r"\\(?:lsptoprule|lspbottomrule|REF|uline|sout|biberror|ulp|ule|soutp|soute|oneline|centerfit|fittable|fitpagewidth|shadecell|longrule|tablevspace|largerpage)\b|\\begin\{(?:tabularx|fitverb|widetabular)\}"),
    ("langsci-gb4e", r"\\(?:ea|ex|z|gll|glll|glt)\b|\\begin\{exe\}"),
    ("langsci-plot", r"\\lspPie\b|\\begin\{axis\}"),
    ("langsci-textipa", r"\\textipa\b|\\begin\{IPA\}"),
    ("langsci-forest-setup", r"\\begin\{forest\}"),
    ("langsci-avm", r"\\begin\{avm\}|\\avm\b"),
)
_COMMENT = re.compile(r"(?<!\\)%.*")
_VERBATIM = re.compile(r"\\begin\{verbatim\}.*?\\end\{verbatim\}", re.DOTALL)


def required_packages(text):
    """The names of the packages of `PACKAGE_TRIGGERS` that `text` uses, in that order. Comments and verbatim blocks (the bibliography) do not count."""
    code = _COMMENT.sub("", _VERBATIM.sub("", text))
    return [name for name, trigger in PACKAGE_TRIGGERS if re.search(trigger, code)]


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
    LaTeX (escaped). `bibliography=False` leaves out `\\printbibliography` (a text without citations needs no biber run).
    The packages that the text needs (`required_packages`) are listed as `%\\usepackage{...}` after the document class."""
    postamble = PAPER_POSTAMBLE if bibliography else "\n\\end{document}"
    documentclass, rest = PAPER_PREAMBLE.split("\n", 1)
    packages = "".join(f"%\\usepackage{{{name}}}\n" for name in required_packages(text))
    return documentclass + "\n" + packages + rest.replace("\\title{Title}", "\\title{%s}" % title, 1) + text + postamble


def write_project_zip(chapter, skeletondir, outdir, workdir, original="", commands="", packages="", counters="", paper_chapter=False, media=None):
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
    if media and os.path.isdir(media):  # the pictures that the chapter includes as figures/KEY-N.ext
        shutil.copytree(media, os.path.join(localskeletond, "figures"), dirs_exist_ok=True)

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

    def __init__(self, commands, environments, packages, counters, text, layers=W2L_LAYERS, report=(), media=None, key="key"):
        self.commands = commands
        self.environments = environments
        self.packages = packages
        self.counters = counters
        self.text = text
        self.layers = layers
        self.report = tuple(report)  # lines for the person who converts (unknown styles, missing programs)
        self.media = media  # the directory of the pictures of the document, or None
        self.key = key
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
            media=self.media,
        )

    def getModtext(self):
        """postprocess the raw output of the converter: the steps of its layers (see `STEPS`), then the author key in the labels of the shared layer"""
        modtext = postprocess(self.text, self.layers)
        if self.key != "key":
            modtext = re.sub(r"\b(ex|tab|fig|sec):key:", rf"\1:{self.key}:", modtext)
        return modtext
