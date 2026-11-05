"""Check ONIX files against the official EDItEUR schemas.

    validate_onix.py scopus/                          every .xml file in the directory
    validate_onix.py vlb_onix/9783999990118.xml       one file
    validate_onix.py --fetch                          download the schemas (once, network), then exit

The schema is chosen by the root element: ONIX 3.0 reference tags (XML Schema if the file has the ONIX namespace, else the
DTD), ONIX 3.1 short tags (XML Schema), ONIX 2.1 (DTD, checked with the JDK: needs `java`). The schemas are kept in
~/.cache/langsci/onix or in the directory named by --schema-dir / the environment variable LANGSCI_ONIX_SCHEMAS.
The exit status is 1 if a file is invalid. Needs lxml (extra `onix`).
"""

import argparse
import os
import sys
from pathlib import Path

from langsci.catalog.export import onixvalidate


def _files(arguments: list[str]) -> list[Path]:
    files = []
    for argument in arguments:
        path = Path(argument)
        files.extend(sorted(path.glob("*.xml")) if path.is_dir() else [path])
    return files


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Validate ONIX files against the EDItEUR schemas")
    parser.add_argument("paths", nargs="*", metavar="FILE_OR_DIRECTORY", help="ONIX files, or directories with .xml files")
    parser.add_argument("--fetch", action="store_true", help="download the schemas into the schema directory and exit")
    parser.add_argument("--schema-dir", help=f"directory of the schemas (default: ${onixvalidate.ENV} or ~/.cache/langsci/onix)")
    args = parser.parse_args(argv)
    if args.schema_dir:
        os.environ[onixvalidate.ENV] = args.schema_dir
    if args.fetch:
        print(f"schemas in {onixvalidate.fetch_schemas()}")
        return 0
    if not args.paths:
        parser.error("give files or directories (or --fetch)")
    try:
        onixvalidate.schema_dir()
    except onixvalidate.SchemasNotFound as error:
        parser.exit(2, f"{error}\n")
    files = _files(args.paths)
    if not files:
        parser.error("no .xml files found")
    invalid = 0
    for path in files:
        try:
            errors = onixvalidate.validate_file(path)
        except (ValueError, onixvalidate.SchemasNotFound) as error:
            errors = [str(error)]
        except (OSError, SyntaxError) as error:  # lxml's XMLSyntaxError is a SyntaxError
            errors = [f"not well-formed XML: {error}"]
        if errors:
            invalid += 1
            print(f"INVALID {path}")
            for message in errors[:10]:
                print(f"    {message}")
            if len(errors) > 10:
                print(f"    ... {len(errors) - 10} more")
        else:
            print(f"valid   {path}")
    print(f"{len(files) - invalid} of {len(files)} files valid")
    return 1 if invalid else 0


if __name__ == "__main__":
    sys.exit(main())
