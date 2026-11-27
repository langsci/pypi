# LangSci web services (`langsci_web`)

A lean replacement of the old Pyramid application (inventory and security review of the old code: `history/notes/webapp_review.md`).
Python only (Flask, Jinja2), **no JavaScript**, one 3 KB stylesheet, no CDN, no web fonts. It wraps the converters of this
package: `doc2tex`, `txt2bib` (references to BibTeX), `normalizebib` and the guideline checks (`sanitylocal`/`sanitygit`).

## Pages

| Address | What | Notes |
|---|---|---|
| `/` | all services | |
| `POST /doc2tex` | odt or docx -> LaTeX (`convert` + `ziptex`) with the converter of the form (`w2l` or `pandoc`) and an optional author key | result at `/result/<job>`: the notes of the converter (unknown styles, figures without a caption, pictures that could not be converted), four texts (book, chapter, preamble, expert) in **tabs** (CSS only, no script), link to Overleaf, zip at `/download/<job>.zip` (with the `figures/` of the pandoc converter) |
| `/txt2bib` | pasted references, one per line -> BibTeX; LaTeX escapes in them (`\"o`, `\ss`, `{\o}`, ...) become Unicode characters first (`langsci.latex.accents.latex_to_unicode`) | formerly `/doc2bib` (redirects); lines that no pattern converts are stored in `logs/txt2bib-unconverted.jsonl` (docs/logging.md) |
| `/normalizebib` | pasted BibTeX -> normalized | same code as the command `normalizebib` (the old page called it with `split_preamble=False`, which doubled the `@` of a first record) |
| `POST /sanity` | one tex or bib file -> guideline check | the result page can **dismiss** a message or all messages of its kind, **group** messages by kind inside each file, and **collapse** the file reports; all of it is kept in the address of the page (`?hide=..&skip=..&group=class&fold=1`), nothing on the server; see `sanityview.py` |
| `/sanity/github`, `/sanity/overleaf` | GitHub project `github.com/langsci/<number>` or Overleaf project | **POST** (the old `GET` addresses `/githubsanity?githuburl=` redirect to the prefilled form); Overleaf only if `OVERLEAF_TOKEN_FILE` is set |
| `/eaf2cldf` | one `.eaf` file and options -> glossed examples | **POST** (the form is the `GET` page); the result page shows `examples.csv` and LaTeX for `langsci-gb4e`; see below |
| `/flex2cldf` | one `.flextext` file and options -> glossed examples | the same for FLEx text exports; see below |
| `/health` | `ok` | for monitoring |

## How it works

```
browser --POST--> Flask view --checks--> job directory --subprocess--> worker --result.json--> view --> page
                  (size, type, odt zip)  DATA_DIR/jobs/<id>/            python -m langsci_web.worker
```

- Every request that does real work gets a **job directory** (`DATA_DIR/jobs/<128-bit random id>/`, mode 0700) with `input/`, `work/`,
  `request.json`, `result.json`, `worker.log`. The client's file name is only displayed (after `display_name`), never used as a path.
- The **worker** is a separate process in its own process group, started with a minimal environment (`HOME`/`TMPDIR` inside the job,
  `PYTHONUTF8=1`), a wall-clock timeout (`TIMEOUTS`, the whole group is killed), `RLIMIT_CPU` and `RLIMIT_FSIZE`, and an optional sandbox prefix.
  A crash or timeout cannot take the web server down; Python/Java output of the converters goes to `worker.log`, never to the browser.
- At most `MAX_JOBS` workers run at once (file locks, shared by all Apache processes); a further request waits up to `SLOT_WAIT_SECONDS` (15 s) for a free slot, then gets a polite 503.
- Results (`/result/<id>`) and the zip (`/download/<id>.zip`) are kept for `JOB_TTL_SECONDS` (a day), then deleted (when a job starts, at most every ten
  minutes, and by `python -m langsci_web.cleanup` from cron). The uploaded manuscript itself is deleted as soon as the result exists.
- The zip is served by the application (`Cache-Control: no-store`), not from a public directory. Overleaf fetches it from the address in
  `PUBLIC_BASE_URL`; the id in that address is the only secret, so use https.

## Security measures (details and reasons: `history/notes/webapp_review.md`)

- Upload limits at three levels: Apache `LimitRequestBody`, Flask `MAX_CONTENT_LENGTH` (25 MB), and per text (`MAX_TEXT_BYTES`, 8 MB; the old page allowed 1 MB).
- An odt must be a zip with the `mimetype` entry `application/vnd.oasis.opendocument.text` and must not be password-protected (no encrypted entries in its manifest); a docx must be a zip with `[Content_Types].xml` and `word/document.xml`
  (a password-protected docx is not a zip: it is refused with that explanation); the optional `.doc` only has its OLE signature checked (and is off by default: `UPLOAD_SUFFIXES`). Entry count, unpacked size, compression ratio and entry names
  are checked **before** the converter sees the file. Pasted text and tex/bib uploads must be UTF-8 without NUL bytes.
- Repository checks: strict URL parsing (organisation `langsci`, number `[0-9]{2,}a?`; Overleaf 24 hex digits), shallow **blobless, sparse** `git clone`/`fetch` (`--filter=blob:none`, then a non-cone
  sparse checkout of `*.tex *.bib *.png *.jpg` in every directory: exactly what `SanityDir` reads, `repos.SANITY_PATTERNS`; pdfs, data and other binaries are never downloaded; a server that does not support
  filters would send everything, but only those files are written to the working tree) with hooks, submodules and all
  protocols but https switched off. **The checkout is kept** in `DATA_DIR/repos/<kind>-<id>/` (so that checking again, as authors do repeatedly, only fetches what changed: 1.0 s instead of
  2.3 s for `langsci/50`; unused ones are deleted after `REPO_TTL_SECONDS`, six months); the checker works on a copy that is stripped of `.git` and **all symbolic links** (a link to
  `/etc/passwd` named `main.tex` would show its contents in the error excerpts) and deleted again. A checkout over `MAX_REPO_BYTES` (2 GB of the files above) is removed. A cache made before the sparse checkout existed is replaced by a new clone. Two requests for the same
  repository are serialised by a lock. In the sandbox only the cache of the requested repository is writable. The Overleaf token is never in a command line, URL, log or clone:
  `GIT_ASKPASS` reads the token file; the application only fetches from Overleaf, it has no code that pushes. (Overleaf projects can be private manuscripts: shorten `REPO_TTL_SECONDS` if that matters.)
- **Sandbox** (recommended; needs `bubblewrap`): `WORKER_PREFIX = BWRAP_PREFIX` runs workers with a read-only file system, a private `/tmp`, only their own job directory
  writable (the other jobs are invisible), and **no network**; `BWRAP_PREFIX_NET` for the repository checks. This also contains a possible XML external entity attack in `w2l`.
  Tested with a real conversion (`tests/test_web.py`) and on the test server with a GitHub and an Overleaf project. For Overleaf the sandbox also shows the directory of the `GIT_ASKPASS` helper (`LANGSCI_ASKPASS_DIR`,
  read-only): the data directory is an empty tmpfs in there, and the first Overleaf check failed ("not found, or no access") until that was added. If the converters are installed below `/home`, bind them explicitly.
- **Login (optional)**: HTTP basic authentication in Apache for the whole service (`install.sh --auth-user NAME`, password in `LANGSCI_AUTH_PASSWORD`; see `install.md`). The
  application itself knows no users. Only the address of the zip of a doc2tex result (`/download/<22 random characters>.zip`) is open, because Overleaf fetches it from outside and cannot log in.
  Without TLS the password travels in clear text. Without `--auth-user` the service is open (the LangSci office's original decision: authors worldwide).
- Deliberately not built in (decided by the LangSci office): per-client rate limiting (the service has run for years
  without being a target). What bounds the damage anyway: `MAX_JOBS` parallel workers, size limits, timeouts, 24 h job lifetime, and a total cap on the repository caches
  (`REPO_CACHE_MAX_BYTES`, 20 GB, least recently used first), because anybody can ask for any `langsci/<number>`.

## Installation with Apache (mod_wsgi)

**`web/docs/install.md`** is the manual and `web/deploy/install.sh` the script (one installer for Apache, Flask, https and the rest; `langsci`, the package of the tools, from a path on the server or from PyPI). What was tested, and what not:
the application, the workers, the sandbox, a development server; **Apache 2.4.69 with the real `mod_wsgi` 5.0.2 (Python 3.13)** serving a deployment written by `install.sh --skip-system` (daemon mode,
mounted at `/doc2tex`, static `Alias`, `LimitRequestBody`; requests with curl: pages, odt upload and zip download, 30 MB refused with 413, 1.8 MB textarea, repeated GitHub check, old-URL redirect,
concurrent requests). **Then, on 2026-11-06, the whole script as root on a fresh Debian 13 server** (`apt`, `useradd`, `a2enmod`, reload, ownership, the `runuser` check, the sandbox together with Apache and mod_wsgi, the login, both mount points): odt, ELAN
and FLEx conversions in both layouts with the PDF, the zip fetched without login and its project compiled, GitHub and Overleaf checks. The Content-Security-Policy of the `otc` pages and the stylesheet of the OTC site were not looked at in a browser (none starts in the development container).

`mod_wsgi` must be built for the same Python as the virtual environment (Debian 13: 3.13, Ubuntu 24.04: 3.12); the script checks this and takes the interpreter from `--python`. Supported systems, and replacing the old Ubuntu 18.04 server: `install.md`.
The Apache error log has the application's errors (`request <id> failed`, with the reference shown to the user). A job that crashed keeps
`DATA_DIR/jobs/<id>/worker.log` (the output and traceback of the worker) without the uploaded manuscript until `JOB_TTL_SECONDS` is over; a job that was
refused (wrong file, too large, busy) is deleted at once. Logging and reporting: `logging.md`.

Development: `python -m langsci_web --port 8080 [--skeleton-dir DIR]` (local only, temporary data directory).

## Settings

All in `src/langsci_web/config.py` with comments: `DATA_DIR`, `SKELETON_DIR`, `PUBLIC_BASE_URL`, `OTC_SITE_URL`, `WORKER_PYTHON`, the limits (`MAX_CONTENT_LENGTH`, `MAX_TEXT_BYTES` (8 MB per pasted text),
`MAX_ODT_*` (they apply to docx too), `MAX_REPO_BYTES`, `MAX_JOBS`, `SLOT_WAIT_SECONDS`, `JOB_TTL_SECONDS`, `REPO_TTL_SECONDS`, `TIMEOUTS`, `CPU_SECONDS`, `SOFFICE_MAX_MB`, `PANDOC_MAX_MB`), the sandbox (`WORKER_PREFIX`, `WORKER_PREFIX_NET`), `UPLOAD_SUFFIXES`
(`.odt` and `.docx`; `.doc` is possible with LibreOffice installed but widens the attack surface and has no structure check), `DOC2TEX_CONVERTERS` and `DOC2TEX_CONVERTER` (see "The converters of doc2tex"), `GITHUB_ORGANISATION`, `OVERLEAF_TOKEN_FILE`, `LOG_FILE`.
The file named by `LANGSCI_WEB_CONFIG` (or `create_app(config_file=...)`) overrides the defaults.

## Logging and reporting

One JSON line per request and per worker run (no manuscript content, no file names, no client address, no full job id), a report (`python -m langsci_web.report`),
cron mail on crashes and time-outs, logrotate. Strategy, formats, retention proposals and the route from a user's "reference a1b2c3d4" to the cause: **`web/docs/logging.md`**.

## `eaf2cldf`: ELAN files to glossed examples

`POST /eaf2cldf` takes one `.eaf` file (`eaffile`, at most `MAX_CONTENT_LENGTH`) and these fields (all optional): `languages` (ISO 639-1 codes of the translations, default `en`; `additional`: English, Portuguese, Russian, Indonesian, Chinese, Arabic;
or `any`: no language detection, the linguistic type of a tier alone decides; a translation tier must be in one of the languages, a transcription tier must not), `gloss_tier` (a `TIER_ID`, else the tier with the most varied glosses), `unglossed` (`on`: also the sentences that have no gloss, with
empty analyzed words and glosses; off by default, the page says how many such sentences the file has when it found none), the linguistic types of the four kinds of tiers
(`transcription_types`, `translation_types`, `gloss_types`, `comment_types`, comma separated; default: the names in `langsci/elan/data/tier_types.csv`), and for the LaTeX
`output_type` (`examples`, `lines`, `columns`, `pages`, `translation`), `orthographic_line`, `standalone`, `title`. The old form's `spanish` checkbox became `languages=en,es`.
The result page shows the CLDF table `examples.csv` (`ID, Primary_Text, Analyzed_Word, Gloss, Translated_Text, Comment, LGRConformance`) and the LaTeX (`langsci-gb4e`), a table of **the tiers the rows come from**
(transcription, translation, gloss, comment: tier and linguistic type) with the number of examples that have no translation, and **downloads** of both (`GET /download/<job>/examples.csv` and `examples.tex`; the tabs inside
the cells of the csv do not survive a copy from a text area). If no glossed sentence is found it lists the tiers of the file and their linguistic types, which is what to look at before naming types on the form.
Typical time: below one second for a 3 MB file (`TIMEOUTS["eaf2cldf"]` is 120 s).

The work is the task function `eaf2cldf` in `worker.py` (own process, limits and sandbox like `doc2tex`; no network). `langsci.elan` reads the XML without entities and without network access
(an upload is untrusted) and imports only `lxml` and `langdetect`; the code is described in [docs/user-guide.md](../../docs/user-guide.md) ("ELAN files"). The uploaded file is deleted when the job is finished; the result is kept for a day.

## `flex2cldf`: FLEx text exports to glossed examples

`POST /flex2cldf` takes one `.flextext` file (`flexfile`) and the same LaTeX options as `eaf2cldf` (`output_type`, `orthographic_line`, `standalone`, `title`); `object_language` and `gloss_language` (the `lang` of the FLEx
items, for example `nv` and `en`) are optional: by default they are the most frequent language of the words and of the glosses in the file. The result page is the same: `examples.csv` and the LaTeX, one row per phrase.
The task function is `flex2cldf` in `worker.py`; the reader is `langsci.flex` (`lxml` only). Samples are in the maintainer's `test_input/flextext/` (nine Navajo texts, 1,429 phrases); the old application called the external
command `cldflex corpus FILE`, whose conventions `langsci.flex` follows (see [docs/user-guide.md](../../docs/user-guide.md), "FLEx text exports").

## Layouts of `/eaf2cldf` and `/flex2cldf`; the LaTeX project and the PDF

The addresses are the same in every deployment and under every mount point (`/services/eaf2cldf`, `/doc2tex/eaf2cldf`, `/otcapp/eaf2cldf`, ...). The setting **`EXAMPLES_LAYOUT`** picks the pages: `langsci` (default: a form for each kind of file, the
layout of the other pages) or `otc`, the pages of the Open Text Collections site (its header, menu and footer, the stylesheet from that site). In the `otc` layout both addresses show **the same form**, as in the HTML the site supplied: `input_file` (`.eaf`;
`.flextext` or `.xml` are FLEx exports; **the converter is picked by the suffix of the file**, whichever address the form was sent to), the checkboxes `spanish` and `portuguese` (English is always allowed; they add `es` and `pt` to the languages
of the translations), and `tier-type-transcription`, `-translation`, `-gloss`, `-comment` (the linguistic type of the tier, `auto` or nothing: the known types, comma separated if there are several). Output is the numbered gb4e examples with the
primary text line. The job, the worker, the limits and the result are those of the other layout; the result page `/result/<job>` is in the layout of the job (`layout` in `meta.json`), also if the setting is changed later. It has the downloads (`examples.csv`,
`examples.tex`, `examples.pdf`, the project zip, **Open in Overleaf**), the table of the rows (`ID, Primary_Text, Analyzed_Word, Glosses, Translation, Comment, LGR Conformance`) and the CSV as text.

**Deployment of the second mount point**: `install.sh --otc-mount /otcapp --otc-site-url http://otc.example.org` (`install.md`) writes a second WSGI file and `langsci_otc.cfg` (it runs `langsci_web.cfg` and sets `EXAMPLES_LAYOUT = "otc"` and `OTC_SITE_URL`), serves
`/otcapp` from the same daemon process group in an application group of its own, puts the login around it too, and keeps both on updates. The pages of the `otc` layout load the stylesheet and the images of the site (`OTC_SITE_URL`, empty: the same host) and have a style block
and style attributes, so **their Content-Security-Policy differs** (`app.py`: `style-src 'self' 'unsafe-inline' SITE; img-src 'self' SITE; font-src 'self' SITE`; still no script); every other page keeps `default-src 'none'; style-src 'self'; img-src 'self'`.

- **Tabs stay in the cells.** CLDF separates the words of `Analyzed_Word` and `Glosses` by tabs and HTML shows a tab as one space, so the words would run together. The cells keep their tabs and the page makes them visible
  with the style `.cldf { white-space: pre-wrap; tab-size: 4 }` (in `templates/otc_base.html`); copying a cell gives the tabs back.
- **The chapter** (`chapters/filename.tex` of the project) is a paper of the LangSci edited volumes: `\documentclass[output=paper]{langscibook}`, title (the `title` of the form, escaped, else `Examples`), the examples, the bibliography
  command, `\end{document}` (`convertertools.paper`, which also makes the `chapter` text of doc2tex; it calls `\togglepaper` only `\ifdefined`, because the class of 2024/12 has none). `main.tex` takes it with `\includepaper`, which the class defines only
  with the option `collection`, so the project's `main.tex` is `\documentclass[output=book,collection]` (F73); `localcommands.tex` gets `\verntrans`, which the output type `lines` uses. `standalone` of the form
  does not apply to the project (the download `examples.tex` is as before).
- **Open in Overleaf** and the zip are made by the function of doc2tex, `convertertools.write_project_zip` (`Document.ziptex` calls it too). The link needs `PUBLIC_BASE_URL` (Overleaf fetches the zip from there) and `SKELETON_DIR` (the package's skeleton by
  default; the development server uses it as well). The result pages of both layouts have the button.
- **The PDF is compiled on the server**: `LATEX_COMMAND` (default `xelatex`, `""`: no PDF) runs **once** in `chapters/` of the copy of the skeleton (`TEXINPUTS=../:`, `-interaction=nonstopmode -halt-on-error -no-shell-escape`, a font cache in the job):
  the chapter has no cross references and no bibliography (it has no `\printbibliography`), so no second run and no biber. At most `LATEX_TIMEOUT` (60) seconds. A server without the command gives no PDF and no message; a failing run shows the end of its log on the result page (the other downloads stay). The task runs in the
  sandbox of the workers like the others. A working LaTeX installation on the server is assumed (the packages are listed in `docs/install.md`); **no LaTeX was available for development: the tests use a script that makes a dummy PDF, so the real compilation
  of the chapter with `langscibook` is untested.**
- `OTC_SITE_URL` (default empty, the same host) is put before the addresses of the site's stylesheet, images and menu when the application runs on another host.
- The supplied HTML had two mistakes that are corrected: an unclosed `<a>` (Home) and `</label>` written as `/label>`.

## Memory

Measured on the development machine (Python 3.13, Linux; peak resident memory of the worker process, `VmHWM`, plus, for `doc2tex`, the sum over the process tree including Java; 2026-11-06):

| Task and input | Peak |
|---|---|
| web process (Flask, after `create_app` and a few requests) | 35-40 MB each (`apache.conf.in`: 2 processes) |
| worker that does nothing (imports only) | 32 MB |
| `eaf2cldf`, languages `any`, 0.09 / 0.66 / 4.1 / 24.6 MB file | 39 / 44 / 71 / 250 MB |
| `eaf2cldf`, languages `en` (`langdetect` profiles: +60 MB and about 2.5 s start-up) | 100 / 105 / 129 / 250 MB |
| `flex2cldf`, 3.1 MB file | 72 MB (85 MB when the Overleaf project is made: the worker then also imports the converter module; same for `eaf2cldf` with `en`: +12 MB) |
| `sanity`, 0.13 MB tex | 35 MB |
| `txt2bib` | 49 MB |
| `doc2tex` (Java `w2l` included), 0.09 / 1.8 / 11 / 41.5 MB odt | 103 / 177 / 222 / 269 MB |
| `doc2tex` with the pandoc converter (LibreOffice, pandoc and the worker), corpus of 310 manuscripts, one at a time, 2026-11-17 | median about 0.25 GB, 99% of the samples below 0.85 GB, at most 0.92 GB above a baseline of 0.75 GB (the corpus run also converted each file with w2l); the largest odt of the corpus is 36 MB |

At most `MAX_JOBS` (2) workers run at the same time, so the web processes (about 80 MB), plus two of the heaviest workers (about 540 MB) is a worst case of roughly 0.7 GB above the system and Apache. The repository
clone for `/sanity/repo` and the Java heap of very large documents were not measured. The Java heap limit defaults to a quarter of the physical memory. There is no `RLIMIT_AS`: an `eaf2cldf` file takes about 10 times its size.

## Tests

`web/tests/test_doc2tex_pandoc.py`: the form, the options, the structure checks of docx and odt (limits, protected and damaged files), a real docx and a real odt converted with pandoc (key, notes, figures in the zip), a file that passes the checks
but cannot be read, the memory limit of LibreOffice, and the settings written for `--no-w2l`.
`web/tests/test_web.py` (about 120 tests): pages, headers, limits, odt validation, zip handling, job ids and cleanup, timeouts and killed process groups, busy server (and
waiting for a free slot), crashing worker, repository URL parsing, clone/fetch/reset and the sparse checkout against a local git repository, the repository cache, the event log and the report,
the deployment files (including the login), the examples services, the real conversion of an odt (needs `w2l`), the bubblewrap sandbox (needs `bwrap`). Apache itself was exercised by hand with a private
`httpd.conf` and the real `mod_wsgi` (see "Installation with Apache" above); that is not an automatic test.

## The converters of doc2tex

`doc2tex` has two converters. **`w2l`** (Writer2LaTeX, Java; the converter so far) reads an odt directly, and a docx or doc through LibreOffice. **`pandoc`** reads a docx directly and an odt after LibreOffice has made a docx of it;
it keeps the styles of the document and writes the LangSci markup (examples, captions, tables, notes) with a Lua filter (`langsci.conversion.pandoc`, `data/langsci.lua`). The form offers both when `DOC2TEX_CONVERTERS` lists both,
the field `converter` picks one (the default is `DOC2TEX_CONVERTER`, `pandoc`; the form shows radio buttons, pandoc first; Writer2LaTeX reads odt only, so a docx with `w2l` is refused: pandoc is the converter that is developed further, the future of w2l is uncertain), the optional field `key` is the author key of the labels and picture names
(lower case letters and digits; without it the key is derived from the document). How to prepare a document, and what each note and marker in the result means: [docs/doc2tex-manual.md](../../docs/doc2tex-manual.md); how the pandoc converter is built: [docs/doc2tex-pandoc-route.md](../../docs/doc2tex-pandoc-route.md).

The worker interface did not change (`request.json` -> `result.json`): the views check the upload and the options, `worker.doc2tex` calls `convert(..., converter=, key=)` and returns the texts, the **report** of the converter
(shown on the result page) and the converter used. What is new for the sandbox and the limits:

- **Memory.** Some documents make LibreOffice grow without end (one manuscript of the test corpus took 30 MB per second until the container was full). The pandoc converter therefore watches the resident memory of every LibreOffice
  it starts (all its processes) and kills it above `SOFFICE_MAX_MB` (default 1500), and gives pandoc a heap limit (`PANDOC_MAX_MB`, default 2000, as `GHCRTS=-M`); the worker gets both through its environment. A document over a limit
  gives the message "too large or too complicated", not a crash. `MAX_JOBS` jobs run at once: size the machine for `MAX_JOBS * (SOFFICE_MAX_MB + a few hundred MB)`.
- **Time.** The `doc2tex` timeout of the job (180 s: authors do not wait longer, and a file that needs more is converted by the support) also covers LibreOffice and pandoc, which have time limits of their own (180 s each); a timeout kills every process the converter started.
- **Files that cannot be read.** Damaged and password-protected files are not supported, by choice. The upload checks refuse what they can recognise (not a zip, a protected odt, a docx without a document part) with a message that says
  so; a file that passes the checks but cannot be read (pandoc or LibreOffice fails) gives "The file could not be read ... not supported". The details are in the `worker.log` of the job.
- **Sandbox.** pandoc and LibreOffice run inside the same bubblewrap sandbox as the other workers: they read the upload from the job directory, write to the job directory and to the job's private `/tmp`; LibreOffice gets a profile
  of its own in that `/tmp` for every conversion. Not tried inside `bwrap` on the development machine (user namespaces are not allowed there): the tests of the sandbox are skipped or fail there for every task, not only this one.
- **Java** is only needed for `w2l`. A server installed with `install.sh --no-w2l` has neither Java nor writer2latex, and its settings offer `pandoc` only.

**Measured on langsci.press** (Debian 13, 4 GB RAM, 2 cores, 8 GB swap file; 2026-11-18, through the live form): the three heaviest files of the test corpus with pandoc need 52 s (`Fooni`, a small odt with many objects), 38 s (`DISS`, 7.5 MB) and 28 s (`Wiemann`, 11 MB, which made LibreOffice use more than 900 MB), `DISS` with w2l 13 s. One job at a time the machine uses at most 2.5 GB (595 MB idle); two at once 3.3 GB and 47 MB of swap; a third request is refused with "busy" after 15 s (`SLOT_WAIT_SECONDS`). A file above the memory or time limits gets the message with the address of the support, who convert it on their own computer.

