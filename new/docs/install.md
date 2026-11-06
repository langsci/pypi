# Installing the LangSci web services

For a Debian 13 server (or another system with Python 3.11 or newer, see "Supported systems") with Apache. The script `new/deploy/install.sh` does everything below; this page says what it does and what remains by hand.
Background, security and settings: `webapp.md`; logs and reports: `logging.md`.

## The two ways to get the `langsci` package

| | When | Command |
|---|---|---|
| **From this source tree** | the **first deployment**: the modules exactly as they are in the repository | `sudo new/deploy/install.sh` |
| **From PyPI** | **every later install and update**: the newest release of `langsci` | `sudo /opt/langsci-web/install.sh --from-pypi` (a fixed release: `--version 0.2.0`) |

Everything else (Apache configuration, WSGI file, cron, logrotate) comes **inside the package** (`langsci/web/deploy/*.in`, written by `python -m langsci.web.deploy`), so every release
brings the matching files, and an update needs no checkout. The script copies itself to `/opt/langsci-web/install.sh` and remembers your options in `/etc/langsci-web/install.env`.

## Supported systems

`langsci` needs **Python 3.11 or newer** (tested on 3.11, 3.12 and 3.13), and the Python of `libapache2-mod-wsgi-py3` must be the same one as the virtual environment's (the script checks both and stops with a message).

| System | Python | Works? |
|---|---|---|
| Debian 13 (trixie) | 3.13 | yes: the system everything was tested on (all but the root-only steps of the script) |
| Debian 12 (bookworm) | 3.11 | expected to work (the package is tested on 3.11), not tried |
| Ubuntu 24.04 LTS | 3.12 | expected to work (the package is tested on 3.12), **not tried on Ubuntu itself**; the script only uses package names that exist in Debian and Ubuntu (`writer2latex` is in `universe`) |
| Ubuntu 22.04 LTS | 3.10 | **no**: the build-tool tests need `tomllib` (3.11); the application itself ran on 3.10 |
| Ubuntu 18.04 LTS (the old server) | 3.6 | **no**; see "Replacing the old server" |

On any other system, install a Python 3.11+ next to the system one and pass it with `--python`; mod_wsgi would then have to be built against it, which is why a distribution whose own Python is new enough is the practical choice.

## First deployment

1. A Debian 13 machine, root access, a DNS name for the service, and TLS (Overleaf only fetches zips over `https`; `certbot --apache` is the usual way).
2. Get the source tree: `git clone <repository> && cd langsci_refactor`.
3. Run (the options are all optional; `--help` lists them):

   ```sh
   sudo new/deploy/install.sh --public-url https://tools.langsci-press.org
   ```

   It does, in this order (and prints each step):

   | Step | What |
   |---|---|
   | system packages | `apache2 apache2-utils libapache2-mod-wsgi-py3 python3-venv git bubblewrap default-jre-headless writer2latex` (`writer2latex` provides `w2l`, the document converter) |
   | LaTeX (for the PDF of `/eaf2cldf` and `/flex2cldf`, and to compile the zip of a conversion) | without recommended packages: `texlive-xetex texlive-latex-extra texlive-fonts-recommended texlive-fonts-extra texlive-science texlive-pstricks texlive-publishers texlive-bibtex-extra texlive-lang-european texlive-plain-generic biber latexmk make ghostscript libreoffice-writer-nogui fonts-croscore fonts-dejavu-mono` (`soffice` for docx/doc). Fonts: `langscibook.cls` sets Libertinus Serif (in TeX Live), Arimo (`fonts-croscore`) and DejaVu Sans Mono (`fonts-dejavu-mono`) and nothing else; the language font options (`japanesefont`, `koreanfont`, ...) are never set, Libertine is not used, and the Langscitinus variant of Libertinus (`github.com/langsci/langscitinus`) is not installed (vanilla fonts). TeX Live of Debian 13 is 2024/2025: the packages `langsci-gb4e`, `langsci-lgr`, ... are part of it, the skeleton brings its own newer `langscibook.cls`, `langsci-optional.sty` and `langsci-affiliations.sty`. A real odt converted by the application, its zip compiled with `xelatex`, `biber`, `xelatex` gave 50 pages (2026-11-06). Without `xelatex` on the `PATH` (or `LATEX_COMMAND = ""`) there is simply no PDF |
   | user and directories | system user `langsciweb`; `/var/lib/langsci-web` (mode 0700, jobs, repository checkouts, event log); `/opt/langsci-web` (program); `/etc/langsci-web` (settings) |
   | virtual environment | `/opt/langsci-web/venv`, then `langsci[webapp]` from the source tree (a clean copy: your checkout gets no `build/` directory) |
   | files | `/opt/langsci-web/langsci_web.wsgi`, `/etc/apache2/conf-available/langsci-web.conf`, `/etc/cron.d/langsci-web`, `/etc/logrotate.d/langsci-web`, **once** `/etc/langsci-web/langsci_web.cfg` |
   | Apache | `a2enmod wsgi headers`, `a2enconf langsci-web`, `apachectl configtest`, reload |
   | check | starts the application as `langsciweb` and calls `/health`: proves the settings are readable and the data directory writable |

4. By hand: TLS; open `https://<host>/doc2tex/` (with a login, if you gave `--auth-user`) and convert an odt file; optionally the Overleaf token (below). Reports go to `info@langsci-press.org`
   (`--mail` to change; `logging.md`).

The service lives at `/doc2tex` (the old address, so old links keep working); `--mount` changes it.

### Overleaf checks (optional)

Put the git token of the press's Overleaf account into `/etc/langsci-web/overleaf.token` (`chown langsciweb`, `chmod 0400`) and set `OVERLEAF_TOKEN_FILE = "/etc/langsci-web/overleaf.token"` in
`/etc/langsci-web/langsci_web.cfg`. Without it the Overleaf check is simply not offered. The token is only used to **fetch** (`clone`, `fetch`: the application has no code that pushes), and it is handed to git
through `GIT_ASKPASS`; the sandbox gets the directory of that helper (`/var/lib/langsci-web/bin`, read-only) because it hides the rest of the data directory. Tried on 2026-11-06 with a real project
(first check 3.9 s, repeated check 3.7 s). The installer never touches the token or the setting; the token itself is not part of the repository or of any file in it.

### Login (optional)

```sh
sudo LANGSCI_AUTH_PASSWORD='the password' new/deploy/install.sh --auth-user langsci
```

writes the bcrypt hash into `/etc/apache2/langsci-web.htpasswd` (`root:www-data`, mode 0640) and puts HTTP basic authentication around the whole service (`<Location /doc2tex>`); the file name is remembered in `install.env`, so
updates keep the login. `--no-auth` removes it. **Use TLS**: basic authentication sends the password in clear text. The only open address is that of the zip of a doc2tex result
(`/download/<22 random characters>.zip`): Overleaf fetches it from outside and cannot log in. `--auth-password` exists too, but a command line is visible to every user of the machine.

### The Open Text Collections pages (optional second mount point)

```sh
sudo new/deploy/install.sh --otc-mount /otcapp --otc-site-url http://otc.example.org
```

serves the application a second time at `/otcapp`, with the pages of the Open Text Collections site at `/otcapp/eaf2cldf` and `/otcapp/flex2cldf` (`EXAMPLES_LAYOUT = "otc"`): its own `/opt/langsci-web/langsci_otc.wsgi` and
`/etc/langsci-web/langsci_otc.cfg` (created once; it runs `langsci_web.cfg` first, so changes there apply to both), the same daemon process group (an application group of its own), the same data directory. The mount point and the site
URL are remembered for updates; `--no-otc` removes the mount. The pages take the stylesheet, the images and the menu links from `--otc-site-url` (scheme and host of the site, e.g. the production host; without it: the same host).
The site must deliver them to the browser: the host that was tried on 2026-11-06 answered 401 to an anonymous request for its stylesheet. A result opens at either mount, in the layout of its job. The login covers both mounts.

### Your settings

`/etc/langsci-web/langsci_web.cfg` is yours: it is created once and never overwritten. If a newer release changes the template, the new one is written next to it as `langsci_web.cfg.new`
for you to compare. All settings and their defaults: `langsci/web/config.py`. Changes take effect after `sudo systemctl reload apache2`.

## Updates

```sh
sudo /opt/langsci-web/install.sh --from-pypi
```

Installs the newest `langsci[webapp]` into the same virtual environment, rewrites the Apache/cron/logrotate files from the new release, reloads Apache and repeats the check. Your settings, data and token
are untouched. If something is wrong with the new release, `--version <the previous one>` goes back.

## Replacing the old server (Ubuntu 18.04, `doc4tex.conf`)

The old service runs under the Apache of an Ubuntu 18.04.6 host with `libapache2-mod-wsgi-py3` 4.5.17 (built for Python 3.6), configured in `/etc/apache2/conf-enabled/doc4tex.conf`. One Apache
can load only one mod_wsgi, so the new service **cannot share that Apache**; and after the operating system is upgraded the old Pyramid application, written for Python 3.6, will most likely stop working
too. Plan it as a cutover, not as two services side by side:

1. **Back up** what the old service has: `/home/doc4tex` (including `overleaf.token`), `/usr/local/projects/doc4tex`, `/etc/apache2/conf-enabled/doc4tex.conf`, and the zips and tex files in
   `/var/www/wlport` and `/var/www/html/overleaf` (the new service does not need them; they were never cleaned up and can be deleted afterwards).
   **`zenodostats.py` is the only other valuable thing on that server**, and it is **not** part of this package: a script that a cron job runs once a day and that appends download numbers to a SQLite file
   (`downloads.db`; the path is in the script). Save the script, the **database** (its history cannot be recreated) and the cron entry (`crontab -l` of the user that runs it, and any file in `/etc/cron.d`).
   After the reinstall it needs only `apt install python3-requests python3-bs4` and runs on any Python 3. Note that it reads the HTML of langsci-press.org and zenodo.org and so depends on the pages
   looking as they did when it was written, which they currently do not (finding F59): check what it writes before trusting the numbers, and consider pausing the cron job until the pages are as expected.
2. **A current system**: either upgrade the server (the release upgrades go 18.04 -> 20.04 -> 22.04 -> 24.04 -> ..., one at a time) or, since nothing else runs on it, reinstall it with a release that
   satisfies "Supported systems" below. A fresh installation is the simpler of the two. Keep the Let's Encrypt certificates (`/etc/letsencrypt`) or request new ones: the new Apache file is a
   `conf-enabled` file, so it applies to the TLS virtual host as well.
3. **Install the new service** at the old address: `sudo new/deploy/install.sh --public-url https://www.langsci-press-gug.org`. It lives at `/doc2tex`, like the old one, and the old addresses
   (`/doc2tex/doc2bib`, `/githubsanity?githuburl=...`, `/overleafsanity?...`) redirect to the new pages. Copy the Overleaf token to `/etc/langsci-web/overleaf.token` (see above).
4. **To compare old and new before the switch**, put the new service on another machine (any Debian 13 container or VM), or install it on the upgraded server with `--mount /doc2tex-new` first and
   re-run the script with `--mount /doc2tex` when you are satisfied.

## Publishing the package (before the first `--from-pypi`)

`langsci` on PyPI is currently the **old** package (latest 0.0.48, no web service). `install.sh --from-pypi` refuses to continue with it and says so. The refactored package is version `0.1.0`
(`new/pyproject.toml`; `requires-python >= 3.11`). To publish a release:

```sh
cd new && python -m pip install build twine
python -m build                       # dist/langsci-0.1.0.tar.gz and a wheel; the templates, skeleton and data files are included (checked)
python -m twine upload dist/*         # needs your PyPI token
```

Raise `version` in `pyproject.toml` for every later release: pip takes the highest version, and the old 0.0.x releases stay below it. Before uploading, a trial in a scratch directory
(no root needed): `new/deploy/install.sh --skip-system --no-sandbox --prefix /tmp/t/opt --data-dir /tmp/t/data --conf-dir /tmp/t/etc --apache-dir /tmp/t/apache --cron-dir /tmp/t/cron --logrotate-dir /tmp/t/lr`.

## Trial run without root

`--skip-system` skips apt, the user, ownership, Apache and the reload, and writes everything into the directories you name; `--no-sandbox` is needed when they are under `/tmp` (the sandbox
shows the workers an empty `/tmp`, so the virtual environment would vanish; the installer refuses that combination). This is how the script was tested here: the files it wrote were served by a
private Apache with the real `mod_wsgi`, an odt was converted and its zip downloaded.

## Where things are

| What | Where |
|---|---|
| program, virtual environment | `/opt/langsci-web/` (`venv/`, `langsci_web.wsgi`, `install.sh`) |
| settings, remembered install options | `/etc/langsci-web/` (`langsci_web.cfg`, `install.env`, `overleaf.token`) |
| jobs (24 h), repository checkouts (six months), event log | `/var/lib/langsci-web/` (`jobs/`, `repos/`, `logs/events.jsonl`) |
| Apache configuration | `/etc/apache2/conf-available/langsci-web.conf` (written by the installer; do not edit, it is overwritten) |
| login | `/etc/apache2/langsci-web.htpasswd` (bcrypt, `root:www-data` 0640; only with `--auth-user`) |
| the helper for the Overleaf token | `/var/lib/langsci-web/bin/askpass.sh` (contains no secret; made by the application) |
| nothing | `/var/www`: the application writes nothing below the document root |

**Disk space** (Debian 13 with everything the script installs: about 7 GB; TeX Live alone is 2.5 GB). The data directory is bounded: repository caches `REPO_CACHE_MAX_BYTES` (20 GB; a cache is about twice the size of the
tex, bib, png and jpg files it holds), plus at most `MAX_JOBS` copies of a repository (`MAX_REPO_BYTES`, 2 GB each) while they are checked, plus jobs for a day. Plan for 40 GB; the test server has 80 GB. `apt-get clean` frees
about 1.3 GB of downloaded packages.

## Removing it

`a2disconf langsci-web && systemctl reload apache2; rm -r /opt/langsci-web /etc/langsci-web /etc/cron.d/langsci-web /etc/logrotate.d/langsci-web /etc/apache2/conf-available/langsci-web.conf /etc/apache2/langsci-web.htpasswd`;
the data directory `/var/lib/langsci-web` and the user `langsciweb` stay until you delete them (TeX Live, Java and the other packages stay as well).
