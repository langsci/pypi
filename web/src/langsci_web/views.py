"""The pages: one function per entry point of the old application (see history/notes/webapp_review.md)."""

import contextlib
import csv
import io
import json
import re
import shutil
import time
from pathlib import Path
from urllib.parse import quote

from flask import Blueprint, Response, abort, current_app, g, redirect, render_template, request, send_file, url_for

from langsci_web import repos, sanityview
from langsci_web.uploads import UserError, check_suffix, display_name, read_text, save_upload, validate_doc, validate_docx, validate_odt

bp = Blueprint("main", __name__)


@contextlib.contextmanager
def _guard(job):
    """A job that was refused (UserError) is deleted at once; one that crashed keeps its directory for the operator (the
    `worker.log`), without the uploaded manuscript, until the time to live is over"""
    try:
        yield
    except UserError:
        _jobs().discard(job)
        raise
    except BaseException:
        shutil.rmtree(job.input, ignore_errors=True)
        raise


EXAMPLE_REFERENCES = """Bloomfield, Leonard. 1925. On the sound-system of central Algonquian. Language 1(4). 130-156.

Lahiri, Aditi (ed.). 2000. Analogy, leveling, markedness: Principles of change in phonology and morphology (Trends in Linguistics 127). Berlin: Mouton de Gruyter.
"""

EXAMPLE_BIB = """%This is a comment

@article{Jones1999,
  author = {Jane Jones et al},
  year = {1999},
  title = {Exploring unknown movements of NP},
  journal = {Annals of Improbable research}
}

@BOOK{Smith2000,
  author = {John Smith},
  year = {2000},
  title = {A Grammar of the Turkish Language},
  publisher = {Oxford University Press}
}
"""


def _jobs():
    return current_app.extensions["langsci_jobs"]


def _cfg(name):
    return current_app.config[name]


def _new_job(kind: str):
    job = _jobs().new(kind)
    g.job_ref = job.id[:4]  # for the event log: enough to find the directory, not enough to open the result
    return job


def _run(job, task: str, params: dict, **kwargs) -> dict:
    """Run a worker and put its outcome (ok, user_error:<status>, crash) and duration into the event log"""
    started, outcome = time.monotonic(), "ok"
    try:
        return _jobs().run(job, task, params, **kwargs)
    except UserError as error:
        outcome = f"user_error:{error.status}"
        raise
    except BaseException:
        outcome = "crash"
        raise
    finally:
        current_app.extensions["langsci_events"].write(
            "worker", rid=g.get("request_id"), task=task, outcome=outcome, seconds=round(time.monotonic() - started, 1), job=job.id[:4]
        )


def _store_meta(job, kind: str, title: str, repo: dict | None = None, layout: str | None = None) -> None:
    (job.path / "meta.json").write_text(json.dumps({"kind": kind, "title": title, "repo": repo, "layout": layout}), encoding="utf-8")


def _finish(job, kind: str, title: str, repo: dict | None = None, query: dict | None = None, layout: str | None = None):
    """Keep the result of a job for a while and send the browser to it (so that reloading does not upload again)"""
    shutil.rmtree(job.input, ignore_errors=True)  # the manuscript itself is not kept, only the result
    _store_meta(job, kind, title, repo, layout)
    return redirect(url_for("main.result", job_id=job.id, **(query or {})), 303)


# --- home ------------------------------------------------------------------------------------------------------------------

CONVERTER_NAMES = {
    "pandoc": "pandoc (reads Word and LibreOffice files; the converter that is developed further: please tell us what you miss)",
    "w2l": "Writer2LaTeX (the converter used so far; LibreOffice files only)",
}


@bp.get("/")
def index():
    return render_template(
        "index.html",
        suffixes=", ".join(_cfg("UPLOAD_SUFFIXES")),
        converters=_cfg("DOC2TEX_CONVERTERS"),
        default_converter=_cfg("DOC2TEX_CONVERTER"),
        converter_names=CONVERTER_NAMES,
        overleaf=bool(_cfg("OVERLEAF_TOKEN_FILE")),
        organisation=_cfg("GITHUB_ORGANISATION"),
    )


@bp.get("/health")
def health():
    return "ok\n", 200, {"Content-Type": "text/plain; charset=utf-8"}


# --- doc2tex ---------------------------------------------------------------------------------------------------------------


KEY_PATTERN = re.compile(r"[a-z][a-z0-9]{0,29}")
VALIDATORS = {".odt": validate_odt, ".docx": validate_docx}


def _doc2tex_options(form, suffix: str) -> tuple[str, str | None]:
    """The converter and the author key of the form (both optional): the converter must be one that this server offers (Writer2LaTeX only reads odt),
    the key is lower case letters and digits (it becomes part of the labels, `ex:smith:1`, and of the names of the pictures)"""
    converter = (form.get("converter") or _cfg("DOC2TEX_CONVERTER")).strip()
    if converter not in _cfg("DOC2TEX_CONVERTERS"):
        raise UserError("This converter is not offered.")
    if converter == "w2l" and suffix != ".odt":
        raise UserError("Writer2LaTeX reads LibreOffice files (.odt) only. Choose pandoc for a Word file.")
    key = (form.get("key") or "").strip().lower()
    if key and not KEY_PATTERN.fullmatch(key):
        raise UserError("The author key may only have the letters a-z and digits, start with a letter and be at most 30 characters long (for example smith).")
    return converter, key or None


@bp.post("/doc2tex")
def doc2tex():
    storage = request.files.get("docfile")
    if storage is None or not storage.filename:
        raise UserError("You did not choose a file.")
    suffix = check_suffix(storage.filename, _cfg("UPLOAD_SUFFIXES"))
    converter, key = _doc2tex_options(request.form, suffix)
    job = _new_job("doc2tex")
    with _guard(job):
        path = job.input / f"upload{suffix}"
        save_upload(storage, path, _cfg("MAX_CONTENT_LENGTH"))
        VALIDATORS.get(suffix, validate_doc)(path, _cfg("MAX_ODT_UNCOMPRESSED_BYTES"), _cfg("MAX_ODT_ENTRIES"), _cfg("MAX_ODT_RATIO"))
        environment = {"SOFFICE_MAX_MB": str(_cfg("SOFFICE_MAX_MB")), "PANDOC_MAX_MB": str(_cfg("PANDOC_MAX_MB"))}
        _run(job, "doc2tex", {"converter": converter, "key": key, "suffix": suffix}, extra_env=environment)
    return _finish(job, "doc2tex", display_name(storage.filename))


@bp.get("/doc2tex")
def doc2tex_form():
    return redirect(url_for("main.index") + "#doc2tex", 303)


# --- bibliography tools ----------------------------------------------------------------------------------------------------


MAX_UNCONVERTED_PER_REQUEST = 200  # lines of txt2bib that no pattern converted and that are kept for inspection (see UNCONVERTED_FILE)
MAX_UNCONVERTED_LINE = 2000  # characters of such a line that are kept


def _bib_tool(task: str, template: str, example: str):
    text, output = example, ""
    if request.method == "POST":
        text = read_text(request.form.get("bibinput", ""), _cfg("MAX_TEXT_BYTES"), "The text")
        job = _new_job(task)
        try:
            result = _run(job, task, {"text": text})
            output = result["output"]
            for line in result.get("unconverted", [])[:MAX_UNCONVERTED_PER_REQUEST]:
                current_app.extensions["langsci_unconverted"].write("unconverted", rid=g.get("request_id"), text=line[:MAX_UNCONVERTED_LINE])
        finally:
            _jobs().discard(job)  # nothing to keep
    return render_template(template, bibinput=text, biboutput=output)


@bp.route("/txt2bib", methods=["GET", "POST"])
def txt2bib():
    return _bib_tool("txt2bib", "txt2bib.html", EXAMPLE_REFERENCES)


@bp.route("/normalizebib", methods=["GET", "POST"])
def normalizebib():
    return _bib_tool("normalizebib", "normalizebib.html", EXAMPLE_BIB)


# --- guideline checks ------------------------------------------------------------------------------------------------------


@bp.route("/sanity", methods=["GET", "POST"])
def sanity():
    if request.method == "GET":
        return render_template("sanity.html")
    storage = request.files.get("texbib")
    if storage is None or not storage.filename:
        raise UserError("You did not choose a file.")
    suffix = check_suffix(storage.filename, {".tex", ".bib"})
    text = read_text(storage.stream.read(_cfg("MAX_TEXT_BYTES") + 1), _cfg("MAX_TEXT_BYTES"), "The file")
    job = _new_job("sanity")
    with _guard(job):
        (job.input / f"local-upload{suffix}").write_text(text, encoding="utf-8")  # SanityDir only looks at local*.tex|bib
        _run(job, "sanity", {"display_name": display_name(storage.filename)})
    return _finish(job, "sanity", display_name(storage.filename))


def _repo_check(kind: str, label: str):
    if kind == "overleaf" and not (_cfg("OVERLEAF_TOKEN_FILE") and Path(_cfg("OVERLEAF_TOKEN_FILE")).is_file()):
        raise UserError("Overleaf projects cannot be checked on this server.", 404)
    if request.method == "GET":
        carry = sanityview.View.from_args(request.args).query()  # the way the last result was shown (dismissals, grouping, folding)
        return render_template("sanity_repo.html", kind=kind, label=label, url=request.args.get("url", "")[:300], carry=carry)
    try:
        ref = repos.parse_url(request.form.get("url", ""), kind, _cfg("GITHUB_ORGANISATION"))
    except repos.RepoError as error:
        raise UserError(str(error)) from None
    params = {"kind": ref.kind, "id": ref.id}
    environment = {}
    if kind == "overleaf":
        params["token_file"] = str(_cfg("OVERLEAF_TOKEN_FILE"))
        askpass = repos.write_askpass(Path(_cfg("DATA_DIR")) / "bin")
        params["askpass"] = str(askpass)
        environment["LANGSCI_ASKPASS_DIR"] = str(askpass.parent)  # the sandbox hides DATA_DIR, but not this
    job = _new_job("sanity")
    cache = _jobs().repo_dir(ref.key)  # the checkout stays there for the next check
    environment["LANGSCI_REPO_DIR"] = str(cache)
    with _guard(job):
        _run(job, "sanity_repo", params, network=True, extra_env=environment)
    repo = {"kind": kind, "url": request.form["url"].strip()[:300]}
    return _finish(job, "sanity", f"{kind}: {ref.id}", repo=repo, query=sanityview.View.from_args(request.form).query())


@bp.route("/sanity/github", methods=["GET", "POST"])
def sanity_github():
    return _repo_check("github", "GitHub project")


@bp.route("/sanity/overleaf", methods=["GET", "POST"])
def sanity_overleaf():
    return _repo_check("overleaf", "Overleaf project")


# --- results and downloads -------------------------------------------------------------------------------------------------


def _overleaf(job, data: dict) -> tuple[str | None, str | None]:
    """`(download path of the project zip, link that opens it in Overleaf)` of a job whose worker made a project (`data["zip"]`):
    doc2tex (the converted text) and the example conversions (the examples as a chapter) share this"""
    if not data.get("zip") or not job.zip_file.is_file():
        return None, None
    download_path = url_for("main.download", job_id=job.id)
    public = _cfg("PUBLIC_BASE_URL").rstrip("/")  # Overleaf has to be able to fetch the zip from outside
    zip_url = public + download_path if public else url_for("main.download", job_id=job.id, _external=True)
    return download_path, f"https://www.overleaf.com/docs?snip_uri={quote(zip_url, safe='')}&engine=xelatex"


def _example_rows(csv_text: str) -> list[list[str]]:
    """The rows of `examples.csv` without the header, for a table. The cells keep their tabs: HTML shows them as one space, so the
    page makes them visible with `white-space: pre-wrap` (`.cldf` in the template)."""
    return list(csv.reader(io.StringIO(csv_text)))[1:]


@bp.get("/result/<job_id>")
def result(job_id):
    job = _jobs().get(job_id)
    if job is None or not job.result_file.is_file() or not (job.path / "meta.json").is_file():
        raise UserError("This result does not exist (any more). Results are kept for a day.", 404)
    meta = json.loads((job.path / "meta.json").read_text(encoding="utf-8"))
    data = json.loads(job.result_file.read_text(encoding="utf-8"))["data"]
    if meta["kind"] in ("eaf2cldf", "flex2cldf"):
        download_path, overleaf = _overleaf(job, data)
        if meta.get("layout") == "otc":
            g.otc_layout = True  # the page needs the stylesheet and the images of the OTC site: a wider Content-Security-Policy (app.py)
            return render_template(
                "otc_result.html", title=meta["title"], data=data, job_id=job.id, rows=_example_rows(data["csv"]), overleaf=overleaf, download_path=download_path
            )
        return render_template(
            "result_examples.html", title=meta["title"], kind=meta["kind"], data=data, job_id=job.id, overleaf=overleaf, download_path=download_path
        )
    if meta["kind"] == "doc2tex":
        download_path, overleaf = _overleaf(job, data)
        converter = data.get("converter", "")
        return render_template(
            "result_doc2tex.html", title=meta["title"], texts=data["texts"], overleaf=overleaf, download_path=download_path,
            report=data.get("report", []), converter_name=CONVERTER_NAMES.get(converter, converter).split(" (")[0],
        )
    view = sanityview.View.from_args(request.args)
    page = sanityview.apply(data["files"], data["images"], view)
    again = None
    if meta.get("repo"):  # check the same project again; how you look at it (dismissals, grouping) is carried along: it is in the address, not on the server
        again = url_for(f"main.sanity_{meta['repo']['kind']}", url=meta["repo"]["url"], **view.query())
    return render_template("result_sanity.html", title=meta["title"], job_id=job.id, page=page, again=again)


@bp.get("/download/<job_id>.zip")
def download(job_id):
    job = _jobs().get(job_id)
    if job is None or not job.zip_file.is_file():
        abort(404)
    return send_file(job.zip_file, mimetype="application/zip", as_attachment=True, download_name="langsci-project.zip")


EXAMPLE_FILES = {"examples.csv": ("csv", "text/csv"), "examples.tex": ("tex", "application/x-tex"), "examples.pdf": (None, "application/pdf")}


@bp.get("/download/<job_id>/<name>")
def download_examples(job_id, name):
    """The csv, the LaTeX or the PDF of a finished `eaf2cldf` or `flex2cldf` job as a file (tabs inside csv cells do not survive a
    copy from a text area)"""
    job = _jobs().get(job_id)
    if name not in EXAMPLE_FILES or job is None or not job.result_file.is_file() or not (job.path / "meta.json").is_file():
        abort(404)
    if json.loads((job.path / "meta.json").read_text(encoding="utf-8"))["kind"] not in ("eaf2cldf", "flex2cldf"):
        abort(404)
    key, mimetype = EXAMPLE_FILES[name]
    if key is None:  # the PDF is a file of the job, not part of the result data
        if not (job.path / name).is_file():
            abort(404)
        return send_file(job.path / name, mimetype=mimetype, as_attachment=True, download_name=name)
    data = json.loads(job.result_file.read_text(encoding="utf-8"))["data"]
    return Response(data[key], mimetype=mimetype, headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


# --- ELAN and FLEx to CLDF and LaTeX ---------------------------------------------------------------------------------------

# the output types of langsci.igt.OUTPUT_TYPES, with a label for the form (a test keeps the two together)
LATEX_OUTPUT_TYPES = {
    "examples": "numbered examples (gb4e)",
    "lines": "vernacular and translation side by side",
    "columns": "tables of two columns",
    "pages": "vernacular and translation on alternating pages",
    "translation": "the translations only",
}
LANGUAGE_CODE = re.compile(r"[a-z]{2,3}(-[a-z]{2,4})?")
ITEM_LANGUAGE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,19}")  # the lang attribute of a FLEx item: nv, en, apy, x-ipa
MAX_TIER_TYPES = 30
MAX_NAME_LENGTH = 100


def _names(text: str, what: str) -> list[str]:
    """The comma-separated names of a form field: linguistic types of ELAN tiers, which may contain spaces and brackets"""
    names = [name.strip() for name in (text or "").split(",") if name.strip()]
    if len(names) > MAX_TIER_TYPES or any(len(name) > MAX_NAME_LENGTH or not name.isprintable() for name in names):
        raise UserError(f"{what}: at most {MAX_TIER_TYPES} names of at most {MAX_NAME_LENGTH} characters, separated by commas.")
    return names


def _latex_params(form) -> dict:
    output_type = form.get("output_type", "examples")
    if output_type not in LATEX_OUTPUT_TYPES:
        raise UserError("Unknown kind of LaTeX output.")
    title = form.get("title", "").strip()
    if len(title) > 200 or not title.isprintable():
        raise UserError("The title is too long.")
    return {
        "output_type": output_type,
        "orthographic_line": form.get("orthographic_line") == "on",
        "standalone": form.get("standalone") == "on",
        "title": title,
    }


def _eaf_params(form) -> dict:
    languages = [code.lower() for code in re.split(r"[\s,;]+", form.get("languages", "").strip()) if code]
    if languages == ["any"]:
        languages = None  # no language detection: the linguistic type of a tier alone decides
    elif languages == ["additional"]:
        languages = "additional"  # English, Portuguese, Russian, Indonesian, Chinese, Arabic: expanded by the worker (langsci.elan)
    elif len(languages) > 10 or any(not LANGUAGE_CODE.fullmatch(code) for code in languages):
        raise UserError("Languages of the translation: ISO 639-1 codes such as en or es, separated by commas (at most 10), or additional, or any.")
    gloss_tier = form.get("gloss_tier", "").strip()
    if len(gloss_tier) > 2 * MAX_NAME_LENGTH or not gloss_tier.isprintable():
        raise UserError("The name of the gloss tier is too long.")
    return {
        "languages": ["en"] if languages == [] else languages,
        "gloss_tier": gloss_tier,
        "unglossed": form.get("unglossed") == "on",
        "transcription_types": _names(form.get("transcription_types", ""), "Transcription tier types"),
        "translation_types": _names(form.get("translation_types", ""), "Translation tier types"),
        "gloss_types": _names(form.get("gloss_types", ""), "Gloss tier types"),
        "comment_types": _names(form.get("comment_types", ""), "Comment tier types"),
        **_latex_params(form),
    }


def _flex_params(form) -> dict:
    languages = {}
    for field in ("object_language", "gloss_language"):
        value = form.get(field, "").strip()
        if value and not ITEM_LANGUAGE.fullmatch(value):
            raise UserError("Languages: the code that FLEx uses for the language (for example nv or en), or nothing.")
        languages[field] = value
    return {**languages, **_latex_params(form)}


def _examples_upload(kind: str, field: str, suffix: str, params_of, layout: str | None = None, accepted: tuple[str, ...] | None = None):
    """The common part of the conversions: one uploaded file and the options of the form -> a job -> its result page.
    The file is stored as `upload<suffix>` (what the worker reads); `accepted` are the suffixes the client's file name may have."""
    storage = request.files.get(field)
    if storage is None or not storage.filename:
        raise UserError("You did not choose a file.")
    check_suffix(storage.filename, accepted or (suffix,))
    params = params_of(request.form)
    job = _new_job(kind)
    with _guard(job):
        save_upload(storage, job.input / f"upload{suffix}", _cfg("MAX_CONTENT_LENGTH"))
        _run(job, kind, params)
    return _finish(job, kind, display_name(storage.filename), layout=layout)


# The addresses /eaf2cldf and /flex2cldf exist in every deployment (so does /doc2tex), under the mount point of the deployment
# (/doc2tex, /otcapp, ...). The setting EXAMPLES_LAYOUT picks the pages: "langsci" (the default) has a form for each kind of file;
# "otc" is the page of the Open Text Collections site (its header, menu and footer): the same form at both addresses, which takes
# either kind of file and picks the converter by the suffix of the file name (.eaf: ELAN; .flextext and .xml: FLEx). The result
# page is in the layout of the job (`layout` in meta.json), so a result stays as it was made when the setting changes.

OTC_SUFFIXES = {".eaf": ("eaf2cldf", ".eaf"), ".flextext": ("flex2cldf", ".flextext"), ".xml": ("flex2cldf", ".flextext")}


def _otc_types(form, kind: str) -> list[str]:
    """The type of the tier of a kind from the form: `auto` or nothing means the known ones"""
    value = form.get(f"tier-type-{kind}", "").strip()
    return [] if value.lower() in ("", "auto") else _names(value, f"Type of the {kind} tier")


def _otc_params(form, task: str) -> dict:
    latex = {"output_type": "examples", "orthographic_line": True}
    if task == "flex2cldf":
        return latex
    # English is always allowed (the default of the converter); the two checkboxes add Spanish and Portuguese
    languages = ["en", *(code for field, code in (("spanish", "es"), ("portuguese", "pt")) if form.get(field))]
    return {
        "languages": languages,
        **{f"{kind}_types": _otc_types(form, kind) for kind in ("transcription", "translation", "gloss", "comment")},
        **latex,
    }


def _otc_examples():
    if request.method == "GET":
        g.otc_layout = True  # see the result page
        return render_template("otc_convert.html", action=url_for(request.endpoint))
    storage = request.files.get("input_file")
    if storage is None or not storage.filename:
        raise UserError("You did not choose a file.")
    task, suffix = OTC_SUFFIXES[check_suffix(storage.filename, tuple(OTC_SUFFIXES))]
    return _examples_upload(task, "input_file", suffix, lambda form: _otc_params(form, task), layout="otc", accepted=tuple(OTC_SUFFIXES))


@bp.route("/eaf2cldf", methods=["GET", "POST"])
def eaf2cldf():
    if _cfg("EXAMPLES_LAYOUT") == "otc":
        return _otc_examples()
    if request.method == "GET":
        return render_template("eaf2cldf.html", output_types=LATEX_OUTPUT_TYPES)
    return _examples_upload("eaf2cldf", "eaffile", ".eaf", _eaf_params)


@bp.route("/flex2cldf", methods=["GET", "POST"])
def flex2cldf():
    if _cfg("EXAMPLES_LAYOUT") == "otc":
        return _otc_examples()
    if request.method == "GET":
        return render_template("flex2cldf.html", output_types=LATEX_OUTPUT_TYPES)
    return _examples_upload("flex2cldf", "flexfile", ".flextext", _flex_params)


# --- addresses of the old application --------------------------------------------------------------------------------------


@bp.get("/doc2bib")
def old_doc2bib():
    return redirect(url_for("main.txt2bib"), 301)


@bp.get("/githubsanity")
def old_githubsanity():
    return redirect(url_for("main.sanity_github", url=request.args.get("githuburl", "")), 301)


@bp.get("/overleafsanity")
def old_overleafsanity():
    return redirect(url_for("main.sanity_overleaf", url=request.args.get("overleafurl", "")), 301)
