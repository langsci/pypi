"""The application factory: configuration, security headers, error pages."""

import os
import secrets
import time
from pathlib import Path

from flask import Flask, g, render_template, request
from werkzeug.exceptions import HTTPException

from langsci_web.config import DEFAULTS, ENV_CONFIG_FILE
from langsci_web.events import EventLog
from langsci_web.jobs import Jobs
from langsci_web.uploads import UserError
from langsci_web.views import bp

# No scripts, no inline styles, no framing, forms only to ourselves, images and styles only from our own static files.
CONTENT_SECURITY_POLICY = (
    "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)
# The pages in the layout of the Open Text Collections site (EXAMPLES_LAYOUT "otc") take the stylesheet, the images and the fonts of that site
# (OTC_SITE_URL; empty: the same host) and have a style block and style attributes of their own. Still no script, no framing, forms only to ourselves.
OTC_CONTENT_SECURITY_POLICY = (
    "default-src 'none'; style-src 'self' 'unsafe-inline'{site}; img-src 'self'{site}; font-src 'self'{site}; "
    "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)


def create_app(config: dict | None = None, config_file: str | None = None) -> Flask:
    """A WSGI application. Settings: the defaults of `langsci_web.config`, then the Python file `config_file` (or the file named in
    the environment variable LANGSCI_WEB_CONFIG), then the dict `config` (used by the tests)."""
    app = Flask(__name__)
    app.config.update(DEFAULTS)
    path = config_file or os.environ.get(ENV_CONFIG_FILE)
    if path:
        app.config.from_pyfile(path)
    if config:
        app.config.update(config)
    app.config["MAX_FORM_MEMORY_SIZE"] = int(app.config["MAX_TEXT_BYTES"]) + 64 * 1024  # a pasted text and its field names
    app.config["MAX_FORM_PARTS"] = 20
    log_file = app.config["LOG_FILE"]
    if log_file is None:
        log_file = Path(app.config["DATA_DIR"]) / "logs" / "events.jsonl"
    events = app.extensions["langsci_events"] = EventLog(log_file or None)
    unconverted_file = app.config["UNCONVERTED_FILE"]
    if unconverted_file is None:
        unconverted_file = Path(app.config["DATA_DIR"]) / "logs" / "txt2bib-unconverted.jsonl"
    app.extensions["langsci_unconverted"] = EventLog(unconverted_file or None)
    app.extensions["langsci_jobs"] = Jobs(app.config, events)
    app.register_blueprint(bp)

    @app.before_request
    def request_id():
        g.request_id = secrets.token_hex(4)
        g.started = time.monotonic()

    @app.after_request
    def security_headers(response):
        if g.get("otc_layout"):
            site = app.config["OTC_SITE_URL"]
            response.headers["Content-Security-Policy"] = OTC_CONTENT_SECURITY_POLICY.format(site=f" {site}" if site else "")
        else:
            response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.after_request
    def log_request(response):
        if request.endpoint not in ("static", "main.health"):
            fields = {"rid": g.get("request_id"), "endpoint": request.endpoint or "?", "method": request.method,
                      "status": response.status_code, "ms": round((time.monotonic() - g.get("started", time.monotonic())) * 1000),
                      "bytes_in": request.content_length or 0}  # fmt: skip
            if g.get("job_ref"):
                fields["job"] = g.job_ref
            if g.get("error"):
                fields["error"] = g.error
            events.write("request", **fields)
        return response

    @app.errorhandler(UserError)
    def user_error(error):
        g.error = error.message[:100]
        return render_template("error.html", message=error.message, status=error.status), error.status

    @app.errorhandler(HTTPException)
    def http_error(error):
        messages = {
            404: "This page does not exist.",
            405: "This page cannot be used in this way.",
            413: "The upload is too large.",
        }
        return render_template("error.html", message=messages.get(error.code, error.name), status=error.code), error.code

    @app.errorhandler(Exception)
    def unexpected(error):
        app.logger.exception("request %s failed", g.get("request_id"))
        g.error = f"{type(error).__name__}"  # the type only; the traceback is in the error log
        message = f"Something went wrong on the server. Please report this to the office (reference {g.get('request_id')})."
        return render_template("error.html", message=message, status=500), 500

    return app
