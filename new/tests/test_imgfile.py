from pathlib import Path

from PIL import Image

from langsci.latex.sanity import ImgFile

IMG = Path(__file__).parent / "data" / "img"


def check(path) -> ImgFile:
    f = ImgFile(str(path))
    f.check()
    return f


def test_high_resolution_image_passes():
    assert check(IMG / "good.png").errors == []


def test_low_resolution_image_is_reported():
    errors = check(IMG / "bad.png").errors
    assert [e.msg for e in errors] == ["estimated 80.0dpi, required 300"]


def test_low_dpi_metadata_is_reported(tmp_path):
    path = tmp_path / "lowdpi.png"
    Image.new("RGB", (2000, 1000), "white").save(path, dpi=(50, 50))
    (error,) = check(path).errors  # PNG stores pixels per metre, so 50 dpi comes back as 50.01...
    assert error.msg.startswith("50.") and error.msg.endswith("dpi, required 300")
    assert not error.msg.startswith("estimated")


def test_unreadable_file_gives_no_error_entry(tmp_path):
    path = tmp_path / "broken.png"
    path.write_bytes(b"not a png")
    assert check(path).errors == []
