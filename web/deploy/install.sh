#!/bin/bash
# Install or update the LangSci web services (Debian 13 / Apache + mod_wsgi). Manual: web/docs/install.md.
#
# One installer for the whole server: Apache, Flask application, cron, logrotate, user, directories, TeX tools. It then selects where the Python
# modules of the tools (TeX, BibTeX, ELAN, FLEx: the package `langsci`) come from:
#
#   sudo web/deploy/install.sh --langsci-pypi                      the package langsci from PyPI (the newest; --langsci-version X: a fixed release)
#   sudo web/deploy/install.sh --langsci-path DIR                  a directory on this server: the top directory of a checkout (unreleased code)
#   sudo /opt/langsci-web/install.sh [--langsci-pypi | --langsci-path DIR]    later, from the copy of this script: the choice is remembered
#
# The web application itself (the project web/, `langsci-web`) is never on PyPI: it comes with this script (the checkout it is in; a copy is kept in
# PREFIX/web-src, so that the copy of the script can run again without a checkout).
# Running it again is an update: the virtual environment, the Apache configuration, the cron and logrotate files are brought up to date;
# your settings file (CONF_DIR/langsci_web.cfg), the data directory, the Overleaf token and the login (--auth-user) are never touched.
# What it installs besides the web service: Apache with mod_wsgi, pandoc, Java and writer2latex (w2l; not with --no-w2l), TeX Live with xelatex and
# biber, soffice, and fonts-croscore and fonts-dejavu-mono (the fonts the LangSci class needs); see docs/install.md.
set -euo pipefail

PREFIX=/opt/langsci-web
DATA_DIR=/var/lib/langsci-web
CONF_DIR=/etc/langsci-web
APACHE_DIR=/etc/apache2
CRON_DIR=/etc/cron.d
LOGROTATE_DIR=/etc/logrotate.d
SERVICE_USER=langsciweb
MAIL=info@langsci-press.org
PUBLIC_URL=""
MOUNT=/services
ALIAS_MOUNT=/doc2tex  # remembered: a second path of the same application, the old address of doc2tex (empty: none)
PYTHON=python3
LANGSCI_SOURCE="" # remembered: pypi | path (the source of the package langsci)
LANGSCI_PATH=""   # remembered: with path, the directory with its pyproject.toml
LANGSCI_VERSION="" # remembered: with pypi, a fixed release (empty: the newest)
SKIP_SYSTEM=0
NO_SANDBOX=""
NO_W2L=""         # remembered: --no-w2l, pandoc is the only converter (no Java, no writer2latex)
AUTH_USER=""
AUTH_PASSWORD=${LANGSCI_AUTH_PASSWORD:-}   # better than --auth-password: a command line is visible to every user of the machine
AUTH_FILE=""    # remembered: the htpasswd file in use (empty: no login)
NO_AUTH=0
NO_MTA=""         # remembered: --no-mta
MAIL_TEST=0       # not remembered: send a test mail and stop
OTC_MOUNT=""      # remembered: the second mount point for the Open Text Collections pages (empty: none)
OTC_SITE_URL=""   # remembered: scheme and host of the Open Text Collections site
NO_OTC=0
SERVER_NAME=""    # remembered: the host name of the site, e.g. langsci.press (Apache virtual hosts are written for it)
TLS=0             # remembered: https with a Let's Encrypt certificate for SERVER_NAME
HSTS=0            # remembered: with TLS, the header Strict-Transport-Security
TLS_EMAIL=""      # remembered: the address Let's Encrypt writes to (default: --mail)
TLS_DRY_RUN=0     # not remembered: try the whole certificate request on Let's Encrypt's test server, change nothing

usage() {
    sed -n '2,/^set -euo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'
    cat <<'EOF'

Options (defaults in brackets):
  --langsci-pypi       install the package langsci (the tools: TeX, BibTeX, ELAN, FLEx) from PyPI [the default on a first run]
  --langsci-version X  with --langsci-pypi: this release instead of the newest
  --langsci-path DIR   install langsci from this directory on the server (the one with its pyproject.toml, i.e. the top directory of a checkout)
  --public-url URL     scheme and host as seen from outside, e.g. https://tools.langsci-press.org (Overleaf fetches zips from there) [taken from the request]
  --mail ADDRESS       who gets the cron reports [info@langsci-press.org]
  --mount PATH         where the services live in the web server, e.g. https://langsci.press/services/ [/services]
  --alias-mount PATH   the same application at a second path: the old address of doc2tex keeps working [/doc2tex]; ignored when it is the mount
  --no-alias-mount     no alias
  --prefix DIR         program directory: virtual environment, wsgi file [/opt/langsci-web]
  --data-dir DIR       jobs, repository checkouts, event log [/var/lib/langsci-web]
  --conf-dir DIR       settings file [/etc/langsci-web]
  --user NAME          system user that runs the service [langsciweb]
  --python PYTHON      interpreter for the virtual environment; must be the one mod_wsgi was built for (Debian 13: 3.13, Ubuntu 24.04: 3.12) [python3]
  --apache-dir, --cron-dir, --logrotate-dir   [/etc/apache2, /etc/cron.d, /etc/logrotate.d]
  --skip-system        no apt, user, ownership, a2enmod or reload (to try everything as a normal user in directories you choose)
  --no-sandbox         do not run the workers in the bubblewrap sandbox (the default is to use it; it needs --prefix outside /tmp)
  --no-w2l             pandoc is the only converter of doc2tex: no Java and no writer2latex are installed, and the settings of a first run say so [both converters]
  --auth-user NAME     HTTP basic authentication for the whole service, with this user [no login]; the password is in the environment variable
  --auth-password PW   LANGSCI_AUTH_PASSWORD or given here; kept only as a hash in APACHE_DIR/langsci-web.htpasswd, and the login stays on updates
  --no-auth            remove the login again
  --otc-mount PATH     a second mount point with the pages of the Open Text Collections site (layout "otc"), e.g. /otcapp [none]; kept on updates
  --otc-site-url URL   scheme and host of that site: its stylesheet and menu links, e.g. http://otc.example.org [the same host]
  --no-otc             remove the second mount point again
  --server-name NAME   the host name of the site, e.g. langsci.press: writes the Apache virtual hosts for it, and an index.html at / with links to the books (langsci-press.org) and to the services (https://NAME$MOUNT/)
  --tls                get a Let's Encrypt certificate for NAME (certbot, http-01 over port 80; NAME must already point at this server), serve https,
                       redirect http to it, renew automatically; also sets --public-url to https://NAME
  --tls-email ADDRESS  the address Let's Encrypt writes to about expiry [--mail]
  --tls-dry-run        with --tls: do the whole request on Let's Encrypt's test server (no certificate is stored, nothing is changed), to see that it works
  --hsts               with --tls: send Strict-Transport-Security (browsers then use https only, for a year: switch on when https works)
  --no-tls             back to http (the certificate and its renewal stay; certbot delete --cert-name NAME removes them)
  --no-mta             do not install exim4 (cron mails the reports through the sendmail that is there; without one they are lost) [exim4 is installed if there is no sendmail]
  --mail-test          send a test mail to --mail (the way cron does) and show the result; changes nothing else
EOF
}

die() { echo "install.sh: $*" >&2; exit 1; }
step() { echo; echo "==> $*"; }

# options remembered by an earlier run (see the end of the script); the options on the command line override them
PRE_CONF=$CONF_DIR
for ((i = 1; i < $#; i++)); do
    if [ "${!i}" = --conf-dir ]; then j=$((i + 1)); PRE_CONF=${!j}; fi
done
# shellcheck disable=SC1091
if [ -f "$PRE_CONF/install.env" ]; then . "$PRE_CONF/install.env"; fi

while [ $# -gt 0 ]; do
    case "$1" in
        --langsci-pypi) LANGSCI_SOURCE=pypi; LANGSCI_PATH=""; shift ;;
        --langsci-version) LANGSCI_VERSION=${2:?--langsci-version needs a value}; LANGSCI_SOURCE=pypi; LANGSCI_PATH=""; shift 2 ;;
        --langsci-path) LANGSCI_SOURCE=path; LANGSCI_PATH=${2:?--langsci-path needs a directory}; LANGSCI_VERSION=""; shift 2 ;;
        --public-url) PUBLIC_URL=${2?}; shift 2 ;;
        --mail) MAIL=${2:?}; shift 2 ;;
        --mount) MOUNT=${2:?}; shift 2 ;;
        --alias-mount) ALIAS_MOUNT=${2:?}; shift 2 ;;
        --no-alias-mount) ALIAS_MOUNT=""; shift ;;
        --prefix) PREFIX=${2:?}; shift 2 ;;
        --data-dir) DATA_DIR=${2:?}; shift 2 ;;
        --conf-dir) CONF_DIR=${2:?}; shift 2 ;;
        --user) SERVICE_USER=${2:?}; shift 2 ;;
        --python) PYTHON=${2:?}; shift 2 ;;
        --apache-dir) APACHE_DIR=${2:?}; shift 2 ;;
        --cron-dir) CRON_DIR=${2:?}; shift 2 ;;
        --logrotate-dir) LOGROTATE_DIR=${2:?}; shift 2 ;;
        --skip-system) SKIP_SYSTEM=1; shift ;;
        --no-sandbox) NO_SANDBOX=--no-sandbox; shift ;;
        --no-w2l) NO_W2L=--no-w2l; shift ;;
        --auth-user) AUTH_USER=${2:?}; shift 2 ;;
        --auth-password) AUTH_PASSWORD=${2:?}; shift 2 ;;
        --no-auth) NO_AUTH=1; shift ;;
        --otc-mount) OTC_MOUNT=${2:?}; shift 2 ;;
        --otc-site-url) OTC_SITE_URL=${2?}; shift 2 ;;
        --no-otc) NO_OTC=1; shift ;;
        --server-name) SERVER_NAME=${2:?--server-name needs a host name}; shift 2 ;;
        --tls) TLS=1; shift ;;
        --no-tls) TLS=0; HSTS=0; shift ;;
        --hsts) HSTS=1; shift ;;
        --tls-email) TLS_EMAIL=${2:?--tls-email needs an address}; shift 2 ;;
        --no-mta) NO_MTA=--no-mta; shift ;;
        --mail-test) MAIL_TEST=1; shift ;;
        --tls-dry-run) TLS_DRY_RUN=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; die "unknown option: $1" ;;
    esac
done
if [ "$MAIL_TEST" = 1 ]; then
    # the way cron sends the reports: through sendmail; -v shows the conversation with the receiving server (exim), so that a rejection is seen at once
    command -v sendmail >/dev/null || die "there is no sendmail on this machine: cron cannot mail the reports (install without --no-mta)"
    HOST=$(hostname -f)
    {
        printf 'From: LangSci web services <langsciweb@%s>\nTo: %s\nSubject: [langsci-web] test mail from %s\n\n' "${SERVER_NAME:-$HOST}" "$MAIL" "$HOST"
        echo "This is a test of the mails that the LangSci web services send (the daily problem report and the weekly summary, see web/docs/logging.md)."
        echo "Sent $(date -u +%FT%TZ) from $HOST with sendmail. If you read this, the reports arrive."
    } | sendmail -t -oi -odf -v
    echo "test mail handed over to $MAIL; the log of exim4 is /var/log/exim4/mainlog"
    exit 0
fi
if [ "$NO_OTC" = 1 ]; then OTC_MOUNT=""; OTC_SITE_URL=""; fi
if [ "$TLS" = 1 ] || [ "$HSTS" = 1 ]; then
    [ -n "$SERVER_NAME" ] || die "--tls and --hsts need --server-name (e.g. --server-name langsci.press)"
fi
[ "$HSTS" = 0 ] || [ "$TLS" = 1 ] || die "--hsts needs --tls"
[ "$TLS_DRY_RUN" = 0 ] || [ "$TLS" = 1 ] || die "--tls-dry-run needs --tls"
TLS_EMAIL=${TLS_EMAIL:-$MAIL}
if [ "$TLS" = 1 ] && [ -z "$PUBLIC_URL" ]; then PUBLIC_URL="https://$SERVER_NAME"; fi
if [ "$NO_AUTH" = 1 ]; then
    [ -z "$AUTH_USER" ] || die "--no-auth and --auth-user together"
    rm -f "$AUTH_FILE"; AUTH_FILE=""
elif [ -n "$AUTH_USER" ]; then
    [ -n "$AUTH_PASSWORD" ] || die "--auth-user needs a password: --auth-password or the environment variable LANGSCI_AUTH_PASSWORD"
    [[ "$AUTH_USER" =~ ^[A-Za-z0-9._-]+$ ]] || die "the user name may only contain letters, digits, . _ -"
    AUTH_FILE="$APACHE_DIR/langsci-web.htpasswd"
fi

# --- which langsci, which web application -----------------------------------------------------------------------------------
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
[ -n "$LANGSCI_SOURCE" ] || LANGSCI_SOURCE=pypi
if [ "$LANGSCI_SOURCE" = path ]; then
    [ -f "$LANGSCI_PATH/pyproject.toml" ] && grep -q '^name = "langsci"' "$LANGSCI_PATH/pyproject.toml" \
        || die "$LANGSCI_PATH is not the directory of the package langsci (the one with pyproject.toml, the top directory of the checkout)"
    LANGSCI_PATH=$(cd "$LANGSCI_PATH" && pwd)
fi
# the web application: the checkout this script is in (and then a copy in PREFIX/web-src), or that copy
if [ -f "$HERE/../pyproject.toml" ] && grep -q '^name = "langsci-web"' "$HERE/../pyproject.toml"; then
    WEB_SOURCE=$(cd "$HERE/.." && pwd)
elif [ -f "$PREFIX/web-src/pyproject.toml" ]; then
    WEB_SOURCE="$PREFIX/web-src"
else
    die "this script is not in a checkout of the web project (web/deploy/install.sh), and there is no earlier installation in $PREFIX/web-src"
fi
[ "$SKIP_SYSTEM" = 1 ] || [ "$(id -u)" = 0 ] || die "run as root (sudo), or use --skip-system for a trial in your own directories"

echo "LangSci web services: web application from $WEB_SOURCE; langsci from $([ "$LANGSCI_SOURCE" = path ] && echo "$LANGSCI_PATH" || echo "PyPI${LANGSCI_VERSION:+ ($LANGSCI_VERSION)}")"
echo "program $PREFIX, data $DATA_DIR, settings $CONF_DIR, mounted at $MOUNT${ALIAS_MOUNT:+ (alias $ALIAS_MOUNT)}"
if [ "$MOUNT" = /doc2tex ]; then echo "note: the services are still mounted at /doc2tex (an earlier run); new installations use /services: add --mount /services (the old address stays as the alias)"; fi

# --- the system ------------------------------------------------------------------------------------------------------------
"$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null \
    || die "$PYTHON is missing or older than Python 3.11, which langsci needs. Debian 12/13 and Ubuntu 24.04 work; Ubuntu 18.04 (3.6) and 22.04 (3.10) do not: see web/docs/install.md, \"Supported systems\"."
if [ -r /etc/os-release ]; then
    # shellcheck disable=SC1091
    echo "system: $(. /etc/os-release; echo "$PRETTY_NAME"), $("$PYTHON" --version)"
fi

# --- system packages, user, directories --------------------------------------------------------------------------------------
if [ "$SKIP_SYSTEM" = 0 ]; then
    step "system packages"
    apt-get install -y apache2 apache2-utils libapache2-mod-wsgi-py3 python3-venv git bubblewrap pandoc
    if [ -z "$NO_W2L" ]; then apt-get install -y default-jre-headless writer2latex; fi
    # LaTeX: xelatex for the LangSci skeleton (langscibook.cls and what it loads), biber/bibtex/makeindex, soffice for docx and doc;
    # without the recommended packages (TeX Live would bring documentation and a desktop). The class sets Libertinus Serif (TeX Live,
    # texlive-fonts-extra), Arimo (fonts-croscore) and DejaVu Sans Mono (fonts-dejavu-mono); no other font: the language fonts
    # (japanesefont, koreanfont, ...) are never set, and Libertine is not used.
    apt-get install -y --no-install-recommends texlive-xetex texlive-latex-extra texlive-fonts-recommended texlive-fonts-extra texlive-science \
        texlive-pstricks texlive-publishers texlive-bibtex-extra texlive-lang-european texlive-plain-generic biber latexmk make ghostscript \
        libreoffice-writer-nogui fonts-croscore fonts-dejavu-mono
    if [ -z "$NO_MTA" ] && ! command -v sendmail >/dev/null; then
        # The cron reports are mailed by cron through /usr/sbin/sendmail; a Debian server has none, and cron then discards the output. exim4 as an
        # "internet site" delivers straight to the MX of the recipient (port 25 outbound; no relay account needed). It is not open to the world: it
        # listens on 127.0.0.1 and ::1 only (dc_local_interfaces), takes mail from this machine only, and relays for nobody (dc_relay_nets and
        # dc_relay_domains are empty); docs/logging.md shows how to check that from outside.
        step "mail: exim4 (sends the reports; listens on localhost only)"
        MAILNAME=${SERVER_NAME:-$(hostname -f)}
        debconf-set-selections <<EOF
exim4-config exim4/dc_eximconfig_configtype select internet site; mail is sent and received directly using SMTP
exim4-config exim4/dc_local_interfaces string 127.0.0.1 ; ::1
exim4-config exim4/mailname string $MAILNAME
exim4-config exim4/dc_other_hostnames string
exim4-config exim4/dc_relay_nets string
exim4-config exim4/dc_relay_domains string
exim4-config exim4/dc_minimaldns boolean false
exim4-config exim4/dc_postmaster string $MAIL
exim4-config exim4/hide_mailname boolean false
exim4-config exim4/use_split_config boolean false
EOF
        DEBIAN_FRONTEND=noninteractive apt-get install -y exim4-daemon-light
    fi
    if [ "$TLS" = 1 ]; then
        step "certbot"
        apt-get install -y certbot
        install -d -m 0755 /var/www/letsencrypt
    fi
    step "user and directories"
    id -u "$SERVICE_USER" >/dev/null 2>&1 || useradd --system --home-dir "$DATA_DIR" --shell /usr/sbin/nologin "$SERVICE_USER"
    install -d -o "$SERVICE_USER" -g "$SERVICE_USER" -m 0700 "$DATA_DIR"
    install -d -m 0755 "$PREFIX"
    install -d -o root -g "$SERVICE_USER" -m 0750 "$CONF_DIR"
else
    mkdir -p "$DATA_DIR" "$PREFIX" "$CONF_DIR"
    if [ -z "$NO_W2L" ]; then command -v w2l >/dev/null || echo "note: w2l (Writer2LaTeX) is not installed: the converter w2l of doc2tex will not work until it is"; fi
    command -v pandoc >/dev/null || echo "note: pandoc is not installed: the converter pandoc of doc2tex will not work until it is"
fi

# --- virtual environment and the package -------------------------------------------------------------------------------------
step "virtual environment $PREFIX/venv"
[ -x "$PREFIX/venv/bin/python3" ] || "$PYTHON" -m venv "$PREFIX/venv"
PIP="$PREFIX/venv/bin/python3 -m pip"
$PIP install --quiet --upgrade pip

step "installing langsci ($LANGSCI_SOURCE)"
EXTRAS=elan,flex,sanity     # what the tools of the web services need besides the core: lxml, langdetect, Pillow
BUILD=$(mktemp -d)
trap 'rm -rf "$BUILD"' EXIT
if [ "$LANGSCI_SOURCE" = path ]; then
    # a clean copy of what the wheel is built from (the top directory of a checkout also has web/, eldpy/, history/ and tests): pip builds in place and would leave build/ and egg-info in your checkout
    tar -C "$LANGSCI_PATH" --exclude=build --exclude='*.egg-info' --exclude=__pycache__ --exclude=dist -cf - pyproject.toml README.md LICENSE src | tar -C "$BUILD" -xf -
    $PIP install --quiet --upgrade "$BUILD[$EXTRAS]"                       # the dependencies
    $PIP install --quiet --force-reinstall --no-deps "$BUILD"              # the modules as they are, whatever the version number says
else
    # --force-reinstall: what PyPI has, also if a copy from a path (with a higher number) is installed
    $PIP install --quiet --upgrade --force-reinstall "langsci[$EXTRAS]${LANGSCI_VERSION:+==$LANGSCI_VERSION}"
fi
"$PREFIX/venv/bin/python3" -c 'import langsci.conversion, langsci.elan, langsci.flex, langsci.latex.accents' 2>/dev/null \
    || die "the installed langsci ($($PIP show langsci | sed -n 's/^Version: //p')) is too old or not the package of the press: it needs 0.1.0 or later (PyPI has the old 0.0.x until the release is published: use --langsci-path)"
echo "installed: langsci $($PIP show langsci | sed -n 's/^Version: //p') in $("$PREFIX"/venv/bin/python3 -c 'import langsci, pathlib; print(pathlib.Path(langsci.__file__).parent)')"

step "installing the web application (langsci-web)"
# a copy in PREFIX/web-src: the next run of the copy of this script (no checkout) needs it; the web application is not on PyPI
if [ "$WEB_SOURCE" != "$PREFIX/web-src" ]; then
    rm -rf "$PREFIX/web-src.new"; mkdir -p "$PREFIX/web-src.new"
    tar -C "$WEB_SOURCE" --exclude=build --exclude='*.egg-info' --exclude=__pycache__ --exclude=dist --exclude=tests -cf - . | tar -C "$PREFIX/web-src.new" -xf -
    rm -rf "$PREFIX/web-src"; mv "$PREFIX/web-src.new" "$PREFIX/web-src"
fi
$PIP install --quiet --upgrade Flask                                        # its dependency besides langsci, which is installed above from the chosen source
$PIP install --quiet --force-reinstall --no-deps "$PREFIX/web-src"
"$PREFIX/venv/bin/python3" -c 'import langsci_web.deploy' || die "the web application did not install"
echo "installed: langsci-web $($PIP show langsci-web | sed -n 's/^Version: //p')"

# --- configuration files -----------------------------------------------------------------------------------------------------
step "configuration files"
if [ -n "$AUTH_USER" ]; then
    command -v htpasswd >/dev/null || die "htpasswd is missing (apt install apache2-utils)"
    ( umask 027; htpasswd -B -b -c "$AUTH_FILE" "$AUTH_USER" "$AUTH_PASSWORD" >/dev/null )
    if [ "$SKIP_SYSTEM" = 0 ]; then chown root:www-data "$AUTH_FILE"; fi
    chmod 0640 "$AUTH_FILE"
    echo "login: user $AUTH_USER, hash in $AUTH_FILE"
fi
run_deploy() {   # $@: --tls [--hsts] once the certificate exists
    "$PREFIX/venv/bin/python3" -m langsci_web.deploy --prefix "$PREFIX" --data-dir "$DATA_DIR" --conf-dir "$CONF_DIR" --apache-dir "$APACHE_DIR" \
        --cron-dir "$CRON_DIR" --logrotate-dir "$LOGROTATE_DIR" --user "$SERVICE_USER" --mail "$MAIL" --public-url "$PUBLIC_URL" --mount "$MOUNT" --alias-mount "$ALIAS_MOUNT" $NO_SANDBOX $NO_W2L \
        ${AUTH_FILE:+--auth-file "$AUTH_FILE"} ${OTC_MOUNT:+--otc-mount "$OTC_MOUNT" --otc-site-url "$OTC_SITE_URL"} \
        ${SERVER_NAME:+--server-name "$SERVER_NAME"} "$@"
}
# https is switched on in the files only when the certificate is there: first run, the site is served over http and certbot gets its token files
CERT_DIR=/etc/letsencrypt/live/${SERVER_NAME:-none}
tls_flags() { if [ "$HSTS" = 1 ]; then echo "--tls --hsts"; else echo "--tls"; fi; }
TLS_FLAGS=""
if [ "$TLS" = 1 ] && { [ -f "$CERT_DIR/fullchain.pem" ] || [ "$SKIP_SYSTEM" = 1 ]; } && [ "$TLS_DRY_RUN" = 0 ]; then
    TLS_FLAGS=$(tls_flags)
fi
run_deploy $TLS_FLAGS

if [ "$SKIP_SYSTEM" = 0 ]; then
    chgrp "$SERVICE_USER" "$CONF_DIR/langsci_web.cfg"
    if [ -n "$OTC_MOUNT" ]; then chgrp "$SERVICE_USER" "$CONF_DIR/langsci_otc.cfg"; fi
    chown -R "$SERVICE_USER:$SERVICE_USER" "$DATA_DIR"
    step "Apache"
    # mod_wsgi runs the application with the Python it was built for; the virtual environment must be made with the same one
    MODULE=/usr/lib/apache2/modules/mod_wsgi.so
    WSGI_PY=$(ldd "$MODULE" | sed -n 's/.*libpython\([0-9]*\.[0-9]*\).*/\1/p' | head -n 1)
    VENV_PY=$("$PREFIX/venv/bin/python3" -c 'import sys; print("%d.%d" % sys.version_info[:2])')
    [ "$WSGI_PY" = "$VENV_PY" ] || die "mod_wsgi ($MODULE) is built for Python ${WSGI_PY:-?}, but the virtual environment uses Python $VENV_PY. Use --python with the interpreter that matches (or remove $PREFIX/venv and run again)."
    a2enmod wsgi headers >/dev/null
    a2enconf langsci-web >/dev/null
    if [ -n "$SERVER_NAME" ]; then a2enconf langsci-web-site >/dev/null; fi
    if [ -n "$TLS_FLAGS" ]; then a2enmod ssl rewrite >/dev/null; fi
    if [ -n "$SERVER_NAME" ] && apachectl -S 2>/dev/null | grep -E "namevhost $SERVER_NAME " | grep -vq "langsci-web-site"; then
        die "Apache has another virtual host for $SERVER_NAME (see: apachectl -S). Two would clash: put the lines of $APACHE_DIR/conf-available/langsci-web-site.conf into that one and run without --server-name, or disable the other."
    fi
    apachectl configtest
    systemctl reload apache2

    # --- https: the certificate, then the virtual host on 443 ---------------------------------------------------------------
    if [ "$TLS" = 1 ]; then
        step "https: Let's Encrypt certificate for $SERVER_NAME"
        getent hosts "$SERVER_NAME" >/dev/null || die "$SERVER_NAME does not resolve (DNS): Let's Encrypt must reach this server by that name over port 80. Point the name at this server first."
        if ! hostname -I | tr ' ' '\n' | grep -qxF "$(getent ahostsv4 "$SERVER_NAME" | awk 'NR==1{print $1}')"; then
            echo "note: $SERVER_NAME resolves to $(getent ahostsv4 "$SERVER_NAME" | awk 'NR==1{print $1}'), which is none of this machine's addresses ($(hostname -I)): fine behind NAT or a proxy that passes port 80 to this server, else the request fails"
        fi
        CERTBOT="certbot certonly --webroot -w /var/www/letsencrypt -d $SERVER_NAME -m $TLS_EMAIL --agree-tos --non-interactive --no-eff-email"
        if [ "$TLS_DRY_RUN" = 1 ]; then
            $CERTBOT --dry-run
            echo "dry run ok: Let's Encrypt can validate $SERVER_NAME. Nothing was stored or changed; run again without --tls-dry-run."
            exit 0
        fi
        [ -f "$CERT_DIR/fullchain.pem" ] || $CERTBOT
        if [ -z "$TLS_FLAGS" ]; then
            TLS_FLAGS=$(tls_flags)
            run_deploy $TLS_FLAGS
            a2enmod ssl rewrite >/dev/null
            apachectl configtest
            systemctl reload apache2
        fi
        # renewal: the systemd timer of the package certbot runs `certbot renew` twice a day; Apache must reload to use the new certificate
        install -d /etc/letsencrypt/renewal-hooks/deploy
        printf '#!/bin/sh\nsystemctl reload apache2\n' > /etc/letsencrypt/renewal-hooks/deploy/langsci-web-reload
        chmod 0755 /etc/letsencrypt/renewal-hooks/deploy/langsci-web-reload
        certbot renew --dry-run >/dev/null 2>&1 && echo "renewal: ok (certbot renew --dry-run)" || echo "warning: certbot renew --dry-run failed: run it by hand and read the message"
    fi
fi

# --- remember, and does it start ---------------------------------------------------------------------------------------------
# The options of this run are kept in CONF_DIR/install.env (read by the next run; options given then override them), and the script
# itself is copied to PREFIX/install.sh, so that a later run needs no checkout: PREFIX/install.sh [--langsci-pypi | --langsci-path DIR]
{
    echo "# options of the last run of install.sh; edit or delete freely"
    for name in PREFIX DATA_DIR CONF_DIR APACHE_DIR CRON_DIR LOGROTATE_DIR SERVICE_USER MAIL NO_MTA PUBLIC_URL MOUNT ALIAS_MOUNT PYTHON NO_SANDBOX NO_W2L AUTH_FILE OTC_MOUNT OTC_SITE_URL LANGSCI_SOURCE LANGSCI_PATH LANGSCI_VERSION SERVER_NAME TLS HSTS TLS_EMAIL; do
        printf '%s=%q\n' "$name" "${!name}"
    done
} > "$CONF_DIR/install.env"
[ "$(readlink -f "$0")" = "$(readlink -f "$PREFIX/install.sh")" ] || install -m 0755 "$0" "$PREFIX/install.sh"

step "check"
SMOKE="from langsci_web import create_app; app = create_app(config_file='$CONF_DIR/langsci_web.cfg'); r = app.test_client().get('/health'); assert r.status_code == 200, r.status_code; print('application starts, /health: ok')"
if [ "$SKIP_SYSTEM" = 0 ]; then
    runuser -u "$SERVICE_USER" -- "$PREFIX/venv/bin/python3" -c "$SMOKE"   # as the service user: proves it can read the settings and write the data directory
else
    "$PREFIX/venv/bin/python3" -c "$SMOKE"
fi

if [ "$TLS" = 1 ]; then
    TLS_TODO="https: ${PUBLIC_URL}${MOUNT}/ (the certificate renews by itself; check: certbot renew --dry-run)$([ "$HSTS" = 1 ] || echo "; HSTS is off: add --hsts when https works")"
else
    TLS_TODO="https is not set up: add --server-name NAME --tls (Overleaf fetches the zip over https; basic authentication sends the password in clear text without it)"
fi

cat <<EOF

Done. Still to do by hand (web/docs/install.md):
  - $TLS_TODO
  - optional: the Overleaf token in $CONF_DIR/overleaf.token (mode 0400, owner $SERVICE_USER) and OVERLEAF_TOKEN_FILE in the settings
  - open $MOUNT/ in a browser${ALIAS_MOUNT:+ (also $ALIAS_MOUNT/)}${AUTH_FILE:+ (it asks for a login: the users are in $AUTH_FILE)} and try an odt file${OTC_MOUNT:+; the Open Text Collections pages are at $OTC_MOUNT/ (settings: $CONF_DIR/langsci_otc.cfg)}
Update later:  $PREFIX/install.sh --langsci-pypi        (or --langsci-path DIR; a newer web application: run web/deploy/install.sh of a newer checkout)
EOF
