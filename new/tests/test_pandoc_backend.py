"""The pandoc backend (langsci.conversion.pandoc and data/langsci.lua) on documents built by pandoc itself from markdown (custom styles, tables, notes, pictures)."""

import base64
import re
import shutil
import subprocess
import sys
from importlib.resources import as_file, files
from pathlib import Path

import pytest

from langsci.conversion import pandoc
from langsci.conversion.convertertools import Document, convert

pytestmark = pytest.mark.skipif(shutil.which("pandoc") is None, reason="pandoc not installed")

# a 1x1 png
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


def make_docx(tmp_path: Path, markdown: str, name: str = "doc") -> Path:
    (tmp_path / "pic.png").write_bytes(PNG)
    source = tmp_path / f"{name}.md"
    source.write_text(markdown, encoding="utf-8")
    target = tmp_path / f"{name}.docx"
    subprocess.run(["pandoc", str(source), "-o", str(target), f"--resource-path={tmp_path}"], check=True, capture_output=True)
    return target


def tex_of(tmp_path, markdown, **kwargs):
    return convert(make_docx(tmp_path, markdown), tmpdir=tmp_path, converter="pandoc", **kwargs)


def test_pandoc_is_the_default_converter(tmp_path):
    docx = make_docx(tmp_path, "Some *italic* text.\n")
    assert convert(docx, tmpdir=tmp_path).text == convert(docx, tmpdir=tmp_path, converter="pandoc").text


def test_character_formatting_and_notes(tmp_path):
    doc = tex_of(tmp_path, "Some *italic*, [underlined]{.underline}, ~~struck~~ and [small]{.smallcaps} text.[^1]\n\n[^1]: A note.\n")
    assert r"\textit{italic}" in doc.text
    assert r"\uline{underlined}" in doc.text
    assert r"\sout{struck}" in doc.text and r"\st{" not in doc.text   # \st is soul's, the skeleton loads ulem
    assert r"\textsc{small}" in doc.text
    assert r"\footnote{A note.}" in doc.text
    assert "textsuperscript" not in doc.text


def test_unicode_quotes_are_not_made_into_tex_ligatures(tmp_path):
    doc = tex_of(tmp_path, "He said “yes” to ‘say, tell’ and l’homme.\n")
    assert "“yes”" in doc.text and "‘say, tell’" in doc.text
    assert "``" not in doc.text and "''" not in doc.text


def test_press_styles_make_sections_and_unknown_styles_are_reported(tmp_path):
    doc = tex_of(
        tmp_path,
        '::: {custom-style="ls_Section1"}\nIntroduction\n:::\n\n::: {custom-style="ls_Section2"}\n1.2 Details\n:::\n\n'
        '::: {custom-style="MyOwnStyle"}\nplain\n:::\n\n::: {custom-style="Normal (Web)"}\nweb\n:::\n',
    )
    assert r"\section{Introduction}" in doc.text
    assert r"\subsection{Details}\label{sec:" in doc.text and ":1.2}" in doc.text
    assert "plain" in doc.text and "web" in doc.text
    assert any("MyOwnStyle" in line for line in doc.report)
    assert not any("Normal (Web)" in line for line in doc.report)


def test_lean_table(tmp_path):
    doc = tex_of(tmp_path, "| a | b | c |\n|---|---|---|\n| 1 | 2 | 3 |\n| 4 | 5 | 6 |\n")
    table = doc.text
    assert r"\begin{tabularx}{\textwidth}{XXX}" in table
    assert r"\lsptoprule" in table and r"\midrule" in table and r"\lspbottomrule" in table
    for forbidden in (r"\hline", "longtable", r"\real{", "p{", "m{"):
        assert forbidden not in table
    assert "a & b & c" in table and "4 & 5 & 6" in table


def test_a_numbered_caption_of_any_style_next_to_a_table_goes_into_the_float(tmp_path):
    table = "| a | b |\n|---|---|\n| 1 | 2 |\n"
    doc = tex_of(tmp_path, '::: {custom-style="Quote"}\n*Table 2: Sample phrases.*\n:::\n\n' + table + "\nTable 2 above shows more.\n", key="abc")
    assert r"\caption{Sample phrases.}" in doc.text and r"\label{tab:abc:2}" in doc.text
    assert doc.text.index(r"\begin{table}") < doc.text.index(r"\caption") < doc.text.index(r"\begin{tabularx}")
    assert "begin{quote}" not in doc.text and "Table 2 above shows more." in doc.text
    assert doc.modtext.count(r"\begin{table}") == doc.modtext.count(r"\end{table}") == 1


def test_a_line_break_in_a_table_cell_is_newline(tmp_path):
    doc = tex_of(tmp_path, "| a | b |\n|---|---|\n| one\\\ntwo | 2 |\n")
    assert r"one\newline two & 2 \\" in doc.text


def test_a_table_in_a_list_or_quote_is_lean_too(tmp_path):
    doc = tex_of(tmp_path, "1. item\n\n    | a | b |\n    |---|---|\n    | 1 | 2 |\n\n> | c | d |\n> |---|---|\n> | 3 | 4 |\n")
    assert doc.text.count(r"\begin{tabularx}") == 2
    for forbidden in ("longtable", r"\real{", r"\hline"):
        assert forbidden not in doc.text


def test_a_caption_number_may_have_a_dot(tmp_path):
    doc = tex_of(tmp_path, "Table 4.1: Background data\n\n| a | b |\n|---|---|\n| 1 | 2 |\n", key="abc")
    assert r"\caption{Background data}" in doc.text and r"\label{tab:abc:4.1}" in doc.text


def test_examples_in_table_cells_are_left_as_plain_text(tmp_path):
    grid = (
        "+----------------------------------------+-----+\n| a                                      | b   |\n+========================================+=====+\n"
        '| ::: {custom-style="ls_SourceLine"}     | 2   |\n| he left                                |     |\n| :::                                    |     |\n'
        "+----------------------------------------+-----+\n"
    )
    doc = tex_of(tmp_path, grid)
    assert "he left & 2" in doc.text
    assert r"\gll" not in doc.text and r"\ea" not in doc.text


def test_lists(tmp_path):
    doc = tex_of(tmp_path, "- one\n- two\n\n1. first\n2. second\n")
    assert doc.text.count(r"\begin{itemize}") == 1 and doc.text.count(r"\begin{enumerate}") == 1
    assert r"\item one" in doc.text and r"\item second" in doc.text
    assert "tightlist" not in doc.text


def test_figure_with_a_short_caption_is_named_after_it(tmp_path):
    doc = tex_of(tmp_path, "![Figure 1. A map](pic.png)\n", key="gregersen")
    assert r"\begin{figure}" in doc.text and r"\caption{A map}" in doc.text and r"\label{fig:gregersen:1}" in doc.text
    assert r"\includegraphics[width=\textwidth]{figures/gregersen-a-map.png}" in doc.text
    assert (tmp_path / "figures" / "gregersen-a-map.png").read_bytes() == PNG
    assert doc.media == tmp_path / "figures"


def test_figure_with_a_long_caption_is_numbered(tmp_path):
    doc = tex_of(tmp_path, "![Figure 1. A map of the whole region](pic.png)\n", key="gregersen")
    assert r"\includegraphics[width=\textwidth]{figures/gregersen-1.png}" in doc.text
    assert (tmp_path / "figures" / "gregersen-1.png").read_bytes() == PNG


def style(name, text):
    return f'::: {{custom-style="{name}"}}\n{text}\n:::\n\n'


def test_example_paragraphs_make_a_gb4e_example_with_formatting_per_word(tmp_path):
    doc = tex_of(
        tmp_path,
        style("ls_Sourceline", "**one two** *three* four") + style("ls_IMT", "[a-b c-d]{.smallcaps} e f") + style("ls_Translation", "‘Some *text*’") + "After.\n",
        key="abc",
    )
    assert doc.text.count(r"\ea") == 1 and doc.text.count(r"\z") == 1
    assert "\\ea\\label{ex:abc:1}\n" in doc.text
    assert "\\gll \\textbf{one} \\textbf{two} three four\\\\\n     \\textsc{a-b} \\textsc{c-d} e f\\\\\n\\glt ‘Some \\textit{text}’\n\\z" in doc.text
    assert doc.text.index(r"\z") < doc.text.index("After.")


def test_right_to_left_text_has_no_rl_command_and_a_paragraph_does_not_start_with_a_line_break(tmp_path):
    doc = tex_of(tmp_path, "Arabic [مرحبا]{dir=rtl} here.\n\n\\\nStarts with a break.\n")
    assert "مرحبا" in doc.text and "\\RL" not in doc.text
    assert "\\\\" not in doc.text


def test_strike_through_stops_at_a_subscript_like_underline(tmp_path):
    doc = tex_of(tmp_path, "A ~~x~2~ y~~ z.\n")
    assert r"\textsubscript{\sout{2}}" in doc.text and r"\sout{x\textsubscript" not in doc.text


def test_footnotes_in_the_gloss_lines_become_marks_with_their_texts_after_the_example(tmp_path):
    # a \footnote in a \gll line makes TeX run out of memory; the editors write \footnotemark there and \footnotetext after \z
    doc = tex_of(
        tmp_path,
        style("ls_Sourceline", "one[^1] two[^2]") + style("ls_IMT", "a b") + style("ls_Translation", "‘Some text’[^3]") + "After.\n\n[^1]: First note.\n\n[^2]: Second note.\n\n[^3]: Third.\n",
        key="abc",
    )
    assert "\\gll one\\footnotemark{} two\\footnotemark{}\\\\\n     a b\\\\\n\\glt ‘Some text’\\footnote{Third.}\n\\z\n" in doc.text
    assert "\\z\n\\footnotetext[\\numexpr\\value{footnote}-2\\relax]{First note.}\n\\footnotetext[\\numexpr\\value{footnote}-1\\relax]{Second note.}\nAfter." in doc.text.replace("\n\n", "\n")   # the \footnote of the translation comes after both


def test_a_numbered_example_takes_its_number_and_the_paragraphs_after_its_empty_item(tmp_path):
    doc = tex_of(
        tmp_path,
        "3. " + '::: {custom-style="ls_Langinfo"}\n   Quechua (Quechuan; Smith 2000: 5)\n   :::\n\n' + style("ls_Sourceline", "wasi") + style("ls_IMT", "house") + style("ls_Translation", "‘house’")
        + "Next.\n",
        key="abc",
    )
    assert "\\ea\\label{ex:abc:3}\n{Quechua (Quechuan; Smith 2000: 5)}\\\\\n\\gll wasi\\\\\n     house\\\\\n\\glt ‘house’\n\\z" in doc.text
    assert "enumerate" not in doc.text


def test_an_inner_numbered_list_gives_sub_examples(tmp_path):
    items = '1.  First sentence.\n\n    a.  ' + '::: {custom-style="ls_Langinfo"}\n        One\n        :::\n\n    b.  ' + '::: {custom-style="ls_Langinfo"}\n        Two\n        :::\n'
    doc = tex_of(tmp_path, items, key="abc")
    assert "\\ea\\label{ex:abc:1}\n{First sentence.}\\\\\n\\ea {One}\n\\ex {Two}\n\\z\n\\z" in doc.text


def test_a_numbered_list_without_example_styles_stays_a_list(tmp_path):
    doc = tex_of(tmp_path, "1. first\n2. second\n")
    assert r"\begin{enumerate}" in doc.text and r"\ea" not in doc.text


def test_a_picture_anchored_in_its_caption_paragraph_is_split(tmp_path):
    doc = tex_of(tmp_path, "![](pic.png)Figure 5: A map\n", key="abc")
    assert r"\caption{A map}" in doc.text and r"\label{fig:abc:5}" in doc.text and doc.text.count(r"\begin{figure}") == 1
    assert doc.modtext.count(r"\begin{figure}") == doc.modtext.count(r"\end{figure}") == 1


def test_an_indented_caption_keeps_its_italics_and_its_footnote_goes_into_a_comment(tmp_path):
    # Word's caption style is indented: pandoc reads that as a block quote, and the caption was lost. The guidelines do not allow footnotes in captions (and TeX stops at one): the note
    # is left out, its text follows the float as a comment, the report says so
    doc = tex_of(tmp_path, "![](pic.png)\n\n" + style("caption", "> Figure 2: A *map* of the region.[^1]") + "[^1]: Source: the author.\n", key="abc")
    assert r"\caption{A \textit{map} of the region.}" in doc.text and r"\footnote" not in doc.text
    assert doc.text.index(r"\end{figure}") < doc.text.index("%% footnote left out") < doc.text.index("Source: the author.")
    assert r"\label{fig:abc:2}" in doc.text and doc.text.count(r"\begin{figure}") == 1
    assert any("1 footnote in captions or section titles left out" in line for line in doc.report)


def test_a_footnote_in_a_section_title_is_left_out_into_a_comment(tmp_path):
    # the guidelines do not allow it, and TeX does not finish a title with a footnote that holds a \\citet
    doc = tex_of(tmp_path, "# A title[^1]\n\nText.\n\n[^1]: The note.\n")
    assert doc.text.startswith("\\section{A title}")
    assert "%% footnote left out (the guidelines do not allow footnotes in captions or section titles): The note." in doc.text and r"\footnote" not in doc.text
    assert any("1 footnote in captions or section titles left out" in line for line in doc.report)


def test_underlined_text_is_reported_because_the_guidelines_allow_it_only_exceptionally(tmp_path):
    doc = tex_of(tmp_path, "Some [underlined]{.underline} text.\n")
    assert r"\uline{underlined}" in doc.text
    assert any("1 underlined passage:" in line for line in doc.report)


def test_underline_stops_at_a_subscript_because_ulem_cannot_hold_one(tmp_path):
    doc = tex_of(tmp_path, "A [x~2~ y]{.underline} z.\n")
    assert r"\textsubscript{\uline{2}}" in doc.text   # the underline goes inside the subscript
    assert r"\uline{x\textsubscript" not in doc.text and r"\uline{\textsubscript" not in doc.text


def test_a_figure_without_a_caption_gets_the_placeholder_and_a_numeric_label(tmp_path):
    doc = tex_of(tmp_path, "![](pic.png)\n", key="abc")
    assert r"\caption{please provide a caption}" in doc.text and r"\label{fig:abc:1}" in doc.text


def test_the_report_tells_what_is_left_to_do_by_hand(tmp_path):
    (tmp_path / "drawing.emf").write_bytes(b"not really an emf")
    doc = tex_of(tmp_path, "![](pic.png)\n\n![](drawing.emf)\n", key="abc")
    assert any("2 figures without a caption" in line and "please provide a caption" in line for line in doc.report)
    assert any("1 picture could not be converted" in line for line in doc.report)
    assert tex_of(tmp_path, "Just text.\n").report == ()


def test_a_table_without_a_caption_is_a_bare_tabular_not_a_float(tmp_path):
    doc = tex_of(tmp_path, "| a | b |\n|---|---|\n| 1 | 2 |\n", key="abc")
    assert r"\begin{tabularx}" in doc.text
    assert r"\begin{table}" not in doc.text and r"\caption" not in doc.text and r"\label{tab:" not in doc.text


def test_a_numbered_figure_caption_without_a_picture_is_a_figure_with_a_note_and_a_label(tmp_path):
    # the picture is a drawing of the word processor that no reader converts: the caption and its label must survive
    doc = tex_of(tmp_path, "Some text.\n\n" + style("caption", "Abbildung 4: A *drawn* map") + "More text.\n", key="abc")
    assert r"\caption{A \textit{drawn} map}" in doc.text and r"\label{fig:abc:4}" in doc.text
    assert "%% drawing missing: there is no picture next to this caption" in doc.text and "NOTE" not in doc.text
    assert any("1 picture could not be converted" in line for line in doc.report)


def test_a_numbered_table_caption_without_a_table_is_a_table_with_a_note_and_a_label(tmp_path):
    doc = tex_of(tmp_path, "Some text.\n\n" + style("caption", "Tabelle 1: Strategien") + "More text.\n", key="abc")
    assert r"\caption{Strategien}" in doc.text and r"\label{tab:abc:1}" in doc.text and "%% table missing" in doc.text


def test_a_paragraph_in_the_caption_style_that_is_no_caption_keeps_its_text(tmp_path):
    doc = tex_of(tmp_path, "Some text.\n\n" + style("caption", "3.1 Before the 16th century") + "More text.\n", key="abc")
    assert "\n3.1 Before the 16th century\n" in doc.text and "%%" not in doc.text and r"\caption" not in doc.text


def test_the_number_of_a_float_without_a_caption_is_not_one_that_a_caption_has(tmp_path):
    doc = tex_of(tmp_path, "![](pic.png)\n\nSome text.\n\n![](pic.png)\n\n" + style("caption", "Figure 1: A map"), key="abc")
    assert r"\caption{A map}" in doc.text and r"\label{fig:abc:1}" in doc.text
    assert r"\caption{please provide a caption}" in doc.text and r"\label{fig:abc:2}" in doc.text
    assert doc.text.count(r"\label{fig:abc:") == 2


def test_a_caption_with_a_number_and_no_text_gets_the_placeholder(tmp_path):
    doc = tex_of(tmp_path, "![](pic.png)\n\n" + style("caption", "Figure 3:"), key="abc")
    assert r"\caption{please provide a caption}" in doc.text and r"\label{fig:abc:3}" in doc.text


@pytest.mark.parametrize("caption", ["Figure: A map", "Figure. A map", "FIGURE: A map", "Abbildung: A map", "Fig.: A map", "Figure 2 - A map", "Figure 2 \u2013 A map"])
def test_the_label_of_a_figure_caption_is_cut_off_with_or_without_number(tmp_path, caption):
    doc = tex_of(tmp_path, "![](pic.png)\n\n" + style("caption", caption), key="abc")
    assert r"\caption{A map}" in doc.text
    assert (r"\label{fig:abc:2}" in doc.text) == ("2" in caption)  # no number, no label


def test_the_label_of_a_table_caption_without_number_is_cut_off(tmp_path):
    doc = tex_of(tmp_path, "Table: Strategies\n\n| a | b |\n|---|---|\n| 1 | 2 |\n", key="abc")
    assert r"\caption{Strategies}" in doc.text and r"\begin{table}" in doc.text and r"\label{" not in doc.text


def test_a_word_that_only_starts_like_a_caption_label_stays_text(tmp_path):
    doc = tex_of(tmp_path, "![](pic.png)\n\n" + style("caption", "Figures of speech"), key="abc")
    assert r"\caption{Figures of speech}" in doc.text


def test_percent_signs_in_captions_are_escaped(tmp_path):
    doc = tex_of(tmp_path, "![](pic.png)\n\nFigure 1: *Share* of 50% (10 %)[^1]\n\n[^1]: Note 5% more.\n\nTable 2: Rates of 5% & 30%\n\n| a | b |\n|---|---|\n| 5% | 2 |\n", key="abc")
    assert r"\caption{\textit{Share} of 50\% (10 \%)}" in doc.text and r"\caption{Rates of 5\% \& 30\%}" in doc.text
    assert "%% footnote left out (the guidelines do not allow footnotes in captions or section titles): Note 5\\% more." in doc.text
    assert not re.search(r"(?<!\\)%[^% ]", doc.text.replace("  % media/", ""))


def test_a_caption_that_the_reader_found_is_escaped_and_loses_its_label(tmp_path):
    # pandoc's own readers (not the docx reader with styles) give a table a caption: the same cut and escaping as for any caption
    source = tmp_path / "t.md"
    source.write_text("| a | b |\n|---|---|\n| 1 | 2 |\n\n: Table 3: Rates of 50% & more\n", encoding="utf-8")
    with as_file(files("langsci.conversion").joinpath("data", "langsci.lua")) as lua:
        tex = subprocess.run(["pandoc", "-f", "markdown", "-t", "latex-smart", f"--lua-filter={lua}", str(source)], check=True, capture_output=True, text=True).stdout
    assert r"\caption{Rates of 50\% \& more}" in tex and r"\label{tab:key:3}" in tex


@pytest.mark.parametrize(
    "caption",
    ["Figure 2: *A map*", "*Figure 2: A map*", "**Figure 2: A map**", "**Figure 2.** *A map*", "***Figure 2: A map***"],
)
def test_a_caption_in_all_italics_or_all_bold_is_plain(tmp_path, caption):
    doc = tex_of(tmp_path, "![](pic.png)\n\n" + style("caption", caption), key="abc")
    assert r"\caption{A map}" in doc.text and r"\label{fig:abc:2}" in doc.text


@pytest.mark.parametrize("content", [b"PK\x03\x04garbage", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 an encrypted package"])
def test_a_damaged_or_protected_file_ends_with_one_message_and_no_traceback(tmp_path, content):
    (tmp_path / "bad.docx").write_bytes(content)
    code = "import sys; from langsci.cli.doc2tex import main; sys.argv = ['doc2tex', 'bad.docx', '--converter', 'pandoc']; main()"
    result = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 1
    assert "Traceback" not in result.stderr and "cannot convert bad.docx" in result.stderr and "not supported" in result.stderr


def test_a_picture_that_latex_cannot_include_is_a_missing_drawing(tmp_path):
    (tmp_path / "drawing.emf").write_bytes(b"not really an emf")
    doc = tex_of(tmp_path, "![](drawing.emf)\n")
    assert "%% drawing missing" in doc.text and "includegraphics" not in doc.text


def test_key_comes_from_the_option_else_the_author_else_the_file_name(tmp_path):
    body = "A reference (1) and (2).\n"
    named = '::: {custom-style="ls_Author"}\nAnna Müller\n:::\n\n' + body
    assert convert(make_docx(tmp_path, named, "plain"), tmpdir=tmp_path, converter="pandoc").key == "muller"
    assert convert(make_docx(tmp_path, body, "Smithpaper"), tmpdir=tmp_path, converter="pandoc").key == "smithpaper"
    assert convert(make_docx(tmp_path, body, "02"), tmpdir=tmp_path, converter="pandoc").key == "key"
    assert convert(make_docx(tmp_path, named, "plain"), tmpdir=tmp_path, converter="pandoc", key="abc").key == "abc"


def test_the_key_is_in_the_labels_of_the_shared_layer(tmp_path):
    doc = tex_of(tmp_path, "As in (1) and Table 2.\n", key="abc")
    assert r"\REF{ex:abc:1}" in doc.modtext and r"\tabref{tab:abc:2}" in doc.modtext
    assert ":key:" not in doc.modtext


def test_only_the_shared_layer_runs_on_pandoc_output(tmp_path):
    doc = Document("", "", "", "", "Text.", layers=("shared",))
    assert doc.modtext.endswith("\\end{verbatim}")
    assert "w2l" not in doc.layers and pandoc.PandocConverter.layers == ("shared",)


def test_the_report_names_a_missing_libreoffice_for_odt(tmp_path, monkeypatch):
    monkeypatch.setattr(pandoc, "soffice_program", lambda: None)
    (tmp_path / "x.md").write_text("Some text\n", encoding="utf-8")
    odt = tmp_path / "x.odt"
    subprocess.run(["pandoc", str(tmp_path / "x.md"), "-o", str(odt)], check=True, capture_output=True)
    doc = convert(odt, tmpdir=tmp_path, converter="pandoc")
    assert "Some text" in doc.text
    assert any("LibreOffice is not available" in line for line in doc.report)


def test_quotes_in_table_cells_stay_unicode(tmp_path):
    doc = tex_of(tmp_path, "| a | b |\n|---|---|\n| “Intro” | ‘x’ |\n")
    assert "“Intro”" in doc.text and "``" not in doc.text and "''" not in doc.text


def test_body_text_in_the_styles_of_page_headers_footers_margins_and_comments_is_kept(tmp_path):
    """Authors use these Word styles for body text (corpus: 23,000 words of one book in `Footer`); the page headers and footers themselves are not part of the document body."""
    names = ["Footer", "Header", "Marginalia", "annotation text"]
    doc = tex_of(tmp_path, style("Contents 1", "toc entry") + "".join(style(name, f"text in {name.split()[0]}") for name in names))
    for name in names:
        assert f"text in {name.split()[0]}" in doc.text
    assert "toc entry" not in doc.text


def test_polytonic_greek_stays_unicode_as_typed(tmp_path):
    """Greek and Cyrillic need no math mode or \\textgreek; polytonic letters (Greek Extended) and a base letter with a combining mark are kept as in the input."""
    text = "Μέγα λεξικόν ὅλης τῆς ἑλληνικῆς γλώσσης, ἄνθρωπος, ὲ, ι\u0301 и Ж."
    doc = tex_of(tmp_path, text + "\n")
    assert text in doc.text
    assert "textgreek" not in doc.text and "$" not in doc.text


CHART = (
    '<?xml version="1.0"?><c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><c:chart>'
    '<c:plotArea><c:barChart><c:barDir val="col"/><c:grouping val="clustered"/><c:ser><c:tx><c:strRef><c:strCache><c:pt idx="0"><c:v>2020</c:v></c:pt></c:strCache></c:strRef></c:tx>'
    '<c:cat><c:strRef><c:strCache><c:pt idx="0"><c:v>North</c:v></c:pt><c:pt idx="1"><c:v>South</c:v></c:pt></c:strCache></c:strRef></c:cat>'
    '<c:val><c:numRef><c:numCache><c:pt idx="0"><c:v>12</c:v></c:pt><c:pt idx="1"><c:v>7</c:v></c:pt></c:numCache></c:numRef></c:val></c:ser></c:barChart></c:plotArea></c:chart></c:chartSpace>'
)


def with_chart(docx: Path, placeholder: str) -> Path:
    """`docx` with the paragraph `placeholder` replaced by a drawing that points to a chart part (what Word writes for a chart)."""
    import re
    import zipfile

    target = docx.with_name("chart.docx")
    with zipfile.ZipFile(docx) as source, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename == "word/document.xml":
                drawing = (
                    '</w:t></w:r><w:r><w:drawing><wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"><a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                    '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" r:id="rIdChart1"/>'
                    '</a:graphicData></a:graphic></wp:inline></w:drawing></w:r><w:r><w:t xml:space="preserve">'
                )
                data = data.decode("utf-8").replace(placeholder, drawing).encode("utf-8")   # the chart stands where the word was, in the same paragraph
            if info.filename == "word/_rels/document.xml.rels":
                data = data.decode("utf-8").replace("</Relationships>", '<Relationship Id="rIdChart1" Type="chart" Target="charts/chart1.xml"/></Relationships>').encode("utf-8")
            out.writestr(info.filename, data)
        out.writestr("word/charts/chart1.xml", CHART)
    return target


def test_a_chart_of_a_docx_is_a_figure_with_pgfplots_code_and_its_caption(tmp_path):
    docx = with_chart(make_docx(tmp_path, "Intro.\n\nCHARTHERE\n\n" + style("caption", "Figure 2: Speakers per region") + "After.\n"), "CHARTHERE")
    doc = convert(docx, tmpdir=tmp_path, converter="pandoc", key="abc")
    assert doc.text.count(r"\begin{figure}") == 1 and r"\begin{tikzpicture}" in doc.text and "symbolic x coords={North,South}" in doc.text
    assert doc.text.index(r"\begin{tikzpicture}") < doc.text.index(r"\caption{Speakers per region}") and r"\label{fig:abc:2}" in doc.text
    assert "LSPCHART" not in doc.text and "drawing missing" not in doc.text
    assert doc.packages == "\\usepackage{langsci-plot}\n"
    assert doc.text.count("%% NOTE: this chart was extracted") == 1 and "faulty" in doc.text  # a person has to check it
    assert any("1 chart was extracted from the document by a program" in line and "faulty" in line for line in doc.report)


def test_a_document_without_charts_needs_no_plot_package(tmp_path):
    assert tex_of(tmp_path, "Just text.\n").packages == ""


def test_a_chart_anchored_inside_its_caption_paragraph_is_lifted_out_of_it(tmp_path):
    # Word anchors a picture in a paragraph: "Fig. <chart> 2: text" (found in a dissertation); no marker word may stay in the text, no words may be lost
    docx = with_chart(make_docx(tmp_path, "Intro.\n\n" + style("caption", "Fig. CHARTHERE 2: Speakers per region") + "After.\n"), "CHARTHERE")
    doc = convert(docx, tmpdir=tmp_path, converter="pandoc", key="abc")
    assert "LSPCHART" not in doc.text and "ENDLSP" not in doc.text and "drawing missing" not in doc.text
    assert doc.text.index(r"\begin{tikzpicture}") < doc.text.index(r"\caption{Speakers per region}") and r"\label{fig:abc:2}" in doc.text


def test_chapter_tex_lists_the_packages_that_the_text_needs_commented_out(tmp_path):
    examples = "\n\n".join(["Text.", style("ls_Langinfo", "Swahili (Bantu)") + style("ls_Sourceline", "ni-na-soma") + style("ls_IMT", "1SG-PRS-read") + style("ls_Translation", "I read.")])
    doc = tex_of(tmp_path, examples + "\n\n| a | b |\n|---|---|\n| 1 | 2 |\n", key="abc")
    assert r"\gll" in doc.modtext, doc.modtext
    lines = doc.papertext.splitlines()
    assert lines[0].startswith(r"\documentclass")
    assert lines[1:3] == [r"%\usepackage{langsci-optional}", r"%\usepackage{langsci-gb4e}"]
    assert "langsci-plot" not in doc.papertext and "langsci-lgr" not in doc.papertext and "langinfo" not in doc.papertext


def test_chapter_tex_without_special_markup_lists_no_package(tmp_path):
    doc = tex_of(tmp_path, "Just *text*.\n")
    assert r"\usepackage" not in doc.papertext
