"""Run one kind of corpus file through the library and write one JSON record per file.

usage: python runner.py {bib,tex,odt} CORPUS_DIR OUT.json [--jobs N] [--limit N]

--limit N processes an evenly spread, deterministic subset of N files.

`langsci` is imported from wherever PYTHONPATH / the venv points; the same runner is used for
history/old/ (PYTHONPATH=history/old) and the installed package, so results can be compared file by file.
Each file is processed in a fresh worker process (bibtools keeps global state) with a timeout.

A record is {"status": "ok" | "error:<ExceptionName>" | "timeout", "digest": sha1 of the result,
"detail": ...}. Outputs themselves are not stored: the corpus is private.
"""

import hashlib
import json
import multiprocessing as mp
import os
import shutil
import signal
import sys
import tempfile
import warnings
from pathlib import Path

TIMEOUT = 120


class Timeout(Exception):
    pass


def _alarm(signum, frame):
    raise Timeout


def digest(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8", "surrogatepass")).hexdigest()


def process_bib(path: str) -> dict:
    from langsci.bib.bibtools import normalize

    import re

    def count_records(bib: str) -> int:
        """records that are not empty, i.e. contain a "=" (records must never be lost)"""
        return sum("=" in part for part in re.split("\n *@", bib.lstrip()))

    text = Path(path).read_text(encoding="utf-8", errors="replace")
    out = normalize(text, inkeysd={}, restrict=False)
    return {
        "digest": digest(out),
        "detail": {"records_in": count_records(text), "records_out": count_records(out)},
    }


def process_tex(path: str) -> dict:
    from langsci.latex.sanity import TexFile

    f = TexFile(path)
    f.check()
    errors = [(e.linenr, e.msg) for e in f.errors]
    return {"digest": digest(json.dumps(errors)), "detail": {"errors": errors}}


def process_odt(path: str) -> dict:
    from langsci.conversion.convertertools import convert

    with tempfile.TemporaryDirectory() as tmp:
        local = os.path.join(tmp, "in.odt")
        shutil.copy(path, local)
        doc = convert(local, tmpdir=tmp, wd=tmp, converter="w2l")
        # the IPA warning lists a set; the old code printed it in hash order, the new one sorted
        parts = [
            "\n".join(l for l in p.split("\n") if not l.startswith("% ATTENTION: Diacritics"))
            for p in (doc.text, doc.modtext, doc.papertext)
        ]
    return {"digest": digest("\0".join(parts)), "detail": {"chars": [len(p) for p in parts]}}


PROCESSORS = {"bib": process_bib, "tex": process_tex, "odt": process_odt}


def work(args):
    kind, path = args
    warnings.simplefilter("ignore")
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(TIMEOUT)
    sys.stdout = open(os.devnull, "w")  # the library prints a lot
    os.dup2(os.open(os.devnull, os.O_WRONLY), 2)  # so does w2l (Java stack traces)
    try:
        rec = PROCESSORS[kind](path)
        rec["status"] = "ok"
    except Timeout:
        rec = {"status": "timeout", "digest": None, "detail": None}
    except BaseException as e:  # noqa: BLE001 - robustness run: record everything
        rec = {"status": f"error:{type(e).__name__}", "digest": None, "detail": str(e)[:200]}
    finally:
        signal.alarm(0)
    return path, rec


def main() -> None:
    if os.environ.get("PYTHONHASHSEED") != "0":
        # the conversion output depends on string hash order; fix it so runs are comparable
        os.execve(sys.executable, [sys.executable, *sys.argv[:1], *sys.argv[1:]], {**os.environ, "PYTHONHASHSEED": "0"})
    kind, corpus, out = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
    jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else os.cpu_count()
    ext = {"bib": "*.bib", "tex": "*.tex", "odt": "*.odt"}[kind]
    files = sorted(str(p) for p in (corpus / kind).rglob(ext) if p.is_file())
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
        if limit < len(files):
            files = [files[i * len(files) // limit] for i in range(limit)]
    with mp.Pool(jobs, maxtasksperchild=1) as pool:
        results = dict(pool.imap_unordered(work, [(kind, f) for f in files], chunksize=1))
    rel = {str(Path(k).relative_to(corpus)): v for k, v in sorted(results.items())}
    Path(out).write_text(json.dumps(rel, indent=0, ensure_ascii=False), encoding="utf-8")
    statuses = {}
    for r in rel.values():
        statuses[r["status"]] = statuses.get(r["status"], 0) + 1
    print(kind, len(rel), statuses)


if __name__ == "__main__":
    main()
