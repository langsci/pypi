# Pandoc experiments (2026-11-17)

Throwaway scripts behind `notes/pandoc_strategy.md`; they need the private corpus (`test_input/`), pandoc 3.1.11 and, for route B, `soffice`. Paths are those of the machine they ran on (pandoc unpacked in `/tmp/pandoc`).

| File | What |
|---|---|
| `baseline_stats.py` | `pandoc -f odt -t latex` on eight pilot files: time, lines, tables, footnotes, images, underline, labels, warnings |
| `compare_routes.py` | for the strongly matched odt/tex pairs (`new/tests/corpus/odt_tex_mapping.csv`): route A (`-f odt`) against route B (soffice odt->docx, `-f docx+styles`): 5-gram recall/precision of the text against the edited tex, counts of footnotes, tables, images, sections, underline, small caps, styles |
| `compare_routes_result.json` | its result for the pilot files |
| `survey_vector.py`, `chart2pgfplots.py` | the survey of pictures and ODF charts, and the chart to pgfplots prototype (section 12 of the note) |

The writer filter and its driver are production code since M2: `new/src/langsci/conversion/data/langsci.lua` and `langsci/conversion/pandoc.py`; the corpus run is `new/tests/corpus/pandoc_run.py`.

Pandoc itself: Debian trixie `pandoc` 3.1.11.1, unpacked without root in `/home/agent/pandoc` (`apt-get download pandoc pandoc-data libyaml-0-2 liblua5.4-0 libnuma1` with a private apt state directory, `dpkg -x`); the wrapper `/home/agent/pandoc/bin/pandoc` sets `pandoc_datadir` and `LD_LIBRARY_PATH`. On a server: `apt install pandoc`. The user-space LibreOffice shim `~/.local/bin/soffice` forces one profile (`-env:UserInstallation`); parallel runs need `SOFFICE=~/.local/bin/soffice-raw` (the same without that option).
