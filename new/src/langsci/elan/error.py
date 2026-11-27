"""The one exception of `langsci.elan`."""


class ElanError(Exception):
    """An ELAN file cannot be read (not XML, or not an ELAN annotation document)."""
