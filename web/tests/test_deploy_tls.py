"""The virtual hosts of the site (langsci.press) and https with Let's Encrypt: what deploy writes before and after the certificate exists."""

import re

import pytest

from test_web import deployed


def site(tmp_path, **overrides):
    deployed(tmp_path, public_url="", server_name="langsci.press", **overrides)
    return (tmp_path / "apache" / "conf-available" / "langsci-web-site.conf").read_text(encoding="utf-8")


def test_without_a_server_name_there_is_no_virtual_host(tmp_path):
    deployed(tmp_path)
    assert not (tmp_path / "apache" / "conf-available" / "langsci-web-site.conf").exists()


def test_before_the_certificate_the_site_serves_the_token_files_of_certbot_over_http_and_nothing_redirects(tmp_path):
    text = site(tmp_path)
    assert "ServerName langsci.press" in text and text.count("<VirtualHost") == 1 and "*:80" in text
    assert "Alias /.well-known/acme-challenge/ /var/www/letsencrypt/.well-known/acme-challenge/" in text
    assert "RewriteRule" not in text and "SSLEngine" not in text


def test_the_site_has_an_index_page_with_links_to_the_books_and_the_services(tmp_path):
    text = site(tmp_path, tls=True)
    index = (tmp_path / "www" / "index.html").read_text(encoding="utf-8")
    assert re.findall(r'href="([^"]+)"', index) == ["https://langsci-press.org/", "/services/"]
    assert text.count(f"DocumentRoot {tmp_path}/www") == 2  # http and https
    assert f"<Directory {tmp_path}/www>" in text


def test_without_a_server_name_there_is_no_index_page(tmp_path):
    deployed(tmp_path)
    assert not (tmp_path / "www").exists()


def test_with_tls_http_goes_to_https_except_the_token_files_and_https_has_the_certificate_of_the_server_name(tmp_path):
    text = site(tmp_path, tls=True)
    assert re.search(r"RewriteCond %\{REQUEST_URI\} !\^/\\\.well-known/acme-challenge/\n\s+RewriteRule \^ https://langsci\.press%\{REQUEST_URI\} \[R=301,L,NE\]", text)
    assert "<VirtualHost *:443>" in text and "SSLEngine on" in text
    assert "SSLCertificateFile /etc/letsencrypt/live/langsci.press/fullchain.pem" in text
    assert "SSLCertificateKeyFile /etc/letsencrypt/live/langsci.press/privkey.pem" in text
    assert "Strict-Transport-Security" not in text


def test_hsts_is_only_sent_when_asked_for(tmp_path):
    assert 'Header always set Strict-Transport-Security "max-age=31536000"' in site(tmp_path, tls=True, hsts=True)


def test_the_public_address_is_https_and_the_server_name_when_tls_is_on_and_none_was_given(tmp_path):
    deployed(tmp_path, public_url="", server_name="langsci.press", tls=True)
    assert 'PUBLIC_BASE_URL = "https://langsci.press"' in (tmp_path / "etc" / "langsci_web.cfg").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "bad",
    [
        {"server_name": "Langsci.Press"}, {"server_name": "langsci"}, {"server_name": "a b.org"}, {"server_name": "x.org\nRequire all granted"},
        {"tls": True}, {"hsts": True, "server_name": "langsci.press"}, {"server_name": "langsci.press", "acme_dir": "var/www"},
    ],
)
def test_values_that_could_break_a_config_file_or_make_no_sense_are_refused(tmp_path, bad):
    from langsci_web import deploy

    with pytest.raises(deploy.DeployError):
        deployed(tmp_path, **bad)
