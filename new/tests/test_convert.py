import os
import shutil
import subprocess
import sys

import pytest

from langsci.conversion.convertertools import convert

needs_w2l = pytest.mark.skipif(shutil.which("w2l") is None, reason="w2l not installed")
needs_soffice = pytest.mark.skipif(shutil.which("soffice") is None, reason="soffice not installed")


@needs_w2l
def test_odt_with_awkward_path_is_converted_without_changing_the_working_directory(tmp_path, make_odt):
    # the directory contains "odt" and "doc", the file name quotes, spaces and shell metacharacters
    directory = tmp_path / "doctor odt files"
    directory.mkdir()
    odt = directory / "it's a \"test\" $(x) `y`.odt"
    make_odt(odt, "Swahili is spoken in Africa.")
    before = os.getcwd()

    doc = convert(str(odt), wd=str(tmp_path), tmpdir=str(directory), converter="w2l")

    assert "Swahili is spoken in Africa." in doc.modtext
    assert os.getcwd() == before
    assert (directory / "it's a \"test\" $(x) `y`.tex").exists()


@needs_w2l
@needs_soffice
@pytest.mark.parametrize("extension", ["docx", "doc"])
def test_docx_and_doc_are_converted_via_soffice(tmp_path, make_odt, extension):
    directory = tmp_path / "doctor"  # a directory name containing "doc"
    directory.mkdir()
    make_odt(directory / "in.odt", "Quechua has verb agreement.")
    subprocess.run(
        ["soffice", "--headless", "--convert-to", extension, "--outdir", str(directory), str(directory / "in.odt")],
        check=True,
        capture_output=True,
    )
    (directory / "in.odt").unlink()
    before = os.getcwd()

    doc = convert(str(directory / f"in.{extension}"), wd=str(tmp_path), converter="w2l")

    assert "Quechua has verb agreement." in doc.modtext
    assert os.getcwd() == before
    assert (directory / "in.odt").exists() and (directory / "in.tex").exists()


@needs_w2l
def test_unknown_extension_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        convert(str(tmp_path / "x.pdf"), wd=str(tmp_path))


@needs_w2l
def test_ipa_warning_does_not_depend_on_the_hash_seed(tmp_path, make_odt):
    make_odt(tmp_path / "ipa.odt", "Vowels \u0251 \u025b \u026a \u0254 \u028a \u0259 \u0268 \u0289 end.")
    code = (
        "import sys; from langsci.conversion.convertertools import convert; "
        "d = convert('ipa.odt', wd='.', tmpdir='.', converter='w2l'); print(d.modtext.splitlines()[0])"
    )

    def first_line(seed: str) -> str:
        env = {**os.environ, "PYTHONHASHSEED": seed}
        return subprocess.run(
            [sys.executable, "-c", code], cwd=tmp_path, env=env, capture_output=True, text=True, check=True
        ).stdout.strip().splitlines()[-1]

    lines = {first_line(seed) for seed in ("1", "2", "3", "4")}
    assert len(lines) == 1
    assert "ATTENTION" in lines.pop()


def test_w2l_accent_commands_become_characters_and_greek_math_letters_unicode():
    from langsci.conversion.w2l import replace_w2l_macros

    assert replace_w2l_macros(r"ba\c{l}ay Niva\^cle \v{Z}ivot \'{a} $\alpha $") == "baļay Nivaĉle Život á α"
    assert replace_w2l_macros("form\\=\\ica") == "formīca"  # w2l does not separate `\i` from the next letter
    # Greek letters keep the case of the input; one math group can hold several; \varphi and \epsilon are not \phi and \varepsilon
    assert replace_w2l_macros(r"$\Sigma \beta $ and $\mu \mu $ and $\varepsilon \epsilon \varphi $ but $x \beta $") == r"Σβ and μμ and εεφ but $x \beta $"  # epsilon: the reversed 3


BODY = "Some text of the chapter.\n\n" * 40
ENTRIES = "Smith, John. 2001. A title. London: Pub.\nJones, Ann. 2005. Another title. Paris: Press.\n"



@pytest.mark.parametrize("text, expected", [
    ("see § 2.1.", r"see \sectref{sec:key:2.1}."),
    ("see §2.1", r"see \sectref{sec:key:2.1}"),
    ("see §~2.1", r"see \sectref{sec:key:2.1}"),   # pandoc writes a non-breaking space as ~
    ("see Section\u00a02.1", r"see \sectref{sec:key:2.1}"),
    ("Figure~3 and Table~4", r"\figref{fig:key:3} and \tabref{tab:key:4}"),
    ("Sections 2.1 and 2.2", "Sections 2.1 and 2.2"),
])
def test_references_to_sections_figures_and_tables_with_a_non_breaking_space(text, expected):
    from langsci.conversion.markup import captions_and_references

    assert captions_and_references(text) == expected

@pytest.mark.parametrize(
    "heading",
    [
        "\n\\section{References}\n\n",
        "\n\\subsection*{References}\n\n",
        "\n\\subsubsection{\\textbf{Bibliography}}\n\n",
        "\n\\paragraph{Referencias}\n\n",
        "\n\\section{Literatur}\n\n",
        "\n\\section{6. References:}\n\n",
        "\n\\section{Referencias}\\label{sec:key:8}\n\n",  # the converter puts the label of the heading behind it
        "\n\\begin{enumerate}\n\\item References\n\\end{enumerate}\n\n",
        "\n\\section{}\n\nReferences",  # EndNote: the heading is glued to the first entry
        "\n\\section{}\n\n\\phantomsection\\label{_Toc213932966}{}References",
        "\n\\begin{quote}\nReferences\n\\end{quote}\n\n",  # Word indents the list: pandoc reads block quotes, the heading is inside one
    ],
)
def test_the_reference_list_is_found_after_the_usual_forms_of_its_heading(heading):
    from langsci.conversion.markup import reference_list

    text = reference_list(BODY + heading + ENTRIES)
    body, bib = text.split("%%move bib entries to  localbibliography.bib")
    assert bib.count("@") == 2 and "Smith2001" in bib and "Jones2005" in bib
    assert "Smith, John" not in body and "enumerate" not in body and "section{}" not in body and "References" not in body and "quote" not in body
    assert body.count("Some text of the chapter.") == 40


def test_a_heading_in_the_first_part_of_the_text_is_no_reference_list():
    from langsci.conversion.markup import reference_list

    text = "\\section{Literature}\n\n" + ENTRIES + BODY * 3
    assert reference_list(text).split("%%move bib entries to  localbibliography.bib")[1].count("@") == 0


def test_the_last_heading_near_the_end_is_the_reference_list():
    from langsci.conversion.markup import reference_list

    text = BODY + "\n\\section{Literature}\n\nA review.\n" + BODY + "\n\\section{References}\n\n" + ENTRIES
    body, bib = reference_list(text).split("%%move bib entries to  localbibliography.bib")
    assert bib.count("@") == 2 and "A review." in body
