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
   | system packages | `apache2 libapache2-mod-wsgi-py3 python3-venv git bubblewrap default-jre-headless writer2latex` (`writer2latex` provides `w2l`, the document converter) |
   | LaTeX (for the PDF of `/eaf2cldf` and `/flex2cldf`) | a working installation with `xelatex` and the packages of `langscibook.cls` (no biber: the PDF has no bibliography), for example Debian `texlive-xetex texlive-latex-extra texlive-fonts-recommended`. The list is a guess: no LaTeX was available for development, so the chapter was never compiled with `langscibook`. Without `xelatex` on the `PATH` (or `LATEX_COMMAND = ""`) there is simply no PDF |
   | user and directories | system user `langsciweb`; `/var/lib/langsci-web` (mode 0700, jobs, repository checkouts, event log); `/opt/langsci-web` (program); `/etc/langsci-web` (settings) |
   | virtual environment | `/opt/langsci-web/venv`, then `langsci[webapp]` from the source tree (a clean copy: your checkout gets no `build/` directory) |
   | files | `/opt/langsci-web/langsci_web.wsgi`, `/etc/apache2/conf-available/langsci-web.conf`, `/etc/cron.d/langsci-web`, `/etc/logrotate.d/langsci-web`, **once** `/etc/langsci-web/langsci_web.cfg` |
   | Apache | `a2enmod wsgi headers`, `a2enconf langsci-web`, `apachectl configtest`, reload |
   | check | starts the application as `langsciweb` and calls `/health`: proves the settings are readable and the data directory writable |

4. By hand: TLS; open `https://<host>/doc2tex/` and convert an odt file; optionally the Overleaf token (below). Reports go to `info@langsci-press.org`
   (`--mail` to change; `logging.md`).

The service lives at `/doc2tex` (the old address, so old links keep working); `--mount` changes it.

### Overleaf checks (optional)

Put the git token of the press's Overleaf account into `/etc/langsci-web/overleaf.token` (`chown langsciweb`, `chmod 0400`) and set `OVERLEAF_TOKEN_FILE = "/etc/langsci-web/overleaf.token"` in
`/etc/langsci-web/langsci_web.cfg`. Without it the Overleaf check is simply not offered.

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
| nothing | `/var/www`: the application writes nothing below the document root |

## Removing it

`a2disconf langsci-web && systemctl reload apache2; rm -r /opt/langsci-web /etc/langsci-web /etc/cron.d/langsci-web /etc/logrotate.d/langsci-web /etc/apache2/conf-available/langsci-web.conf`;
the data directory `/var/lib/langsci-web` and the user `langsciweb` stay until you delete them.
