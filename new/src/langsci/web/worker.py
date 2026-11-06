"""The worker: does one task for one job in its own process.

    python -m langsci.web.worker JOBDIR

Reads `JOBDIR/request.json` (`task`, `params`, `limits`, `config`), writes `JOBDIR/result.json`:

    {"ok": true, "data": {...}}                                  the task's result
    {"ok": false, "message": "...", "status": 422}               a problem with the input, shown to the user

Anything else that goes wrong is logged (the job's `worker.log`) and reported as a failure without details. All printing of the
library code (the converters print a lot) goes to that log too.
"""

import hashlib
import json
import os
import resource
import shutil
import sys
import traceback
from pathlib import Path


class TaskError(Exception):
    """A problem with the input that the user should see"""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.message = message
        self.status = status


def _limits(limits: dict) -> None:
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if limits.get("cpu"):
        resource.setrlimit(resource.RLIMIT_CPU, (limits["cpu"], limits["cpu"]))
    if limits.get("fsize"):
        resource.setrlimit(resource.RLIMIT_FSIZE, (limits["fsize"], limits["fsize"]))


# --- tasks ---------------------------------------------------------------------------------------------------------------


def doc2tex(job: Path, params: dict, config: dict) -> dict:
    """odt -> the four texts and, if a skeleton is configured, the zip for Overleaf"""
    from langsci.conversion.convertertools import convert

    odt = job / "input" / "upload.odt"
    work = job / "work"
    try:
        document = convert(str(odt), wd=str(work), tmpdir=str(work))
    except (UnicodeEncodeError, FileNotFoundError, ValueError, IndexError):
        traceback.print_exc()
        raise TaskError(
            "The file could not be converted. Common causes: 1. an automatic table of contents or index (remove it, save, try again); "
            "2. faulty Unicode; 3. many graphics; 4. complicated tables. Remove problematic elements, save as odt and retry."
        ) from None
    zipped = False
    skeleton = config.get("SKELETON_DIR")
    if skeleton and Path(skeleton).is_dir():
        document.ziptex(skeletondir=skeleton, outdir=str(job), workdir=str(work))
        (job / f"{document.zipfn}.zip").rename(job / "project.zip")
        zipped = True
    preamble = "\n\n".join(
        ["%Copy this to localcommands.tex", document.packages, document.environments, document.commands, document.counters]
    )
    return {
        "texts": {"book": document.modtext, "chapter": document.papertext, "preamble": preamble, "expert": document.text},
        "zip": zipped,
    }


def txt2bib(job: Path, params: dict, config: dict) -> dict:
    """One reference per line -> BibTeX"""
    from langsci.bib.bibtools import Record

    lines = [line for line in params["text"].splitlines() if line.strip()]
    return {"output": "\n\n".join(Record(line).bibstring for line in lines)}


def normalizebib(job: Path, params: dict, config: dict) -> dict:
    """Same as the command `normalizebib` (the old web application passed split_preamble=False, which doubled the @ of a first
    record and dropped a comment at the top of the file)"""
    from langsci.bib.bibtools import normalize

    return {"output": normalize(params["text"])}


def _examples_zip(job: Path, config: dict, examples: list, params: dict) -> bool:
    """If a skeleton is configured: the project for Overleaf (`project.zip`, the same as doc2tex makes) with the examples as its chapter.
    The chapter is the LaTeX without the document around it (`standalone` does not apply)."""
    skeleton = config.get("SKELETON_DIR")
    if not examples or not skeleton or not Path(skeleton).is_dir():
        return False
    from langsci.conversion.convertertools import write_project_zip
    from langsci.igt import to_tex

    chapter = to_tex(
        examples,
        title=params.get("title", ""),
        output_type=params.get("output_type", "examples"),
        orthographic_line=params.get("orthographic_line", True),
        standalone=False,
    )
    name = write_project_zip(chapter, skeleton, str(job), str(job / "work"))
    (job / f"{name}.zip").rename(job / "project.zip")
    return True


def eaf2cldf(job: Path, params: dict, config: dict) -> dict:
    """An ELAN file (input/upload.eaf) -> its glossed sentences as CLDF csv (the table `examples.csv`) and as LaTeX (langsci-gb4e)

    `params`: `languages` (ISO 639-1 codes of the translations), `gloss_tier` (a TIER_ID), the linguistic types of the four kinds of tiers
    (`transcription_types`, `translation_types`, `gloss_types`, `comment_types`: empty means the known ones), and for the LaTeX
    `output_type`, `orthographic_line`, `standalone`, `title`."""
    from langsci.elan import ADDITIONAL_LANGUAGES, ElanError, ElanFile
    from langsci.igt import to_csv, to_tex

    path = job / "input" / "upload.eaf"
    try:
        eaf = ElanFile(path)
        eaf.populate(
            transcription_types=params.get("transcription_types") or None,
            translation_types=params.get("translation_types") or None,
            gloss_types=params.get("gloss_types") or None,
            comment_types=params.get("comment_types") or None,
            major_languages=ADDITIONAL_LANGUAGES if params.get("languages") == "additional" else params.get("languages", ["en"]),  # None: no detection
        )
        unglossed = bool(params.get("unglossed", False))
        examples = eaf.examples(params.get("gloss_tier") or None, include_unglossed=unglossed)
        # nothing found and the sentences were not asked for: say how many there are, so that the page can offer them
        available = 0 if examples or unglossed else len(eaf.examples(params.get("gloss_tier") or None, include_unglossed=True))
    except ElanError as error:
        raise TaskError(f"This is not a usable ELAN file: {str(error).replace(str(path), 'the file')}") from None
    tex = to_tex(
        examples,
        title=params.get("title", ""),
        output_type=params.get("output_type", "examples"),
        orthographic_line=params.get("orthographic_line", True),
        standalone=params.get("standalone", False),
    )
    types = dict(eaf.tier_overview())
    used = [
        {"kind": kind, "tier": tier_id, "type": types.get(tier_id, "")}
        for kind, tier_ids in eaf.tiers_used.items()
        for tier_id in tier_ids
    ]
    without_translation = sum(1 for row in examples if row.translation == "TRANSLATION NOT RETRIEVED")
    return {
        "count": len(examples),
        "unglossed": sum(1 for row in examples if not row.analyzed_word),
        "available_unglossed": available,
        "csv": to_csv(examples),
        "tex": tex,
        "tiers": eaf.tier_overview(),
        "used": used,
        "without_translation": without_translation,
        "zip": _examples_zip(job, config, examples, params),
    }


def flex2cldf(job: Path, params: dict, config: dict) -> dict:
    """A FLEx text export (input/upload.flextext) -> its phrases as CLDF csv (the table `examples.csv`) and as LaTeX (langsci-gb4e)

    `params`: `object_language` and `gloss_language` (the `lang` of the FLEx items; empty: found in the file), and for the LaTeX
    `output_type`, `orthographic_line`, `standalone`, `title`."""
    from langsci.flex import FlexError, read_examples
    from langsci.igt import to_csv, to_tex

    path = job / "input" / "upload.flextext"
    try:
        examples = read_examples(path, params.get("object_language") or None, params.get("gloss_language") or None)
    except FlexError as error:
        raise TaskError(f"This is not a usable FLEx text export: {str(error).replace(str(path), 'the file')}") from None
    tex = to_tex(
        examples,
        title=params.get("title", ""),
        output_type=params.get("output_type", "examples"),
        orthographic_line=params.get("orthographic_line", True),
        standalone=params.get("standalone", False),
    )
    return {"count": len(examples), "csv": to_csv(examples), "tex": tex, "zip": _examples_zip(job, config, examples, params)}


def _error_data(error) -> dict:
    return {
        "line": error.linenr + 1 if isinstance(error.linenr, int) else "",
        "pre": error.pre[-100:],
        "offending": error.offendingstring,
        "post": error.post[:100],
        "msg": error.msg,
        "cls": str(error.name),  # the kind of message: what "dismiss all like this" refers to
        "color": int(error.name) % 12,  # one of 12 colours in the stylesheet, the same for the same message
    }


def _image_error_data(message: str) -> dict:
    number = int(hashlib.sha1(message.encode("utf-8")).hexdigest()[:9], 16)
    return {"line": "", "pre": "", "offending": "", "post": "", "msg": message, "cls": str(number), "color": number % 12}


def _sanity(directory: Path) -> dict:
    from langsci.latex.sanity import SanityDir

    checked = SanityDir(str(directory), ignorecodes=[])
    checked.check()
    files = [
        {"name": Path(name).name, "errors": [_error_data(e) for e in errors]} for name, errors in sorted(checked.texterrors.items())
    ]
    images = [
        {"name": Path(name).name, "errors": [_image_error_data(str(e)) for e in errors]}
        for name, errors in sorted(checked.imgerrors.items())
        if errors
    ]
    return {"files": files, "images": images}


def sanity(job: Path, params: dict, config: dict) -> dict:
    """One uploaded tex or bib file (stored as input/local-upload.tex|bib, the name SanityDir looks for); it is shown under the
    client's file name `display_name`"""
    data = _sanity(job / "input")
    for file in data["files"]:
        file["name"] = params.get("display_name", file["name"])
    return data


def sanity_repo(job: Path, params: dict, config: dict) -> dict:
    """Check a GitHub or Overleaf project. The checkout stays in the repository's cache directory (LANGSCI_REPO_DIR, set by the
    application; inside the job if there is none), so that a repeated check only fetches the changes; the checker works on a
    clean copy that is deleted again."""
    from langsci.web import repos

    ref = repos.RepoRef(params["kind"], params["id"])
    limit = config["MAX_REPO_BYTES"]
    cache = Path(os.environ.get("LANGSCI_REPO_DIR") or job / "cache")
    checkout, copy = cache / "checkout", job / "repo"
    try:
        with repos.locked(cache):
            repos.update(ref, checkout, home=job / "home", token_file=params.get("token_file"), askpass=params.get("askpass"))
            if repos.tree_size(checkout) > limit:
                shutil.rmtree(checkout, ignore_errors=True)
                raise repos.RepoError("The repository is too large to be checked here.")
            os.utime(cache)  # marks the cache as used, for the cleanup of old ones
            repos.export_tree(checkout, copy)
        repos.prepare(copy, limit)
    except repos.RepoError as error:
        shutil.rmtree(copy, ignore_errors=True)
        raise TaskError(str(error)) from None
    try:
        return _sanity(copy)
    finally:
        shutil.rmtree(copy, ignore_errors=True)


TASKS = {
    "doc2tex": doc2tex,
    "txt2bib": txt2bib,
    "normalizebib": normalizebib,
    "eaf2cldf": eaf2cldf,
    "flex2cldf": flex2cldf,
    "sanity": sanity,
    "sanity_repo": sanity_repo,
}


def main(argv=None) -> int:
    job = Path(sys.argv[1] if argv is None else argv[0]).resolve()
    request = json.loads((job / "request.json").read_text(encoding="utf-8"))
    log = open(job / "worker.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = log  # the converters print
    result_file = job / "result.json"
    try:
        _limits(request.get("limits", {}))
        data = TASKS[request["task"]](job, request.get("params", {}), request.get("config", {}))
        result = {"ok": True, "data": data}
    except TaskError as error:
        result = {"ok": False, "message": error.message, "status": error.status}
    except MemoryError:
        result = {"ok": False, "message": "The job needed too much memory.", "status": 422}
    except Exception:  # noqa: BLE001 (reported without details, logged with them)
        traceback.print_exc(file=log)
        result = {"ok": False, "message": "The job failed unexpectedly. The error was logged.", "status": 500}
    result_file.write_text(json.dumps(result), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
