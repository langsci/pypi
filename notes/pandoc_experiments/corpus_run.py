"""Run the prototype pipeline (soffice odt -> docx, pandoc + langsci.lua) over the whole odt corpus; write one JSON line per file.

    python corpus_run.py [--limit N] > corpus_run.jsonl     (soffice and pandoc on the PATH or in the default places; about 3 s per file)
"""
import argparse, json, os, subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import proto_run

ROOT = Path(os.environ.get("LANGSCI_CORPUS", Path(__file__).parents[2] / "test_input")) / "odt"
parser = argparse.ArgumentParser(); parser.add_argument("--limit", type=int, default=0); options = parser.parse_args()
env = {**os.environ, "HOME": os.environ.get("HOME", "/home/agent")}
files = sorted(ROOT.glob("*.odt"))[: options.limit or None]
with tempfile.TemporaryDirectory() as tmp:
    for path in files:
        row = {"odt": path.name}
        t = time.time()
        try:
            subprocess.run(["soffice", f"-env:UserInstallation=file://{tmp}/profile", "--headless", "--convert-to", "docx", "--outdir", tmp, str(path)], capture_output=True, env=env, timeout=180)
            docx = Path(tmp) / (path.stem + ".docx")
            row["soffice_s"] = round(time.time() - t, 1)
            if not docx.exists():
                row["error"] = "soffice made no docx"
            else:
                t = time.time()
                tex, unknown = proto_run.convert(docx)
                row.update(pandoc_s=round(time.time() - t, 2), lines=tex.count("\n"), tables=tex.count("begin{tabularx}"), floats=tex.count("\\caption{"), problems=proto_run.checks(tex), unknown=unknown)
                docx.unlink()
        except Exception as error:  # noqa: BLE001
            row["error"] = f"{type(error).__name__}: {str(error)[:200]}"
        print(json.dumps(row, ensure_ascii=False), flush=True)
