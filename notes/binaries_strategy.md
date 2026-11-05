# Strategy: Linux binaries for the commands and scripts

Status: strategy plus a spike (2026-11-05). Nothing is added to the repository build yet. Linux (x86-64) is
sufficient (maintainer).

## What was tried

PyInstaller 6, `--onefile`, Python 3.13.5, in a clean venv with `langsci` (from `new/`), `requests`, `beautifulsoup4`.

| Binary | Built from | Size | Result |
|---|---|---|---|
| `normalizebib` | the installed console script | 8.2 MB | `--help` works |
| `doc2tex` | the installed console script | 8.4 MB | converted `tests/characterization/data/real/test.odt` (w2l found on `PATH`) |
| `refubium` | `new/scripts/omptools/refubium.py` | 12.8 MB | starts and runs; fails with `could not retrieve citeinfo` because langsci-press.org currently renders incorrectly (not a packaging problem) |

Build time 5 to 10 s each. Commands:

```sh
python -m venv /tmp/pyi && /tmp/pyi/bin/pip install pyinstaller new/ requests beautifulsoup4
/tmp/pyi/bin/pyinstaller --onefile --name normalizebib /tmp/pyi/bin/normalizebib      # installed commands
/tmp/pyi/bin/pyinstaller --onefile --name refubium new/scripts/omptools/refubium.py   # plain scripts
```

PyInstaller found `langsci.*` and `requests` by import analysis; no hidden imports and no data files were needed.

## Recommendation

1. **Two levels, do not mix them up.**
   - *Installed commands* (`doc2tex`, `normalizebib`): the normal route is `pipx install` / `uv tool install` of the
     `langsci` wheel (console scripts, Python 3.13 required on the machine). This is the route for people who can
     install Python packages.
   - *Single-file binaries* (PyInstaller): for machines without a suitable Python (the server that runs `ziptex`,
     proofreaders, the press office). One binary per command or script.
2. **PyInstaller `--onefile`** is the tool: it worked first time, needs no change in the code, and the binary
   starts a normal CPython, so behaviour is identical to the installed package. Nuitka would give faster
   code but needs a C compiler and a long build for no gain here (the work is I/O and regex); `zipapp`/`shiv`
   still need a matching Python on the target.
3. **Build on the oldest Linux the binaries must run on** (glibc is forward compatible only). Build in a
   container of that distribution (for example Debian oldstable or a manylinux image with Python 3.13), not on the
   development machine. Check with `objdump -T BINARY | grep -o 'GLIBC_[0-9.]*' | sort -uV | tail -1`.
4. **Scope of the first release**: the commands and the scripts that do not need large dependencies.

| Group | Binaries | Extra at build time | Note |
|---|---|---|---|
| core | `doc2tex`, `normalizebib` | none | `doc2tex` still needs `w2l` (Java) and, for docx/doc, `soffice` on the target: **cannot be bundled**. The behaviour of the binary when they are missing was not tested. |
| bib/tex scripts | `deduplicate_bib`, `dezoterorize`, `autoindex`, `fixindex`, `sanitylocal` | `sanity` (Pillow) for `sanitylocal` | `sanitygit` needs `git` and the network: ship only if wanted. |
| press scripts | `omptools/*`, `exports/generate_catalog`, `exports/ku_csv`, `zenodotools/registerzenodo`, `paperhivetools/analyzepaperhive` | `web` | about 13 MB each. |
| heavy | `proofreadingtools/proofreadingdensity` (numpy, matplotlib), `proofreading_email` (pypdf), `exports/generate_ebsco` (xlrd, xlsxwriter), `bodtools/bodxml2` (PyPDF2<3) | the script's extra | matplotlib/numpy make the binary large (expect 50 MB or more; not measured); prefer the pipx route. |
| imtvault | `python -m langsci.imtvault.wikidatagraph`, `transitiveclosure` | `wikidata` | only if people without Python run them; otherwise pipx. |
| later | ONIX generators, `degruyter`/INEL imports | | low priority (maintainer). |

## Things that bite

- **One shared binary is better than twenty.** The press scripts are tiny; each `--onefile` binary carries its own
  interpreter (8 to 13 MB). Option: one multi-call entry point `langsci-press SCRIPT ARGS` (a `runpy` dispatcher
  over the files in `scripts/`), built once. This is the cheapest way to ship all press scripts; it needs the
  scripts to be included as data (`--add-data`). Decide with the maintainer before building.
- **Plain scripts run top-level code.** They are not importable, so a dispatcher must use `runpy.run_path`.
  Turning them into `main()` functions is a separate cleanup (not requested).
- **Working directory is the interface.** All tools read and write the current directory (`g2.json`,
  `entitiestitles.json`, `closure.csv`, `zenodo.token`, `main.pdf`, ...). Binaries keep that behaviour; do not
  bundle data that the user edits. Data that never changes (`bibnouns`, `misextractions`, `wikidata_ids`) is
  imported code and is inside the binary automatically.
- **Secrets**: `registerzenodo` reads `zenodo.token` from the current directory. Never bake tokens in.
- **Startup**: `--onefile` unpacks to a temp directory at every start (measured: 0.24 s for `normalizebib --help`).
  For a server that starts `doc2tex` per upload consider `--onedir`.
- **Reproducibility**: pin `pyinstaller` and the extras in the build container; record `pip freeze` next to
  the artifacts; run the smoke tests below against the built binary, not against the venv.

## Smoke tests per binary (to be automated when the build is added)

- `normalizebib` / `doc2tex`: run the characterization inputs in `new/tests/characterization/data` and compare
  with the golden files (the tests already run the commands as subprocesses; point `PATH` at the binary).
- Press scripts: `--help` where it exists, otherwise run with a bad book ID and expect the same message as the
  Python script (`could not retrieve citeinfo` today).

## Open questions for the maintainer

1. Which machines have no Python 3.13 (this decides how many binaries are needed at all)?
2. One multi-call binary for the press scripts, or one per script?
3. Is `doc2tex` on the server run per upload (`--onedir`) or by hand (`--onefile`)?
