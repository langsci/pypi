"""langsci.latex.accents: LaTeX accent commands become Unicode characters, everything else stays."""

import pytest

from langsci.latex.accents import decode_accents, latex_to_unicode


@pytest.mark.parametrize(
    "source, expected",
    [
        (r"caf\'e", "café"),
        (r"caf\'{e}", "café"),
        (r"caf\' e", "café"),
        (r"\`{a}\^{e}\"{o}\~{n}\={u}", "àêöñū"),
        (r"\.{z}\.I", "żİ"),
        (r"\u{g}\v{s}\v{C}\H{o}\c{c}\c{S}", "ğšČőçŞ"),
        (r"\k{a}\k{e}\r{a}\d{s}\b{n}", "ąęåṣṉ"),
        (r"Gr\"o\ss e", "Grö\\ss e"),  # \ss is not an accent
        (r"\'{E}\'{x}", "Éx́"),  # no precomposed x with acute: letter and combining mark
        (r"\'{ɛ}\~{ŋ}", "ɛ́ŋ̃"),
        (r"\'{ë}", "ë́"),
    ],
)
def test_the_accent_commands_of_the_text_mode(source, expected):
    assert decode_accents(source) == expected


def test_a_letter_and_its_accent_are_one_character_where_unicode_has_one():
    assert decode_accents(r"\'{e}") == "\u00e9"
    assert decode_accents(r"\v{s}") == "\u0161"


@pytest.mark.parametrize("source, expected", [(r"\'{\i}", "í"), (r"\"\i", "ï"), (r"\^{\i}", "î"), (r"\v{\j}", "ǰ"), (r"\.{\i}", "i̇")])
def test_dotless_i_and_j_lose_their_dot_under_an_accent(source, expected):
    assert decode_accents(source) == expected


def test_the_letter_after_a_command_made_of_a_letter_needs_a_space_as_in_tex():
    assert decode_accents(r"\v s \u a \c c") == "š ă ç"
    assert decode_accents(r"\ua \vs \cc \dots \cite{x} \bf \rm") == r"\ua \vs \cc \dots \cite{x} \bf \rm"


def test_an_accent_can_stand_on_an_accented_letter():
    assert decode_accents(r"\'{\"{o}}") == "ö\u0301"
    assert decode_accents(r"\'\"o") == "ö\u0301"


def test_braces_around_the_accent_command_stay_for_the_caller_to_strip():
    assert decode_accents(r"{\'e}") == "{é}"
    assert decode_accents(r"{\'{e}}") == "{é}"


def test_a_line_break_followed_by_a_quote_is_no_accent_command():
    assert decode_accents(r"a\\'e") == r"a\\'e"
    assert decode_accents(r"a\\\'e") == "a\\\\é"  # a line break, then \'e


@pytest.mark.parametrize(
    "source",
    [
        "\\'", "\\'{}", "\\'{ee}", "\\'{ }", "\\'{e", "\\'\ne", "\\'1", "\\'{1}", "\\~{}n",
        r"\o \ae \i \l \textsc{ab} \textipa{e} \t{oo} \newtie $x$", "plain text, ǵ and é",
    ],
)
def test_what_is_no_accent_command_is_left_alone(source):
    assert decode_accents(source) == source


def test_accents_in_a_longer_text_with_other_commands():
    source = "\\textit{Pr\\'esident} and \\textsc{caf\\'e}\n\\footnote{Sch\\\"on}"
    assert decode_accents(source) == "\\textit{Président} and \\textsc{café}\n\\footnote{Schön}"


@pytest.mark.parametrize(
    "source, expected",
    [
        (r"Stra\ss e", "Straße"),  # the space belongs to the command, as in TeX
        (r"Stra\ss{}e", "Straße"),
        (r"\o rsted, \O{}ster, {\o}rsted", "ørsted, Øster, ørsted"),
        (r"\l{}\'od\'z, \L{}\'od\'z", "łódź, Łódź"),
        (r"\ae\AE\oe\OE\aa\AA", "æÆœŒåÅ"),
        (r"\th\TH\dh\DH\ng\NG\dj\DJ", "þÞðÐŋŊđĐ"),
        (r"\i \j", "ıȷ"),
        (r"\'\o", "ǿ"),  # an accent on a letter that is a command
        (r"Sch{\"o}n, {\'{e}}t{\'e}, na{\"\i}ve", "Schön, été, naïve"),
        (r"{\"O}sterreich {\v{S}}", "Österreich Š"),
    ],
)
def test_latex_to_unicode_has_the_letters_and_drops_the_braces_of_one_escape(source, expected):
    assert latex_to_unicode(source) == expected


@pytest.mark.parametrize(
    "source",
    [
        r"\ssi \textit{x} \label{a} \item \lambda \ldots \ob \thanks{x}",  # commands that only start like a letter command
        r"Smith \& Jones, 10\% -- 20\%",
        r"{\textit{x}} {A}",
        r"a\\o b \\ss",  # a line break, then a letter
    ],
)
def test_latex_to_unicode_leaves_other_commands_alone(source):
    assert latex_to_unicode(source) == source


def test_braces_that_hold_more_than_the_escape_stay():
    assert latex_to_unicode(r"{\'e text} {Pr\'esident}") == "{é text} {Président}"
