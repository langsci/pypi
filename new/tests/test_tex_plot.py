"""The plot style of tex/ compiles with the charts that doc2tex writes: bar, horizontal bar, line, scatter and one pie chart."""

import shutil
import subprocess
from pathlib import Path

import pytest

TEX = Path(__file__).resolve().parent.parent / "tex"


def _kpse(name):
    return shutil.which("kpsewhich") and subprocess.run(["kpsewhich", name], capture_output=True, text=True, check=False).stdout.strip()


pytestmark = pytest.mark.skipif(
    not (shutil.which("lualatex") and _kpse("pgfplots.sty") and _kpse("pgf-pie.sty")),
    reason="needs lualatex with pgfplots and pgf-pie",
)


def test_plot_test_document_compiles(tmp_path):
    env = {"TEXINPUTS": f"{TEX}:", "PATH": __import__("os").environ["PATH"], "HOME": str(tmp_path), "TEXMFVAR": str(tmp_path / "var")}
    result = subprocess.run(
        ["lualatex", "-interaction=nonstopmode", "-halt-on-error", f"-output-directory={tmp_path}", str(TEX / "tests" / "plot-test.tex")],
        capture_output=True, text=True, env=env, cwd=tmp_path, timeout=300, check=False,
    )
    assert result.returncode == 0, result.stdout[-2000:]
    assert (tmp_path / "plot-test.pdf").stat().st_size > 1000
