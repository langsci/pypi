"""Delete expired jobs: `python -m langsci.web.cleanup [--config FILE]`, for cron (the application also does this by itself,
at most every ten minutes, when a job is started)."""

import argparse

from langsci.web.app import create_app


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Delete the expired jobs of the LangSci web services")
    parser.add_argument("--config", help="the configuration file (default: $LANGSCI_WEB_CONFIG)")
    args = parser.parse_args(argv)
    app = create_app(config_file=args.config)
    print(f"{app.extensions['langsci_jobs'].cleanup()} jobs deleted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
