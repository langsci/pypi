# The old web application (`old/oldapp.zip`): inventory, canonical files, security review

Reviewed 2026-11-05 from `old/oldapp.zip` (unpacked to /tmp, `old/` untouched). The replacement is `langsci.web`
(`new/src/langsci/web`, deployment templates in `new/src/langsci/web/deploy`, installer `new/deploy/install.sh`, documentation in `new/docs/webapp.md` and `install.md`).

## 1. What is in the zip

Three Pyramid projects below `projects/`, with the symlinks of the live server turned into copies:

| Tree | What it is | Verdict |
|---|---|---|
| `doc4tex/doc4tex/` (+ `doc4tex/setup.py`, `production.ini`, `pyramid.wsgi`) | The newest app (files up to 2026-01-16). `pyramid.wsgi` loads `/usr/local/projects/doc4tex/production.ini`, which is `egg:doc4tex`; `routes.py` has all routes, `views/views.py` (524 lines) all views, `templates/*.pt` the pages. The CLDF routes are commented out in `routes.py`. | **canonical** |
| `doc4tex/doc2tex/` | Byte-identical copy of `doc4tex/doc4tex/` (a symlink in the live tree). | stale (duplicate) |
| `doc4tex/doc4tex/views/templates/`, `views/views.py` vs `templates/` | The `views/` directory also contains a copy of `templates/` (symlink). `views/default.py`/`notfound.py` are cookiecutter leftovers; they do register the `home` view and the 404 page, so they are part of the app. | templates: use `doc4tex/doc4tex/templates/`; `views/templates/` stale |
| `doc4tex/doc4tex/{__init__.py.bak,__init__.py.cp,templates/.eaf2cldf.pt.swp,views/.git}` | editor and backup debris | stale |
| `doc2tex/doc2tex/` (+ `production.ini`, `pyramid.wsgi`, `helloworld.py`, `myproject.log`, `dist/doc2tex-0.0.tar.gz`) | The first version: one 404-line `views.py`, the routes in `__init__.py`; contains the CLDF code (`conversionresult`, `otc`) that doc4tex lost. | stale, but see assets |
| `doc2tex/assets/skeletonbase/` | **The LangSci LaTeX skeleton** (48 files, 4 MB: `langscibook.cls`, `.sty` files, `unified.bst`, fonts, `Makefile`, sample figure). `Document.ziptex` copies it into every zip that is offered to Overleaf. `assets/pics` are images. | **canonical asset**. Now `new/src/langsci/web/skeleton/` (432 KB: the 10 font files removed on the user's instruction, `modfonts` dropped from `main.tex`, the fonts' README removed); `SKELETON_DIR` can point elsewhere. See finding F55. |
| `doc3tex/` | An unfinished Pyramid cookiecutter scaffold (mako templates, a 6-line view) around a copy of the doc2tex views. | stale |
| `doc2tex/doc2tex/static/theme.min.css`, `pyramid*.png`, bootstrap 3.3.7 and jQuery from CDNs in every template | Heavy front end for pages that are forms and textareas. | dropped |

## 2. Entry points (from `routes.py`, `mytemplate.pt` and the views)

| URL (old) | Method | What | New |
|---|---|---|---|
| `/` | GET | home: all forms | `/` |
| `/result` | POST `docfile` | odt -> `langsci.conversion.convertertools.convert`, `ziptex`; shows 4 texts (book, chapter, preamble, raw) and an Overleaf link to the zip in a public web directory | `POST /doc2tex`, result at `/result/<job>` |
| `/doc2bib` | GET/POST `bibinput` | one reference per line -> `Record(line).bibstring` | `/txt2bib` (old URL redirects) |
| `/normalizebib` | GET/POST `bibinput` | `normalize(text, split_preamble=False)` | `/normalizebib` |
| `/sanitycheck` | POST `texbibzip` | one tex or bib file, renamed `local-<name>`, `SanityDir.check()` | `POST /sanity` |
| `/githubsanity?githuburl=` | **GET** | `git clone`/`pull` of `github.com/langsci/<id>`, `SanityDir` | `/sanity/github` (form, POST); old URL redirects to the form |
| `/overleafsanity?overleafurl=` | **GET** | clone with a token from `/home/doc4tex/overleaf.token` | `/sanity/overleaf` (form, POST) |
| `/conversionresult` (doc2tex tree only; commented out in doc4tex) | POST `input_file`, `spanish`, 4 tier fields | ELAN `eaf` / FLEx `flextext` -> CLDF csv -> tex -> pdf (xelatex) | placeholders `/eaf2cldf`, `/flex2cldf` (501) |

What the CLDF code of the old tree needed and does not have in the zip: `ElanFile`, `get_tex_content`, `get_matrix_content_from_csv`
(missing imports: they lived in another project), the external command `cldflex corpus FILE` (writes `examples.csv`), `xelatex`,
and hard-coded paths in `/home/otc/`. Output columns: `ID,Primary_Text,Analyzed_Word,Glosses,Translation,Comment,LGR`. Form fields:
`spanish` (checkbox), `tier-type-{transcription,translation,gloss,comment}` (text, default `auto`).

## 3. Security review of the old upload and the rest

Findings, most serious first. "New" says what `langsci.web` does about it.

1. **Everything runs inside the web process, unbounded.** `convert()` starts `w2l` (Java) and `soffice` without timeout, resource
   limits or isolation; the sanity checker and the bibliography regexes run on untrusted input in the WSGI thread (ReDoS and memory
   exhaustion take the whole site down). New: each task runs in a **worker subprocess** (own process group) with a wall-clock timeout, CPU
   and file-size limits, an optional sandbox prefix (`bwrap`, `systemd-run`, ...), and a **cap on concurrent jobs** (file locks, 503 when busy).
2. **No size limit** on uploads or textareas; the temp copy is written in a loop until the client stops. New: `MAX_CONTENT_LENGTH`,
   limits per text field, Apache `LimitRequestBody` in the example configuration.
3. **File type is decided by the file name only** (last `.`-suffix after filtering the name). An odt is a zip: zip bombs, thousands
   of entries and XML with external entities go straight to w2l. New: the odt is checked before the worker starts (zip structure,
   `mimetype` entry, entry count, total uncompressed size, ratio, no absolute or `..` entry names); sandbox prefix recommended
   (no network, read-only file system) because XXE in w2l's parser cannot be ruled out from here.
4. **Uploads are never removed**: one directory per request under `/home/doc4tex/<uuid>` and a zip in the public `wlport` directory for
   ever. Disk fills up; unpublished manuscripts stay on the server. New: job directories with a time to live, opportunistic and cron cleanup.
5. **Manuscripts in a public web directory.** The Overleaf link needs a URL that Overleaf can fetch, so the zip sits in `/var/www/wlport`
   with a random uuid name: fine only as long as directory listing is off. New: zips are served by the app at `/download/<128-bit token>.zip`
   (`Cache-Control: no-store`), nothing is written below the document root; the Overleaf link stays.
6. **Overleaf token handling**: the token is put into the clone URL (`https://git:TOKEN@git.overleaf.com/...`), which is printed to stdout
   (-> Apache error log), visible in the process list, and stored in `.git/config` of the clone. New: `GIT_ASKPASS` helper that reads the
   token file; the token never appears in an argument, a log or a clone.
7. **`os.chdir()` in `cloneorpull`** in a threaded server (races between requests), `git pull` into persistent clones (state shared between
   users), `GET` requests that clone repositories (crawlers, link prefetching and cross-site requests can trigger work). New: no `chdir`;
   repository checks are **POST** forms (the old GET URLs redirect to the prefilled form). The user wants repeated checks of the same project
   (`old/further_instructions`), so the checkout is **kept** per repository (`DATA_DIR/repos/<kind>-<id>`, shallow, `fetch` + `reset --hard` + `clean`,
   lock per repository, deleted after `REPO_TTL_SECONDS`); the checker only ever sees a copy without `.git` and symlinks; in the sandbox only that repository's cache is writable.
8. **Repository URLs**: `"langsci" in url` / `"overleaf" in url` decide the host by substring and `m.group(1)` crashes with a 500 when the
   regex does not match; the clone target is built from the match, which is safe, but an arbitrary clone of an arbitrary GitHub ID is possible
   and hooks/submodule settings of the cloned repository are not considered. New: strict parsing (GitHub: organisation `langsci` only,
   ID `[0-9]{2,}a?`; Overleaf: 24 hex digits), `git -c core.hooksPath=/dev/null`, `GIT_ALLOW_PROTOCOL=https`, no submodules, depth 1, size cap, timeout.
9. **Information leaks and error handling**: tracebacks and Python exception text reach the browser (`GitHubError` handler returns the
   exception, other handlers `Response` with file type text); `print()` of paths and URLs into the server log. New: error pages with
   fixed messages and a request id, details only in the log.
10. **No CSRF concern for state**, there are no sessions, but also **no authentication, no rate limit**. Anyone can start expensive jobs.
    New: concurrency cap, size caps and lifetimes. Authentication and per-client rate limiting were considered and **dropped** on the LangSci office's decision
    (open service by design, no history of abuse); Apache can add either later (`mod_qos`, fail2ban, `AuthType Basic`) without changes to the application.
11. **Front end**: Bootstrap and jQuery from CDNs with `onclick` handlers in the sanity result (inline JS, XSS surface via IDs), the logo is
    hot-linked over plain http (mixed content). New: no JavaScript at all, one ~3 KB stylesheet, templates are auto-escaped,
    `Content-Security-Policy: default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'`.
12. **`locale.getpreferredencoding` is monkey-patched** to UTF-8 in the views. New: the worker is started with `PYTHONUTF8=1` and `LC_ALL=C.UTF-8`.

Not solved by design (needs a decision by the operator): a sandbox for `w2l`/`soffice` (example `bwrap` command in the docs), `docx`/`doc`
uploads (they need `soffice` and a larger attack surface; the old app accepted only `odt` too, now `UPLOAD_SUFFIXES` could be extended), authentication.
