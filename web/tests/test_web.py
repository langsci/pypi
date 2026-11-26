"""The web application (langsci_web): pages, uploads, limits, isolation. Offline; the odt conversion needs w2l and is skipped without it."""

import io
import json
import os
import re
import shutil
import stat
import time
import zipfile
from pathlib import Path

import pytest

pytest.importorskip("flask")

from langsci_web import create_app, repos  # noqa: E402
from langsci_web.config import DEFAULTS  # noqa: E402
from langsci_web.jobs import Jobs  # noqa: E402
from langsci_web.uploads import ODT_MIMETYPE, UserError, check_suffix, display_name, read_text, validate_odt  # noqa: E402

REAL_ODT = Path(__file__).parent / "data" / "test.odt"
needs_w2l = pytest.mark.skipif(shutil.which("w2l") is None, reason="w2l not installed")

REFERENCE = "Bloomfield, Leonard. 1925. On the sound-system of central Algonquian. Language 1(4). 130-156."


@pytest.fixture
def skeleton(tmp_path):
    directory = tmp_path / "skeleton"
    directory.mkdir()
    for name in ("main.tex", "localcommands.tex", "localpackages.tex", "langscibook.cls"):
        (directory / name).write_text(f"% {name}\n", encoding="utf-8")
    return directory


@pytest.fixture
def app(tmp_path, skeleton):
    return create_app({"DATA_DIR": str(tmp_path / "data"), "SKELETON_DIR": str(skeleton), "TESTING": True})


@pytest.fixture
def client(app):
    return app.test_client()


def page(response) -> str:
    return response.get_data(as_text=True)


def odt_bytes(entries: dict[str, bytes], mimetype: bytes = ODT_MIMETYPE) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        if mimetype is not None:
            archive.writestr("mimetype", mimetype, compress_type=zipfile.ZIP_STORED)
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def upload(client, url, field, name, data, **extra):
    return client.post(url, data={field: (io.BytesIO(data), name), **extra}, content_type="multipart/form-data")


# --- pages and headers -------------------------------------------------------------------------------------------------------


def test_home_page_lists_the_services_and_needs_no_javascript(client):
    html = page(client.get("/"))
    for entry in ("/doc2tex", "/sanity", "/sanity/github", "/txt2bib", "/normalizebib", "/eaf2cldf", "/flex2cldf"):
        assert f'"{entry}' in html
    assert "<script" not in html and "onclick" not in html and "http://" not in html
    assert "/sanity/overleaf" not in html  # no token configured: not offered


def test_security_headers_on_every_kind_of_response(client):
    for response in (client.get("/"), client.get("/nothing-here"), client.get("/static/style.css")):
        headers = response.headers
        assert "script-src" not in headers["Content-Security-Policy"] and "default-src 'none'" in headers["Content-Security-Policy"]
        assert headers["X-Content-Type-Options"] == "nosniff" and headers["X-Frame-Options"] == "DENY"
    assert client.get("/").headers["Cache-Control"] == "no-store"


def test_stylesheet_is_small():
    assert (Path(__file__).parents[1] / "src" / "langsci_web" / "static" / "style.css").stat().st_size < 6000


def test_unknown_pages_and_methods_have_plain_error_pages(client):
    assert client.get("/nothing-here").status_code == 404
    response = client.get("/sanity/../etc/passwd")
    assert response.status_code == 404 and "Traceback" not in page(response)
    assert client.delete("/").status_code == 405


# --- bibliography tools ----------------------------------------------------------------------------------------------------


def test_txt2bib_converts_references(client):
    html = page(client.post("/txt2bib", data={"bibinput": REFERENCE}))
    assert "@article{Bloomfield1925" in html and "pages = {130--156}" in html


def test_txt2bib_second_author_is_named_once_in_the_key(client):
    text = "Bailey, Guy & Ross, Garry. 1988. The shape of the superstrate: Morphosyntactic features of Ship English. English World-Wide. 9(2). 193-212."
    assert "@article{BaileyRoss1988," in page(client.post("/txt2bib", data={"bibinput": text}))


def test_txt2bib_keeps_the_lines_it_could_not_convert_and_only_those(client, app):
    lines = REFERENCE + "\nSmith J (2001) a reference in no known format"
    html = page(client.post("/txt2bib", data={"bibinput": lines}))
    assert "@article{Bloomfield1925" in html and "no known format" in html  # the line stays in the output
    stored = [json.loads(line) for line in (Path(app.config["DATA_DIR"]) / "logs" / "txt2bib-unconverted.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [entry["text"] for entry in stored] == ["Smith J (2001) a reference in no known format"]
    assert stored[0]["event"] == "unconverted" and set(stored[0]) == {"ts", "event", "rid", "text"}


def test_txt2bib_stores_nothing_if_every_line_is_converted(client, app):
    client.post("/txt2bib", data={"bibinput": REFERENCE})
    assert not (Path(app.config["DATA_DIR"]) / "logs" / "txt2bib-unconverted.jsonl").exists()


def test_the_unconverted_lines_are_not_stored_if_the_file_is_switched_off(tmp_path):
    app = create_app({"DATA_DIR": str(tmp_path), "UNCONVERTED_FILE": ""})
    app.test_client().post("/txt2bib", data={"bibinput": "no known format"})
    assert not (tmp_path / "logs" / "txt2bib-unconverted.jsonl").exists()


def test_normalizebib_normalizes_and_keeps_the_comment_on_top(client):
    html = page(client.post("/normalizebib", data={"bibinput": "%a comment\n@book{smith2000,\n author = {John Smith},\n year = {2000},\n title = {A Grammar},\n publisher = {OUP}\n}\n"}))
    assert "address = {Oxford}" in html and "%a comment" in html and "@@" not in html


def test_bib_tools_show_an_example_first_and_keep_no_job(client, app):
    html = page(client.get("/txt2bib"))
    assert "Bloomfield" in html
    client.post("/txt2bib", data={"bibinput": REFERENCE})
    assert list((Path(app.config["DATA_DIR"]) / "jobs").iterdir()) == []


def test_too_long_text_is_refused_without_starting_a_job(tmp_path):
    app = create_app({"DATA_DIR": str(tmp_path), "MAX_TEXT_BYTES": 100})
    response = app.test_client().post("/txt2bib", data={"bibinput": "x" * 101})
    assert response.status_code == 413 and "too long" in page(response)


def test_text_with_binary_data_is_refused(client):
    assert client.post("/normalizebib", data={"bibinput": "a\x00b"}).status_code == 400


# --- guideline check of a file ---------------------------------------------------------------------------------------------


def test_sanity_check_of_a_tex_file(client):
    source = b"\\documentclass{article}\n\\begin{document}\nSmith et al. found it in pages 12-14, \\small text\n\\end{document}\n"
    response = upload(client, "/sanity", "texbib", "chapter.tex", source)
    assert response.status_code == 303
    html = page(client.get(response.headers["Location"]))
    assert "possible error" in html and "<summary>chapter.tex" in html and "local-upload.tex" not in html
    assert "et al." in html and 'class="issue c' in html


def test_sanity_check_of_a_bib_file(client):
    response = upload(client, "/sanity", "texbib", "refs.bib", b"@book{Smith2000,\n author = {Smith, John},\n title = {A grammar},\n year = {2000}\n}\n")
    assert response.status_code == 303


def test_sanity_refuses_other_suffixes_and_non_utf8(client):
    assert upload(client, "/sanity", "texbib", "x.exe", b"MZ").status_code == 400
    assert upload(client, "/sanity", "texbib", "x.tex", b"\xff\xfe\x00").status_code == 400
    assert client.post("/sanity", data={}, content_type="multipart/form-data").status_code == 400


def test_uploaded_text_is_kept_only_as_result(client, app):
    response = upload(client, "/sanity", "texbib", "ch.tex", b"Hello  world\n")
    job_id = response.headers["Location"].rsplit("/", 1)[-1]
    job = Path(app.config["DATA_DIR"]) / "jobs" / job_id
    assert (job / "result.json").exists() and not (job / "input").exists()


def test_the_client_filename_is_only_displayed_never_used_as_a_path(client, app):
    response = upload(client, "/sanity", "texbib", "../../etc/<b>x</b>.tex", b"Hello  world\n")
    html = page(client.get(response.headers["Location"]))
    assert "<b>" not in html
    assert not (Path(app.config["DATA_DIR"]).parent / "etc").exists()


# --- doc2tex -----------------------------------------------------------------------------------------------------------------


@needs_w2l
def test_doc2tex_converts_an_odt_and_offers_zip_and_overleaf(client, app):
    response = upload(client, "/doc2tex", "docfile", "My paper.odt", REAL_ODT.read_bytes())
    assert response.status_code == 303
    location = response.headers["Location"]
    html = page(client.get(location))
    assert "My_paper.odt" in html and '<label for="tab-1">book</label>' in html and '<label for="tab-3">preamble</label>' in html
    assert "<details" not in html and html.count('type="radio"') == 4 and html.count('<div class="panel">') == 4 and " checked>" in html  # tabs, no accordion
    assert "overleaf.com/docs?snip_uri=http%3A%2F%2Flocalhost%2Fdownload%2F" in html and "&amp;engine=xelatex" in html
    job_id = location.rsplit("/", 1)[-1]
    archive = client.get(f"/download/{job_id}.zip")
    assert archive.status_code == 200 and archive.mimetype == "application/zip"
    assert "attachment" in archive.headers["Content-Disposition"]
    names = zipfile.ZipFile(io.BytesIO(archive.data)).namelist()
    assert "langscibook.cls" in names and "chapters/filename.tex" in names
    job = Path(app.config["DATA_DIR"]) / "jobs" / job_id
    assert not (job / "input").exists()  # the manuscript is not kept


@needs_w2l
def test_doc2tex_public_base_url_is_used_for_the_overleaf_link(tmp_path, skeleton):
    app = create_app({"DATA_DIR": str(tmp_path), "SKELETON_DIR": str(skeleton), "PUBLIC_BASE_URL": "https://tools.example.org/"})
    client = app.test_client()
    location = upload(client, "/doc2tex", "docfile", "p.odt", REAL_ODT.read_bytes()).headers["Location"]
    assert "snip_uri=https%3A%2F%2Ftools.example.org%2Fdownload%2F" in page(client.get(location))


@needs_w2l
def test_the_packaged_skeleton_has_no_fonts_and_makes_a_complete_project_zip(tmp_path):
    skeleton = Path(DEFAULTS["SKELETON_DIR"])
    assert (skeleton / "langscibook.cls").is_file() and not [p for p in skeleton.rglob("*") if p.suffix in (".otf", ".ttf")]
    assert "modfonts" not in (skeleton / "main.tex").read_text()  # the modified fonts are not part of it
    client = create_app({"DATA_DIR": str(tmp_path)}).test_client()
    location = upload(client, "/doc2tex", "docfile", "p.odt", REAL_ODT.read_bytes()).headers["Location"]
    names = zipfile.ZipFile(io.BytesIO(client.get(f"/download/{location.rsplit('/', 1)[1]}.zip").data)).namelist()
    assert {"main.tex", "langscibook.cls", "chapters/filename.tex", "localcommands.tex"} <= set(names)


@needs_w2l
def test_doc2tex_without_skeleton_has_texts_but_no_zip(tmp_path):
    client = create_app({"DATA_DIR": str(tmp_path), "SKELETON_DIR": ""}).test_client()
    location = upload(client, "/doc2tex", "docfile", "p.odt", REAL_ODT.read_bytes()).headers["Location"]
    html = page(client.get(location))
    assert '<label for="tab-1">book</label>' in html and "Overleaf" not in html


def test_doc2tex_refuses_what_is_not_an_odt(client):
    assert upload(client, "/doc2tex", "docfile", "p.docx", b"PK").status_code == 400  # suffix
    assert upload(client, "/doc2tex", "docfile", "p.odt", b"this is not a zip").status_code == 400
    assert upload(client, "/doc2tex", "docfile", "p.odt", odt_bytes({"content.xml": b"<x/>"}, mimetype=None)).status_code == 400
    assert upload(client, "/doc2tex", "docfile", "p.odt", odt_bytes({}, mimetype=b"application/zip")).status_code == 400
    assert client.post("/doc2tex", data={}, content_type="multipart/form-data").status_code == 400
    assert client.get("/doc2tex").status_code == 303


def test_failed_uploads_leave_no_job_behind(client, app):
    upload(client, "/doc2tex", "docfile", "p.odt", b"this is not a zip")
    assert list((Path(app.config["DATA_DIR"]) / "jobs").iterdir()) == []


def test_validate_odt_limits(tmp_path):
    def check(entries, mimetype=ODT_MIMETYPE, **limits):
        path = tmp_path / "t.odt"
        path.write_bytes(odt_bytes(entries, mimetype))
        args = dict(max_uncompressed=10**9, max_entries=100, max_ratio=200) | limits
        validate_odt(path, **args)

    check({"content.xml": b"<x/>"})
    with pytest.raises(UserError, match="unsafe"):
        check({"../evil": b"x"})
    with pytest.raises(UserError, match="unsafe"):
        check({"/abs": b"x"})
    with pytest.raises(UserError, match="too large") as raised:
        check({"content.xml": b"0" * 10000}, max_uncompressed=5000)
    assert raised.value.status == 413
    with pytest.raises(UserError, match="too many"):
        check({f"f{i}": b"x" for i in range(5)}, max_entries=3)
    with pytest.raises(UserError, match="suspiciously"):
        check({"content.xml": b"0" * (3 * 1024 * 1024)})  # compresses a thousandfold


def test_upload_size_limit(tmp_path):
    app = create_app({"DATA_DIR": str(tmp_path), "MAX_CONTENT_LENGTH": 2000})
    response = upload(app.test_client(), "/doc2tex", "docfile", "p.odt", b"x" * 5000)
    assert response.status_code == 413


def test_helpers():
    assert display_name("../../a b/<c>.odt") == "c_.odt"
    assert display_name("") == "upload" and len(display_name("x" * 500)) == 80
    assert check_suffix("A.ODT", {".odt"}) == ".odt"
    with pytest.raises(UserError, match="not accepted"):
        check_suffix("a.exe", {".odt"})
    assert read_text("ä".encode(), 10) == "ä"


# --- results and downloads ---------------------------------------------------------------------------------------------------


def test_unknown_expired_and_malformed_job_ids(client):
    assert client.get("/result/AAAAAAAAAAAAAAAAAAAAAA").status_code == 404
    assert client.get("/download/AAAAAAAAAAAAAAAAAAAAAA.zip").status_code == 404
    for bad in ("..", "..%2F..%2Fetc", "x" * 30, "a b"):
        assert client.get(f"/result/{bad}").status_code == 404
        assert client.get(f"/download/{bad}.zip").status_code == 404


def test_jobs_get_refuses_ids_before_touching_the_file_system(tmp_path):
    jobs = Jobs(DEFAULTS | {"DATA_DIR": str(tmp_path), "MAX_JOBS": 1, "JOB_TTL_SECONDS": 10, "SLOT_WAIT_SECONDS": 0})
    assert jobs.get("../../etc") is None and jobs.get("") is None and jobs.get(None) is None
    job = jobs.new("x")
    assert jobs.get(job.id).path == job.path and len(job.id) == 22
    assert stat.S_IMODE(job.path.stat().st_mode) == 0o700


def test_expired_jobs_are_deleted(tmp_path):
    jobs = Jobs(DEFAULTS | {"DATA_DIR": str(tmp_path), "MAX_JOBS": 1, "JOB_TTL_SECONDS": 10, "SLOT_WAIT_SECONDS": 0})
    old, fresh = jobs.new("x"), jobs.new("x")
    os.utime(old.path, (time.time() - 100, time.time() - 100))
    assert jobs.cleanup() == 1 and not old.path.exists() and fresh.path.exists()


def test_cleanup_sweeps_only_every_ten_minutes(tmp_path):
    jobs = Jobs(DEFAULTS | {"DATA_DIR": str(tmp_path), "MAX_JOBS": 1, "JOB_TTL_SECONDS": 10, "SLOT_WAIT_SECONDS": 0})
    old = jobs.new("x")  # new() sweeps once
    os.utime(old.path, (time.time() - 100, time.time() - 100))
    assert jobs.maybe_cleanup() == 0 and old.path.exists()
    assert jobs.maybe_cleanup(now=time.time() + 700) == 1


# --- isolation of the worker -------------------------------------------------------------------------------------------------


def make_script(tmp_path, body: str) -> str:
    script = tmp_path / "fake-python"
    script.write_text(f"#!/bin/sh\n{body}\n")
    script.chmod(0o755)
    return str(script)


def test_a_worker_that_runs_too_long_is_killed_with_its_children(tmp_path):
    marker = tmp_path / "child-alive"
    python = make_script(tmp_path, f"(sleep 3; touch {marker}) &\nsleep 30")
    app = create_app({"DATA_DIR": str(tmp_path / "d"), "WORKER_PYTHON": python, "TIMEOUTS": {"txt2bib": 1, "repo": 1}})
    started = time.time()
    response = app.test_client().post("/txt2bib", data={"bibinput": "x"})
    assert response.status_code == 504 and "longer than 1 seconds" in page(response)
    assert time.time() - started < 10
    time.sleep(3.5)
    assert not marker.exists()  # the whole process group was killed


def test_a_crashing_worker_gives_a_generic_error_with_a_reference(tmp_path):
    python = make_script(tmp_path, "echo secret traceback detail >&2\nexit 3")
    app = create_app({"DATA_DIR": str(tmp_path / "d"), "WORKER_PYTHON": python})
    response = app.test_client().post("/txt2bib", data={"bibinput": "x"})
    html = page(response)
    assert response.status_code == 500 and "reference" in html and "secret" not in html and "Traceback" not in html


def test_the_worker_prefix_comes_first_and_the_environment_is_minimal(tmp_path):
    log = tmp_path / "log"
    prefix = ["/bin/sh", "-c", f'env | sort > {log}; exec "$@"', "sh"]
    app = create_app({"DATA_DIR": str(tmp_path / "d"), "WORKER_PREFIX": prefix})
    os.environ["LANGSCI_TEST_SECRET"] = "hunter2"
    try:
        response = app.test_client().post("/txt2bib", data={"bibinput": REFERENCE})
    finally:
        del os.environ["LANGSCI_TEST_SECRET"]
    assert response.status_code == 200 and "@article{Bloomfield1925" in page(response)
    environment = log.read_text()
    assert "PYTHONUTF8=1" in environment and "HOME=" in environment and "hunter2" not in environment


def test_only_max_jobs_workers_run_at_once(tmp_path):
    jobs = Jobs(DEFAULTS | {"DATA_DIR": str(tmp_path), "MAX_JOBS": 2, "JOB_TTL_SECONDS": 10, "SLOT_WAIT_SECONDS": 0})
    with jobs.slot(), jobs.slot():
        with pytest.raises(UserError) as busy:
            with jobs.slot():
                pass
        assert busy.value.status == 503
    with jobs.slot():  # slots are released
        pass


def test_busy_server_answers_503(tmp_path):
    app = create_app({"DATA_DIR": str(tmp_path), "MAX_JOBS": 1, "SLOT_WAIT_SECONDS": 0})
    jobs = app.extensions["langsci_jobs"]
    with jobs.slot():
        response = app.test_client().post("/txt2bib", data={"bibinput": REFERENCE})
    assert response.status_code == 503 and "busy" in page(response)


# --- repositories --------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "https://github.com/langsci/123",
        "github.com/langsci/123/",
        "https://www.github.com/langsci/123a.git",
        "http://github.com/langsci/123/tree/master",
    ],
)
def test_github_urls_of_the_organisation_are_accepted(text):
    ref = repos.parse_url(text, "github")
    assert ref.kind == "github" and ref.url.startswith("https://github.com/langsci/") and ref.url.endswith(".git")


@pytest.mark.parametrize(
    "text",
    [
        "https://github.com/evil/123",
        "https://evil.example/github.com/langsci/123",
        "https://github.com/langsci/1",
        "https://github.com/langsci/../../evil/123",
        "file:///etc/passwd",
        "https://github.com/langsci/123; rm -rf /",
        "-oProxyCommand=x",
        "",
    ],
)
def test_other_github_urls_are_refused(text):
    with pytest.raises(repos.RepoError):
        repos.parse_url(text, "github")


def test_overleaf_urls():
    ref = repos.parse_url("https://www.overleaf.com/project/5f3e1a2b3c4d5e6f7a8b9c0d", "overleaf")
    assert ref.id == "5f3e1a2b3c4d5e6f7a8b9c0d" and ref.url == "https://git@git.overleaf.com/5f3e1a2b3c4d5e6f7a8b9c0d"
    for bad in ("https://www.overleaf.com/project/xyz", "https://evil/overleaf.com/project/5f3e1a2b3c4d5e6f7a8b9c0d", ""):
        with pytest.raises(repos.RepoError):
            repos.parse_url(bad, "overleaf")


def test_clone_arguments_are_a_shallow_blobless_single_branch_clone_without_submodules(tmp_path):
    ref = repos.RepoRef("overleaf", "5f3e1a2b3c4d5e6f7a8b9c0d")
    command = repos.clone_command(ref, tmp_path / "x")
    assert command[:1] == ["clone"] and "--depth" in command and "--no-recurse-submodules" in command and "--single-branch" in command
    assert "--filter=blob:none" in command and "--no-checkout" in command
    assert command[command.index("--") + 1] == "https://git@git.overleaf.com/5f3e1a2b3c4d5e6f7a8b9c0d" and "token" not in " ".join(command).lower()


def test_the_sparse_patterns_are_what_the_checker_reads():
    assert repos.SANITY_PATTERNS == ("*.tex", "*.bib", "*.png", "*.jpg")
    assert repos.sparse_command() == ["sparse-checkout", "set", "--no-cone", "*.tex", "*.bib", "*.png", "*.jpg"]


def test_askpass_helper_contains_no_secret(tmp_path):
    script = repos.write_askpass(tmp_path / "bin")
    assert script.read_text() == repos.ASKPASS_SCRIPT and "LANGSCI_OVERLEAF_TOKEN_FILE" in script.read_text()
    assert stat.S_IMODE(script.stat().st_mode) == 0o700


def test_prepare_removes_links_and_git_directory_and_limits_size(tmp_path):
    repo = tmp_path / "r"
    (repo / "chapters").mkdir(parents=True)
    (repo / ".git").mkdir()
    (repo / ".git" / "config").write_text("secret")
    secret = tmp_path / "secret.txt"
    secret.write_text("top secret")
    (repo / "main.tex").symlink_to(secret)
    (repo / "chapters" / "ch1.tex").write_text("Hello")
    (repo / "linked").symlink_to(tmp_path)
    repos.prepare(repo, 1000)
    assert not (repo / "main.tex").exists() and not (repo / "main.tex").is_symlink() and not (repo / "linked").is_symlink()
    assert (repo / "chapters" / "ch1.tex").read_text() == "Hello" and not (repo / ".git").exists()
    assert secret.read_text() == "top secret"
    (repo / "big.tex").write_text("x" * 2000)
    with pytest.raises(repos.RepoError, match="too large"):
        repos.prepare(repo, 1000)


needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


def make_local_repo(path: Path) -> None:
    """A small git repository with a chapter and a symbolic link to a secret outside"""
    import subprocess

    path.mkdir(parents=True)
    (path / "chapters").mkdir()
    (path / "chapters" / "ch1.tex").write_text("Smith et al. found it in pages 12-14\n")
    outside = path.parent / "secret.txt"
    outside.write_text("top secret")
    (path / "main.tex").symlink_to(outside)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "-C", str(path)]
    subprocess.run([*git[:5], "init", "-q", str(path)], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-qm", "first"], check=True)


def commit(path: Path, name: str, text: str, amend: bool = False) -> None:
    import subprocess

    (path / name).write_text(text)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "-C", str(path)]
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-qm", "again", *(["--amend"] if amend else [])], check=True)


@needs_git
def test_only_the_files_the_checker_reads_are_downloaded_and_old_full_checkouts_are_replaced(tmp_path):
    import subprocess

    origin, checkout, home = tmp_path / "origin", tmp_path / "checkout", tmp_path / "home"
    home.mkdir()
    make_local_repo(origin)
    for name, data in {"figures/a.png": b"png", "figures/b.jpg": b"jpg", "figures/c.pdf": b"pdf", "data.csv": b"1,2", "chapters/x.txt": b"txt",
                       "deep/dir/notes.tex": b"deep"}.items():  # fmt: skip
        (origin / name).parent.mkdir(parents=True, exist_ok=True)
        (origin / name).write_bytes(data)
    subprocess.run(["git", "-C", str(origin), "config", "uploadpack.allowFilter", "true"], check=True)  # what GitHub does
    commit(origin, "localbibliography.bib", "@book{a,}\n")
    ref, local = repos.RepoRef("github", "123"), dict(home=home, url=origin.as_uri(), protocols=("file",))

    def files():
        return sorted(p.relative_to(checkout).as_posix() for p in checkout.rglob("*") if p.is_file() and ".git" not in p.relative_to(checkout).parts)

    repos.update(ref, checkout, **local)
    assert files() == ["chapters/ch1.tex", "deep/dir/notes.tex", "figures/a.png", "figures/b.jpg", "localbibliography.bib", "main.tex"]
    listing = subprocess.run(["git", "-C", str(checkout), "rev-list", "--objects", "--missing=print", "HEAD"], capture_output=True, text=True).stdout
    assert len([line for line in listing.splitlines() if line.startswith("?")]) == 3  # c.pdf, data.csv, x.txt were never downloaded
    (origin / "big.bin").write_bytes(b"x" * 10_000)
    (origin / "figures" / "e.jpg").write_bytes(b"jpg")
    commit(origin, "figures/d.png", "new")
    repos.update(ref, checkout, **local)  # the fetch keeps the rules
    assert files() == ["chapters/ch1.tex", "deep/dir/notes.tex", "figures/a.png", "figures/b.jpg", "figures/d.png", "figures/e.jpg", "localbibliography.bib", "main.tex"]
    shutil.rmtree(checkout)  # a checkout from before the change: a full clone
    subprocess.run(["git", "clone", "-q", origin.as_uri(), str(checkout)], check=True)
    assert "data.csv" in files() and "big.bin" in files()
    repos.update(ref, checkout, **local)
    assert "data.csv" not in files() and "big.bin" not in files() and "figures/d.png" in files()


@needs_git
def test_a_failed_clone_leaves_no_half_made_checkout(tmp_path):
    home, checkout = tmp_path / "home", tmp_path / "checkout"
    home.mkdir()
    with pytest.raises(repos.RepoError):
        repos.update(repos.RepoRef("github", "123"), checkout, home=home, url=(tmp_path / "missing").as_uri(), protocols=("file",))
    assert not checkout.exists()


@needs_git
def test_update_clones_then_fetches_and_survives_a_rewritten_history(tmp_path):
    origin, checkout, home = tmp_path / "origin", tmp_path / "cache" / "checkout", tmp_path / "home"
    home.mkdir()
    make_local_repo(origin)
    ref = repos.RepoRef("github", "123")
    local = dict(home=home, url=origin.as_uri(), protocols=("file",))
    repos.update(ref, checkout, **local)
    assert (checkout / "chapters" / "ch1.tex").exists() and (checkout / ".git").is_dir()
    commit(origin, "chapters/ch2.tex", "second chapter\n")
    repos.update(ref, checkout, **local)  # fetch + reset, not a second clone
    assert (checkout / "chapters" / "ch2.tex").read_text() == "second chapter\n"
    commit(origin, "chapters/ch2.tex", "history was rewritten\n", amend=True)
    repos.update(ref, checkout, **local)
    assert (checkout / "chapters" / "ch2.tex").read_text() == "history was rewritten\n"
    (checkout / "chapters" / "stray.tex").write_text("local junk")
    repos.update(ref, checkout, **local)
    assert not (checkout / "chapters" / "stray.tex").exists()  # the checkout always equals the repository


@needs_git
def test_export_gives_a_clean_copy_and_leaves_the_checkout_alone(tmp_path):
    origin, checkout, home = tmp_path / "origin", tmp_path / "checkout", tmp_path / "home"
    home.mkdir()
    make_local_repo(origin)
    repos.update(repos.RepoRef("github", "123"), checkout, home=home, url=origin.as_uri(), protocols=("file",))
    copy = tmp_path / "copy"
    repos.export_tree(checkout, copy)
    assert not (copy / ".git").exists() and (copy / "main.tex").is_symlink()  # copied as a link, never followed
    repos.prepare(copy, 10**6)
    assert not (copy / "main.tex").exists() and not (copy / "main.tex").is_symlink()
    assert (checkout / ".git").is_dir() and (checkout / "main.tex").is_symlink()
    assert repos.tree_size(checkout) == len("Smith et al. found it in pages 12-14\n")


def test_git_is_called_without_hooks_without_foreign_protocols_and_without_token(tmp_path, monkeypatch):
    calls = []

    def record(command, **kwargs):
        calls.append((command, kwargs["env"]))

    monkeypatch.setattr(repos.subprocess, "run", record)
    token = tmp_path / "overleaf.token"
    token.write_text("secret-token")
    ref = repos.RepoRef("overleaf", "5f3e1a2b3c4d5e6f7a8b9c0d")
    repos.update(ref, tmp_path / "checkout", home=tmp_path, token_file=str(token), askpass="/x/askpass.sh")
    command, env = calls[0]
    joined = " ".join(command)
    assert "core.hooksPath=/dev/null" in joined and "protocol.allow=never" in joined and "--depth 1" in joined
    assert "protocol.https.allow=always" in joined and "protocol.file.allow" not in joined
    assert "secret-token" not in joined and "token" not in joined.lower() and command[command.index("--") + 1] == ref.url
    assert env["GIT_ASKPASS"] == "/x/askpass.sh" and env["LANGSCI_OVERLEAF_TOKEN_FILE"] == str(token)
    assert "secret-token" not in " ".join(env.values())  # only the path of the token file is passed on


def test_overleaf_needs_token_and_helper(tmp_path):
    with pytest.raises(repos.RepoError, match="cannot be checked"):
        repos.update(repos.RepoRef("overleaf", "5f3e1a2b3c4d5e6f7a8b9c0d"), tmp_path / "c", home=tmp_path)


def test_repository_check_task_reuses_the_cache_and_deletes_its_copy(tmp_path, monkeypatch):
    from langsci_web import worker

    updates = []

    def fake_update(ref, checkout, home, token_file=None, askpass=None, **kwargs):
        updates.append(checkout)
        (checkout / "chapters").mkdir(parents=True, exist_ok=True)
        (checkout / "chapters" / "ch1.tex").write_text("Smith et al. found it in pages 12-14\n")
        (checkout / ".git").mkdir(exist_ok=True)

    monkeypatch.setattr(repos, "update", fake_update)
    cache = tmp_path / "cache"
    monkeypatch.setenv("LANGSCI_REPO_DIR", str(cache))
    job = tmp_path / "job"
    job.mkdir()
    for _ in range(2):  # the same repository twice: same cache directory
        data = worker.sanity_repo(job, {"kind": "github", "id": "123"}, {"MAX_REPO_BYTES": 10**6})
        assert [f["name"] for f in data["files"]] == ["ch1.tex"] and data["files"][0]["errors"]
        assert not (job / "repo").exists()  # the copy is deleted again
    assert updates == [cache / "checkout"] * 2 and (cache / "checkout" / ".git").is_dir()  # the checkout stays


def test_too_large_checkout_is_removed(tmp_path, monkeypatch):
    from langsci_web import worker

    def fake_update(ref, checkout, home, **kwargs):
        checkout.mkdir(parents=True)
        (checkout / "big.tex").write_text("x" * 100)

    monkeypatch.setattr(repos, "update", fake_update)
    monkeypatch.setenv("LANGSCI_REPO_DIR", str(tmp_path / "cache"))
    (tmp_path / "job").mkdir()
    with pytest.raises(worker.TaskError, match="too large"):
        worker.sanity_repo(tmp_path / "job", {"kind": "github", "id": "123"}, {"MAX_REPO_BYTES": 50})
    assert not (tmp_path / "cache" / "checkout").exists()


def test_repository_caches_are_per_repository_and_expire(tmp_path):
    jobs = Jobs(DEFAULTS | {"DATA_DIR": str(tmp_path), "REPO_TTL_SECONDS": 100})
    first, second = jobs.repo_dir("github-123"), jobs.repo_dir("overleaf-5f3e1a2b3c4d5e6f7a8b9c0d")
    assert first != second and stat.S_IMODE(first.stat().st_mode) == 0o700
    for bad in ("../x", "github-../x", "github-12/3", "other-12", ""):
        with pytest.raises(ValueError):
            jobs.repo_dir(bad)
    os.utime(first, (time.time() - 1000, time.time() - 1000))
    jobs.cleanup()
    assert not first.exists() and second.exists()


def test_repository_forms(client):
    assert client.get("/sanity/github?url=github.com/langsci/42").status_code == 200
    assert 'value="github.com/langsci/42"' in page(client.get("/sanity/github?url=github.com/langsci/42"))
    assert "&lt;script&gt;" in page(client.get("/sanity/github?url=<script>"))
    refused = client.post("/sanity/github", data={"url": "https://evil.example/x"})
    assert refused.status_code == 400 and "Not a valid LangSci project" in page(refused)
    assert client.get("/sanity/overleaf").status_code == 404  # no token configured


def test_overleaf_check_needs_a_token_file(tmp_path):
    token = tmp_path / "overleaf.token"
    token.write_text("secret-token\n")
    client = create_app({"DATA_DIR": str(tmp_path / "d"), "OVERLEAF_TOKEN_FILE": str(token)}).test_client()
    assert "/sanity/overleaf" in page(client.get("/"))
    assert client.get("/sanity/overleaf").status_code == 200
    refused = client.post("/sanity/overleaf", data={"url": "https://github.com/langsci/123"})
    assert refused.status_code == 400 and "secret-token" not in page(refused)


def test_old_addresses_lead_to_the_new_pages(client):
    assert client.get("/doc2bib").headers["Location"].endswith("/txt2bib")
    moved = client.get("/githubsanity?githuburl=github.com/langsci/42")
    assert moved.status_code == 301 and "/sanity/github" in moved.headers["Location"] and "langsci" in moved.headers["Location"]
    assert "/sanity/overleaf" in client.get("/overleafsanity?overleafurl=x").headers["Location"]



# --- eaf2cldf ----------------------------------------------------------------------------------------------------------------


def eaf_text(*, with_glosses=True) -> bytes:
    from elan_samples import eaf, standard_tiers

    tiers = [t for t in standard_tiers() if with_glosses or 'TIER_ID="gl"' not in t]
    return eaf(*tiers).encode("utf-8")


def convert_eaf(client, data=None, name="My text.eaf", **form):
    response = upload(client, "/eaf2cldf", "eaffile", name, eaf_text() if data is None else data, **form)
    if response.status_code != 303:
        return response
    return client.get(response.headers["Location"])


def test_eaf2cldf_gives_the_glossed_sentences_as_csv_and_latex(client, app):
    response = upload(client, "/eaf2cldf", "eaffile", "My text.eaf", eaf_text(), orthographic_line="on")
    job = Path(app.config["DATA_DIR"]) / "jobs" / response.headers["Location"].rsplit("/", 1)[-1]
    assert (job / "result.json").exists() and not (job / "input").exists()  # the file itself is not kept
    html = page(client.get(response.headers["Location"]))
    assert "2 glossed sentences found" in html and "My_text.eaf" in html
    assert "&#34;a1&#34;,&#34;ba-ka tu lo&#34;" in html  # the csv, quoted
    assert "\\ea\\label{ex:a1}" in html and "child-\\textsc{pl}" in html
    assert "\\documentclass" not in html  # no preamble unless asked for


def test_eaf2cldf_options_reach_the_converter(client):
    html = page(convert_eaf(client, languages="es", output_type="lines", standalone="on", title="Fish & chips"))
    assert "TRANSLATION NOT RETRIEVED" in html  # the translations are in English, not in Spanish
    assert "\\verntrans{" in html and "\\title{Fish \\&amp; chips}" in html  # the title is escaped for LaTeX (and for HTML)
    assert "\\documentclass" in html


def test_eaf2cldf_lists_the_tiers_when_nothing_is_found(client):
    html = page(convert_eaf(client, data=eaf_text(with_glosses=False)))
    assert "No glossed sentences were found" in html
    assert "<td>tx</td><td>tx</td>" in html and "<td>ft</td><td>free translation</td>" in html
    html = page(convert_eaf(client, data=eaf_text().replace(b'"gloss"', b'"mystery"'), gloss_types="mystery"))
    assert "2 glossed sentences found" in html  # named on the form


def test_eaf2cldf_refuses_what_is_not_an_elan_file(client, app):
    assert upload(client, "/eaf2cldf", "eaffile", "t.txt", b"x").status_code == 400  # suffix
    assert client.post("/eaf2cldf", data={}, content_type="multipart/form-data").status_code == 400
    for data in (b"not xml", b"<html/>"):
        response = upload(client, "/eaf2cldf", "eaffile", "t.eaf", data)
        assert response.status_code == 422 and "not a usable ELAN file" in page(response)
        assert "/input/upload.eaf" not in page(response)  # no path of the server
    assert not list((Path(app.config["DATA_DIR"]) / "jobs").glob("*"))  # refused jobs are deleted at once


@pytest.mark.parametrize(
    "form",
    [
        {"languages": "english"},
        {"languages": "en," * 11},
        {"output_type": "slides"},
        {"gloss_types": ",".join(f"t{i}" for i in range(31))},
        {"gloss_types": "x" * 101},
        {"title": "x" * 201},
    ],
)
def test_eaf2cldf_refuses_bad_options_before_starting_a_job(client, form):
    assert upload(client, "/eaf2cldf", "eaffile", "t.eaf", eaf_text(), **form).status_code == 400


def test_the_form_offers_exactly_the_output_types_of_the_converter():
    from langsci.igt import OUTPUT_TYPES
    from langsci_web.views import LATEX_OUTPUT_TYPES

    assert tuple(LATEX_OUTPUT_TYPES) == OUTPUT_TYPES


def test_eaf2cldf_with_languages_any_does_not_detect_languages(client):
    # the translations are English; "es" discards them (test above), "any" takes every tier of a translation type
    html = page(convert_eaf(client, languages="any"))
    assert "&#34;The children go to the river&#34;" in html and "&#34;TRANSLATION NOT RETRIEVED&#34;" not in html


def test_the_option_additional_takes_translations_in_six_languages_the_default_en_takes_only_english(client):
    from elan_samples import TRANSLATIONS, eaf, translated

    portuguese = eaf(*translated("pt")).encode("utf-8")
    assert "&#34;TRANSLATION NOT RETRIEVED&#34;" in page(convert_eaf(client, data=portuguese))  # the default is en
    html = page(convert_eaf(client, data=portuguese, languages="additional"))
    assert TRANSLATIONS["pt"][0] in html and "&#34;TRANSLATION NOT RETRIEVED&#34;" not in html
    assert upload(client, "/eaf2cldf", "eaffile", "t.eaf", portuguese, languages="additional, en").status_code == 400  # a list of codes, not a mixture


def test_sentences_without_glosses_are_offered_and_come_with_a_switch(client):
    flat = eaf_text(with_glosses=False)
    html = page(convert_eaf(client, data=flat, languages="any"))
    assert "No glossed sentences were found" in html
    assert "The file has 2 sentences without glosses" in html and "also the sentences that have no gloss" in html
    html = page(convert_eaf(client, data=flat, languages="any", unglossed="on"))
    assert "2 sentences found, 2 of them without glosses" in html
    assert "&#34;a1&#34;,&#34;ba-ka tu lo&#34;,&#34;&#34;,&#34;&#34;,&#34;The children go to the river&#34;" in html  # empty analyzed words and glosses
    assert "<tr><td>sentence</td><td>tx</td><td>tx</td></tr>" in html
    assert "\\gll" not in html and "\\glt `The children go to the river" in html
    # a file with glosses is not changed by the switch where every sentence has them
    assert "2 glossed sentences found" in page(convert_eaf(client, languages="any"))


def test_the_result_page_says_which_tiers_were_used_and_how_many_examples_have_no_translation(client):
    html = page(convert_eaf(client, languages="es"))  # the translations are English: none is accepted
    assert "Where the rows come from" in html
    assert "<tr><td>gloss</td><td>gl</td><td>gloss</td></tr>" in html
    assert "<tr><td>transcription</td><td>tx</td><td>tx</td></tr>" in html
    assert "2 of 2 have no translation" in html


def test_the_csv_and_the_latex_can_be_downloaded_as_files_with_their_tabs(client):
    response = upload(client, "/eaf2cldf", "eaffile", "t.eaf", eaf_text(), languages="any", orthographic_line="on")
    job_id = response.headers["Location"].rsplit("/", 1)[-1]
    assert f"/download/{job_id}/examples.csv" in page(client.get(response.headers["Location"]))
    csv_file = client.get(f"/download/{job_id}/examples.csv")
    assert csv_file.status_code == 200 and csv_file.mimetype == "text/csv"
    assert 'attachment; filename="examples.csv"' in csv_file.headers["Content-Disposition"] and csv_file.headers["Cache-Control"] == "no-store"
    assert "ba-ka\ttu\tlo" in csv_file.get_data(as_text=True)  # the tabs are there
    tex_file = client.get(f"/download/{job_id}/examples.tex")
    assert tex_file.status_code == 200 and "\\ea\\label{ex:a1}" in tex_file.get_data(as_text=True)


def test_only_the_two_files_of_an_examples_job_can_be_downloaded(client):
    response = upload(client, "/eaf2cldf", "eaffile", "t.eaf", eaf_text(), languages="any")
    job_id = response.headers["Location"].rsplit("/", 1)[-1]
    for name in ("result.json", "examples.xml", "..%2Frequest.json"):
        assert client.get(f"/download/{job_id}/{name}").status_code == 404
    assert client.get("/download/" + "0" * 32 + "/examples.csv").status_code == 404
    other = upload(client, "/sanity", "texbib", "ch.tex", b"Hello  world\n").headers["Location"].rsplit("/", 1)[-1]
    assert client.get(f"/download/{other}/examples.csv").status_code == 404  # a job of another kind


# --- flex2cldf ---------------------------------------------------------------------------------------------------------------


def flex_text(phrases=True) -> bytes:
    from flex_samples import flextext, morph, phrase, text, word

    body = (
        [
            phrase(
                [word(morph("stem", "kaikuxi", "jaguar"), txt="kaikuxi"), word(morph("suffix", "-se", "SUP"), txt="-se")],
                translation="The jaguar.",
                segnum="1.1",
            )
        ]
        if phrases
        else []
    )
    return flextext(text(*body, abbreviation="po2")).encode("utf-8")


def convert_flex(client, data=None, name="My texts.flextext", **form):
    response = upload(client, "/flex2cldf", "flexfile", name, flex_text() if data is None else data, **form)
    return client.get(response.headers["Location"]) if response.status_code == 303 else response


def test_flex2cldf_gives_the_phrases_as_csv_and_latex(client, app):
    response = upload(client, "/flex2cldf", "flexfile", "My texts.flextext", flex_text(), orthographic_line="on")
    job = Path(app.config["DATA_DIR"]) / "jobs" / response.headers["Location"].rsplit("/", 1)[-1]
    assert (job / "result.json").exists() and not (job / "input").exists()  # the file itself is not kept
    html = page(client.get(response.headers["Location"]))
    assert "1 glossed phrase found" in html and "My_texts.flextext" in html
    assert "&#34;po2-1.1&#34;,&#34;kaikuxi -se&#34;" in html
    assert "\\ea\\label{ex:po2-1.1}" in html and "\\textsc{sup}" in html


def test_flex2cldf_options_reach_the_converter(client):
    html = page(convert_flex(client, output_type="lines", standalone="on", title="Jaguar", object_language="nv", gloss_language="en"))
    assert "\\verntrans{" in html and "\\documentclass" in html and "\\title{Jaguar}" in html


def test_flex2cldf_says_so_when_there_is_nothing_to_convert(client):
    assert "No phrases with words were found" in page(convert_flex(client, data=flex_text(phrases=False)))


def test_flex2cldf_refuses_what_is_not_a_flex_export(client):
    assert upload(client, "/flex2cldf", "flexfile", "t.eaf", b"x").status_code == 400  # suffix
    assert client.post("/flex2cldf", data={}, content_type="multipart/form-data").status_code == 400
    assert client.get("/flex2cldf").status_code == 200
    for data in (b"not xml", b"<html/>"):
        response = upload(client, "/flex2cldf", "flexfile", "t.flextext", data)
        assert response.status_code == 422 and "not a usable FLEx text export" in page(response)
        assert "/input/upload" not in page(response)  # no path of the server


@pytest.mark.parametrize("form", [{"object_language": "n v"}, {"gloss_language": "en;x"}, {"output_type": "slides"}, {"title": "x" * 201}])
def test_flex2cldf_refuses_bad_options_before_starting_a_job(client, form):
    assert upload(client, "/flex2cldf", "flexfile", "t.flextext", flex_text(), **form).status_code == 400


def test_health(client):
    assert client.get("/health").get_data(as_text=True) == "ok\n"


def test_config_file_and_environment(tmp_path, monkeypatch):
    config = tmp_path / "settings.cfg"
    config.write_text(f'DATA_DIR = "{tmp_path / "d"}"\nMAX_JOBS = 7\n')
    monkeypatch.setenv("LANGSCI_WEB_CONFIG", str(config))
    assert create_app().config["MAX_JOBS"] == 7
    assert create_app({"MAX_JOBS": 3}).config["MAX_JOBS"] == 3


def test_worker_result_file_protocol(tmp_path):
    from langsci_web import worker

    (tmp_path / "request.json").write_text(json.dumps({"task": "txt2bib", "params": {"text": REFERENCE}}))
    worker.main([str(tmp_path)])
    result = json.loads((tmp_path / "result.json").read_text())
    assert result["ok"] and "@article{Bloomfield1925" in result["data"]["output"]


# --- the ready-made bubblewrap sandbox ---------------------------------------------------------------------------------------

needs_bwrap = pytest.mark.skipif(shutil.which("bwrap") is None, reason="bubblewrap not installed")


@needs_bwrap
def test_sandbox_prefix_shows_the_worker_only_its_own_job(tmp_path):
    import subprocess

    from langsci_web.config import BWRAP_PREFIX

    jobs = tmp_path / "data" / "jobs"
    (jobs / "mine").mkdir(parents=True)
    (jobs / "other").mkdir()
    (jobs / "other" / "secret.txt").write_text("not for you")
    listing = subprocess.run(
        [*BWRAP_PREFIX, "sh", "-c", f"ls {jobs}; cat {jobs}/other/secret.txt; touch {jobs}/mine/ok; touch /etc/x"],
        cwd=jobs / "mine", capture_output=True, text=True,
    )  # fmt: skip
    assert listing.stdout.split() == ["mine"] and "not for you" not in listing.stdout
    assert (jobs / "mine" / "ok").exists()  # its own job directory is writable
    assert "Read-only" in listing.stderr or "denied" in listing.stderr  # the rest of the file system is not


@needs_bwrap
def test_sandbox_prefix_has_no_network_unless_asked(tmp_path):
    import subprocess

    from langsci_web.config import BWRAP_PREFIX, BWRAP_PREFIX_NET

    (tmp_path / "d" / "jobs" / "j").mkdir(parents=True)
    interfaces = "tail -n +3 /proc/net/dev | cut -d: -f1"  # /proc belongs to the sandbox's own network namespace
    isolated = subprocess.run([*BWRAP_PREFIX, "sh", "-c", interfaces], cwd=tmp_path / "d" / "jobs" / "j", capture_output=True, text=True)
    shared = subprocess.run([*BWRAP_PREFIX_NET, "sh", "-c", interfaces], cwd=tmp_path / "d" / "jobs" / "j", capture_output=True, text=True)
    assert [name.strip() for name in isolated.stdout.split()] == ["lo"]
    assert "lo" in [name.strip() for name in shared.stdout.split()]


@needs_bwrap
@needs_w2l
def test_doc2tex_runs_inside_the_sandbox(tmp_path, skeleton):
    from langsci_web.config import BWRAP_PREFIX

    app = create_app({"DATA_DIR": str(tmp_path / "d"), "SKELETON_DIR": str(skeleton), "WORKER_PREFIX": BWRAP_PREFIX})
    response = upload(app.test_client(), "/doc2tex", "docfile", "p.odt", REAL_ODT.read_bytes())
    assert response.status_code == 303


# --- deployment files (python -m langsci_web.deploy) -----------------------------------------------------------------------------


def deployed(tmp_path, **overrides):
    from langsci_web import deploy

    settings = deploy.Settings(
        prefix=str(tmp_path / "opt"), data_dir=str(tmp_path / "data"), conf_dir=str(tmp_path / "etc"), apache_dir=str(tmp_path / "apache"),
        cron_dir=str(tmp_path / "cron"), logrotate_dir=str(tmp_path / "logrotate"), user="langsciweb", mail="info@langsci-press.org",
        public_url="https://tools.example.org", venv="/opt/langsci-venv", www_dir=str(tmp_path / "www"),  # a path that need not exist: only text goes into the files
    )  # fmt: skip
    for name, value in overrides.items():
        setattr(settings, name, value)
    return settings, deploy.deploy(settings)


def test_deploy_writes_every_file_without_leftover_placeholders(tmp_path):
    _, report = deployed(tmp_path)
    assert [line.split()[0] for line in report] == ["wrote"] * 5
    files = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert len(files) == 5
    for path in files:
        assert not re.findall(r"@[A-Z_]+@", path.read_text()), path  # every placeholder was replaced
    apache = (tmp_path / "apache" / "conf-available" / "langsci-web.conf").read_text()
    assert "python-home=/opt/langsci-venv" in apache and f"home={tmp_path}/data" in apache and f"WSGIScriptAlias /services {tmp_path}/opt/langsci_web.wsgi" in apache
    from langsci_web import deploy  # (the static directory is the one of the installed package)

    assert "Alias /services/static/ " in apache and str(Path(deploy.__file__).parent / "static") in apache
    cron = (tmp_path / "cron" / "langsci-web").read_text()
    assert "MAILTO=info@langsci-press.org" in cron and f"/opt/langsci-venv/bin/python3 -m langsci_web.report {tmp_path}/data/logs/events.jsonl" in cron
    assert f"{tmp_path}/data/logs/events.jsonl {{" in (tmp_path / "logrotate" / "langsci-web").read_text()


def test_the_written_configuration_and_wsgi_file_run_the_application(tmp_path):
    deployed(tmp_path)
    namespace = {}
    exec((tmp_path / "opt" / "langsci_web.wsgi").read_text(), namespace)  # create_app(config_file=<the written settings>)
    app = namespace["application"]
    assert app.config["DATA_DIR"] == str(tmp_path / "data") and app.config["PUBLIC_BASE_URL"] == "https://tools.example.org"
    assert app.config["WORKER_PYTHON"] == "/opt/langsci-venv/bin/python3" and app.config["WORKER_PREFIX"][0] == "/bin/sh"
    assert app.config["MAX_JOBS"] == 2 and app.config["OVERLEAF_TOKEN_FILE"] is None
    assert app.test_client().get("/health").status_code == 200


def test_a_second_run_changes_nothing_and_never_overwrites_the_users_settings(tmp_path):
    from langsci_web import deploy

    settings, _ = deployed(tmp_path)
    cfg = tmp_path / "etc" / "langsci_web.cfg"
    assert all(line.startswith("unchanged") for line in deploy.deploy(settings))
    cfg.write_text(cfg.read_text() + "\nMAX_JOBS = 5\n")  # the operator edits the settings
    settings.public_url = "https://other.example.org"  # ... and the next version of the template differs
    report = deploy.deploy(settings)
    assert any(line.startswith("kept") and "langsci_web.cfg.new" in line for line in report)
    assert "MAX_JOBS = 5" in cfg.read_text() and "other.example.org" not in cfg.read_text()
    assert "other.example.org" in (tmp_path / "etc" / "langsci_web.cfg.new").read_text()
    assert "other.example.org" not in (tmp_path / "apache" / "conf-available" / "langsci-web.conf").read_text()  # no such value there
    assert stat.S_IMODE(cfg.stat().st_mode) == 0o640


def test_deploy_refuses_values_that_could_break_a_config_file(tmp_path):
    from langsci_web import deploy

    for bad in ({"prefix": "/opt/x y"}, {"data_dir": "relative"}, {"user": "Bad User"}, {"mail": "a b@c"}, {"public_url": "https://x/path"}, {"mount": "/a/b"},
                {"mount": "doc2tex"}, {"conf_dir": '/etc/"x"'}):
        with pytest.raises(deploy.DeployError):
            deployed(tmp_path / "x", **bad)
    assert not (tmp_path / "x").exists()  # nothing written
    assert deploy.main(["--user", "Bad User", "--prefix", str(tmp_path / "y")]) == 2 and not (tmp_path / "y").exists()


def test_deploy_with_an_auth_file_protects_the_service_but_not_the_zip_for_overleaf(tmp_path):
    htpasswd = str(tmp_path / "apache" / "langsci-web.htpasswd")
    deployed(tmp_path / "open")
    deployed(tmp_path / "closed", auth_file=htpasswd)
    open_conf = (tmp_path / "open" / "apache" / "conf-available" / "langsci-web.conf").read_text()
    conf = (tmp_path / "closed" / "apache" / "conf-available" / "langsci-web.conf").read_text()
    assert "AuthType" not in open_conf and "Require valid-user" not in open_conf
    assert "AuthType Basic" in conf and f"AuthUserFile {htpasswd}" in conf and "Require valid-user" in conf
    zip_rule = re.search(r'<LocationMatch "([^"]+)">\s*Require all granted', conf)
    assert zip_rule  # a pattern in Apache's regular expression syntax, here Python's is the same for this one
    assert re.search(zip_rule.group(1), "/services/download/" + "A" * 22 + ".zip") and re.search(zip_rule.group(1), "/doc2tex/download/" + "A" * 22 + ".zip")
    for address in ("/services/download/" + "A" * 22 + "/examples.csv", "/services/", "/services/result/" + "A" * 22, "/services/download/short.zip"):
        assert not re.search(zip_rule.group(1), address), address


def test_deploy_refuses_an_auth_file_that_is_not_a_plain_path(tmp_path):
    from langsci_web import deploy

    with pytest.raises(deploy.DeployError, match="auth-file"):
        deployed(tmp_path, auth_file="/etc/x\nRequire all granted")


def test_deploy_command_line_takes_the_auth_file(tmp_path):
    from langsci_web import deploy

    base = ["--prefix", str(tmp_path / "opt"), "--data-dir", str(tmp_path / "d"), "--conf-dir", str(tmp_path / "e"), "--apache-dir", str(tmp_path / "ap"),
            "--cron-dir", str(tmp_path / "c"), "--logrotate-dir", str(tmp_path / "l"), "--venv", "/opt/v"]  # fmt: skip
    assert deploy.main([*base, "--auth-file", "/etc/apache2/x.htpasswd"]) == 0
    assert "AuthUserFile /etc/apache2/x.htpasswd" in (tmp_path / "ap" / "conf-available" / "langsci-web.conf").read_text()


def test_the_second_mount_runs_the_same_application_with_the_layout_of_the_otc_site(tmp_path):
    settings, report = deployed(tmp_path, otc_mount="/otcapp", otc_site_url="http://otc.example.org")
    assert len(report) == 7 and (tmp_path / "opt" / "langsci_otc.wsgi").is_file() and (tmp_path / "etc" / "langsci_otc.cfg").is_file()
    conf = (tmp_path / "apache" / "conf-available" / "langsci-web.conf").read_text()
    assert f"WSGIScriptAlias /otcapp {tmp_path}/opt/langsci_otc.wsgi process-group=langsciweb application-group=otc" in conf
    assert "Alias /otcapp/static/ " in conf and "WSGIScriptAlias /services " in conf
    for path in tmp_path.rglob("*"):
        assert not path.is_file() or not re.findall(r"@[A-Z_]+@", path.read_text()), path
    first, second = {}, {}
    exec((tmp_path / "opt" / "langsci_web.wsgi").read_text(), first)
    exec((tmp_path / "opt" / "langsci_otc.wsgi").read_text(), second)  # create_app(config_file=langsci_otc.cfg), which reads langsci_web.cfg first
    one, other = first["application"], second["application"]
    assert one.config["EXAMPLES_LAYOUT"] == "langsci" and other.config["EXAMPLES_LAYOUT"] == "otc"
    assert other.config["OTC_SITE_URL"] == "http://otc.example.org" and one.config["OTC_SITE_URL"] == ""
    assert other.config["DATA_DIR"] == one.config["DATA_DIR"] == str(tmp_path / "data")  # the settings of the first are the settings of the second
    assert other.config["PUBLIC_BASE_URL"] == "https://tools.example.org" and other.config["WORKER_PREFIX"] == one.config["WORKER_PREFIX"]
    assert other.test_client().get("/health").status_code == 200


def test_the_login_covers_both_mounts_and_the_zip_stays_open_at_both(tmp_path):
    deployed(tmp_path, auth_file="/etc/apache2/x.htpasswd", otc_mount="/otcapp")
    conf = (tmp_path / "apache" / "conf-available" / "langsci-web.conf").read_text()
    assert "<Location /services>\n    AuthType Basic" in conf and "<Location /doc2tex>\n    AuthType Basic" in conf and "<Location /otcapp>\n    AuthType Basic" in conf
    rule = re.search(r'<LocationMatch "([^"]+)">\s*Require all granted', conf).group(1)
    for mount in ("services", "doc2tex", "otcapp"):
        assert re.search(rule, f"/{mount}/download/" + "A" * 22 + ".zip")
    assert not re.search(rule, "/other/download/" + "A" * 22 + ".zip") and not re.search(rule, "/otcapp/eaf2cldf")


def test_the_second_mount_is_refused_when_it_cannot_be_one(tmp_path):
    from langsci_web import deploy

    for bad in ({"otc_mount": "/doc2tex"}, {"otc_mount": "otcapp"}, {"otc_mount": "/a/b"}, {"otc_mount": "/otcapp", "otc_site_url": "http://x/\nEvil"}):
        with pytest.raises(deploy.DeployError):
            deployed(tmp_path / "x", **bad)
    assert not (tmp_path / "x").exists()


def test_the_old_address_of_doc2tex_is_an_alias_of_the_same_application(tmp_path):
    deployed(tmp_path)
    conf = (tmp_path / "apache" / "conf-available" / "langsci-web.conf").read_text()
    assert conf.count(f"{tmp_path}/opt/langsci_web.wsgi") == 2  # one application at two paths
    assert f"WSGIScriptAlias /services {tmp_path}/opt/langsci_web.wsgi process-group=langsciweb" in conf
    assert f"WSGIScriptAlias /doc2tex {tmp_path}/opt/langsci_web.wsgi process-group=langsciweb" in conf and "Alias /doc2tex/static/ " in conf


def test_no_alias_when_it_is_empty_or_the_mount_itself(tmp_path):
    for index, overrides in enumerate(({"alias_mount": ""}, {"mount": "/doc2tex"})):  # the second: an installation that still has the old mount
        deployed(tmp_path / str(index), **overrides)
        conf = (tmp_path / str(index) / "apache" / "conf-available" / "langsci-web.conf").read_text()
        assert conf.count("WSGIScriptAlias") == 1 and "No alias mount point" in conf


def test_the_alias_is_refused_when_it_cannot_be_one(tmp_path):
    from langsci_web import deploy

    for bad in ({"alias_mount": "doc2tex"}, {"alias_mount": "/a/b"}, {"alias_mount": "/otcapp", "otc_mount": "/otcapp"}):
        with pytest.raises(deploy.DeployError):
            deployed(tmp_path / "x", **bad)
    assert not (tmp_path / "x").exists()


def test_deploy_dry_run_writes_nothing(tmp_path):
    from langsci_web import deploy

    settings = deploy.Settings(prefix=str(tmp_path / "opt"), conf_dir=str(tmp_path / "etc"), apache_dir=str(tmp_path / "ap"), cron_dir=str(tmp_path / "c"),
                               logrotate_dir=str(tmp_path / "l"), data_dir=str(tmp_path / "d"), venv="/opt/v")  # fmt: skip
    assert all(line.startswith("would write") for line in deploy.deploy(settings, dry_run=True)) and not list(tmp_path.iterdir())


def test_a_placeholder_without_a_value_is_an_error():
    from langsci_web import deploy

    with pytest.raises(deploy.DeployError, match="@TYPO@"):
        deploy.render("x @PREFIX@ @TYPO@", {"PREFIX": "/opt"})


def test_a_crashed_job_keeps_its_log_but_not_the_manuscript_and_a_refused_one_is_deleted(tmp_path):
    python = make_script(tmp_path, "echo boom >&2\nexit 3")
    app = create_app({"DATA_DIR": str(tmp_path / "d"), "WORKER_PYTHON": python})
    client = app.test_client()
    assert upload(client, "/sanity", "texbib", "ch.tex", b"Hello  world\n").status_code == 500
    jobs = list((tmp_path / "d" / "jobs").iterdir())
    assert len(jobs) == 1 and (jobs[0] / "worker.log").read_text().strip() == "boom" and not (jobs[0] / "input").exists()
    assert upload(client, "/sanity", "texbib", "ch.exe", b"x").status_code == 400
    assert len(list((tmp_path / "d" / "jobs").iterdir())) == 1  # the refused upload left nothing


def test_a_request_waits_for_a_free_slot_before_it_gets_503(tmp_path):
    import threading

    jobs = Jobs(DEFAULTS | {"DATA_DIR": str(tmp_path), "MAX_JOBS": 1, "SLOT_WAIT_SECONDS": 5})
    holder_ready, release = threading.Event(), threading.Event()

    def hold():
        with jobs.slot():
            holder_ready.set()
            release.wait(5)

    thread = threading.Thread(target=hold)
    thread.start()
    holder_ready.wait(5)
    threading.Timer(0.5, release.set).start()
    started = time.time()
    with jobs.slot():  # waits for the holder, then gets the slot
        waited = time.time() - started
    thread.join()
    assert 0.3 < waited < 4


def test_long_texts_are_accepted(tmp_path):
    app = create_app({"DATA_DIR": str(tmp_path)})
    assert app.config["MAX_TEXT_BYTES"] >= 4 * 1024 * 1024 and app.config["MAX_FORM_MEMORY_SIZE"] > app.config["MAX_TEXT_BYTES"]
    text = "% a long comment line that makes the bibliography large\n" * 25000  # 1.4 MB
    assert len(text) > 1024 * 1024
    response = app.test_client().post("/normalizebib", data={"bibinput": text})
    assert response.status_code == 200 and "too long" not in page(response)


@needs_bwrap
def test_sandbox_gives_a_repository_check_only_its_own_cache(tmp_path):
    import subprocess

    from langsci_web.config import BWRAP_PREFIX_NET

    data = tmp_path / "data"
    (data / "jobs" / "j").mkdir(parents=True)
    mine, other = data / "repos" / "github-12", data / "repos" / "github-34"
    mine.mkdir(parents=True)
    other.mkdir(parents=True)
    (other / "private.txt").write_text("another project")
    env = {**os.environ, "LANGSCI_REPO_DIR": str(mine)}
    result = subprocess.run(
        [*BWRAP_PREFIX_NET, "sh", "-c", f"touch {mine}/checkout-file; ls {data}/repos; cat {other}/private.txt"],
        cwd=data / "jobs" / "j", capture_output=True, text=True, env=env,
    )  # fmt: skip
    assert result.stdout.split() == ["github-12"] and "another project" not in result.stdout
    assert (mine / "checkout-file").exists()  # the cache of this repository is writable and survives


# --- event log ---------------------------------------------------------------------------------------------------------------


def read_log(app):
    import json

    return [json.loads(line) for line in Path(app.extensions["langsci_events"].path).read_text().splitlines()]


def test_events_record_outcomes_without_content_or_secrets(tmp_path):
    secret = "Bloomfield, Leonard. 1925. TOPSECRETTITLE. Language 1(4). 130-156."
    app = create_app({"DATA_DIR": str(tmp_path)})
    client = app.test_client()
    client.post("/txt2bib", data={"bibinput": secret})
    client.post("/sanity", data={"texbib": (io.BytesIO(b"Hello  world\n"), "private-name.tex")})
    client.post("/sanity", data={"texbib": (io.BytesIO(b"x"), "evil.exe")})
    client.get("/health")
    client.get("/static/style.css")
    events = read_log(app)
    requests = [e for e in events if e["event"] == "request"]
    assert [(e["endpoint"], e["status"]) for e in requests] == [("main.txt2bib", 200), ("main.sanity", 303), ("main.sanity", 400)]
    assert requests[2]["error"].startswith("Only") or "not" in requests[2]["error"].lower()
    workers = [e for e in events if e["event"] == "worker"]
    assert [(e["task"], e["outcome"]) for e in workers] == [("txt2bib", "ok"), ("sanity", "ok")]
    assert all(e["rid"] and e["ms"] >= 0 for e in requests) and all(e["seconds"] >= 0 for e in workers)
    raw = Path(app.extensions["langsci_events"].path).read_text()
    assert "TOPSECRETTITLE" not in raw and "private-name" not in raw  # no content, no file names
    job_id = next(p.name for p in (tmp_path / "jobs").iterdir())
    assert job_id not in raw and requests[1]["job"] == job_id[:4]  # only a prefix of the id (it is the key to the result)


def test_events_record_crashes_and_timeouts_and_the_user_gets_the_same_reference(tmp_path):
    python = make_script(tmp_path, "exit 3")
    app = create_app({"DATA_DIR": str(tmp_path / "d"), "WORKER_PYTHON": python})
    response = app.test_client().post("/txt2bib", data={"bibinput": "x"})
    events = read_log(app)
    reference = next(e["rid"] for e in events if e["event"] == "request")
    assert response.status_code == 500 and reference in page(response)
    assert [(e["task"], e["outcome"], e["rid"]) for e in events if e["event"] == "worker"] == [("txt2bib", "crash", reference)]
    assert next(e for e in events if e["event"] == "request")["status"] == 500


def test_a_log_that_cannot_be_written_does_not_fail_the_request(tmp_path, capsys):
    blocked = tmp_path / "blocked"
    blocked.write_text("a file where the log directory should be")
    app = create_app({"DATA_DIR": str(tmp_path / "d")})
    app.extensions["langsci_events"].path = blocked / "events.jsonl"
    assert app.test_client().post("/normalizebib", data={"bibinput": "@book{a, title={T}}"}).status_code == 200
    assert "cannot write the event log" in capsys.readouterr().err


def test_log_can_be_switched_off_and_moved(tmp_path):
    assert create_app({"DATA_DIR": str(tmp_path / "a"), "LOG_FILE": ""}).extensions["langsci_events"].path is None
    moved = create_app({"DATA_DIR": str(tmp_path / "b"), "LOG_FILE": str(tmp_path / "elsewhere" / "log.jsonl")})
    moved.test_client().get("/")
    assert (tmp_path / "elsewhere" / "log.jsonl").exists() and not (tmp_path / "b" / "logs").exists()


def test_cleanup_is_logged(tmp_path):
    app = create_app({"DATA_DIR": str(tmp_path), "JOB_TTL_SECONDS": 10})
    job = app.extensions["langsci_jobs"].new("x")
    os.utime(job.path, (time.time() - 100, time.time() - 100))
    app.extensions["langsci_jobs"].cleanup()
    assert [e for e in read_log(app) if e["event"] == "cleanup"][0]["jobs"] == 1


def test_report_summarizes_and_lists_problems(tmp_path):
    from datetime import datetime, timedelta, timezone

    from langsci_web import events, report

    log = events.EventLog(tmp_path / "events.jsonl")
    for seconds in (2.0, 4.0, 6.0):
        log.write("worker", rid="r", task="doc2tex", outcome="ok", seconds=seconds, job="abcd")
    log.write("worker", rid="bad1", task="doc2tex", outcome="crash", seconds=0.2, job="abcd")
    log.write("worker", rid="slow", task="sanity", outcome="user_error:504", seconds=120.0, job="abcd")
    log.write("worker", rid="busy", task="sanity", outcome="user_error:503", seconds=0.0, job="abcd")
    log.write("request", rid="r", endpoint="main.doc2tex", method="POST", status=303, ms=5, bytes_in=1)
    log.write("request", rid="busy", endpoint="main.sanity", method="POST", status=503, ms=1, bytes_in=1, error="The server is busy")
    (tmp_path / "events.jsonl").open("a").write("garbage line\n")
    summary = report.summarize(report.read_events([tmp_path / "events.jsonl"]))
    assert summary["outcomes"]["doc2tex"] == {"ok": 3, "crash": 1} and summary["durations"]["doc2tex"] == [2.0, 4.0, 6.0]
    assert [(what, rid) for _, what, rid, _ in summary["problems"]] == [("crash", "bad1"), ("user_error:504", "slow")]  # busy is no problem
    text = report.format_summary(summary)
    assert "doc2tex" in text and "4.0 / 6.0 / 6.0 s" in text and "503 The server is busy: 1" in text
    # --since drops what is older
    assert list(report.read_events([tmp_path / "events.jsonl"], datetime.now(timezone.utc) + timedelta(days=1))) == []
    assert report.parse_since("7d") < report.parse_since("12h") and report.parse_since("2026-11-01").day == 1


def test_alerts_only_prints_nothing_without_problems(tmp_path, capsys):
    from langsci_web import events, report

    log = events.EventLog(tmp_path / "e.jsonl")
    log.write("worker", rid="r", task="txt2bib", outcome="ok", seconds=1.0, job="abcd")
    assert report.main([str(tmp_path / "e.jsonl"), "--alerts-only"]) == 0 and capsys.readouterr().out == ""
    log.write("worker", rid="r2", task="txt2bib", outcome="crash", seconds=1.0, job="abcd")
    report.main([str(tmp_path / "e.jsonl"), "--alerts-only"])
    assert "reference r2" in capsys.readouterr().out


# --- the check page: dismissing, grouping, folding (all state in the address) ------------------------------------------------

from langsci_web import sanityview  # noqa: E402

TWO_KINDS = (
    b"\\documentclass{article}\n\\begin{document}\n"
    b"Smith et al. found it in pages 12-14.\nJones et al. agree on pages 20-22.\nAn unrelated line here.\n"
    b"\\end{document}\n"
)


def check_page(client, query="", source=TWO_KINDS, name="chapter.tex"):
    location = upload(client, "/sanity", "texbib", name, source).headers["Location"]
    return location, page(client.get(location + query))


def hrefs(html, text):
    """the addresses of the links with this text"""
    import html as htmllib
    import re

    return [htmllib.unescape(m) for m in re.findall(r'<a href="([^"]*)">' + re.escape(text) + "</a>", html)]


def test_a_message_can_be_dismissed_and_restored_with_nothing_stored_on_the_server(client, app):
    location, html = check_page(client)
    before = html.count('class="issue c')
    assert before >= 2
    dismiss = hrefs(html, "dismiss this message")[0]
    assert "skip=" in dismiss and "#" in dismiss  # the state is in the address; the anchor keeps the reading position
    after = page(client.get(dismiss.split("#")[0]))
    assert after.count('class="issue c') == before - 1 and "1 message is dismissed" in after
    restore = hrefs(after, "restore")[0]
    assert page(client.get(restore)).count('class="issue c') == before
    job_dir = next((Path(app.config["DATA_DIR"]) / "jobs").iterdir())
    assert not [p for p in job_dir.rglob("*") if "dismiss" in p.name]  # no file, no cookie
    assert "Set-Cookie" not in client.get(dismiss.split("#")[0]).headers


def test_a_class_of_messages_can_be_dismissed_at_once(client):
    _, html = check_page(client)
    classes = {}
    for query in hrefs(html, "dismiss all messages like this"):
        classes.setdefault(query.split("hide=")[1].split("&")[0].split("#")[0], query)
    assert len(classes) >= 2  # at least two kinds of messages in the sample
    one = next(iter(classes.values()))
    after = page(client.get(one.split("#")[0]))
    assert after.count('class="issue c') < html.count('class="issue c') and "dismissed" in after
    assert "Restore everything" in after


def test_dismissing_survives_text_added_above_it_because_messages_are_not_identified_by_line_number(client):
    _, html = check_page(client)
    dismiss = hrefs(html, "dismiss this message")[0].split("#")[0]
    shifted = TWO_KINDS.replace(b"\\begin{document}\n", b"\\begin{document}\nAdded line one.\nAdded line two.\n")
    location, _ = check_page(client, source=shifted)
    key = dismiss.split("skip=")[1]
    assert page(client.get(location + "?skip=" + key)).count('class="issue c') == html.count('class="issue c') - 1


def test_messages_can_be_grouped_by_kind_inside_each_file(client):
    location, html = check_page(client)
    grouped = page(client.get(location + "?group=class"))
    assert 'class="group c' in grouped and 'class="group c' not in html
    assert grouped.count('class="issue c') == html.count('class="issue c')  # the same messages
    assert hrefs(grouped, "list by line") and hrefs(html, "group messages by kind")
    assert "dismiss all messages like this" in grouped and grouped.count("dismiss all messages like this") == grouped.count('class="group c')
    group_dismiss = hrefs(grouped, "dismiss all messages like this")[0]
    assert "group=class" in group_dismiss  # dismissing keeps the grouping
    assert page(client.get(group_dismiss.split("#")[0])).count('class="issue c') < grouped.count('class="issue c')


def test_file_reports_can_be_collapsed_and_the_file_being_worked_on_stays_open(client):
    location, html = check_page(client)
    assert "<details id=\"f0\" open>" in html
    folded = page(client.get(location + "?fold=1"))
    assert '<details id="f0">' in folded and "open>" not in folded.split("</summary>")[0]
    dismiss = hrefs(folded.replace('<details id="f0">', '<details id="f0" open>'), "dismiss this message")
    assert dismiss  # (links exist in the folded page too; the browser opens the details on a click)
    assert "open=f0" in dismiss[0] and "fold=1" in dismiss[0]
    reopened = page(client.get(dismiss[0].split("#")[0]))
    assert '<details id="f0" open>' in reopened  # still open after the reload
    assert hrefs(html, "collapse all files") and hrefs(folded, "expand all files")


def test_view_parameters_are_validated_and_capped():
    view = sanityview.View.from_args({"hide": "12,../x,<script>,34,12", "skip": "a" * 30, "group": "evil", "fold": "yes", "open": "f0,;;"})
    assert view.hide == ("12", "34") and view.skip == () and view.group == "line" and not view.fold and view.opened == ("f0",)
    many = sanityview.View.from_args({"hide": ",".join(str(i) for i in range(500)), "skip": ",".join(f"k{i}" for i in range(500))})
    assert len(many.hide) == sanityview.MAX_CLASSES and len(many.skip) == sanityview.MAX_ITEMS
    assert sanityview.View().query() == {}  # the default view has no parameters


def test_the_repository_form_carries_the_view_to_the_next_check(client):
    html = page(client.get("/sanity/github?url=github.com/langsci/42&hide=12,34&skip=ab12&group=class&fold=1"))
    for name, value in (("hide", "12,34"), ("skip", "ab12"), ("group", "class"), ("fold", "1")):
        assert f'<input type="hidden" name="{name}" value="{value}">' in html
    assert 'type="hidden"' not in page(client.get("/sanity/github"))


# --- the repository caches have a total size cap (open internet: anybody can ask for any langsci/<number>) ---------------------


def fill(directory: Path, size: int, age: float) -> None:
    directory.mkdir()
    (directory / "checkout").mkdir()
    (directory / "checkout" / "big.bin").write_bytes(b"x" * size)
    os.utime(directory, (time.time() - age, time.time() - age))


def test_new_repository_cache_evicts_the_least_recently_used_ones(tmp_path):
    jobs = Jobs(DEFAULTS | {"DATA_DIR": str(tmp_path), "REPO_CACHE_MAX_BYTES": 900, "MAX_REPO_BYTES": 400})
    for name, age in (("github-11", 300), ("github-22", 200), ("github-33", 100)):
        fill(jobs.repos / name, 300, age)  # 900 bytes in all
    jobs.repo_dir("github-44")  # needs room for 400 more: the two oldest go
    assert sorted(p.name for p in jobs.repos.iterdir()) == ["github-33", "github-44"]
    jobs.repo_dir("github-33")  # already there: nothing is evicted
    assert (jobs.repos / "github-33").exists()


def test_a_cache_in_use_is_never_evicted(tmp_path):
    import fcntl

    jobs = Jobs(DEFAULTS | {"DATA_DIR": str(tmp_path), "REPO_CACHE_MAX_BYTES": 500, "MAX_REPO_BYTES": 400})
    fill(jobs.repos / "github-11", 300, 300)
    fill(jobs.repos / "github-22", 300, 200)
    with open(jobs.repos / "github-11" / "lock", "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)  # a running check holds the lock
        jobs.repo_dir("github-33")
    assert (jobs.repos / "github-11").exists() and not (jobs.repos / "github-22").exists()


def test_cleanup_enforces_the_cap_too_and_logs_it(tmp_path):
    app = create_app({"DATA_DIR": str(tmp_path), "REPO_CACHE_MAX_BYTES": 400})
    jobs = app.extensions["langsci_jobs"]
    fill(jobs.repos / "github-11", 300, 200)
    fill(jobs.repos / "github-22", 300, 100)
    jobs.cleanup()
    assert [p.name for p in jobs.repos.iterdir()] == ["github-22"]
    assert [e for e in read_log(app) if e["event"] == "evict"][0]["repos"] == 1


def test_deploy_without_sandbox_comments_the_sandbox_out_and_refuses_a_venv_the_sandbox_would_hide(tmp_path):
    from langsci_web import deploy

    _, _ = deployed(tmp_path / "a", sandbox=False, venv="/opt/x")
    config = (tmp_path / "a" / "etc" / "langsci_web.cfg").read_text()
    assert "#WORKER_PREFIX = BWRAP_PREFIX" in config and "\nWORKER_PREFIX = BWRAP_PREFIX" not in config
    _, _ = deployed(tmp_path / "b", venv="/opt/x")
    assert "\nWORKER_PREFIX = BWRAP_PREFIX" in (tmp_path / "b" / "etc" / "langsci_web.cfg").read_text()
    with pytest.raises(deploy.DeployError, match="under /tmp"):
        deployed(tmp_path / "c", venv="/tmp/venv")  # bubblewrap shows the workers an empty /tmp
    deployed(tmp_path / "d", venv="/tmp/venv", sandbox=False)  # fine without the sandbox
