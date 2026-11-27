"""One interlinear glossed example (`\\gll`) as the dict that goes into the JSON for the example store.

The attributes of `gll` are the keys of the JSON, see `langsci.imtvault.schema` for their meaning.
Everything that needs a network service is injectable, so that the class can be used offline:

- `lookups`: a `GlottologLookups` (default: the live Glottolog, cached per process), used when `glottocode` is given;
- `entity_finder` / `parent_entity_finder`: functions `text -> [{"wdid", "label"}]` and `entities -> [...]`
  (default: the NERD service and the closure file of `langsci.imtvault.named_entities`).
"""

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache

from langsci.catalog.titlemapping import ID_to_title as titlemapping
from langsci.imtvault.imtvaultconstants import (
    BRACESPATTERN,
    CITATION,
    ENDINGQUOTE,
    INDEXCOMMANDS,
    LABELCOMMANDS,
    LGRPATTERN_LOWER,
    LGRPATTERN_UPPER,
    LGRPATTERN_UPPER_LOWER,
    STARTINGQUOTE,
    TEXREPLACEMENTS,
    TEXSTYLEENVIRONMENT,
    TEXTARGYANKS,
    TEXTEXT,
)
from langsci.imtvault.named_entities import get_entities, get_parent_entities
from langsci.imtvault.providers import doc_url, spdx
from langsci.latex.accents import decode_accents
from langsci.resources.macroareas import macroarea_d
from langsci.services import webglottolog


SMALLCAPS = re.compile(r"\\textsc\{([-=.:a-zA-Z0-9)(/\[\]]+?)\}")

ALLCAPS = re.compile(r"([-=.:A-Z0-9)(/\[\]]+)")

# an abbreviation in a gloss: capital letters and digits, at least one capital letter ("3PL", "SG")
ABBREVIATION = re.compile(r"[A-Z0-9]*[A-Z][A-Z0-9]*")

LICENCE_URL = "https://creativecommons.org/licenses/by/4.0"


class ExampleError(ValueError):
    """The example cannot be turned into a record (for example: different numbers of source and gloss words)."""


@dataclass(frozen=True)
class GlottologLookups:
    """The Glottolog services used for the language fields of an example; replace them to work offline.

    Each field is a function of a glottocode, except `glottocode` (a language name -> glottocode, `None` or `False`
    if there is no unique one).
    """

    glottocode: Callable[[str], str | None | bool]
    name: Callable[[str], str]
    iso: Callable[[str], str]
    countries: Callable[[str], list]  # [{"ISO3166": "KE", "label": "Kenya"}, ...]
    coords: Callable[[str], tuple | list]  # (longitude, latitude) or empty
    ancestors: Callable[[str], list]  # [{"id": glottocode, "label": name}, ...], top family first


@cache
def web_lookups() -> GlottologLookups:
    """The live Glottolog; every answer is remembered for the lifetime of the process."""
    return GlottologLookups(
        glottocode=cache(webglottolog.string2glottocode),
        name=cache(webglottolog.glottocode2name),
        iso=cache(webglottolog.glottocode2iso),
        countries=cache(webglottolog.glottocode2countries),
        coords=cache(webglottolog.glottocode2geocoords),
        ancestors=cache(webglottolog.glottocode2ancestors),
    )


def macroareas_of(countries):
    """Macro areas of a list of `{"ISO3166": ..}` in the order of the countries, without repetitions."""
    areas = []
    for country in countries:
        area = macroarea_d.get(country["ISO3166"])
        if area is not None and area not in areas:
            areas.append(area)
    return areas


class gll:
    def __init__(
        self,
        presource,
        glottocode,
        src,
        imt,
        trs,
        filename=None,
        book_metalanguage="stan1293",
        provider="langsci",
        rightsholder=None,
        abbrkey=None,
        analyze=False,
        extract_entities=False,
        extract_parent_entities=False,
        categories="smallcaps",
        nercache=None,
        external_ID=None,
        provided_citation=None,
        lookups=None,
        entity_finder=None,
        parent_entity_finder=None,
    ):
        """
        presource: the line before `\\gll` (may carry `\\cite`); src, imt, trs: source line, gloss line (words
        separated by TAB) and translation line (all TeX).
        glottocode: of the language of the example (`""`/None: unknown, no language fields).
        filename: `<...>/<book ID>/<file>.tex`; the directory name is the book ID (`doc_ID`).
        book_metalanguage: glottocode of the metalanguage of the book (the catalog gives the ISO code).
        rightsholder: the citation string of the book; no attribute if None (then the record is not valid).
        abbrkey: abbreviation -> expansion of the book; only the abbreviations of this gloss line are kept.
        categories: "smallcaps": the `\\textsc{}` arguments of the gloss line; "allcaps": the capitalized parts of the bare gloss words.
        """
        self.set_licence(LICENCE_URL)
        self.doc_ID = int(filename.split("/")[-2])
        self.provider = provider
        url = doc_url(provider, self.doc_ID)
        if url is not None:  # a provider that is not in providers.csv has none: the caller has to deal with that
            self.doc_URL = url
        if provider == "langsci":
            self.book_title = titlemapping.get(self.doc_ID)
        if rightsholder is not None:
            self.rightsholder = rightsholder
        self.book_metalanguage = book_metalanguage
        self.entities = []
        self.parententities = []
        srcwordstex = self.strip_tex_comment(src).split("\t")
        imtwordstex = [
            self.resolve_lgr(i) for i in self.strip_tex_comment(imt).split("\t")
        ]
        if len(srcwordstex) != len(imtwordstex):
            raise ExampleError(
                "number of words don't match in\n%s\n%s" % (srcwordstex, imtwordstex)
            )
        self.srcwordsbare = [self.striptex(w) for w in srcwordstex]
        self.imtwordsbare = [self.striptex(w, sc2upper=True) for w in imtwordstex]
        if categories == "smallcaps":
            self.categories = self.tex2categories(imt)
        else:
            self.categories = self.allcaps2categories(" ".join(self.imtwordsbare))
        used = {a for w in self.imtwordsbare for a in ABBREVIATION.findall(w)}
        self.abbrkey = {a: v for a, v in (abbrkey or {}).items() if a in used}
        imt_html = "\n".join(
            [
                '\t<div class="imtblock">\n\t\t<div class="srcblock">'
                + self.tex2html(t[0])
                + '</div>\n\t\t<div class="glossblock">'
                + self.tex2html(t[1], abbrkey=self.abbrkey)
                + "</div>\n\t</div>"
                for t in zip(srcwordstex, imtwordstex)
            ]
        )
        self.html = f'<div class="imtblocks">\n{imt_html}\n</div>\n'
        if external_ID:
            self.ID = external_ID
        else:
            self.ID = "%s%s-%s" % (
                provider or "",
                self.doc_ID,
                hashlib.sha256(" ".join(self.srcwordsbare).encode("utf-8")).hexdigest()[
                    :10
                ],
            )
        self.clength = len(src)
        self.wlength = len(self.srcwordsbare)

        self.citation = None
        if provided_citation is not None:
            self.citation = provided_citation
        else:
            match = CITATION.search(presource) or CITATION.search(trs)
            if match:
                self.citation = match.group(2)
        self.trs = trs.replace("\\\\", " ").strip()
        try:
            if self.trs[0] in STARTINGQUOTE:
                self.trs = self.trs[1:]
            if self.trs[-1] in ENDINGQUOTE:
                self.trs = self.trs[:-1]
            self.trs = self.strip_tex_comment(self.trs)
            self.trs = self.striptex(self.trs)
            self.trs = self.trs.replace("()", "")
        except IndexError:  # s is  ''
            pass
        m = CITATION.search(self.trs)
        if m is not None:
            if m.group(2) != "":
                self.trs = (
                    re.sub(CITATION, r"(\2: \1)", self.trs)
                    .replace("[", "")
                    .replace("]", "")
                )
            else:
                self.trs = re.sub(CITATION, r"(\2)", self.trs)

        if glottocode:
            self.set_language(glottocode, lookups or web_lookups())

        if analyze:
            self.analyze()
        if extract_entities:
            if entity_finder is None:
                nercache = {} if nercache is None else nercache

                def entity_finder(text):
                    return get_entities(text, nercache=nercache)

            self.entities = entity_finder(self.trs)
        if extract_parent_entities:
            self.parententities = (parent_entity_finder or get_parent_entities)(
                self.entities
            )

    def set_licence(self, url):
        """The licence of the example: its URL as `licence` and, for a Creative Commons licence, its SPDX identifier as `licence_spdx`."""
        self.licence = url
        identifier = spdx(url)
        if identifier is None:
            self.__dict__.pop("licence_spdx", None)
        else:
            self.licence_spdx = identifier

    def set_language(self, glottocode, lookups):
        """The language fields; they are all set or (if `glottocode` is empty) none."""
        self.language_glottocode = glottocode
        self.language_name = lookups.name(glottocode)
        self.language_iso6393 = lookups.iso(glottocode)
        self.ancestors = list(lookups.ancestors(glottocode))
        self.coords = list(lookups.coords(glottocode))
        self.countries = list(lookups.countries(glottocode))
        self.macroareas = macroareas_of(self.countries)

    def strip_tex_comment(self, s):
        return re.split(r"(?<!\\)%", s)[0].replace(r"\%", "%")

    def resolve_lgr(self, s):
        s = re.sub(LGRPATTERN_UPPER, r"\1", s)
        for m in LGRPATTERN_LOWER.findall(s):
            g = m[0]
            s = re.sub(r"\\%s(?![a-zA-Z])" % g, g.upper(), s)
        for m in LGRPATTERN_UPPER_LOWER.findall(s):
            g = m[0]
            s = re.sub(r"\\%s(?![a-zA-Z])" % g, g.upper(), s)
        return s


    def tex2html(self, s, abbrkey={}):
        result = self.striptex(s, html=True)
        # repeated for nested  \textsomething{\textsomethingelse{}}
        result = TEXTEXT.sub('<span class="\\1">\\2</span>', result)
        result = TEXTEXT.sub('<span class="\\1">\\2</span>', result)
        result = TEXTEXT.sub('<span class="\\1">\\2</span>', result)
        allcaps_strings = re.findall('[A-Z][A-Z]+', result)
        for allcaps_string in allcaps_strings:
            expansion = abbrkey.get(allcaps_string)
            if expansion:
                result =  re.sub(f'(?<![A-Z]){allcaps_string}(?![A-Z])', f"<span class='abbr'>{allcaps_string}<span class='abbrexpansion'>{expansion}</span></span>", result)
        return result


    def striptex(self, s, sc2upper=False, html=False):
        result = decode_accents(s)
        if sc2upper:
            for m in re.findall(r"\\textsc{([-\.:=<> a-zA-Z0-9]*?)}", result):
                result = result.replace("\\textsc{%s}" % m, m.upper())
        result = re.sub(INDEXCOMMANDS, "", result)
        result = re.sub(LABELCOMMANDS, "", result)
        result = re.sub(TEXSTYLEENVIRONMENT, r"\1", result)
        for r in TEXREPLACEMENTS:
            result = result.replace(*r)
        for r in TEXTARGYANKS:
            result = re.sub(r"\\%s{.*?}" % r, "", result)
        result = re.sub(r"\\footnote{[^}{]*}", "", result)
        # add " " in front of string so that lookbehind matches if at beginning of line
        result = re.sub(BRACESPATTERN, r"\1", " " + result)[1:]
        # strip "\ " (latex protected space)
        result = re.sub(r"(?<!\\)\\ ", " ", result)
        if html:  # keep \textbf, \texit for the time being, to be included in <span>s
            return result
        else:
            # repeat  for nested  \textsomething{\textsomethingelse{}}
            result = re.sub(TEXTEXT, "\\2", result)
            result = re.sub(TEXTEXT, "\\2", result)
            result = re.sub(BRACESPATTERN, r"\1", " " + result)[1:]
            return re.sub(TEXTEXT, "\\2", result)

    def tex2categories(self, s):
        d = {}
        smallcaps = SMALLCAPS.findall(s)
        for sc in smallcaps:
            cats = re.split(r"[-=.:0-9)(/\[\]]", sc)
            for cat in cats:
                d[cat] = True
        return sorted(list(d.keys()))

    def allcaps2categories(self, s):
        d = {}
        # allcaps = re.findall("([-=.:A-Z0-9)(/\[\]]+)", s)
        allcaps = ALLCAPS.findall(s)
        for ac in allcaps:
            cats = re.split(r"[-=.:0-9)(/\[\]]", ac)
            for cat in cats:
                if cat != "":
                    d[cat] = True
        # print(d)
        return sorted(list(d.keys()))

    # def json(self):
    # print(json.dumps(self.__dict__, sort_keys=True, indent=4))

    # def __str__(self):
    # return "%s\n%s\n%s\n" % (self.srcwordshtml, self.imtwordshtml, self.trs)

    def analyze(self):
        if " and " in self.trs:
            self.coordination = "and"
        if " or " in self.trs:
            self.coordination = "or"
        if " yesterday " in self.trs.lower():
            self.time = "past"
        if " tomorrow " in self.trs.lower():
            self.time = "future"
        if " now " in self.trs.lower():
            self.time = "present"
        if " want" in self.trs.lower():
            self.modality = "volitive"
        if " not " in self.trs.lower():
            self.polarity = "negative"
