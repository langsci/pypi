import zipfile

from langsci.conversion.convertertools import Document


def test_ziptex_uses_configured_directories(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # ziptex calls os.chdir; monkeypatch restores the cwd
    skeleton = tmp_path / "skeleton_src"
    skeleton.mkdir()
    for name in ("localcommands.tex", "localpackages.tex", "localcounters.tex"):
        (skeleton / name).write_text(f"% {name}\n", encoding="utf-8")
    work, out = tmp_path / "work", tmp_path / "out"
    work.mkdir()
    out.mkdir()

    doc = Document("\\newcommand{\\a}{a}\n", "\\newenvironment{b}{}{}\n", "\\usepackage{c}\n", "\\newcounter{d}\n", "Some text.")
    doc.ziptex(skeletondir=str(skeleton), outdir=str(out), workdir=str(work))

    archive = out / f"{doc.zipfn}.zip"
    assert archive.exists()
    with zipfile.ZipFile(archive) as z:
        names = set(z.namelist())
        assert {"localcommands.tex", "chapters/filename.tex", "chapters/filenameorig.tex"} <= names
        commands = z.read("localcommands.tex").decode("utf-8")
        assert commands.startswith("% localcommands.tex") and "\\newcommand{\\a}{a}" in commands
        assert "\\newenvironment{b}" in commands
        assert z.read("chapters/filenameorig.tex").decode("utf-8") == "Some text."
    assert not list(work.glob("*.zip"))
