# Publishing `langsci` and `eldpy` on PyPI

With **hatch** (`hatchling` is the build backend of both projects). Nothing in this repository uploads anything: the upload is the maintainer's step, with the maintainer's token.

| Package | Directory | Version | What |
|---|---|---|---|
| `langsci` | the top directory | 0.1.0 | the tools of the press (TeX, BibTeX, ELAN, FLEx, catalog, exports, statistics); `requires-python >= 3.11` |
| `eldpy` | `eldpy/` | 0.1.0 | a thin distribution: depends on `langsci[elan,flex]>=0.1.0,<0.2` and exports `ElanFile`, `read_examples`, `to_csv`, `to_tex`, ... under the old name (the archive download and reports of 0.0.x are not included: its README says so) |

**Not published: the web services** (`web/`, the project `langsci-web`). They are installed by `web/deploy/install.sh`, which takes `langsci` from PyPI or from a path on the server (`web/docs/install.md`).
`build_release.py` stops if anything of them (`langsci_web`, Flask) is in a wheel or an sdist of these two.

Both are MIT-licensed (`LICENSE`, `eldpy/LICENSE`, `license = "MIT"` in the two `pyproject.toml` files); `langsci.latex.accents` replaced the only third-party file that had no license (finding F38).

## Build and check

```sh
.venv/bin/pip install -e ".[release]"                   # hatch
.venv/bin/python packaging/build_release.py             # hatch build of the top directory and eldpy/, checks, trial install of both wheels in a clean venv
```

`hatch build` writes `dist/release/langsci/` and `dist/release/eldpy/` (an sdist and a wheel each; the binaries in the rest of `dist/` stay). The script checks that name, version, license and README are in every file, that no web service is, that every data file below `src/langsci/` (CSV,
skeleton, ...) is in the wheel and no `.env`, token or test data, and then installs both wheels into an empty virtual environment, loads the commands and runs a small ELAN file through `eldpy` to CSV and LaTeX.
(`twine check`, which also renders the README, is not run: you use hatch.)

## Upload

`langsci` first (`eldpy` depends on it):

```sh
export HATCH_INDEX_USER=__token__ HATCH_INDEX_AUTH=pypi-...   # a project-scoped API token; never write it into the repository
hatch publish dist/release/langsci
hatch publish dist/release/eldpy
```

A trial first: `hatch publish -r test` (the index test.pypi.org, its own account and token; `pip install --index-url https://test.pypi.org/simple --extra-index-url https://pypi.org/simple langsci eldpy`).
PyPI never accepts the same version twice: raise `version` in the `pyproject.toml` for every release, and the range of `eldpy`'s dependency when `langsci` gets a new minor version (`tests/test_packaging.py` fails if
the version of `langsci` is outside that range). pip takes the highest version, so the old 0.0.x releases of both names stay below.

After the first release of `langsci`, the web installer can use it: `sudo web/deploy/install.sh --langsci-pypi`. Until then PyPI has the old 0.0.x package, and the installer refuses it with a message (use `--langsci-path`).
