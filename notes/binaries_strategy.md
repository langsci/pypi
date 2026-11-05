# Linux binaries: one standalone executable per command and script

Decision (maintainer, 2026-11-05): **one binary per function** (no multi-call binary), Linux x86-64 only, size does not
matter, the files are offered for download.

## Tooling

`new/packaging/build_binaries.py` (PyInstaller 6, `--onefile`, `--collect-data langsci` so that `books.csv` etc. are inside):

```sh
.venv/bin/pip install -e "new/[all,build]"                          # all script dependencies + pyinstaller
.venv/bin/python new/packaging/build_binaries.py --list             # 28 targets: [project.scripts] + every new/scripts/**/*.py
.venv/bin/python new/packaging/build_binaries.py --outdir dist/bin  # build all (4 in parallel; about 2 minutes)
.venv/bin/python new/packaging/build_binaries.py --outdir dist/bin --smoke      # python original vs binary, `--help`
.venv/bin/python new/packaging/build_binaries.py --outdir dist/bin --package dist/download
```

- Targets are discovered, not listed: the installed commands (`doc2tex`, `normalizebib`, `extractgll`, `wikidatagraph`,
  `transitiveclosure`) and each plain script (name = file name without `.py`; duplicates are refused).
  `tests/test_packaging.py` checks discovery and that every binary has a one-line description.
- `--smoke` runs the Python original and the binary with `--help` in an empty directory and compares exit status and last
  line of output. Scripts without `argparse` fail the same way in both (that is the check). `analyzepaperhive` is skipped:
  its top-level code starts 334 network requests at once.
- `--package DIR` copies the binaries to `DIR`, writes `README.txt` (what each program does, what must be installed
  separately), `SHA256SUMS`, and `langsci-tools-<version>-linux-<arch>.tar.gz` with everything. Measured: 28 binaries,
  1.1 GB in `DIR`, 560 MB for the tar.gz.

## Sizes (measured)

| Binary | Size |
|---|---|
| plain bib/tex tools, `doc2tex`, `normalizebib`, `integrate_entities`, `transitiveclosure` | 8 MB |
| tools with `requests`/`bs4` (`refubium`, `wikicite`, `generate_proquest`, ...) | 18 MB |
| `generate_ku`, `generate_ebsco`, `bodxml2` (openpyxl, yaml, PyPDF2) | 41 MB |
| `sanitylocal`, `sanitygit` (Pillow, GitPython) | 33 MB |
| `proofreading_email` (pypdf), `proofreadingdensity` (numpy, matplotlib) | 44 / 51 MB |

## Limits

- **Build on the oldest Linux the binaries must run on** (glibc is forward compatible only). The README of the package
  names the build system. The current build is on Debian 13; for older targets build in a container of that distribution.
- **Not bundled**: `w2l` (Java) and `soffice` for `doc2tex`, `git` for `sanitygit`. The behaviour of `doc2tex` without
  them was not tested.
- **Working directory is the interface.** The tools read and write the current directory (`zenodo.token`, `main.pdf`, `closure.csv`, ...).
  Data that does not change (`books.csv`, `bibnouns`, `misextractions`) is inside the binary.
- **Secrets are never baked in**: `registerzenodo` reads `zenodo.token` from the current directory.
- **Startup** of a `--onefile` binary unpacks to a temp directory (measured 0.24 s for `normalizebib --help`); `--onedir`
  would avoid this if a server starts `doc2tex` per upload.
- The press scripts depend on langsci-press.org, whose HTML is unstable (F48): a binary of `refubium` starts and fails
  exactly like the script does.
- Not signed. Checksums only.
