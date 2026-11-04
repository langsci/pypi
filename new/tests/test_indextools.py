from langsci.latex.indextools import processfile, processline


def test_unparsable_line_is_kept_and_warned_about(capsys):
    assert processline("garbage\n") == "garbage\n"
    assert "WARNING" in capsys.readouterr().out


def test_each_conversion_is_announced_once_per_file(tmp_path, capsys):
    index = tmp_path / "main.ldx"
    entry = "\\indexentry {M{\\\"u}ller|hyperpage}{%d}\n"
    index.write_text("".join(entry % n for n in (1, 2, 3)) + "not an entry\n", encoding="utf-8")

    processfile(str(index))
    out = capsys.readouterr().out
    assert out.count("=>") == 1
    assert (tmp_path / "main.ldx.bak").exists()
    assert index.read_text(encoding="utf-8").endswith("not an entry\n")

    index.write_text(entry % 4, encoding="utf-8")
    processfile(str(index))
    assert capsys.readouterr().out.count("=>") == 1  # a second file is announced again
