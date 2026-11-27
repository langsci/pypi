"""LaTeX escapes as Unicode: `caf\\'e` and `caf\\'{e}` become `café`, `Stra\\ss e` becomes `Straße`.

    from langsci.latex.accents import decode_accents, latex_to_unicode
    decode_accents(r"Gr\\"{o}\\ss e, na\\"\\i ve, \\v{s}")   # 'Grö\\ss e, naïve, š'   only the accent commands
    latex_to_unicode(r"Gr\\"{o}\\ss e, {\\o}rsted, \\l{}\\'od\\'z")   # 'Größe, ørsted, łódź'   accents, letters, braces around them gone

The accent commands of the text mode: the symbols \\' \\` \\^ \\" \\~ \\= \\. and the letters \\u \\v \\H \\c \\k \\r \\d \\b. The
argument is one letter, in braces or not (after a command made of a letter, a space must separate them: `\\v s`, as in TeX); `\\i` and `\\j`
stand for i and j under an accent. A letter and its accent are composed (NFC): `\\'{e}` is the single character é, `\\k{y}` is y with a
combining ogonek, where Unicode has no precomposed form. Accents on accents work (`\\'{\\"{o}}`).

`latex_to_unicode` also turns the letters that are commands into characters: \\o \\O \\ae \\AE \\oe \\OE \\aa \\AA \\l \\L \\ss \\i \\j
and the letters of the T1 encoding \\th \\TH \\dh \\DH \\ng \\NG \\dj \\DJ. As in TeX, the spaces after such a command belong to it
(`\\ss e` is `ße`; `\\ss{}e` too) and so does an empty group. A group that holds nothing but one such escape loses its braces: `{\\"o}` is `ö`.
In BibTeX braces protect capitals, so that is the right thing for the plain text of a reference, but not for a record that is
being normalised: those keep their braces (`decode_accents`).

Everything else is left as it is: other commands, `\\&`, `\\%`, `--`, `\\\\'a` (a line break, then a quote and an `a`), braces that
hold more than the escape.
"""

import re
import unicodedata

COMBINING = {
    "'": "\u0301",  # acute
    "`": "\u0300",  # grave
    "^": "\u0302",  # circumflex
    '"': "\u0308",  # diaeresis
    "~": "\u0303",  # tilde
    "=": "\u0304",  # macron
    ".": "\u0307",  # dot above
    "u": "\u0306",  # breve
    "v": "\u030c",  # caron
    "H": "\u030b",  # double acute
    "c": "\u0327",  # cedilla
    "k": "\u0328",  # ogonek
    "r": "\u030a",  # ring above
    "d": "\u0323",  # dot below
    "b": "\u0331",  # macron below
}

LETTERS = {
    "o": "ø", "O": "Ø", "ae": "æ", "AE": "Æ", "oe": "œ", "OE": "Œ", "aa": "å", "AA": "Å", "l": "ł", "L": "Ł", "ss": "ß",
    "i": "ı", "j": "ȷ",
    "th": "þ", "TH": "Þ", "dh": "ð", "DH": "Ð", "ng": "ŋ", "NG": "Ŋ", "dj": "đ", "DJ": "Đ",
}

_LETTER = r"(?:[^\W\d_]|\\[ij](?![A-Za-z]))"  # a letter, or \i, \j
_OPEN = r"(?P<open>\{[ \t]*)?"  # braces around the escape (the group is checked at the end: (?(open)...))
_CLOSE = r"(?(open)[ \t]*\})"
_ACCENT = re.compile(
    r"(?P<escaped>\\\\)"  # \\ is a line break: a quote after it is no accent command
    + "|" + _OPEN + r"\\(?P<macro>['`^\"~=.]|[uvHckrdb](?![A-Za-z]))"
    r"(?:\{[ \t]*(?P<braced>" + _LETTER + r")[ \t]*\}|[ \t]*(?P<bare>" + _LETTER + r"))" + _CLOSE
)
_LETTER_COMMAND = re.compile(
    r"(?P<escaped>\\\\)"
    + "|" + _OPEN + r"\\(?P<name>" + "|".join(sorted(LETTERS, key=len, reverse=True)) + r")(?![A-Za-z])(?:\{\}|[ \t]+)?" + _CLOSE
)


def _keep_or_drop_braces(match: re.Match, text: str, unwrap: bool) -> str:
    return text if unwrap or not match.group("open") else "{" + text + "}"


def _accent(unwrap: bool):
    def compose(match: re.Match) -> str:
        if match.group("escaped"):
            return match.group(0)
        letter = match.group("braced") or match.group("bare")
        if letter.startswith("\\"):
            letter = letter[1]  # \i and \j lose their dot under the accent
        composed = unicodedata.normalize("NFC", letter + COMBINING[match.group("macro")])
        return _keep_or_drop_braces(match, composed, unwrap)

    return compose


def _letter(match: re.Match) -> str:
    return match.group(0) if match.group("escaped") else LETTERS[match.group("name")]


def _until_stable(pattern: re.Pattern, replacement, text: str) -> str:
    while True:  # an escape can have another one as its argument: the inner one goes first
        decoded = pattern.sub(replacement, text)
        if decoded == text:
            return text
        text = decoded


def decode_accents(text: str) -> str:
    """The text with its accent commands replaced by the accented characters; braces around a command stay."""
    return _until_stable(_ACCENT, _accent(unwrap=False), text)


def latex_to_unicode(text: str) -> str:
    """The text with its accent commands and letter commands (\\ss, \\o, \\l, ...) as characters, and the braces around one such escape gone."""
    text = _until_stable(_ACCENT, _accent(unwrap=True), text)
    text = _until_stable(_LETTER_COMMAND, _letter, text)
    return _until_stable(_ACCENT, _accent(unwrap=True), text)  # an accent on a letter that was a command: \'\o
