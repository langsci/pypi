"""A lean web application for the LangSci tools: doc2tex, txt2bib, normalizebib and the guideline checks.

    from langsci_web import create_app
    app = create_app()          # a WSGI application (Flask), see web/docs/webapp.md for the Apache setup

Python only, no JavaScript. Every request that does real work (conversion, checking) runs in a worker subprocess with a
time limit, so that a bad upload cannot take the web server down.
"""

from langsci_web.app import create_app

__all__ = ["create_app"]
