"""The application factory: configuration, security headers, error pages."""

import os
import secrets

from flask import Flask, g, render_template, request
from werkzeug.exceptions import HTTPException

from langsci.web.config import DEFAULTS, ENV_CONFIG_FILE
from langsci.web.jobs import Jobs
from langsci.web.uploads import UserError
from langsci.web.views import bp

# No scripts, no inline styles, no framing, forms only to ourselves, images and styles only from our own static files.
CONTENT_SECURITY_POLICY = (
    "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)


def create_app(config: dict | None = None, config_file: str | None = None) -> Flask:
    """A WSGI application. Settings: the defaults of `langsci.web.config`, then the Python file `config_file` (or the file named in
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
    app.extensions["langsci_jobs"] = Jobs(app.config)
    app.register_blueprint(bp)

    @app.before_request
    def request_id():
        g.request_id = secrets.token_hex(4)

    @app.after_request
    def security_headers(response):
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(UserError)
    def user_error(error):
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
        message = f"Something went wrong on the server. Please report this to the office (reference {g.get('request_id')})."
        return render_template("error.html", message=message, status=500), 500

    return app
