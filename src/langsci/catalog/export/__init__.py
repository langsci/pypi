"""Metadata exports for distributors, built from `langsci.catalog.record.BookRecord`s.

One module per target: `ebsco` (xlsx), `ku` (xlsx and csv), `proquest` (ONIX 3.0 and 2.1), `scopus` (ONIX 3.0),
`vlb` (ONIX 3.1, short tags), `catalog` (table of the whole catalog). `cli` has the command line parts shared by the scripts
in `scripts/exports/`. The records come from `langsci.catalog.recordsources`.

The ONIX targets are a `Profile` and a `write_*` function each, on top of `onix` (the messages), `onixparts` (one function
per ONIX composite) and `onixtags` (reference names and short tags); `onixvalidate` checks files against the EDItEUR schemas.
"""
