"""What `eaf2cldf` and `flex2cldf` have in common: the output options and writing the two files per input file."""

import argparse
import sys
from collections.abc import Callable
from pathlib import Path

from langsci.igt import OUTPUT_TYPES, Example, to_csv, to_tex


def add_output_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--out", default=".", metavar="DIR", help="write the results here (default: the current directory)")
    parser.add_argument("--latex", default="examples", choices=OUTPUT_TYPES, help="kind of LaTeX output (default: examples)")
    parser.add_argument("--no-primary-text", action="store_true", help="no line with the primary text above the glossed line")
    parser.add_argument("--standalone", action="store_true", help="add a preamble and \\end{document}, so that the file compiles on its own")
    parser.add_argument("--title", default="", help="title for the preamble (with --standalone)")


def run(arguments: argparse.Namespace, files: list[str], read: Callable[[Path], list[Example]], errors: tuple[type[Exception], ...]) -> int:
    """Convert every file: `<name>.csv` (the CLDF table `examples.csv`) and `<name>.tex` (langsci-gb4e) in `arguments.out`.

    Returns 1 if a file could not be read (the others are converted all the same), else 0. A file without any example writes nothing."""
    out = Path(arguments.out)
    out.mkdir(parents=True, exist_ok=True)
    status = 0
    for name in files:
        path = Path(name)
        try:
            examples = read(path)
        except errors as error:
            print(f"{name}: {error}", file=sys.stderr)
            status = 1
            continue
        if not examples:
            print(f"{name}: no glossed sentences found", file=sys.stderr)
            continue
        csv_path, tex_path = out / f"{path.stem}.csv", out / f"{path.stem}.tex"
        csv_path.write_text(to_csv(examples), encoding="utf-8", newline="")
        tex = to_tex(
            examples,
            title=arguments.title,
            output_type=arguments.latex,
            orthographic_line=not arguments.no_primary_text,
            standalone=arguments.standalone,
        )
        tex_path.write_text(tex, encoding="utf-8", newline="")
        print(f"{name}: {len(examples)} examples -> {csv_path}, {tex_path}")
    return status
