# LangSci web services (`langsci.web`)

A lean replacement of the old Pyramid application (inventory and security review of the old code: `notes/webapp_review.md`).
Python only (Flask, Jinja2), **no JavaScript**, one 3 KB stylesheet, no CDN, no web fonts. It wraps the converters of this
package: `doc2tex`, `txt2bib` (references to BibTeX), `normalizebib` and the guideline checks (`sanitylocal`/`sanitygit`).

## Pages

| Address | What | Notes |
|---|---|---|
| `/` | all services | |
| `POST /doc2tex` | odt -> LaTeX (`convert` + `ziptex`) | result at `/result/<job>`: four texts (book, chapter, preamble, expert) in **tabs** (CSS only, no script), link to Overleaf, zip at `/download/<job>.zip` |
| `/txt2bib` | pasted references, one per line -> BibTeX | formerly `/doc2bib` (redirects) |
| `/normalizebib` | pasted BibTeX -> normalized | same code as the command `normalizebib` (the old page called it with `split_preamble=False`, which doubled the `@` of a first record) |
| `POST /sanity` | one tex or bib file -> guideline check | the result page can **dismiss** a message or all messages of its kind, **group** messages by kind inside each file, and **collapse** the file reports; all of it is kept in the address of the page (`?hide=..&skip=..&group=class&fold=1`), nothing on the server; see `sanityview.py` |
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
- At most `MAX_JOBS` workers run at once (file locks, shared by all Apache processes); a further request waits up to `SLOT_WAIT_SECONDS` (15 s) for a free slot, then gets a polite 503.
- Results (`/result/<id>`) and the zip (`/download/<id>.zip`) are kept for `JOB_TTL_SECONDS` (a day), then deleted (when a job starts, at most every ten
  minutes, and by `python -m langsci.web.cleanup` from cron). The uploaded manuscript itself is deleted as soon as the result exists.
- The zip is served by the application (`Cache-Control: no-store`), not from a public directory. Overleaf fetches it from the address in
  `PUBLIC_BASE_URL`; the id in that address is the only secret, so use https.

## Security measures (details and reasons: `notes/webapp_review.md`)

- Upload limits at three levels: Apache `LimitRequestBody`, Flask `MAX_CONTENT_LENGTH` (25 MB), and per text (`MAX_TEXT_BYTES`, 8 MB; the old page allowed 1 MB).
- An odt must be a zip with the `mimetype` entry `application/vnd.oasis.opendocument.text`; entry count, unpacked size, compression ratio and entry names
  are checked **before** the converter sees the file. Pasted text and tex/bib uploads must be UTF-8 without NUL bytes.
- Repository checks: strict URL parsing (organisation `langsci`, number `[0-9]{2,}a?`; Overleaf 24 hex digits), shallow `git clone`/`fetch` with hooks, submodules and all
  protocols but https switched off. **The checkout is kept** in `DATA_DIR/repos/<kind>-<id>/` (so that checking again, as authors do repeatedly, only fetches what changed: 1.0 s instead of
  2.3 s for `langsci/50`; unused ones are deleted after `REPO_TTL_SECONDS`, six months); the checker works on a copy that is stripped of `.git` and **all symbolic links** (a link to
  `/etc/passwd` named `main.tex` would show its contents in the error excerpts) and deleted again. A checkout over `MAX_REPO_BYTES` is removed. Two requests for the same
  repository are serialised by a lock. In the sandbox only the cache of the requested repository is writable. The Overleaf token is never in a command line, URL, log or clone:
  `GIT_ASKPASS` reads the token file. (Overleaf projects can be private manuscripts: shorten `REPO_TTL_SECONDS` if that matters.)
- **Sandbox** (recommended; needs `bubblewrap`): `WORKER_PREFIX = BWRAP_PREFIX` runs workers with a read-only file system, a private `/tmp`, only their own job directory
  writable (the other jobs are invisible), and **no network**; `BWRAP_PREFIX_NET` for the repository checks. This also contains a possible XML external entity attack in `w2l`.
  Tested with a real conversion (`tests/test_web.py`). If the converters are installed below `/home`, bind them explicitly.
- Not built in: authentication (use Apache `AuthType Basic`, see the example) and per-client rate limiting (mod_qos, mod_evasive or fail2ban).

## Installation with Apache (mod_wsgi)

**Tested**: the application, the workers, the sandbox, a development server, and Apache 2.4.69 with the real `mod_wsgi` 5.0.2 (Python 3.13) started with a private `httpd.conf`
equivalent to `new/deploy/apache/langsci-web.conf` (daemon mode, mounted at `/doc2tex`, static `Alias`, `LimitRequestBody`; requests with curl: pages, odt upload, 30 MB refused with 413,
1.8 MB textarea, repeated GitHub check, old-URL redirect, concurrent requests, sandboxed workers). **Not tested**: the system-wide installation steps (`a2enmod`, systemd, user `langsciweb`, cron, logrotate); Debian 13 names:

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
install new/deploy/logrotate/langsci-web /etc/logrotate.d/ && install new/deploy/cron/langsci-web /etc/cron.d/   # edit MAILTO; see logging.md
# the LangSci LaTeX skeleton for the zip is part of the package (src/langsci/web/skeleton, without fonts); SKELETON_DIR only to use another one
apachectl configtest && systemctl reload apache2
```

`mod_wsgi` must be built for the same Python as the virtual environment (Debian 13: 3.13). The static path in `langsci-web.conf` contains `python3.13`; adapt it.
The Apache error log has the application's errors (`request <id> failed`, with the reference shown to the user). A job that crashed keeps
`DATA_DIR/jobs/<id>/worker.log` (the output and traceback of the worker) without the uploaded manuscript until `JOB_TTL_SECONDS` is over; a job that was
refused (wrong file, too large, busy) is deleted at once. Logging and reporting: `logging.md`.

Development: `python -m langsci.web --port 8080 [--skeleton-dir DIR]` (local only, temporary data directory).

## Settings

All in `src/langsci/web/config.py` with comments: `DATA_DIR`, `SKELETON_DIR`, `PUBLIC_BASE_URL`, `WORKER_PYTHON`, the limits (`MAX_CONTENT_LENGTH`, `MAX_TEXT_BYTES` (8 MB per pasted text),
`MAX_ODT_*`, `MAX_REPO_BYTES`, `MAX_JOBS`, `SLOT_WAIT_SECONDS`, `JOB_TTL_SECONDS`, `REPO_TTL_SECONDS`, `TIMEOUTS`, `CPU_SECONDS`), the sandbox (`WORKER_PREFIX`, `WORKER_PREFIX_NET`), `UPLOAD_SUFFIXES`
(only `.odt`, as in the old application; `docx`/`doc` would need `soffice` and widen the attack surface), `GITHUB_ORGANISATION`, `OVERLEAF_TOKEN_FILE`, `LOG_FILE`.
The file named by `LANGSCI_WEB_CONFIG` (or `create_app(config_file=...)`) overrides the defaults.

## Logging and reporting

One JSON line per request and per worker run (no manuscript content, no file names, no client address, no full job id), a report (`python -m langsci.web.report`),
cron mail on crashes and time-outs, logrotate. Strategy, formats, retention proposals and the route from a user's "reference a1b2c3d4" to the cause: **`new/docs/logging.md`**.

## Placeholders: `eaf2cldf` and `flex2cldf`

The routes, the pages and a 501 for `POST` exist; nothing converts yet. To implement one: add a task function to `langsci/web/worker.py` (`TASKS`), a form in
`templates/planned.html` (or a new template), and let the view in `views.py` save the upload with `save_upload`, call `_run(job, "<task>", params)` and `_finish(...)` like
`doc2tex` (`_run` also writes the event log). The conversion code will come from `eldpy`. What the old (unfinished) code did, for the implementer: ELAN files through a class `ElanFile`
(not in the archive: populate transcriptions, translations, glosses, comments;
options: Spanish translations allowed, the type of each of the four tiers, `auto` by default), FLEx files through the external command `cldflex corpus FILE` (writes `examples.csv`);
output columns `ID,Primary_Text,Analyzed_Word,Glosses,Translation,Comment,LGR`, then a tex file and a pdf with `xelatex`. Both belong in the sandbox, with their own timeouts.

## Tests

`new/tests/test_web.py` (about 80 tests): pages, headers, limits, odt validation, zip handling, job ids and cleanup, timeouts and killed process groups, busy server (and
waiting for a free slot), crashing worker, repository URL parsing, clone/fetch/reset against a local git repository, the repository cache, the event log and the report,
the placeholders, the real conversion of an odt (needs `w2l`), the bubblewrap sandbox (needs `bwrap`). Apache itself was exercised by hand with a private
`httpd.conf` and the real `mod_wsgi` (see "Tested" above); that is not an automatic test.

## Later: pandoc, eldpy

- **pandoc** might replace `soffice` and `w2l` for the document conversion. Only the task function `doc2tex` in `worker.py` (and `UPLOAD_SUFFIXES`, `validate_odt`)
  would change: the worker interface is `request.json` -> `result.json`, so a different converter does not touch the views, the sandbox or the limits.
  Pandoc reads `docx` as well as `odt`; `docx` uploads would then need their own structure check (zip with `[Content_Types].xml`) next to `validate_odt`.
- **CLDF** (`eaf2cldf`, `flex2cldf`) will come from the package `eldpy` (to be reviewed): add it as an optional extra, import it inside the task function in `worker.py`, never in `views.py`.
