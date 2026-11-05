# WSGI entry point for Apache/mod_wsgi: copy to /opt/langsci-web/langsci_web.wsgi (see new/docs/webapp.md).
# The virtual environment is selected in the Apache configuration (python-home=...), not here.
from langsci.web import create_app

application = create_app(config_file="/etc/langsci-web/langsci_web.cfg")
