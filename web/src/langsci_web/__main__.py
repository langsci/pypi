"""Development server: `python -m langsci_web [--port 8080]`. Not for production (see web/docs/webapp.md: Apache with mod_wsgi)."""

import argparse
import tempfile

from langsci_web.app import create_app


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the LangSci web services on a local development server")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--host", default="127.0.0.1", help="default: %(default)s (only this machine)")
    parser.add_argument("--data-dir", help="job directory (default: a temporary directory)")
    parser.add_argument("--skeleton-dir", help="the LangSci LaTeX skeleton for the zip files (default: the one in the package)")
    args = parser.parse_args(argv)
    config = {"SKELETON_DIR": args.skeleton_dir} if args.skeleton_dir else {}
    with tempfile.TemporaryDirectory(prefix="langsci-web-") as scratch:
        config["DATA_DIR"] = args.data_dir or scratch
        create_app(config).run(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
