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

- **Rebuild on 2026-11-24** (35 binaries, 580 MB in `dist/bin`, tar.gz 602 MB; 33 smoke-tested ok, `analyzepaperhive` and `getforthcoming` skipped as before). In the container without root two things were missing and are supplied from outside: PyInstaller needs `objdump` (unpack the Debian packages `binutils-x86-64-linux-gnu`, `libbinutils`, `binutils-common`, `libctf0`, `libctf-nobfd0`, `libsframe1`, `libgprofng0` with `dpkg -x` and put wrappers named `objdump` etc. first on `PATH`) and the shared `libpython3.13.so.1.0` (it is in `/home/agent/lo/root/usr/lib/x86_64-linux-gnu`; put that directory on `LD_LIBRARY_PATH`). Run it detached through the reaper with `--jobs 2` (2 GB container): `python3 test_input/reaper.py bash -c '... build_binaries.py --outdir dist/bin --jobs 2 && ... --smoke && ... --package dist/download'`.
- Targets are discovered, not listed: the installed commands (`doc2tex`, `normalizebib`, `extractgll`, `wikidatagraph`,
  `transitiveclosure`) and each plain script (name = file name without `.py`; duplicates are refused).
  `tests/test_packaging.py` checks discovery and that every binary has a one-line description.
- `--smoke` runs the Python original and the binary with `--help` in an empty directory and compares exit status and last
  line of output. Scripts without `argparse` fail the same way in both (that is the check). `analyzepaperhive` is skipped:
  its top-level code starts 334 network requests at once.
- `--package DIR` copies the binaries to `DIR`, writes `README.txt` (what each program does, what must be installed
  separately), `SHA256SUMS`, and `langsci-tools-<version>-linux-<arch>.tar.gz` with everything. Measured: 28 binaries,
  1.1 GB in `DIR`, 560 MB for the tar.gz.

## Sizes (measured, 2026-11-17: 35 binaries)

Before: 740 MB in `dist/bin`, 700 MB tar.gz. After the excludes below: **606 MB, 573 MB tar.gz** (all 35 smoke-tested, 33 ok and the 2 network scripts skipped as before).

| Binary | Before | After | What is in it |
|---|---|---|---|
| plain bib/tex tools, `doc2tex`, `normalizebib`, `integrate_entities`, `transitiveclosure` | 8.6-8.9 MB | same | Python (`libpython` 2.7 MB compressed, `libcrypto` 2.3 MB for `hashlib`, stdlib 1.5 MB) |
| tools with `requests`/`bs4`/`lxml` (`refubium`, `wikicite`, `getforthcoming`, `generate_proquest`, ...), `eaf2cldf`, `flex2cldf`, `validate_onix` | 16-18 MB | 16-17 MB | + `lxml` 4.7 MB, `libssl`, `langdetect` 1 MB |
| `generate_ku`, `generate_ebsco`, `generate_distributors`, `bodxml2` | 41 MB | **25 MB** | no numpy, no cryptography |
| `sanitylocal`, `sanitygit` | 33-34 MB | **16-17 MB** | Pillow (4 MB of codec libraries), no numpy |
| `proofreading_email` | 44.6 MB | **28 MB** | pypdf without `cryptography` |
| `wikidatagraph` | 22.9 MB | 16.6 MB | no pycurl (6 MB: the library of `wptools`, which the tool does not use through curl) |
| `downloadstats`, `proofreadingdensity` | 47-48 MB | 47 MB | numpy (13 MB with OpenBLAS), matplotlib (7.5 MB), Pillow, kiwisolver: needed |

**What was done** (`build_binaries.py`: `EXCLUDE`, `NEEDS_NUMPY`): PyInstaller follows optional imports. `numpy` came in through Pillow's `try: import numpy`, `cryptography` through pypdf (AES-encrypted PDFs), `pycurl` through wptools. They are
excluded; only the two tools that plot keep numpy. Consequence: `proofreading_email` cannot open an AES-encrypted PDF (it says so; the PDFs of the books are not encrypted). Measured and not worth it: `--strip` and `--optimize 2` (-3%), `-O` is not used because
of the asserts in the sources.

**Where there is still room** (measured on a trial build of all 35, not adopted because it changes the packaging):

| Idea | Effect | Cost |
|---|---|---|
| **One shared directory** (`onedir`, one `_internal/` for all 35 launchers; PyInstaller `COLLECT` with several `EXE`s) | the trial build, *before* the `cryptography`/`pycurl` excludes: 269 MB on disk, **167 MB tar.gz** instead of 700 MB; start 0.1-0.25 s instead of 0.3-1.1 s (no unpacking to `/tmp` at every start); after the excludes about 240 MB / 140 MB | not single files any more: the directory has to stay together (35 small launchers of 3 MB beside `_internal/`); the one-binary-per-function decision still holds (each tool is its own executable), the "copy one file anywhere" property does not |
| Two or three such directories by dependency class (stdlib only / lxml + requests / plots) | the plotting libraries (60 MB) only where they are used | three downloads instead of one |
| `lxml` out of the bs4 tools (4.7 MB each) | -27% for `getforthcoming`, `wikicite`, `refubium`, ... | bs4 then parses with `html.parser`, not `lxml`: the trees differ in broken HTML; not without a regression test on real pages |
| UPX (compress the binaries) | typically -35%, not installed here | slower start, antivirus false positives, not recommended |
| `ssl` out of the offline tools (`libssl` + `libcrypto`, 2.8 MB) | -30% for the 8 MB tools | `hashlib` and `random` import `_hashlib`; needs a test of every plain tool |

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
