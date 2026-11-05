# Installing the LangSci web services

For a Debian 13 server with Apache. The script `new/deploy/install.sh` does everything below; this page says what it does and what remains by hand.
Background, security and settings: `webapp.md`; logs and reports: `logging.md`.

## The two ways to get the `langsci` package

| | When | Command |
|---|---|---|
| **From this source tree** | the **first deployment**: the modules exactly as they are in the repository | `sudo new/deploy/install.sh` |
| **From PyPI** | **every later install and update**: the newest release of `langsci` | `sudo /opt/langsci-web/install.sh --from-pypi` (a fixed release: `--version 0.2.0`) |

Everything else (Apache configuration, WSGI file, cron, logrotate) comes **inside the package** (`langsci/web/deploy/*.in`, written by `python -m langsci.web.deploy`), so every release
brings the matching files, and an update needs no checkout. The script copies itself to `/opt/langsci-web/install.sh` and remembers your options in `/etc/langsci-web/install.env`.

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

## Publishing the package (before the first `--from-pypi`)

`langsci` on PyPI is currently the **old** package (latest 0.0.48, no web service). `install.sh --from-pypi` refuses to continue with it and says so. The refactored package is version `0.1.0`
(`new/pyproject.toml`; `requires-python >= 3.13`). To publish a release:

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
