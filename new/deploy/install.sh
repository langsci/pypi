#!/bin/bash
# Install or update the LangSci web services (Debian 13 / Apache + mod_wsgi). Manual: new/docs/install.md.
#
#   sudo new/deploy/install.sh                      first deployment from this checkout: the langsci modules as they are
#   sudo ./install.sh --from-pypi                   later installs and updates: the newest `langsci` from PyPI
#   sudo ./install.sh --from-pypi --version 0.2.0   a fixed release
#
# Running it again is an update: the virtual environment, the Apache configuration, the cron and logrotate files are brought up to date;
# your settings file (CONF_DIR/langsci_web.cfg), the data directory, the Overleaf token and the login (--auth-user) are never touched.
# What it installs besides the web service: Apache with mod_wsgi, Java and writer2latex (w2l), TeX Live with xelatex and biber, soffice, and
# fonts-croscore and fonts-dejavu-mono (the fonts the LangSci class needs); see docs/install.md.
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
MOUNT=/doc2tex
PYTHON=python3
SOURCE=""        # path | pypi
SOURCE_PATH=""
VERSION=""
SKIP_SYSTEM=0
NO_SANDBOX=""
AUTH_USER=""
AUTH_PASSWORD=${LANGSCI_AUTH_PASSWORD:-}   # better than --auth-password: a command line is visible to every user of the machine
AUTH_FILE=""    # remembered: the htpasswd file in use (empty: no login)
NO_AUTH=0
OTC_MOUNT=""      # remembered: the second mount point for the Open Text Collections pages (empty: none)
OTC_SITE_URL=""   # remembered: scheme and host of the Open Text Collections site
NO_OTC=0

usage() {
    sed -n '2,/^set -euo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'
    cat <<'EOF'

Options (defaults in brackets):
  --from-path DIR      install langsci from this source tree (the directory with pyproject.toml) [this checkout, if the script is in one]
  --from-pypi          install the newest langsci from PyPI [if the script is not in a checkout]
  --version X          with --from-pypi: this release instead of the newest
  --public-url URL     scheme and host as seen from outside, e.g. https://tools.langsci-press.org (Overleaf fetches zips from there) [taken from the request]
  --mail ADDRESS       who gets the cron reports [info@langsci-press.org]
  --mount PATH         where the service lives in the web server [/doc2tex]
  --prefix DIR         program directory: virtual environment, wsgi file [/opt/langsci-web]
  --data-dir DIR       jobs, repository checkouts, event log [/var/lib/langsci-web]
  --conf-dir DIR       settings file [/etc/langsci-web]
  --user NAME          system user that runs the service [langsciweb]
  --python PYTHON      interpreter for the virtual environment; must be the one mod_wsgi was built for (Debian 13: 3.13, Ubuntu 24.04: 3.12) [python3]
  --apache-dir, --cron-dir, --logrotate-dir   [/etc/apache2, /etc/cron.d, /etc/logrotate.d]
  --skip-system        no apt, user, ownership, a2enmod or reload (to try everything as a normal user in directories you choose)
  --no-sandbox         do not run the workers in the bubblewrap sandbox (the default is to use it; it needs --prefix outside /tmp)
  --auth-user NAME     HTTP basic authentication for the whole service, with this user [no login]; the password is in the environment variable
  --auth-password PW   LANGSCI_AUTH_PASSWORD or given here; kept only as a hash in APACHE_DIR/langsci-web.htpasswd, and the login stays on updates
  --no-auth            remove the login again
  --otc-mount PATH     a second mount point with the pages of the Open Text Collections site (layout "otc"), e.g. /otcapp [none]; kept on updates
  --otc-site-url URL   scheme and host of that site: its stylesheet and menu links, e.g. http://otc.example.org [the same host]
  --no-otc             remove the second mount point again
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
        --from-path) SOURCE=path; SOURCE_PATH=${2:?--from-path needs a directory}; shift 2 ;;
        --from-pypi) SOURCE=pypi; shift ;;
        --version) VERSION=${2:?--version needs a value}; shift 2 ;;
        --public-url) PUBLIC_URL=${2?}; shift 2 ;;
        --mail) MAIL=${2:?}; shift 2 ;;
        --mount) MOUNT=${2:?}; shift 2 ;;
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
        --auth-user) AUTH_USER=${2:?}; shift 2 ;;
        --auth-password) AUTH_PASSWORD=${2:?}; shift 2 ;;
        --no-auth) NO_AUTH=1; shift ;;
        --otc-mount) OTC_MOUNT=${2:?}; shift 2 ;;
        --otc-site-url) OTC_SITE_URL=${2?}; shift 2 ;;
        --no-otc) NO_OTC=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; die "unknown option: $1" ;;
    esac
done
if [ "$NO_OTC" = 1 ]; then OTC_MOUNT=""; OTC_SITE_URL=""; fi
if [ "$NO_AUTH" = 1 ]; then
    [ -z "$AUTH_USER" ] || die "--no-auth and --auth-user together"
    rm -f "$AUTH_FILE"; AUTH_FILE=""
elif [ -n "$AUTH_USER" ]; then
    [ -n "$AUTH_PASSWORD" ] || die "--auth-user needs a password: --auth-password or the environment variable LANGSCI_AUTH_PASSWORD"
    [[ "$AUTH_USER" =~ ^[A-Za-z0-9._-]+$ ]] || die "the user name may only contain letters, digits, . _ -"
    AUTH_FILE="$APACHE_DIR/langsci-web.htpasswd"
fi

# --- which langsci -----------------------------------------------------------------------------------------------------------
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
if [ -z "$SOURCE" ]; then
    if [ -f "$HERE/../pyproject.toml" ] && grep -q '^name = "langsci"' "$HERE/../pyproject.toml"; then
        SOURCE=path; SOURCE_PATH="$HERE/.."
    else
        SOURCE=pypi
    fi
fi
if [ "$SOURCE" = path ]; then
    [ -f "$SOURCE_PATH/pyproject.toml" ] || die "$SOURCE_PATH has no pyproject.toml"
    SOURCE_PATH=$(cd "$SOURCE_PATH" && pwd)
    [ -z "$VERSION" ] || die "--version only goes with --from-pypi"
fi
[ "$SKIP_SYSTEM" = 1 ] || [ "$(id -u)" = 0 ] || die "run as root (sudo), or use --skip-system for a trial in your own directories"

echo "LangSci web services: langsci from $([ "$SOURCE" = path ] && echo "the source tree $SOURCE_PATH" || echo "PyPI${VERSION:+ ($VERSION)}")"
echo "program $PREFIX, data $DATA_DIR, settings $CONF_DIR, mounted at $MOUNT"

# --- the system ------------------------------------------------------------------------------------------------------------
"$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null \
    || die "$PYTHON is missing or older than Python 3.11, which langsci needs. Debian 12/13 and Ubuntu 24.04 work; Ubuntu 18.04 (3.6) and 22.04 (3.10) do not: see new/docs/install.md, \"Supported systems\"."
if [ -r /etc/os-release ]; then
    # shellcheck disable=SC1091
    echo "system: $(. /etc/os-release; echo "$PRETTY_NAME"), $("$PYTHON" --version)"
fi

# --- system packages, user, directories --------------------------------------------------------------------------------------
if [ "$SKIP_SYSTEM" = 0 ]; then
    step "system packages"
    apt-get install -y apache2 apache2-utils libapache2-mod-wsgi-py3 python3-venv git bubblewrap default-jre-headless writer2latex
    # LaTeX: xelatex for the LangSci skeleton (langscibook.cls and what it loads), biber/bibtex/makeindex, soffice for docx and doc;
    # without the recommended packages (TeX Live would bring documentation and a desktop). The class sets Libertinus Serif (TeX Live,
    # texlive-fonts-extra), Arimo (fonts-croscore) and DejaVu Sans Mono (fonts-dejavu-mono); no other font: the language fonts
    # (japanesefont, koreanfont, ...) are never set, and Libertine is not used.
    apt-get install -y --no-install-recommends texlive-xetex texlive-latex-extra texlive-fonts-recommended texlive-fonts-extra texlive-science \
        texlive-pstricks texlive-publishers texlive-bibtex-extra texlive-lang-european texlive-plain-generic biber latexmk make ghostscript \
        libreoffice-writer-nogui fonts-croscore fonts-dejavu-mono
    step "user and directories"
    id -u "$SERVICE_USER" >/dev/null 2>&1 || useradd --system --home-dir "$DATA_DIR" --shell /usr/sbin/nologin "$SERVICE_USER"
    install -d -o "$SERVICE_USER" -g "$SERVICE_USER" -m 0700 "$DATA_DIR"
    install -d -m 0755 "$PREFIX"
    install -d -o root -g "$SERVICE_USER" -m 0750 "$CONF_DIR"
else
    mkdir -p "$DATA_DIR" "$PREFIX" "$CONF_DIR"
    command -v w2l >/dev/null || echo "note: w2l (Writer2LaTeX) is not installed: doc2tex will not work until it is"
fi

# --- virtual environment and the package -------------------------------------------------------------------------------------
step "virtual environment $PREFIX/venv"
[ -x "$PREFIX/venv/bin/python3" ] || "$PYTHON" -m venv "$PREFIX/venv"
PIP="$PREFIX/venv/bin/python3 -m pip"
$PIP install --quiet --upgrade pip

step "installing langsci[webapp]"
if [ "$SOURCE" = path ]; then
    # a clean copy: pip builds in place and would leave build/ and egg-info in your checkout
    BUILD=$(mktemp -d)
    trap 'rm -rf "$BUILD"' EXIT
    tar -C "$SOURCE_PATH" --exclude=build --exclude='*.egg-info' --exclude=__pycache__ --exclude=dist -cf - . | tar -C "$BUILD" -xf -
    $PIP install --quiet --upgrade "$BUILD[webapp]"                      # the dependencies
    $PIP install --quiet --force-reinstall --no-deps "$BUILD"            # the modules as they are, whatever the version number says
else
    $PIP install --quiet --upgrade "langsci[webapp]${VERSION:+==$VERSION}"
fi
"$PREFIX/venv/bin/python3" -c 'import langsci.web.deploy' 2>/dev/null \
    || die "the installed langsci ($($PIP show langsci | sed -n 's/^Version: //p')) has no web service. PyPI needs a release of the refactored package (0.1.0 or later) first: see new/docs/install.md, \"Publishing\"."
echo "installed: langsci $($PIP show langsci | sed -n 's/^Version: //p') in $("$PREFIX"/venv/bin/python3 -c 'import langsci.web, pathlib; print(pathlib.Path(langsci.web.__file__).parent)')"

# --- configuration files -----------------------------------------------------------------------------------------------------
step "configuration files"
if [ -n "$AUTH_USER" ]; then
    command -v htpasswd >/dev/null || die "htpasswd is missing (apt install apache2-utils)"
    ( umask 027; htpasswd -B -b -c "$AUTH_FILE" "$AUTH_USER" "$AUTH_PASSWORD" >/dev/null )
    if [ "$SKIP_SYSTEM" = 0 ]; then chown root:www-data "$AUTH_FILE"; fi
    chmod 0640 "$AUTH_FILE"
    echo "login: user $AUTH_USER, hash in $AUTH_FILE"
fi
"$PREFIX/venv/bin/python3" -m langsci.web.deploy --prefix "$PREFIX" --data-dir "$DATA_DIR" --conf-dir "$CONF_DIR" --apache-dir "$APACHE_DIR" \
    --cron-dir "$CRON_DIR" --logrotate-dir "$LOGROTATE_DIR" --user "$SERVICE_USER" --mail "$MAIL" --public-url "$PUBLIC_URL" --mount "$MOUNT" $NO_SANDBOX \
    ${AUTH_FILE:+--auth-file "$AUTH_FILE"} ${OTC_MOUNT:+--otc-mount "$OTC_MOUNT" --otc-site-url "$OTC_SITE_URL"}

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
    apachectl configtest
    systemctl reload apache2
fi

# --- remember, and does it start ---------------------------------------------------------------------------------------------
# The options of this run are kept in CONF_DIR/install.env (read by the next run; options given then override them), and the script
# itself is copied to PREFIX/install.sh, so that an update needs no checkout: PREFIX/install.sh --from-pypi
{
    echo "# options of the last run of install.sh; edit or delete freely"
    for name in PREFIX DATA_DIR CONF_DIR APACHE_DIR CRON_DIR LOGROTATE_DIR SERVICE_USER MAIL PUBLIC_URL MOUNT PYTHON NO_SANDBOX AUTH_FILE OTC_MOUNT OTC_SITE_URL; do
        printf '%s=%q\n' "$name" "${!name}"
    done
} > "$CONF_DIR/install.env"
[ "$(readlink -f "$0")" = "$(readlink -f "$PREFIX/install.sh")" ] || install -m 0755 "$0" "$PREFIX/install.sh"

step "check"
SMOKE="from langsci.web import create_app; app = create_app(config_file='$CONF_DIR/langsci_web.cfg'); r = app.test_client().get('/health'); assert r.status_code == 200, r.status_code; print('application starts, /health: ok')"
if [ "$SKIP_SYSTEM" = 0 ]; then
    runuser -u "$SERVICE_USER" -- "$PREFIX/venv/bin/python3" -c "$SMOKE"   # as the service user: proves it can read the settings and write the data directory
else
    "$PREFIX/venv/bin/python3" -c "$SMOKE"
fi

cat <<EOF

Done. Still to do by hand (new/docs/install.md):
  - TLS for the site (Overleaf fetches the zip over https; basic authentication sends the password in clear text without it) and ${PUBLIC_URL:-PUBLIC_BASE_URL in $CONF_DIR/langsci_web.cfg}
  - optional: the Overleaf token in $CONF_DIR/overleaf.token (mode 0400, owner $SERVICE_USER) and OVERLEAF_TOKEN_FILE in the settings
  - open $MOUNT/ in a browser${AUTH_FILE:+ (it asks for a login: the users are in $AUTH_FILE)} and try an odt file${OTC_MOUNT:+; the Open Text Collections pages are at $OTC_MOUNT/ (settings: $CONF_DIR/langsci_otc.cfg)}
Update later:  $PREFIX/install.sh --from-pypi
EOF
