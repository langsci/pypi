"""Write the deployment files of the web services (Apache configuration, WSGI file, settings, cron, logrotate).

    python -m langsci_web.deploy [--prefix /opt/langsci-web] [--data-dir /var/lib/langsci-web] [--conf-dir /etc/langsci-web]
                                 [--apache-dir /etc/apache2] [--cron-dir /etc/cron.d] [--logrotate-dir /etc/logrotate.d]
                                 [--user langsciweb] [--mail ADDRESS] [--public-url https://tools.example.org] [--mount /services] [--alias-mount /doc2tex]
                                 [--auth-file /etc/apache2/langsci-web.htpasswd] [--otc-mount /otcapp] [--otc-site-url http://otc.example.org]
                                 [--server-name langsci.press [--tls [--hsts]]]

Run it with the Python of the virtual environment that has `langsci` installed: the templates (`langsci_web/deploy/*.in`) are part of
the package, so every version of the package brings the matching files. `web/deploy/install.sh` calls it; see web/docs/install.md.

The files are overwritten by every run, except the settings file (`langsci_web.cfg`), which is yours: it is only created if it does not
exist, and if the template has changed since, the new one is written next to it as `langsci_web.cfg.new`.
Every value is checked before it goes into a file that Apache or cron will read.
"""

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

TEMPLATES = Path(__file__).parent / "deploy"
_PATH = re.compile(r"/[A-Za-z0-9_./+@-]*")
_PLACEHOLDER = re.compile(r"@[A-Z_]+@")


class DeployError(Exception):
    """A value is not acceptable; the message says which"""


@dataclass
class Settings:
    prefix: str = "/opt/langsci-web"
    data_dir: str = "/var/lib/langsci-web"
    conf_dir: str = "/etc/langsci-web"
    apache_dir: str = "/etc/apache2"
    cron_dir: str = "/etc/cron.d"
    logrotate_dir: str = "/etc/logrotate.d"
    user: str = "langsciweb"
    mail: str = "info@langsci-press.org"
    public_url: str = ""
    mount: str = "/services"  # https://langsci.press/services/
    alias_mount: str = "/doc2tex"  # a second path of the same application (the old address of doc2tex keeps working, forms and Overleaf links included); empty or equal to the mount: none
    venv: str = ""  # the virtual environment that runs this code
    sandbox: bool = True  # run the workers in bubblewrap (see langsci_web.config.BWRAP_PREFIX)
    w2l: bool = True  # the form offers Writer2LaTeX (Java) as well as pandoc; False: pandoc only (the settings say so; install.sh then leaves Java out)
    auth_file: str = ""  # an htpasswd file: HTTP basic authentication for the whole service; empty: open to everybody
    otc_mount: str = ""  # a second mount point (e.g. /otcapp) for the pages of the Open Text Collections site (EXAMPLES_LAYOUT = "otc"); empty: none
    otc_site_url: str = ""  # scheme and host of the Open Text Collections site, whose stylesheet those pages use; empty: the same host
    server_name: str = ""  # the host name of the site (langsci.press): the Apache virtual hosts for it are written; empty: no virtual host (the service answers on every host)
    tls: bool = False  # https: a virtual host on port 443 with the Let's Encrypt certificate of the server name, and http redirected to it (the certificate must exist)
    hsts: bool = False  # with tls: the header Strict-Transport-Security (browsers then use only https for a year: switch it on when https works)
    www_dir: str = "/var/www/langsci-press"  # with a server name: the document root of the site, with the index.html that links to the books and to the services
    acme_dir: str = "/var/www/letsencrypt"  # where certbot --webroot puts its token files
    letsencrypt_dir: str = "/etc/letsencrypt"  # certbot's directory; the certificate is in live/SERVER_NAME/

    def check(self) -> None:
        for name in ("prefix", "data_dir", "conf_dir", "apache_dir", "cron_dir", "logrotate_dir", "venv", "www_dir"):
            value = getattr(self, name) or (sys.prefix if name == "venv" else "")
            if not _PATH.fullmatch(value):
                raise DeployError(f"{name}: {value!r} is not an absolute path of plain characters")
        if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", self.user):
            raise DeployError(f"user: {self.user!r} is not a user name")
        if not re.fullmatch(r"[A-Za-z0-9._+-]+@[A-Za-z0-9.-]+", self.mail):
            raise DeployError(f"mail: {self.mail!r} is not an e-mail address")
        if not re.fullmatch(r"(https?://[A-Za-z0-9.-]+(:[0-9]+)?)?", self.public_url):
            raise DeployError(f"public-url: {self.public_url!r} must be scheme and host only, e.g. https://tools.example.org (or empty)")
        if not re.fullmatch(r"/[A-Za-z0-9_-]+", self.mount):
            raise DeployError(f"mount: {self.mount!r} must be one path segment such as /services")
        if self.alias_mount and (not re.fullmatch(r"/[A-Za-z0-9_-]+", self.alias_mount) or self.alias_mount == self.otc_mount):
            raise DeployError(f"alias-mount: {self.alias_mount!r} must be one path segment such as /doc2tex, other than the second mount point (or empty)")
        if self.auth_file and not _PATH.fullmatch(self.auth_file):
            raise DeployError(f"auth-file: {self.auth_file!r} is not an absolute path of plain characters")
        if self.otc_mount and (not re.fullmatch(r"/[A-Za-z0-9_-]+", self.otc_mount) or self.otc_mount == self.mount):
            raise DeployError(f"otc-mount: {self.otc_mount!r} must be one path segment such as /otcapp, other than the mount")
        if not re.fullmatch(r"(https?://[A-Za-z0-9.-]+(:[0-9]+)?)?", self.otc_site_url):
            raise DeployError(f"otc-site-url: {self.otc_site_url!r} must be scheme and host only, e.g. http://otc.example.org (or empty)")
        if self.server_name and not re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+", self.server_name):
            raise DeployError(f"server-name: {self.server_name!r} is not a host name in lower case, e.g. langsci.press")
        if (self.tls or self.hsts) and not self.server_name:
            raise DeployError("--tls and --hsts need --server-name")
        if self.hsts and not self.tls:
            raise DeployError("--hsts needs --tls")
        for name in ("acme_dir", "letsencrypt_dir"):
            if not _PATH.fullmatch(getattr(self, name)):
                raise DeployError(f"{name}: {getattr(self, name)!r} is not an absolute path of plain characters")
        venv = self.venv or sys.prefix
        if self.sandbox and any(venv == hidden or venv.startswith(hidden + "/") for hidden in ("/tmp", "/var/tmp")):
            raise DeployError(
                f"venv: {venv} is under /tmp, which the worker sandbox replaces by an empty directory, so the workers could not start. "
                "Use another directory (--prefix), or --no-sandbox for a trial."
            )

    def alias(self) -> str:
        """The alias mount point, or "" (none given, or the same as the mount: an installation that still has the old mount keeps working)"""
        return "" if self.alias_mount == self.mount else self.alias_mount

    def mounts(self) -> list[str]:
        return [self.mount, *([self.alias()] if self.alias() else []), *([self.otc_mount] if self.otc_mount else [])]

    def alias_block(self) -> str:
        """The Apache lines of the alias: the same application at a second path (one application group: it is the one application)"""
        if not self.alias():
            return "# No alias mount point (no --alias-mount).\n"
        return (
            f"# The same application at {self.alias()} as well (the address of the old doc2tex: its links, forms and Overleaf zips keep working).\n"
            f"Alias {self.alias()}/static/ {Path(__file__).parent / 'static'}/\n"
            f"WSGIScriptAlias {self.alias()} {self.prefix}/langsci_web.wsgi process-group=langsciweb application-group=%{{GLOBAL}}\n"
            f"<Location {self.alias()}>\n"
            "    LimitRequestBody 27262976\n"
            "</Location>\n"
        )

    def auth_block(self) -> str:
        """The Apache lines for HTTP basic authentication of the whole service (every mount), or a comment saying that there is none.
        The one exception is the zip of a doc2tex result: Overleaf fetches it from outside and cannot log in. Its address contains
        a random 128-bit job id, like every result address."""
        if not self.auth_file:
            return "# No login (no --auth-file): the service is open to everybody.\n"
        text = ""
        for mount in self.mounts():
            text += (
                f"<Location {mount}>\n"
                '    AuthType Basic\n'
                '    AuthName "LangSci web services"\n'
                "    AuthBasicProvider file\n"
                f"    AuthUserFile {self.auth_file}\n"
                "    Require valid-user\n"
                "</Location>\n"
            )
        text += "# Overleaf fetches the zip of a result from outside and cannot log in\n"
        alternatives = "|".join(mount.lstrip("/") for mount in self.mounts())
        return text + (
            f'<LocationMatch "^/({alternatives})/download/[A-Za-z0-9_-]{{22}}\\.zip$">\n'
            "    Require all granted\n"
            "</LocationMatch>\n"
        )

    def otc_block(self) -> str:
        """The Apache lines of the second mount point: the same application with the layout of the Open Text Collections site, in the
        daemon process group of the first and an application group of its own (its settings: `langsci_otc.cfg`)"""
        if not self.otc_mount:
            return "# No second mount point (no --otc-mount).\n"
        return (
            f"# The pages of the Open Text Collections site: the same application, the layout 'otc' ({self.conf_dir}/langsci_otc.cfg), in the same\n"
            "# daemon process group and an application group of its own.\n"
            f"Alias {self.otc_mount}/static/ {Path(__file__).parent / 'static'}/\n"
            f"WSGIScriptAlias {self.otc_mount} {self.prefix}/langsci_otc.wsgi process-group=langsciweb application-group=otc\n"
            f"<Directory {self.prefix}>\n"
            "    <Files langsci_otc.wsgi>\n"
            "        Require all granted\n"
            "    </Files>\n"
            "</Directory>\n"
            f"<Location {self.otc_mount}>\n"
            "    LimitRequestBody 27262976\n"
            "</Location>\n"
        )

    def document_root(self) -> str:
        return f"    DocumentRoot {self.www_dir.rstrip('/')}\n"

    def http_redirect(self) -> str:
        if not self.tls:
            return "    # No https yet (no --tls): the site answers over http.\n"
        return (
            "    # Everything but the certbot token files goes to https\n"
            "    RewriteEngine on\n"
            "    RewriteCond %{REQUEST_URI} !^/\\.well-known/acme-challenge/\n"
            f"    RewriteRule ^ https://{self.server_name}%{{REQUEST_URI}} [R=301,L,NE]\n"
        )

    def ssl_vhost(self) -> str:
        if not self.tls:
            return ""
        live = f"{self.letsencrypt_dir.rstrip('/')}/live/{self.server_name}"
        hsts = '    Header always set Strict-Transport-Security "max-age=31536000"\n' if self.hsts else "    # No HSTS (no --hsts)\n"
        return (
            "\n<VirtualHost *:443>\n"
            f"    ServerName {self.server_name}\n"
            f"    ServerAdmin {self.mail}\n"
            f"{self.document_root()}"
            "    SSLEngine on\n"
            f"    SSLCertificateFile {live}/fullchain.pem\n"
            f"    SSLCertificateKeyFile {live}/privkey.pem\n"
            f"{hsts}"
            "</VirtualHost>\n"
        )

    def effective_public_url(self) -> str:
        """The address as seen from outside: the one given, else https://SERVER_NAME with tls"""
        return self.public_url or (f"https://{self.server_name}" if self.tls else "")

    def values(self) -> dict[str, str]:
        venv = self.venv or sys.prefix
        return {
            "PREFIX": self.prefix, "DATA_DIR": self.data_dir, "CONF_DIR": self.conf_dir, "APACHE_DIR": self.apache_dir,
            "CRON_DIR": self.cron_dir, "LOGROTATE_DIR": self.logrotate_dir, "USER": self.user, "MAILTO": self.mail,
            "PUBLIC_URL": self.effective_public_url().rstrip("/"), "MOUNT": self.mount, "ALIAS": self.alias_block(), "VENV": venv, "PYTHON": f"{venv}/bin/python3",
            "SANDBOX": "" if self.sandbox else "#",  # the sandbox lines of the settings are commented out without it
            "PANDOC_ONLY": "#" if self.w2l else "",  # the lines that make pandoc the only converter are commented out with w2l
            "STATIC_DIR": str(Path(__file__).parent / "static"), "AUTH": self.auth_block(), "OTC": self.otc_block(),
            "OTC_SITE_URL": self.otc_site_url.rstrip("/"), "OTC_MOUNT": self.otc_mount,
            "SERVER_NAME": self.server_name, "ACME_DIR": self.acme_dir.rstrip("/"), "HTTP_REDIRECT": self.http_redirect(), "SSL_VHOST": self.ssl_vhost(),
            "WWW_DIR": self.www_dir.rstrip("/"), "DOCUMENT_ROOT": self.document_root(),
        }  # fmt: skip


def render(template: str, values: dict[str, str]) -> str:
    """`@NAME@` replaced by its value; a name without a value is an error (a typo in a template must not reach Apache)"""
    text = template
    for name, value in values.items():
        text = text.replace(f"@{name}@", value)
    left = _PLACEHOLDER.findall(text)
    if left:
        raise DeployError(f"unknown placeholder in a template: {', '.join(sorted(set(left)))}")
    return text


def targets(settings: Settings) -> list[tuple[str, Path, bool]]:
    """(template, target file, overwrite?) for every file"""
    files = [
        ("wsgi.in", Path(settings.prefix) / "langsci_web.wsgi", True),
        ("apache.conf.in", Path(settings.apache_dir) / "conf-available" / "langsci-web.conf", True),
        ("cron.in", Path(settings.cron_dir) / "langsci-web", True),
        ("logrotate.in", Path(settings.logrotate_dir) / "langsci-web", True),
        ("cfg.in", Path(settings.conf_dir) / "langsci_web.cfg", False),
    ]
    if settings.server_name:
        files += [
            ("site.conf.in", Path(settings.apache_dir) / "conf-available" / "langsci-web-site.conf", True),
            ("index.html.in", Path(settings.www_dir) / "index.html", True),
        ]
    if settings.otc_mount:
        files += [
            ("wsgi_otc.in", Path(settings.prefix) / "langsci_otc.wsgi", True),
            ("cfg_otc.in", Path(settings.conf_dir) / "langsci_otc.cfg", False),
        ]
    return files


def deploy(settings: Settings, dry_run: bool = False) -> list[str]:
    """Write the files; returns one line per file saying what happened"""
    settings.check()
    values = settings.values()
    report = []
    for name, target, overwrite in targets(settings):
        text = render((TEMPLATES / name).read_text(encoding="utf-8"), values)
        mode = 0o640 if name.startswith("cfg") else 0o644
        existing = target.read_text(encoding="utf-8") if target.is_file() else None
        if existing == text:
            report.append(f"unchanged  {target}")
            continue
        if existing is not None and not overwrite:
            kept = target.with_name(target.name + ".new")
            report.append(f"kept       {target} (yours; the template differs: see {kept.name})")
            target, text = kept, text
        else:
            report.append(f"{'would write' if dry_run else 'wrote'}      {target}")
        if not dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
            target.chmod(mode)
    return report


def main(argv=None) -> int:
    defaults = Settings()
    parser = argparse.ArgumentParser(description="Write the Apache, WSGI, settings, cron and logrotate files of the LangSci web services")
    for field in ("prefix", "data_dir", "conf_dir", "apache_dir", "cron_dir", "logrotate_dir", "user", "mail", "public_url", "mount", "alias_mount", "auth_file",
                  "www_dir", "otc_mount", "otc_site_url", "server_name", "acme_dir", "letsencrypt_dir"):  # fmt: skip
        flag = "--" + field.replace("_", "-")
        parser.add_argument(flag, default=getattr(defaults, field), help="default: %(default)r")
    parser.add_argument("--venv", default="", help="the virtual environment (default: the one running this command)")
    parser.add_argument("--tls", action="store_true", help="https with the Let's Encrypt certificate of --server-name (install.sh gets it first)")
    parser.add_argument("--hsts", action="store_true", help="with --tls: send Strict-Transport-Security")
    parser.add_argument("--no-sandbox", action="store_true", help="leave the bubblewrap sandbox of the workers out of the settings")
    parser.add_argument("--no-w2l", action="store_true", help="pandoc is the only converter of doc2tex (a server without Java)")
    parser.add_argument("--dry-run", action="store_true", help="say what would be written")
    args = parser.parse_args(argv)
    fields = {k: v for k, v in vars(args).items() if k not in ("dry_run", "no_sandbox", "no_w2l")}
    settings = Settings(**fields, sandbox=not args.no_sandbox, w2l=not args.no_w2l)
    try:
        for line in deploy(settings, args.dry_run):
            print(line)
    except DeployError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
