"""When doc2tex inserts the empty example skeleton (\\ea \\gll \\\\ \\\\ \\glt \\z) and when it must not."""

import re

import pytest

from langsci.conversion.convertertools import Document


def modtext(body):
    """The postprocessed text of a w2l body (w2l's text after \\begin{document} starts with a newline)."""
    return Document("", "", "", "", "\n" + body + "\n").modtext


def has_skeleton(text):
    return re.search(r"\\ea\b|\\gll\b|\\glt\b", text) is not None


@pytest.mark.parametrize(
    "body",
    [
        "",
        " ",
        "\n",
        " \n ",
        "text\n \nmore",
        "\\textit{}",
        "\\textbf{ }",
        "\\footnote{ }",
        "\\begin{itemize}\n\\item \n\\end{itemize}",
        "text () more",  # empty parentheses inside a line
        "text\n( )\nmore",  # parentheses with a space
        "text\n(a) a point",
    ],
)
def test_nothing_or_whitespace_is_not_an_example(body):
    assert not has_skeleton(modtext(body))


def test_empty_parentheses_at_the_start_of_a_line_are_an_example_without_number():
    result = modtext("text\n()\nmore")
    assert "\\ea \n \\gll \\\\\n   \\\\\n \\glt\n\\z" in result
    assert result.count("\\ea") == 1


@pytest.mark.parametrize("number", ["1", "12", "123", "999"])
def test_number_in_parentheses_at_the_start_of_a_line_is_an_example(number):
    result = modtext(f"text\n({number}) The cat sat.")
    assert f"\\ea%{number}\n    \\label{{ex:key:{number}}}\n    \\gll \\\\\n         \\\\\n    \\glt\n    \\z" in result
    assert "The cat sat." in result


@pytest.mark.parametrize("year", ["1000", "1500", "1999", "2000"])
def test_year_in_parentheses_at_the_start_of_a_line_is_not_an_example(year):
    result = modtext(f"text\n({year}) showed that it rains.")
    assert not has_skeleton(result)
    assert f"({year}) showed that it rains." in result


def test_example_number_in_the_middle_of_a_line_is_a_reference_not_an_example():
    result = modtext("as in (12) above")
    assert not has_skeleton(result)
    assert "\\REF{ex:key:12}" in result


def test_word_cross_reference_bookmark_with_empty_parentheses_starts_a_well_formed_example_on_its_own_line():
    result = modtext("Some text \\label{bkm:Ref123}() The cat.")
    assert "Some text \n\\ea%bkm:Ref123\n    \\label{bkm:Ref123}\n    \\gll \\\\\n         \\\\\n    \\glt\n    \\z" in result
    assert "The cat." in result
    assert "\\\\gll" not in result and "\\\\\\\n" not in result  # no doubled backslashes
    assert not re.search(r"(?<!\\)ea%", result)  # \ea keeps its backslash
