"""Run the pandoc backend over the odt corpus: robustness (T6), what must never appear (T2), agreement with w2l (T3). One JSON line per file.

usage: python pandoc_run.py CORPUS_DIR OUT.jsonl [--jobs N] [--limit N] [--batch N] [--no-w2l] [--store DIR]

OUT.jsonl is appended to and files already in it are skipped, so a run can be repeated in batches (`--batch N`: convert at most N new files per call) and survives a dead container.

Needs pandoc and soffice on the PATH (and w2l for the comparison). Use the system `/usr/bin/soffice` (Debian `libreoffice-writer`), not the user-space `~/.local/bin/soffice` shim: the shim
forces one fixed profile, so parallel jobs disturb each other and the results vary (`SOFFICE=~/.local/bin/soffice-raw` is the workaround). `to_docx` gives every call a profile of its own,
so no `UserInstallation` is needed here. In a container whose user has no passwd entry only a bare `soffice` call needs it (see history/notes/handover.md). A file is converted in a fresh process with a timeout; the outputs are not stored
(the corpus is private), only counts. Summary at the end: files, errors, files with defects, median agreement, time.
"""

import json
import multiprocessing as mp
import os
import resource
import shutil
import signal
import statistics
import sys
import tempfile
import time
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import pandoc_checks  # noqa: E402

TIMEOUT = 240


def _alarm(signum, frame):
    raise TimeoutError


def work(args):
    path, with_w2l, store = args
    warnings.simplefilter("ignore")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))  # a crashing soffice/java must not leave multi-GB core files
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(TIMEOUT)
    row = {"odt": Path(path).name}
    from langsci.conversion.convertertools import convert

    try:
        with tempfile.TemporaryDirectory() as tmp:
            local = os.path.join(tmp, "in.odt")
            shutil.copy(path, local)
            t = time.time()
            doc = convert(local, tmpdir=tmp, wd=tmp, converter="pandoc")
            row["pandoc_s"] = round(time.time() - t, 2)
            row["chars"] = len(doc.modtext)
            row["problems"] = pandoc_checks.problems(doc.modtext)
            row["unknown_styles"] = [line for line in doc.report if line.startswith("unknown")]
            row["notes"] = [line for line in doc.report if not line.startswith("unknown")]
            row["figures"] = len(list(Path(doc.media).iterdir())) if doc.media else 0
            if store:
                (store / (Path(path).stem + ".new.tex")).write_text(doc.modtext, encoding="utf-8")
            if with_w2l:
                t = time.time()
                old = convert(local, tmpdir=tmp, wd=tmp, converter="w2l")
                row["w2l_s"] = round(time.time() - t, 2)
                row["recall"], row["precision"] = [round(x, 3) for x in pandoc_checks.agreement(doc.modtext, old.modtext)]
                if store:
                    (store / (Path(path).stem + ".old.tex")).write_text(old.modtext, encoding="utf-8")
                row["w2l_problems"] = pandoc_checks.problems(old.modtext)
    except BaseException as error:  # noqa: BLE001 - a robustness run records everything
        row["error"] = f"{type(error).__name__}: {str(error)[:200]}"
    finally:
        signal.alarm(0)
    return row


def main() -> None:
    corpus, out = Path(sys.argv[1]), Path(sys.argv[2])
    jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 4
    files = sorted(str(p) for p in (corpus / "odt").glob("*.odt"))
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
        files = [files[i * len(files) // limit] for i in range(limit)] if limit < len(files) else files
    done = {json.loads(line)["odt"] for line in out.read_text(encoding="utf-8").splitlines() if line.strip()} if out.exists() else set()
    files = [p for p in files if Path(p).name not in done]
    if "--batch" in sys.argv:
        files = files[: int(sys.argv[sys.argv.index("--batch") + 1])]
    with_w2l = "--no-w2l" not in sys.argv
    store = Path(sys.argv[sys.argv.index("--store") + 1]) if "--store" in sys.argv else None  # keep the converted texts (to look at them or to change the metric without converting again)
    if store:
        store.mkdir(parents=True, exist_ok=True)
    sys.stdout = open(os.devnull, "w")  # w2l and the library print
    with mp.Pool(jobs, maxtasksperchild=1) as pool, open(out, "a", encoding="utf-8") as f:
        rows = []
        for row in pool.imap_unordered(work, [(p, with_w2l, store) for p in files]):
            rows.append(row)
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
    sys.stdout = sys.__stdout__
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines() if line.strip()]  # all batches so far
    ok = [r for r in rows if "error" not in r]
    print(f"{len(rows)} files, {len(rows) - len(ok)} errors, {sum(1 for r in ok if r['problems'])} with defects, "
          f"{sum(1 for r in ok if r['unknown_styles'])} with unknown styles")
    if with_w2l:
        print(f"(the w2l route has defects in {sum(1 for r in ok if r.get('w2l_problems'))} files)")
    if with_w2l and ok:
        recalls = [r["recall"] for r in ok if "recall" in r]
        print(f"recall against w2l: median {statistics.median(recalls):.3f}, below 0.9: {sum(1 for x in recalls if x < 0.9)}")
    times = [r["pandoc_s"] for r in ok]
    if times:
        print(f"pandoc route: median {statistics.median(times):.1f} s, max {max(times):.1f} s")


if __name__ == "__main__":
    main()
