# langsci-web

The web services of Language Science Press for Apache + mod_wsgi, and the installer that puts them on a server: `doc2tex` (odt/docx to LaTeX, with an
Overleaf project), `txt2bib` and `normalizebib`, the guideline checks of LaTeX projects (GitHub and Overleaf repositories), and the ELAN/FLEx examples
(`/eaf2cldf`, `/flex2cldf`). Flask, no JavaScript, every request that does real work runs in a sandboxed worker process.

This project is the **web part only**. The tools it runs (TeX, BibTeX, ELAN, FLEx: the package `langsci`) are a separate project, the top directory of this repository, published on PyPI.
It is itself not published: the installer, `deploy/install.sh`, puts it on the server and selects where `langsci` comes from.

```sh
sudo web/deploy/install.sh --langsci-pypi                # langsci from PyPI (the usual)
sudo web/deploy/install.sh --langsci-path /srv/langsci/new   # or from a directory on the server (a checkout: the newest, unreleased code)
```

| Read | |
|---|---|
| [docs/install.md](docs/install.md) | the installer: what it configures, the source of `langsci`, updates, replacing the old server |
| [docs/webapp.md](docs/webapp.md) | what the services do, security, limits, settings |
| [docs/logging.md](docs/logging.md) | event log, reports, monitoring |

Directory layout: `src/langsci_web/` (application, worker, templates, the templates of the server files in `deploy/*.in`), `deploy/install.sh`, `docs/`, `tests/`.

## Tests

```sh
.venv/bin/pip install -e . -e "web/[test]"          # from the top directory of the repository
.venv/bin/python -m pytest web/tests -q      # offline; w2l, bwrap and git make a few more tests run
```
