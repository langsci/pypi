# Installing the LangSci web services

For a Debian 13 server (or another system with Python 3.11 or newer, see "Supported systems") with Apache. The script `web/deploy/install.sh` does everything below; this page says what it does and what remains by hand.
Background, security and settings: `webapp.md`; logs and reports: `logging.md`.

## One installer, two sources for `langsci`

`web/deploy/install.sh` configures the whole server: Apache (mod_wsgi, the virtual hosts, https), the Flask application, cron, logrotate, the user and directories, TeX Live and the other programs. Then it selects where the
**Python modules of the tools** (TeX, BibTeX, ELAN, FLEx, i.e. the package `langsci`) come from. The web application itself (`web/`, the project `langsci-web`) is never on PyPI: it comes with the script.

| `langsci` from | Option | When |
|---|---|---|
| **PyPI** | `--langsci-pypi` (the newest release; `--langsci-version 0.1.2` a fixed one) | the usual case, once the release is published ([docs/publishing.md](../../docs/publishing.md)) |
| **a path on the server** | `--langsci-path DIR` (the top directory of a checkout, the one with `pyproject.toml` and `src/langsci`) | before the first release, or to run unreleased code |

The choice is remembered (`/etc/langsci-web/install.env`); the script copies itself to `/opt/langsci-web/install.sh`, and a copy of the web application is kept in `/opt/langsci-web/web-src`, so later runs need no checkout:

```sh
sudo /opt/langsci-web/install.sh                      # again, with the same source (a new release from PyPI: --langsci-pypi pulls it)
sudo /opt/langsci-web/install.sh --langsci-pypi       # switch to PyPI (installs what PyPI has, even if a copy from a path with a higher number was there)
sudo web/deploy/install.sh --langsci-path /srv/lsp/new     # switch to a path; a newer web application: run the script of a newer checkout
```

The Apache configuration, the WSGI file, the cron and logrotate files come **inside `langsci-web`** (`langsci_web/deploy/*.in`, written by `python -m langsci_web.deploy`), so every version brings the matching files.
The installer refuses a `langsci` older than 0.1.0 (PyPI has the old 0.0.x package until the release is published) and says so.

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

1. A Debian 13 machine, root access, a DNS name for the service (`langsci.press`; it must already point at this machine if you want https from the installer: see "HTTPS"). Overleaf only fetches zips over `https`.
2. Get the repository: `git clone <repository> && cd langsci_refactor` (or only its `web/` directory, with `--langsci-pypi`).
3. Run (the options are all optional; `--help` lists them):

   ```sh
   sudo web/deploy/install.sh --langsci-path /srv/langsci_refactor/new --server-name langsci.press --tls     # before the release; later --langsci-pypi
   ```

   It does, in this order (and prints each step):

   | Step | What |
   |---|---|
   | system packages | `apache2 apache2-utils libapache2-mod-wsgi-py3 python3-venv git bubblewrap pandoc default-jre-headless writer2latex` (`pandoc` is the new document converter, with LibreOffice for odt; `writer2latex` provides `w2l`, the converter used so far, and needs Java: **`--no-w2l`** leaves both out, and the settings written by a first run then offer `pandoc` only) |
   | LaTeX (for the PDF of `/eaf2cldf` and `/flex2cldf`, and to compile the zip of a conversion) | without recommended packages: `texlive-xetex texlive-latex-extra texlive-fonts-recommended texlive-fonts-extra texlive-science texlive-pstricks texlive-publishers texlive-bibtex-extra texlive-lang-european texlive-plain-generic biber latexmk make ghostscript libreoffice-writer-nogui fonts-croscore fonts-dejavu-mono` (`soffice` for docx/doc). Fonts: `langscibook.cls` sets Libertinus Serif (in TeX Live), Arimo (`fonts-croscore`) and DejaVu Sans Mono (`fonts-dejavu-mono`) and nothing else; the language font options (`japanesefont`, `koreanfont`, ...) are never set, Libertine is not used, and the Langscitinus variant of Libertinus (`github.com/langsci/langscitinus`) is not installed (vanilla fonts). TeX Live of Debian 13 is 2024/2025: the packages `langsci-gb4e`, `langsci-lgr`, ... are part of it, the skeleton brings its own newer `langscibook.cls`, `langsci-optional.sty` and `langsci-affiliations.sty`. A real odt converted by the application, its zip compiled with `xelatex`, `biber`, `xelatex` gave 50 pages (2026-11-06). Without `xelatex` on the `PATH` (or `LATEX_COMMAND = ""`) there is simply no PDF |
   | user and directories | system user `langsciweb`; `/var/lib/langsci-web` (mode 0700, jobs, repository checkouts, event log); `/opt/langsci-web` (program); `/etc/langsci-web` (settings) |
   | virtual environment | `/opt/langsci-web/venv`, then `langsci[elan,flex,sanity]` from PyPI or the path (a clean copy: your checkout gets no `build/` directory), then `Flask` and the web application (`/opt/langsci-web/web-src`) |
   | files | `/opt/langsci-web/langsci_web.wsgi`, `/etc/apache2/conf-available/langsci-web.conf` (and with `--server-name` `langsci-web-site.conf`: the virtual hosts), `/etc/cron.d/langsci-web`, `/etc/logrotate.d/langsci-web`, **once** `/etc/langsci-web/langsci_web.cfg` |
   | Apache | `a2enmod wsgi headers`, `a2enconf langsci-web` (`langsci-web-site`), `apachectl configtest`, reload |
   | https (with `--tls`) | `certbot` from apt, the certificate, `a2enmod ssl rewrite`, the virtual host on 443, the renewal hook: see "HTTPS" |
   | check | starts the application as `langsciweb` and calls `/health`: proves the settings are readable and the data directory writable |

4. By hand: open `https://langsci.press/services/` (with a login, if you gave `--auth-user`) and convert an odt file; optionally the Overleaf token (below). Reports go to `info@langsci-press.org`
   (`--mail` to change; `logging.md`).

The services live at `/services` (so `https://langsci.press/services/`); `--mount` changes it. The same application also answers at `/doc2tex` (`--alias-mount`, the address of the old doc2tex: its links, forms and Overleaf zips keep working; `--no-alias-mount` removes it; it is ignored when it is the mount).
An installation that was made with `--mount /doc2tex` (its `install.env` remembers it) moves with one run of `--mount /services`; `/doc2tex` then stays as the alias.

With `--server-name` the installer also writes `/var/www/langsci-press/index.html` (`--www-dir` in `langsci_web.deploy`) and makes that directory the document root of the site: a page with two links, the books (`https://langsci-press.org/`) and the services (`/services/`).

### Overleaf checks (optional)

Put the git token of the press's Overleaf account into `/etc/langsci-web/overleaf.token` (`chown langsciweb`, `chmod 0400`) and set `OVERLEAF_TOKEN_FILE = "/etc/langsci-web/overleaf.token"` in
`/etc/langsci-web/langsci_web.cfg`. Without it the Overleaf check is simply not offered. The token is only used to **fetch** (`clone`, `fetch`: the application has no code that pushes), and it is handed to git
through `GIT_ASKPASS`; the sandbox gets the directory of that helper (`/var/lib/langsci-web/bin`, read-only) because it hides the rest of the data directory. Tried on 2026-11-06 with a real project
(first check 3.9 s, repeated check 3.7 s). The installer never touches the token or the setting; the token itself is not part of the repository or of any file in it.

### Login (optional)

```sh
sudo LANGSCI_AUTH_PASSWORD='the password' web/deploy/install.sh --auth-user langsci
```

writes the bcrypt hash into `/etc/apache2/langsci-web.htpasswd` (`root:www-data`, mode 0640) and puts HTTP basic authentication around the whole service (`<Location /services>`, the alias and the second mount point too); the file name is remembered in `install.env`, so
updates keep the login. `--no-auth` removes it. **Use TLS**: basic authentication sends the password in clear text. The only open address is that of the zip of a doc2tex result
(`/download/<22 random characters>.zip`): Overleaf fetches it from outside and cannot log in. `--auth-password` exists too, but a command line is visible to every user of the machine.

### The Open Text Collections pages (optional second mount point)

```sh
sudo web/deploy/install.sh --otc-mount /otcapp --otc-site-url http://otc.example.org
```

serves the application a second time at `/otcapp`, with the pages of the Open Text Collections site at `/otcapp/eaf2cldf` and `/otcapp/flex2cldf` (`EXAMPLES_LAYOUT = "otc"`): its own `/opt/langsci-web/langsci_otc.wsgi` and
`/etc/langsci-web/langsci_otc.cfg` (created once; it runs `langsci_web.cfg` first, so changes there apply to both), the same daemon process group (an application group of its own), the same data directory. The mount point and the site
URL are remembered for updates; `--no-otc` removes the mount. The pages take the stylesheet, the images and the menu links from `--otc-site-url` (scheme and host of the site, e.g. the production host; without it: the same host).
The site must deliver them to the browser: the host that was tried on 2026-11-06 answered 401 to an anonymous request for its stylesheet. A result opens at either mount, in the layout of its job. The login covers both mounts.

### Your settings

`/etc/langsci-web/langsci_web.cfg` is yours: it is created once and never overwritten. If a newer release changes the template, the new one is written next to it as `langsci_web.cfg.new`
for you to compare. All settings and their defaults: `langsci/web/config.py`. Changes take effect after `sudo systemctl reload apache2`.

## HTTPS (Let's Encrypt)

```sh
sudo web/deploy/install.sh --server-name langsci.press --tls --tls-dry-run     # 1. does Let's Encrypt reach the server? changes nothing, stores nothing
sudo web/deploy/install.sh --server-name langsci.press --tls                   # 2. certificate, https, redirect, renewal
sudo web/deploy/install.sh --hsts                                              # 3. later, when https has been checked: Strict-Transport-Security
```

**Before the first run:** the name `langsci.press` must point (DNS A/AAAA) at this server, and ports 80 and 443 must be open (firewall, the provider's network rules). Let's Encrypt validates over **port 80** (http-01), so port 80 must stay open
after the certificate exists: the renewals use it too. `--tls-email` (default: `--mail`) is the address Let's Encrypt writes to when a certificate is about to expire.

What the installer does with `--server-name NAME --tls` (in this order; every step prints):

1. `apt install certbot`, `/var/www/letsencrypt` (the token directory). `a2enmod ssl rewrite headers`.
2. Checks that NAME resolves; tells you if it resolves to an address that is not one of this machine's (fine behind NAT or a proxy that passes port 80 through, else the request fails), and **stops if Apache already has another virtual host for NAME**
   (`apachectl -S`): two would clash; put the `Alias /.well-known/acme-challenge/` of `langsci-web-site.conf` into that one instead.
3. Writes `conf-available/langsci-web-site.conf` with the virtual host on **port 80** (`ServerName NAME`; serves the certbot token files; no redirect yet), enables it, reloads Apache. The application itself (`langsci-web.conf`) applies to every
   virtual host, so `/services` (and the alias `/doc2tex`) answers on both ports. The same file gives the site its `DocumentRoot` with the `index.html`.
4. `certbot certonly --webroot -w /var/www/letsencrypt -d NAME` (non-interactive; certificate in `/etc/letsencrypt/live/NAME/`). With `--tls-dry-run` this step runs against Let's Encrypt's **test server** (`--dry-run`: no certificate is stored, no
   rate limit is used) and the installer stops there, having changed nothing else: the way to find out about DNS and firewall problems first.
5. Writes the final `langsci-web-site.conf`: port 80 redirects everything except the token files to `https://NAME` (301), port 443 has the certificate (`fullchain.pem`, `privkey.pem`), `PUBLIC_BASE_URL` in `langsci_web.cfg` is `https://NAME`
   (Overleaf fetches the zips from there). `configtest`, reload.
6. **Renewal:** the package `certbot` installs a systemd timer that runs `certbot renew` twice a day (certificates are renewed 30 days before they expire). The installer adds the hook
   `/etc/letsencrypt/renewal-hooks/deploy/langsci-web-reload` (`systemctl reload apache2`) and runs `certbot renew --dry-run` to prove that renewal works. Check later with `systemctl list-timers certbot` and `certbot certificates`.

`--hsts` adds `Strict-Transport-Security: max-age=31536000` on https (browsers then refuse plain http for a year): switch it on only when https and the renewal have been seen to work. `--no-tls` goes back to http only (the certificate and its renewal
stay; `certbot delete --cert-name NAME` removes them). The options are remembered, so a later run of `/opt/langsci-web/install.sh` keeps https.

**Trouble:** `Timeout during connect` / `Connection refused` in the certbot message: DNS points elsewhere or port 80 is closed. `unauthorized` / 404 for the token: another virtual host or a proxy answers for NAME before this one
(`apachectl -S`). Too many failed validations are limited by Let's Encrypt (5 per hour per name): that is what the dry run is for. The log is `/var/log/letsencrypt/letsencrypt.log`.

## Updates

```sh
sudo /opt/langsci-web/install.sh --langsci-pypi       # the newest langsci from PyPI (a fixed release: --langsci-version X)
cd langsci_refactor && git pull && sudo web/deploy/install.sh     # a newer web application (and, with --langsci-path, newer tools from the same checkout)
```

Installs `langsci` from the chosen source and the web application into the same virtual environment, rewrites the Apache/cron/logrotate files, reloads Apache and repeats the check. Your settings, data, token and certificate
are untouched. To go back to a release: `--langsci-version <the previous one>`; to a commit: check it out and run the script again.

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
3. **Install the new service** at the new address: `sudo web/deploy/install.sh --server-name langsci.press --tls` (see "HTTPS"). It lives at `/services`, and `/doc2tex` is its alias, so the old addresses
   (`/doc2tex/doc2bib`, `/githubsanity?githuburl=...`, `/overleafsanity?...`) redirect to the new pages. Copy the Overleaf token to `/etc/langsci-web/overleaf.token` (see above).
4. **To compare old and new before the switch**, put the new service on another machine (any Debian 13 container or VM), or install it on the upgraded server with `--mount /services-new` first and
   re-run the script with `--mount /services` when you are satisfied.

## Trial run without root

`--skip-system` skips apt, the user, ownership, Apache, certbot and the reload, and writes everything into the directories you name (with `--tls` it writes the https virtual host as if the certificate existed); `--no-sandbox` is needed when they are under `/tmp` (the sandbox
shows the workers an empty `/tmp`, so the virtual environment would vanish; the installer refuses that combination). This is how the script was tested here: the files it wrote were served by a
private Apache with the real `mod_wsgi`, an odt was converted and its zip downloaded; the virtual hosts of `--server-name --tls` were checked with `apache2 -t` and a private Apache (redirect, token path, certificate, HSTS). Where `python3 -m venv` has no pip (Debian without `python3-venv`), make `PREFIX/venv` first with `virtualenv`: the script then uses it.

```sh
web/deploy/install.sh --skip-system --no-sandbox --langsci-path new --prefix /tmp/t/opt --data-dir /tmp/t/data --conf-dir /tmp/t/etc --apache-dir /tmp/t/apache --cron-dir /tmp/t/cron --logrotate-dir /tmp/t/lr
```

## Where things are

| What | Where |
|---|---|
| program, virtual environment | `/opt/langsci-web/` (`venv/`, `web-src/` the copy of the web application, `langsci_web.wsgi`, `install.sh`) |
| settings, remembered install options | `/etc/langsci-web/` (`langsci_web.cfg`, `install.env`, `overleaf.token`) |
| jobs (24 h), repository checkouts (six months), event log, unconverted txt2bib lines | `/var/lib/langsci-web/` (`jobs/`, `repos/`, `logs/events.jsonl`, `logs/txt2bib-unconverted.jsonl`) |
| Apache configuration | `/etc/apache2/conf-available/langsci-web.conf` and `langsci-web-site.conf` (virtual hosts; written by the installer; do not edit, they are overwritten) |
| certificate | `/etc/letsencrypt/live/langsci.press/` (certbot), renewal hook `/etc/letsencrypt/renewal-hooks/deploy/langsci-web-reload` |
| login | `/etc/apache2/langsci-web.htpasswd` (bcrypt, `root:www-data` 0640; only with `--auth-user`) |
| the helper for the Overleaf token | `/var/lib/langsci-web/bin/askpass.sh` (contains no secret; made by the application) |
| nothing | `/var/www`: the application writes nothing below the document root |

**Disk space** (Debian 13 with everything the script installs: about 7 GB; TeX Live alone is 2.5 GB). The data directory is bounded: repository caches `REPO_CACHE_MAX_BYTES` (20 GB; a cache is about twice the size of the
tex, bib, png and jpg files it holds), plus at most `MAX_JOBS` copies of a repository (`MAX_REPO_BYTES`, 2 GB each) while they are checked, plus jobs for a day. Plan for 40 GB; the test server has 80 GB. `apt-get clean` frees
about 1.3 GB of downloaded packages.

## Removing it

`a2disconf langsci-web langsci-web-site; systemctl reload apache2; rm -r /opt/langsci-web /etc/langsci-web /etc/cron.d/langsci-web /etc/logrotate.d/langsci-web /etc/apache2/conf-available/langsci-web.conf /etc/apache2/conf-available/langsci-web-site.conf /etc/apache2/langsci-web.htpasswd`;
the data directory `/var/lib/langsci-web` and the user `langsciweb` stay until you delete them (TeX Live, Java and the other packages stay as well).
