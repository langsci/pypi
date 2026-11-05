"""The web application (langsci.web): pages, uploads, limits, isolation. Offline; the odt conversion needs w2l and is skipped without it."""

import io
import json
import os
import shutil
import stat
import time
import zipfile
from pathlib import Path

import pytest

pytest.importorskip("flask")

from langsci.web import create_app, repos  # noqa: E402
from langsci.web.jobs import Jobs  # noqa: E402
from langsci.web.uploads import ODT_MIMETYPE, UserError, check_suffix, display_name, read_text, validate_odt  # noqa: E402

REAL_ODT = Path(__file__).parent / "characterization" / "data" / "real" / "test.odt"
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
    assert (Path(__file__).parents[1] / "src" / "langsci" / "web" / "static" / "style.css").stat().st_size < 6000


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
    assert "possible errors" in html and "<h2>chapter.tex</h2>" in html and "local-upload.tex" not in html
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
    assert "My_paper.odt" in html and "<summary>book</summary>" in html and "<summary>preamble</summary>" in html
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
def test_doc2tex_without_skeleton_has_texts_but_no_zip(tmp_path):
    client = create_app({"DATA_DIR": str(tmp_path)}).test_client()
    location = upload(client, "/doc2tex", "docfile", "p.odt", REAL_ODT.read_bytes()).headers["Location"]
    html = page(client.get(location))
    assert "<summary>book</summary>" in html and "Overleaf" not in html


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
    jobs = Jobs({"DATA_DIR": str(tmp_path), "MAX_JOBS": 1, "JOB_TTL_SECONDS": 10})
    assert jobs.get("../../etc") is None and jobs.get("") is None and jobs.get(None) is None
    job = jobs.new("x")
    assert jobs.get(job.id).path == job.path and len(job.id) == 22
    assert stat.S_IMODE(job.path.stat().st_mode) == 0o700


def test_expired_jobs_are_deleted(tmp_path):
    jobs = Jobs({"DATA_DIR": str(tmp_path), "MAX_JOBS": 1, "JOB_TTL_SECONDS": 10})
    old, fresh = jobs.new("x"), jobs.new("x")
    os.utime(old.path, (time.time() - 100, time.time() - 100))
    assert jobs.cleanup() == 1 and not old.path.exists() and fresh.path.exists()


def test_cleanup_sweeps_only_every_ten_minutes(tmp_path):
    jobs = Jobs({"DATA_DIR": str(tmp_path), "MAX_JOBS": 1, "JOB_TTL_SECONDS": 10})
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
    jobs = Jobs({"DATA_DIR": str(tmp_path), "MAX_JOBS": 2, "JOB_TTL_SECONDS": 10})
    with jobs.slot(), jobs.slot():
        with pytest.raises(UserError) as busy:
            with jobs.slot():
                pass
        assert busy.value.status == 503
    with jobs.slot():  # slots are released
        pass


def test_busy_server_answers_503(tmp_path):
    app = create_app({"DATA_DIR": str(tmp_path), "MAX_JOBS": 1})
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


def test_clone_command_is_locked_down_and_has_no_token(tmp_path):
    command = repos.clone_command(repos.RepoRef("overleaf", "5f3e1a2b3c4d5e6f7a8b9c0d"), tmp_path / "x")
    joined = " ".join(command)
    assert "core.hooksPath=/dev/null" in joined and "protocol.allow=never" in joined and "--depth 1" in joined
    assert "token" not in joined.lower() and "@git.overleaf.com" in joined and command[command.index("--") + 1].startswith("https://")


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


def test_repository_check_task(tmp_path, monkeypatch):
    from langsci.web import worker

    def fake_clone(ref, target, home, token_file=None, askpass=None, timeout=200):
        (target / "chapters").mkdir(parents=True)
        (target / "chapters" / "ch1.tex").write_text("Smith et al. found it in pages 12-14\n")

    monkeypatch.setattr(repos, "clone", fake_clone)
    data = worker.sanity_repo(tmp_path, {"kind": "github", "id": "123"}, {"MAX_REPO_BYTES": 10**6})
    assert [f["name"] for f in data["files"]] == ["ch1.tex"] and data["files"][0]["errors"]
    assert not (tmp_path / "repo").exists()  # deleted again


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


# --- placeholders ------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["eaf2cldf", "flex2cldf"])
def test_cldf_conversions_are_announced_but_not_implemented(client, name):
    assert "not implemented yet" in page(client.get(f"/{name}"))
    response = client.post(f"/{name}", data={})
    assert response.status_code == 501 and "not implemented yet" in page(response)


def test_health(client):
    assert client.get("/health").get_data(as_text=True) == "ok\n"


def test_config_file_and_environment(tmp_path, monkeypatch):
    config = tmp_path / "settings.cfg"
    config.write_text(f'DATA_DIR = "{tmp_path / "d"}"\nMAX_JOBS = 7\n')
    monkeypatch.setenv("LANGSCI_WEB_CONFIG", str(config))
    assert create_app().config["MAX_JOBS"] == 7
    assert create_app({"MAX_JOBS": 3}).config["MAX_JOBS"] == 3


def test_worker_result_file_protocol(tmp_path):
    from langsci.web import worker

    (tmp_path / "request.json").write_text(json.dumps({"task": "txt2bib", "params": {"text": REFERENCE}}))
    worker.main([str(tmp_path)])
    result = json.loads((tmp_path / "result.json").read_text())
    assert result["ok"] and "@article{Bloomfield1925" in result["data"]["output"]


# --- the ready-made bubblewrap sandbox ---------------------------------------------------------------------------------------

needs_bwrap = pytest.mark.skipif(shutil.which("bwrap") is None, reason="bubblewrap not installed")


@needs_bwrap
def test_sandbox_prefix_shows_the_worker_only_its_own_job(tmp_path):
    import subprocess

    from langsci.web.config import BWRAP_PREFIX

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

    from langsci.web.config import BWRAP_PREFIX, BWRAP_PREFIX_NET

    (tmp_path / "d" / "jobs" / "j").mkdir(parents=True)
    interfaces = "tail -n +3 /proc/net/dev | cut -d: -f1"  # /proc belongs to the sandbox's own network namespace
    isolated = subprocess.run([*BWRAP_PREFIX, "sh", "-c", interfaces], cwd=tmp_path / "d" / "jobs" / "j", capture_output=True, text=True)
    shared = subprocess.run([*BWRAP_PREFIX_NET, "sh", "-c", interfaces], cwd=tmp_path / "d" / "jobs" / "j", capture_output=True, text=True)
    assert [name.strip() for name in isolated.stdout.split()] == ["lo"]
    assert "lo" in [name.strip() for name in shared.stdout.split()]


@needs_bwrap
@needs_w2l
def test_doc2tex_runs_inside_the_sandbox(tmp_path, skeleton):
    from langsci.web.config import BWRAP_PREFIX

    app = create_app({"DATA_DIR": str(tmp_path / "d"), "SKELETON_DIR": str(skeleton), "WORKER_PREFIX": BWRAP_PREFIX})
    response = upload(app.test_client(), "/doc2tex", "docfile", "p.odt", REAL_ODT.read_bytes())
    assert response.status_code == 303


def test_the_example_configuration_and_wsgi_file_work(tmp_path):
    deploy = Path(__file__).parents[1] / "deploy"
    text = (deploy / "langsci_web.cfg.example").read_text().replace("/var/lib/langsci-web", str(tmp_path / "data"))
    config = tmp_path / "langsci_web.cfg"
    config.write_text(text)
    app = create_app(config_file=str(config))
    assert app.config["MAX_JOBS"] == 2 and app.config["WORKER_PREFIX"][0] == "/bin/sh" and app.config["OVERLEAF_TOKEN_FILE"] is None
    wsgi = (deploy / "langsci_web.wsgi").read_text()
    assert "application = create_app(config_file=" in wsgi and "/etc/langsci-web/langsci_web.cfg" in wsgi


def test_a_crashed_job_keeps_its_log_but_not_the_manuscript_and_a_refused_one_is_deleted(tmp_path):
    python = make_script(tmp_path, "echo boom >&2\nexit 3")
    app = create_app({"DATA_DIR": str(tmp_path / "d"), "WORKER_PYTHON": python})
    client = app.test_client()
    assert upload(client, "/sanity", "texbib", "ch.tex", b"Hello  world\n").status_code == 500
    jobs = list((tmp_path / "d" / "jobs").iterdir())
    assert len(jobs) == 1 and (jobs[0] / "worker.log").read_text().strip() == "boom" and not (jobs[0] / "input").exists()
    assert upload(client, "/sanity", "texbib", "ch.exe", b"x").status_code == 400
    assert len(list((tmp_path / "d" / "jobs").iterdir())) == 1  # the refused upload left nothing
