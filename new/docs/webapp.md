# LangSci web services (`langsci.web`)

A lean replacement of the old Pyramid application (inventory and security review of the old code: `notes/webapp_review.md`).
Python only (Flask, Jinja2), **no JavaScript**, one 3 KB stylesheet, no CDN, no web fonts. It wraps the converters of this
package: `doc2tex`, `txt2bib` (references to BibTeX), `normalizebib` and the guideline checks (`sanitylocal`/`sanitygit`).

## Pages

| Address | What | Notes |
|---|---|---|
| `/` | all services | |
| `POST /doc2tex` | odt -> LaTeX (`convert` + `ziptex`) | result at `/result/<job>`: four texts (book, chapter, preamble, expert), link to Overleaf, zip at `/download/<job>.zip` |
| `/txt2bib` | pasted references, one per line -> BibTeX | formerly `/doc2bib` (redirects) |
| `/normalizebib` | pasted BibTeX -> normalized | same code as the command `normalizebib` (the old page called it with `split_preamble=False`, which doubled the `@` of a first record) |
| `POST /sanity` | one tex or bib file -> guideline check | |
| `/sanity/github`, `/sanity/overleaf` | GitHub project `github.com/langsci/<number>` or Overleaf project | **POST** (the old `GET` addresses `/githubsanity?githuburl=` redirect to the prefilled form); Overleaf only if `OVERLEAF_TOKEN_FILE` is set |
| `/eaf2cldf`, `/flex2cldf` | **placeholders**: a page saying "planned", `POST` gives 501 | see below |
| `/health` | `ok` | for monitoring |

## How it works

```
browser --POST--> Flask view --checks--> job directory --subprocess--> worker --result.json--> view --> page
                  (size, type, odt zip)  DATA_DIR/jobs/<id>/            python -m langsci.web.worker
```

- Every request that does real work gets a **job directory** (`DATA_DIR/jobs/<128-bit random id>/`, mode 0700) with `input/`, `work/`,
  `request.json`, `result.json`, `worker.log`. The client's file name is only displayed (after `display_name`), never used as a path.
- The **worker** is a separate process in its own process group, started with a minimal environment (`HOME`/`TMPDIR` inside the job,
  `PYTHONUTF8=1`), a wall-clock timeout (`TIMEOUTS`, the whole group is killed), `RLIMIT_CPU` and `RLIMIT_FSIZE`, and an optional sandbox prefix.
  A crash or timeout cannot take the web server down; Python/Java output of the converters goes to `worker.log`, never to the browser.
- At most `MAX_JOBS` workers run at once (file locks, shared by all Apache processes); further requests get a polite 503.
- Results (`/result/<id>`) and the zip (`/download/<id>.zip`) are kept for `JOB_TTL_SECONDS` (a day), then deleted (when a job starts, at most every ten
  minutes, and by `python -m langsci.web.cleanup` from cron). The uploaded manuscript itself is deleted as soon as the result exists.
- The zip is served by the application (`Cache-Control: no-store`), not from a public directory. Overleaf fetches it from the address in
  `PUBLIC_BASE_URL`; the id in that address is the only secret, so use https.

## Security measures (details and reasons: `notes/webapp_review.md`)

- Upload limits at three levels: Apache `LimitRequestBody`, Flask `MAX_CONTENT_LENGTH` (25 MB), and per text (`MAX_TEXT_BYTES`).
- An odt must be a zip with the `mimetype` entry `application/vnd.oasis.opendocument.text`; entry count, unpacked size, compression ratio and entry names
  are checked **before** the converter sees the file. Pasted text and tex/bib uploads must be UTF-8 without NUL bytes.
- Repository checks: strict URL parsing (organisation `langsci`, number `[0-9]{2,}a?`; Overleaf 24 hex digits), shallow `git clone` with hooks, submodules and all
  protocols but https switched off, the clone is stripped of `.git` and **all symbolic links** (a link to `/etc/passwd` named `main.tex` would show
  its contents in the error excerpts), size-capped, and deleted again. The Overleaf token is never in a command line, URL, log or clone: `GIT_ASKPASS` reads the token file.
- Output is auto-escaped; `Content-Security-Policy: default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'`,
  `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy: no-referrer`; error pages say "reference abcd1234" and nothing else (the traceback is in the log).
- **Sandbox** (recommended; needs `bubblewrap`): `WORKER_PREFIX = BWRAP_PREFIX` runs workers with a read-only file system, a private `/tmp`, only their own job directory
  writable (the other jobs are invisible), and **no network**; `BWRAP_PREFIX_NET` for the repository checks. This also contains a possible XML external entity attack in `w2l`.
  Tested with a real conversion (`tests/test_web.py`). If the converters are installed below `/home`, bind them explicitly.
- Not built in: authentication (use Apache `AuthType Basic`, see the example) and per-client rate limiting (mod_qos, mod_evasive or fail2ban).

## Installation with Apache (mod_wsgi)

Tested here: the application, the workers, the sandbox and a development server. **Not tested here: Apache itself** (not installed on the build machine);
the configuration in `new/deploy/` follows the mod_wsgi documentation. Debian 13 names:

```sh
apt install apache2 libapache2-mod-wsgi-py3 python3-venv git bubblewrap default-jre-headless   # + w2l (Writer2LaTeX) as for the doc2tex command
a2enmod wsgi headers
useradd --system --home-dir /var/lib/langsci-web --shell /usr/sbin/nologin langsciweb
install -d -o langsciweb -g langsciweb -m 0700 /var/lib/langsci-web
python3 -m venv /opt/langsci-web/venv
/opt/langsci-web/venv/bin/pip install "/path/to/langsci_refactor/new[webapp]"
install -d /etc/langsci-web && install -m 0640 -g langsciweb new/deploy/langsci_web.cfg.example /etc/langsci-web/langsci_web.cfg   # then edit it
install new/deploy/langsci_web.wsgi /opt/langsci-web/langsci_web.wsgi
install new/deploy/apache/langsci-web.conf /etc/apache2/conf-available/ && a2enconf langsci-web
# the LangSci LaTeX skeleton (langscibook.cls, ...): from the old server, doc2tex/assets/skeletonbase -> /opt/langsci-web/skeletonbase
echo '17 * * * * langsciweb /opt/langsci-web/venv/bin/python -m langsci.web.cleanup --config /etc/langsci-web/langsci_web.cfg' > /etc/cron.d/langsci-web
apachectl configtest && systemctl reload apache2
```

`mod_wsgi` must be built for the same Python as the virtual environment (Debian 13: 3.13). The static path in `langsci-web.conf` contains `python3.13`; adapt it.
The Apache error log has the application's errors (`request <id> failed`, with the reference shown to the user). A job that crashed keeps
`DATA_DIR/jobs/<id>/worker.log` (the output and traceback of the worker) without the uploaded manuscript until `JOB_TTL_SECONDS` is over; a job that was
refused (wrong file, too large, busy) is deleted at once.

Development: `python -m langsci.web --port 8080 [--skeleton-dir DIR]` (local only, temporary data directory).

## Settings

All in `src/langsci/web/config.py` with comments: `DATA_DIR`, `SKELETON_DIR`, `PUBLIC_BASE_URL`, `WORKER_PYTHON`, the limits (`MAX_CONTENT_LENGTH`, `MAX_TEXT_BYTES`,
`MAX_ODT_*`, `MAX_REPO_BYTES`, `MAX_JOBS`, `JOB_TTL_SECONDS`, `TIMEOUTS`, `CPU_SECONDS`), the sandbox (`WORKER_PREFIX`, `WORKER_PREFIX_NET`), `UPLOAD_SUFFIXES`
(only `.odt`, as in the old application; `docx`/`doc` would need `soffice` and widen the attack surface), `GITHUB_ORGANISATION`, `OVERLEAF_TOKEN_FILE`.
The file named by `LANGSCI_WEB_CONFIG` (or `create_app(config_file=...)`) overrides the defaults.

## Placeholders: `eaf2cldf` and `flex2cldf`

The routes, the pages and a 501 for `POST` exist; nothing converts yet. To implement one: add a task function to `langsci/web/worker.py` (`TASKS`), a form in
`templates/planned.html` (or a new template), and let the view in `views.py` save the upload with `save_upload`, call `jobs.run(job, "<task>", params)` and `_finish(...)` like
`doc2tex`. What the old (unfinished) code did, for the implementer: ELAN files through a class `ElanFile` (not in the archive: populate transcriptions, translations, glosses, comments;
options: Spanish translations allowed, the type of each of the four tiers, `auto` by default), FLEx files through the external command `cldflex corpus FILE` (writes `examples.csv`);
output columns `ID,Primary_Text,Analyzed_Word,Glosses,Translation,Comment,LGR`, then a tex file and a pdf with `xelatex`. Both belong in the sandbox, with their own timeouts.

## Tests

`new/tests/test_web.py` (62 tests): pages, headers, limits, odt validation, zip handling, job ids and cleanup, timeouts and killed process groups, busy server, crashing worker,
repository URL parsing and clone hardening, the placeholders, the real conversion of an odt (needs `w2l`), the bubblewrap sandbox (needs `bwrap`).
