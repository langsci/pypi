"""Discovery of the binaries: one per installed command and one per script, with unique names."""

import importlib.util
from pathlib import Path

import pytest

BUILD = Path(__file__).resolve().parents[1] / "packaging" / "build_binaries.py"


@pytest.fixture(scope="module")
def build_binaries():
    spec = importlib.util.spec_from_file_location("build_binaries", BUILD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_command_and_every_script_gets_its_own_binary(build_binaries):
    targets = {t.name: t for t in build_binaries.discover()}
    assert targets["doc2tex"].kind == "command" and targets["doc2tex"].source == "langsci.cli.doc2tex:main"
    assert targets["normalizebib"].kind == "command"
    scripts = list((build_binaries.SCRIPTS).rglob("*.py"))
    assert scripts
    assert {t.name for t in targets.values() if t.kind == "script"} == {p.stem for p in scripts}


def test_duplicate_names_are_refused(build_binaries, tmp_path, monkeypatch):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "same.py").write_text("")
    (tmp_path / "b" / "same.py").write_text("")
    monkeypatch.setattr(build_binaries, "SCRIPTS", tmp_path)
    with pytest.raises(ValueError, match="not unique"):
        build_binaries.discover()


def test_every_binary_has_a_description_for_the_download_readme(build_binaries):
    names = {t.name for t in build_binaries.discover()}
    assert names <= set(build_binaries.DESCRIPTIONS), sorted(names - set(build_binaries.DESCRIPTIONS))
    assert set(build_binaries.DESCRIPTIONS) <= names, sorted(set(build_binaries.DESCRIPTIONS) - names)
