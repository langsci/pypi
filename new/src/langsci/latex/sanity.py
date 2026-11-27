"""
Check files of various types for conformity to Language Science Press guidelines.
Currently the following file types are checked:

* tex files from folder chapters/
* bib files 
* png/jpg files in forlder figures/

"""

import re
import glob
import fnmatch
import textwrap
import uuid
import unicodedata
import hashlib

from PIL import Image

from langsci.latex.texpatterns import CAPITALISED_BEFORE_YEAR


def _char_class(predicate) -> str:
    """The inside of a regular expression character class with every character of the Basic Multilingual Plane for which `predicate` is true, as ranges."""
    ranges: list[list[int]] = []
    for code in range(0x10000):
        if predicate(chr(code)):
            if ranges and code == ranges[-1][1] + 1:
                ranges[-1][1] = code
            else:
                ranges.append([code, code])
    return "".join(re.escape(chr(a)) if a == b else f"{re.escape(chr(a))}-{re.escape(chr(b))}" for a, b in ranges)


UPPER = _char_class(str.isupper)  # [A-Z] does not know Á, Ä, Ø, Σ, Ж
LOWER = _char_class(str.islower)
MARKS = _char_class(lambda c: unicodedata.category(c) == "Mn")  # a capital with a combining mark (A + U+0308)


class SanityError:
    """A record of a potentially problematic passage

    Attributes:
      filename (str): the path to the file where the error is found
      linenr (int): the number of the line where the error is found
      line (str): the full line under consideration
      offendingstring (str): the string which was identified as problematic
      msg (str): information on why this string was found problematic
      pre (str): left context of the offending string
      post (str): right context of the offending string
      ID (str): ID to uniquely refer to a given error in HTML-DOM
      name (str): hexadecimal string used for colour coding based on msg
      color (str): a rgb color string
      bordercolor (str): a rgb color string, which is darker than color
    """

    def __init__(self, filename, linenr, line, offendingstring, msg):
        self.filename = filename.split("/")[-1]
        self.linenr = linenr
        self.line = line
        self.offendingstring = offendingstring
        self.msg = msg
        self.pre = self.line.split(self.offendingstring)[0]
        try:
            self.post = self.line.split(self.offendingstring)[1]
        except IndexError:
            self.post = ""
        self.ID = uuid.uuid1()
        hash_input = msg
        if hash_input.startswith("uncommon character"):
            hash_input = "Uncommon character"
        self.name = str(int(hashlib.md5(str.encode(hash_input)).hexdigest(), 16))[-9:]
        self.color, self.bordercolor = self.get_colors()

    def get_colors(self):
        """
        compute rgb colors from msg
        """
        t = textwrap.wrap(self.name, 3)[-3:]
        red = int(t[0]) % 140 + 115
        green = int(t[1]) % 140 + 115
        blue = int(t[2]) % 140 + 115
        color = f"rgb({red},{green},{blue})"
        border_red = red - 15
        border_green = green - 15
        border_blue = blue - 15
        bordercolor = f"rgb({border_red},{border_green},{border_blue})"
        return color, bordercolor

    def __str__(self):
        return "{linenr}: …{offendingstring}… \t{msg}".format(**self.__dict__)


# A rule about prose (a dash between numbers) has no business inside tikz code (`\draw (0,0) -- (1-2,3)`), in the columns of `\cline{2-3}` and `\cmidrule(lr){2-3}`, in labels and references
# (`\label{ex:1-2}`), in citation keys or in file names. Code environments are tracked over lines; the arguments of those commands are blanked (with spaces of the same length, so
# that the offsets stay) before a prose rule looks at the line.
CODE_ENVIRONMENTS = "tikzpicture|axis|semilogxaxis|semilogyaxis|loglogaxis|polaraxis|groupplot|tikzcd|pgfpicture"
CODE_BEGIN = re.compile(r"\\begin\{(?:%s)\*?\}" % CODE_ENVIRONMENTS)
CODE_END = re.compile(r"\\end\{(?:%s)\*?\}" % CODE_ENVIRONMENTS)
NONPROSE_ARGUMENTS = re.compile(
    r"\\(?:cline|cmidrule|label|[A-Za-z]*(?:ref|REF)|includegraphics|input|include|includepaper|url|nolinkurl|href|doi|orcid|hypertarget|hyperlink)\*?(?:\[[^\]]*\]|\([^)]*\))*\{[^}]*\}"
)
URL = re.compile(r"(?:https?|ftp)://[^\s{}]+")  # an address typed into the text without \url
CITATION_COMMAND = r"\\cite[A-Za-z]*\*?(?:\[[^\]]*\])*"
# only the keys: `\citet[12-14]{a}` has a page range that is prose. A list of keys may be broken over lines: the closing brace can be missing
CITATION_KEYS = re.compile(CITATION_COMMAND + r"(?P<keys>\{[^}]*(?:\}|$))")
UNCLOSED_CITATION = re.compile(CITATION_COMMAND + r"\{[^}]*$")


def ends_inside_citation_keys(line: str, continued: bool = False) -> bool:
    """True if `line` ends in the middle of the keys of a citation (`\\citep{Mixdorff2000,Narusawa2002a`); `continued`: the line before did."""
    if continued:
        if "}" not in line:
            return True
        line = line.split("}", 1)[1]
    return UNCLOSED_CITATION.search(line) is not None


def mask_nonprose(line: str, continued: bool = False) -> str:
    """`line` with the arguments of `\\label`, `\\cline`, `\\cmidrule`, `\\ref` and its relatives, `\\includegraphics`, `\\url`, `\\href`, `\\orcid` ..., web addresses and the keys of citations
    replaced by spaces. `continued`: the line begins inside the keys of a citation (see `ends_inside_citation_keys`): they are masked up to the closing brace."""
    head = ""
    if continued:
        end = line.find("}")
        end = len(line) if end < 0 else end + 1
        head, line = " " * end, line[end:]
    line = NONPROSE_ARGUMENTS.sub(lambda m: " " * len(m.group(0)), line)
    line = URL.sub(lambda m: " " * len(m.group(0)), line)
    return head + CITATION_KEYS.sub(lambda m: m.group(0)[: m.start("keys") - m.start()] + " " * len(m.group("keys")), line)


YEAR_PATTERN = r"[ (][12][8901][0-9][0-9][^0-9]"


def year_after_a_word_that_is_no_author(line: str, match) -> bool:
    """True if the year of `match` (a space or parenthesis, then four digits) stands after a capitalised word that is no author: "In 1999", "November 2000"."""
    word = re.search(r"(\w+)$", line[: match.start(1)])
    return word is not None and word.group(1) in CAPITALISED_BEFORE_YEAR


class SanityFile:
    """A file with information about potentially problematic passages

    Attributes:
      filename (str): the path to the file
      content (str): the content of the file
      lines ([]str): the lines of the file
      errors ([]SanityError): the list of found errors

    """

    antipatterns = ()
    posnegpatterns = ()
    prose_patterns = frozenset()  # antipatterns that are about prose: they are not applied inside code environments and not to the arguments of \label, \cline, \ref ...
    exemptions = {}  # antipattern -> function(line, match) that is true when the match is no problem

    def __init__(self, filename):
        def get_name(key):
            try:
                return unicodedata.name(key)
            except ValueError:
                return "Low ASCII Control Character"

        self.filename = filename
        self.errors = []
        try:
            with open(filename, encoding="utf-8") as content:
                self.content = content.read()
        except UnicodeDecodeError:
            print(f"file {filename} is not in proper Unicode encoding")
            self.content = ""
            self.errors = [
                SanityError(
                    filename, 0, " ", " ", "file not in Unicode, no analysis possible"
                )
            ]
        self.lines =  self._removecomments(self.content).split("\n")
        # get a list of all characters outside of low ASCII range, together with their Unicode name
        self.uncommon_characters = sorted(
            [
                (k, get_name(k))
                for k in set(self.content)
                if ord(k) > 255 and k not in "‘’“…−–—””"
            ]
        )

    def _removecomments(self, s):
        """strip comments from file so that errors are not marked in comments"""

        # negative lookbehind
        try:
            result = re.sub("(?<!\\\\)%.*\n", "\n", s)
        except TypeError:
            print(f"{s} could not be regexed")
            return s
        return result

    def check(self):
        """
        check the file for errors
        """

        depth = 0  # how many code environments (tikzpicture, axis ...) are open
        in_keys = False  # the line begins inside the keys of a citation that was broken over lines
        for i, line in enumerate(self.lines):
            depth += len(CODE_BEGIN.findall(line))
            in_code = depth > 0
            depth = max(0, depth - len(CODE_END.findall(line)))
            continued, in_keys = in_keys, ends_inside_citation_keys(line, in_keys)
            if "\\chk" in line:  # the line is explicitely marked as being correct
                continue
            masked = None
            for antipattern, msg in self.antipatterns:
                subject = line
                if antipattern in self.prose_patterns:  # not for code, and not for the arguments of \label, \cline ...
                    if in_code:
                        continue
                    masked = mask_nonprose(line, continued) if masked is None else masked
                    subject = masked
                exempt = self.exemptions.get(antipattern)
                for m in re.finditer(f"({antipattern})", subject):
                    if exempt is not None and exempt(subject, m):
                        continue
                    g = m.group(1)
                    if g != "":
                        self.errors.append(SanityError(self.filename, i, line, g, msg))
                    break  # one report per rule and line
            for positivepattern, negativepattern, msg in self.posnegpatterns:
                posmatch = re.search(f"({positivepattern})", line)
                if posmatch is None:
                    continue
                # a potential incorrect behaviour is found, but could be saved
                # by the presence of additional material
                g = posmatch.group(1)
                negmatch = re.search(negativepattern, line)
                if (
                    negmatch is None
                ):  # the match required to make this line correct is not found
                    self.errors.append(SanityError(self.filename, i, line, g, msg))

        for ch in self.uncommon_characters:
            self.errors.append(
                SanityError(self.filename, 0, "", ch[0], f"uncommon character: {ch[1]}")
            )

    def get_uncommon_chars(self):
        """
        return the list of uncommon characters
        """

        for ch in self.uncommon_characters:
            return f"The following uncommon characters were found:\n{ch[0]}:{ch[1]}"


class TexFile(SanityFile):
    """
    A tex file to be checked

    Attributes:
      antipatterns (str[]): a list of 2-tuples consisting of a string
                            to match and a message to deliver if the string is found
      posnegpatterns (str[]): a list of 3-tuples consisting a pattern to match,
                            a pattern NOT to match, and a message
      filechecks: currently unused #TODO
    """

    antipatterns = (
        (
            r" et al.",
            "Please use the citation commands \\citet and \\citep",
        ),
        (r"setfont", "You should not set fonts explicitely"),  # no font definitions
        (
            r"\\(small|scriptsize|footnotesize)",
            "Please consider whether changing font sizes manually is really a good idea here",
        ),
        (
            r"([Tt]able|[Ff]igure|[Ss]ection|[Pp]art|[Cc]hapter\() *\\ref",
            "It is often advisable to use the more specialized commands \\tabref,\
\\figref, \\sectref, and \\REF for examples",
        ),  # no \ref
        # ("",""),      #\ea\label
        # ("",""),      #\section\label
        (r" \\footnote", "Footnotes should not be preceded by a space"),
        # ("",""),      #footnotes end with .
        (
            r"\[[0-9]+,[0-9]+\]",
            "Please use a space after the comma in lists of numbers ",
        ),  # no 12,34 without spacing
        (
            r"\([^)]+\\cite[pt][^)]+\)",
            "In order to avoid double parentheses, it can be a good idea\
 to use \\citealt instead of \\citet or \\citep",
        ),
        ("([0-9]+-[0-9]+)", "Please use -- for ranges instead of -"),
        (r"[0-9]+ *ff", "Do not use ff. Give full page ranges"),
        (r"[^-]---[^-]", "Use -- with spaces rather than ---"),
        (r"tabular.*\|", "Vertical lines in tables should be avoided"),
        (r"\\hline", "Use \\midrule rather than \\hline in tables"),
        (
            r"\\gl[lt] *[a-z].*[\.?!] *\\\\ *$",
            "Complete sentences should be capitalized in examples",
        ),
        (r"\\glt * ``", "Use single quotes for translations."),
        # title case after the first word of a section title: a capital, a lower case letter (Á, Ä, Σ, Ж count as capitals, not only A-Z), acronyms like DP are not title case
        (r"\\(?:sub)*section\*?\{[^}]+\s[" + UPPER + "][" + MARKS + "]*[" + LOWER + "]", "Only capitalize this if it is a proper noun"),
        (
            YEAR_PATTERN,
            "Please check whether this should be part of a bibliographic reference",
        ),
        (
            r"(?<!\\)[A-Z]{3,}.*\\\\",
            "Use \\textsc{smallcaps} instead of ALLCAPS if this is a grammatical category",
        ),
        (
            r"(?<![0-9])[?!;\.,][A-Z]",
            # negative lookbehind for numbers because of lists of citation keys
            "Please use a space after punctuation (or use smallcaps in abbreviations)",
        ),
        (
            r"\\textsuperscript\{w\}",
            "Please use Unicode ʷ for labialization instead of superscript w",
        ),
        (
            r"\\textsuperscript\{j\}",
            "Please use Unicode ʲ for palatalization instead of superscript j",
        ),
        (
            r"\\textsuperscript\{h\}",
            "Please use Unicode ʰ for aspiration instead of superscript h",
        ),
        (
            r"\\textipa",
            "Do not use the tipa package. Use Unicode or the package langsci-textipa",
        ),
        (
            r"\\(underline|uline|ul)\{",
            "Please do not use underlining. Consult with support if you really need it",
        ),
        (
            r"\\(caption|chapter|(sub)*section|(sub)?paragraph)\*?(\[[^\]\n]*\])?\{(?:[^{}\n]|\{[^{}\n]*\})*\\footnote",
            "The guidelines do not allow footnotes in section titles or captions. Move the note into the text",
        ),
        (
            r"""quote}[\s]*['’’'‘’'‘'′ʼ´ʹʻˈʹ՚＇‛"“”]""",
            "Please do not use quotation marks for indented quotes",
        ),
        (
            r"\\begin\{tabular\}\[c\]\{l\}",
            "Please do not use nested tables. Get in touch with support",
        ),
        (
            r"\\begin\{minipage\}",
            "Please do not use minipages. Get in touch with support",
        ),
        (
            r"\\vspace",
            "Please do not manually adjust vertical spacing.\
            This will be done during final typesetting by the LangSci office",
        ),
        (
            r"\\hspace",
            "Please do not manually adjust horizontal spacing.\
            This will be done during final typesetting by the LangSci office",
        ),
        (
            r"\\(newpage|pagebreak|clearpage|FloatBarrier)",
            "Please do not manually adjust page breaks.\
            This will be done during final typesetting by the LangSci office",
        ),
        (
            r"{table}\[[hH!]+\]",
            "All table positioning will be done during final typesetting. [h] and [H] will be removed then. There is no way to make sure that this table will be positioned exactly here."
        ),
        (
            r"{figure}\[[hH!]+\]",
            "All figure positioning will be done during final typesetting. [h] and [H] will be removed then. There is no way to make sure that this figure will be positioned exactly here."
        ),
        (
            r"\[hbtp\]",
            "[hbtp] is meaningless. It is entered by some automatic conversion programs and can be removed"
        ),
        (
            r"\[htbp\]",
            "[htbp] is meaningless. It is entered by some automatic conversion programs and can be removed"
        ),
        (
            r"\\centering",
            "Floats are automatically centered in LangSci books, so this command is probably redundant"
        ),
    )

    # the dash rules and the punctuation rule: not in tikz code, not in \cline{2-3}, \label{ex:1-2}, \url, \orcid, web addresses, citation keys (`\citet{Pierrehumbert.Pierrehumbert1990}`) ...
    prose_patterns = frozenset({"([0-9]+-[0-9]+)", r"[^-]---[^-]", r"(?<![0-9])[?!;\.,][A-Z]"})
    exemptions = {YEAR_PATTERN: year_after_a_word_that_is_no_author}  # "In 1999", "November 2000": a capitalised word that is no author

    posnegpatterns = (
        (
            r"\\[sub]*section\{",
            r"\\label",
            "All sections should have a \\label. This is not necessary for subexamples.",
        ),
        # (r"\\ea.*",r"\label","All examples should have a \\label"),
        (
            r"\\gll\W+[A-Z]",
            r"[\.?!][ }]*\\\\ *$",
            "All vernacular sentences should end with punctuation",
        ),
        (
            r"\\glt\W+[A-Z]",
            r"[\.?!][}\\]*['’”ʼ]",
            "All translated sentences should end with punctuation",
        ),
    )

    filechecks = (
        # ("",""),    #src matches #imt
        # ("",""),     #words
        # ("",""),     #hyphens
        # ("",""),    #tabulars have lsptoprule
        # ("",""),    #US/UK
    )


# year not in order in multicite


class BibFile(SanityFile):
    """
    A bib file to be checked

    Attributes:
      antipatterns (str[]): a list of 2-tuples consisting of a string to
                        match and a message to deliver if the string is found
    """

    antipatterns = (
        (
            r"[Aa]ddress\s*=.*[,/&] *[^ ]",
            "No more than one place of publication.\
 No indications of countries or provinces",
        ),
        (
            r"[Aa]ddress\s*=.* and .*", 
            "No more than one place of publication."
        ),
        (
            r"([Bb]ook)?[Tt]itle\s*=\s*(?!{{.*}} *,? *$)(?!.*}} *,? *$).*?(?:---|--|–|—|:) +(?<!{)[a-zA-Z]+",
            "Subtitles should be capitalized. In order to protect the capital\
 letter, enclose it in braces {}",
        ),
        (
            r"([Aa]uthor|[Ee]ditor)\s*=.*(?<=(and|AND|..[,{]))\s*[A-Z]\..*",
            "Full names should be given. Only use abbreviated names if they\
 are known to prefer this. It is OK to use middle initials",
        ),
        (
            r"([Aa]uthor|[Ee]ditor)\s*=.* et al",
            "Do not use et al. for authors/editors. List all names",
        ),
        (
            r"([Aa]uthor|[Ee]ditor)\s*=.*&.*", 
            "Use 'and' rather than & in the bib file"
        ),
        (
            r"([Bb]ook)?[Tt]itle\s*=(.* )?[IVXLCDM]*[IVX]+[IVXLCDM]*[\.,\) ]",
            "To capitalize Roman numerals, enclose them in braces {}",
        ),
        (
            r"\.[A-Z]", 
            "Please use a space after a period or an abbreviated name"
        ),
        (
            r"([Aa]uthor|[Ee]ditor)\s*=\s*[{\"]\s*[A-Z]\.\s+.*",
            "Full names should be given. Only use abbreviated names if they\
 are known to prefer this. It is OK to use middle initials",
        ),
        (
            r"(.*)\s+-\s+(\w+)",            
            "Check hyphen or en dash (--)."
        ),
        (
            r"[Ss]eries\s*=\s*[{\"]\s*[a-z].*",
            "Series should start with a capital."
        ),
        (
            r'[Ss]eries\s*=\s*[{"]\s*[A-Z][^\s]*(?:\s+[a-z0-9(][^\s]*)+\s*[}"]\s*,?\s*$',
            "Capitalize series in headline case, not sentence case,"
        ),
        (
            r"[Jj]ournal\s*=\s*[{\"][a-z].*",
            "Journal should start with a capital."
        ),
        (
            r'[Jj]ournal\s*=\s*[{"]\s*[A-Z][^\s]*(?:\s+[a-z0-9(][^\s]*)+\s*[}"]\s*,?\s*$',
            "Capitalize journal in headline case, not sentence case,"
        ),
        (
            r"([Bb]ook)?[Tt]itle\s*=.*(?<!\w)\{*[Vv]\}*(?:olume|ol\.?)\}*\s+[IVXLCDM0-9\{\}]+\s*[\}\)\",]?\s*$",
            "Use volume = {}, for title volume information without a subtitle",
        ),
        (
            r"([Bb]ooktitle|[Tt]itle|[Ss]eries|[Jj]ournal)\s*=\s*[\"\{].*[,:;\-–—]\s*[\"\}]\s*,?\s*$",
            "Title should not end with comma, colon, semicolon, or dash"
        ),
        (
            r"([Vv]olume|[Nn]umber|[Pp]ages|[Yy]ear|[Aa]ddress|[Pp]ublisher|[Ss]chool|[Aa]uthor|[Ee]ditor|[Tt]ype|[Hh]owpublished|[Nn]ote|[Aa]ddendum)\s*=\s*[\"\{].*[,:;\-–—]\s*[\"\}]\s*,?\s*$",
            "Field should not end with comma, colon, semicolon, or dash"
        ),
    )

    posnegpatterns = []


class ImgFile():
    """
    An image file to be checked
    """

    def __init__(self, filename):
        self.filename = filename
        self.errors = []
        self.spellerrors = []
        self.latexterms = []

    def check(self):
        """
        retrieve the resolution of the image and output an error
        message if it is too low
        """

        try:
            with Image.open(self.filename) as img:
                pass
        except IOError:
            print("could not open", self.filename)
            return
        try:
            x, y = img.info["dpi"]
            if x < 72 or y < 72:
                print("low res for", self.filename.split)
                self.errors.append(
                    SanityError(
                        self.filename,
                        "",
                        "",
                        "low resolution",
                        f"{x}x{y}dpi, required 300",
                    )
                )
        except KeyError:
            x, y = img.size
            if x < 1500:
                estimatedresolution = x / 5
                print(
                    f"resolution of {self.filename.split('/')[-1]} when \
printed full with: {estimatedresolution}. Required: 300"
                )
                self.errors.append(
                    SanityError(
                        self.filename,
                        "low resolution",
                        " ",
                        " ",
                        f"estimated {estimatedresolution}dpi, required 300",
                    )
                )


class SanityDir:
    """
    A directory with various files to be checked
    """

    def __init__(self, dirname, ignorecodes):
        self.dirname = dirname
        self.ignorecodes = ignorecodes
        self.texfiles = self.findallfiles("tex")
        self.bibfiles = self.findallfiles("bib")
        self.imgfiles = self.findallfiles("png") + self.findallfiles("jpg")
        self.texterrors = {}
        self.imgerrors = {}

    def findallfiles(self, extension):
        """
        find all files in or below the current directory with a given extension

        args:
          extension (str):  the extension to be looked for

        returns:
          a list of paths for the retrieved filescd -
        """

        matches = []
        localfiles = glob.glob(f"{self.dirname}/local*") + glob.glob(
            f"{self.dirname}/main.tex"
        )
        chapterfiles = glob.glob(f"{self.dirname}/chapters/*tex")
        imgfiles = glob.glob(f"{self.dirname}/figures/*")
        for filename in fnmatch.filter(
            localfiles + chapterfiles + imgfiles, f"*.{extension}"
        ):
            matches.append(filename)
        return sorted(matches)

    def printErrors(self):
        """
        Print all identified possible errors with metadata (filename, line number, reason
        """
        for filename in sorted(self.texterrors):
            fileerrors = self.texterrors[filename]
            print(
                f"""
{70 * '='}
{filename}, {len(fileerrors)} possible errors found.
Suppressing {len(self.ignorecodes)} error codes: {','.join(self.ignorecodes)}
{70 * '='}"""
            )
            for e in fileerrors:
                if e.name not in self.ignorecodes:
                    print("    ", e.name, e)
        for filename, fileerrors in self.imgerrors.items():
            for e in fileerrors:
                print(filename)
                print("    ", e)

    def check(self):
        """
        Check all files in the directory
        """

        for tfilename in self.texfiles:
            try:
                t = TexFile(tfilename)
            except AttributeError:
                print(tfilename)
                continue
            t.check()
            self.texterrors[tfilename] = t.errors
        for bfilename in self.bibfiles:
            b = BibFile(bfilename)
            b.check()
            self.texterrors[bfilename] = b.errors
        for ifilename in self.imgfiles:
            imgf = ImgFile(ifilename)
            imgf.check()
            self.imgerrors[ifilename] = imgf.errors
