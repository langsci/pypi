# Pandoc experiments (2026-11-17)

Throwaway scripts behind `notes/pandoc_strategy.md`; they need the private corpus (`test_input/`), pandoc 3.1.11 and, for route B, `soffice`. Paths are those of the machine they ran on (pandoc unpacked in `/tmp/pandoc`).

| File | What |
|---|---|
| `baseline_stats.py` | `pandoc -f odt -t latex` on eight pilot files: time, lines, tables, footnotes, images, underline, labels, warnings |
| `compare_routes.py` | for the strongly matched odt/tex pairs (`new/tests/corpus/odt_tex_mapping.csv`): route A (`-f odt`) against route B (soffice odt->docx, `-f docx+styles`): 5-gram recall/precision of the text against the edited tex, counts of footnotes, tables, images, sections, underline, small caps, styles |
| `compare_routes_result.json` | its result for the pilot files |
| `langsci.lua` | prototype of the writer filter: lean `tabularx` tables, `\textit`/`\underline`, footnotes without superscript wrapper, example styles as gb4e, section labels, short image names |

Pandoc itself: Debian trixie `pandoc` 3.1.11.1 (`apt-get download pandoc pandoc-data libyaml-0-2 liblua5.4-0 libnuma1`, unpacked with `dpkg -x`, run with `--data-dir=.../usr/share/pandoc/data`); on a server: `apt install pandoc`.
