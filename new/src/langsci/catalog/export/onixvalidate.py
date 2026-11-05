"""Validate ONIX files against the official EDItEUR schemas.

    >>> from langsci.catalog.export.onixvalidate import validate_file
    >>> validate_file("scopus/9783999990118.xml")          # [] if the file is valid, else the error messages

The schemas are not part of this package (EDItEUR publishes them for download). `fetch_schemas()` downloads them once into
`~/.cache/langsci/onix` (or the directory in the environment variable `LANGSCI_ONIX_SCHEMAS`); `schema_dir()` finds them.
Needs `lxml` (extra `onix`).

What is checked, chosen by the root element of the file:

- ONIX 3.0, reference tags (`ONIXMessage release="3.0"`): the XML Schema of the Issue 75 download if the file has the
  namespace `http://ns.editeur.org/onix/3.0/reference`, otherwise the DTD (the DTD allows, but does not need, the namespace).
- ONIX 3.1, short tags (`ONIXmessage release="3.1"`, namespace `http://ns.editeur.org/onix/3.1/short`): the 3.1 short schema.
- ONIX 2.1 (`ONIXMessage release="2.1"`): the DTD of release 2.1 revision 03.

The schemas check structure, element order and the code lists, not whether the content is right for a distributor.
"""

import io
import os
import urllib.request
import zipfile
from pathlib import Path

ENV = "LANGSCI_ONIX_SCHEMAS"
NS_30 = "http://ns.editeur.org/onix/3.0/reference"
NS_30_SHORT = "http://ns.editeur.org/onix/3.0/short"
NS_31 = "http://ns.editeur.org/onix/3.1/reference"
NS_31_SHORT = "http://ns.editeur.org/onix/3.1/short"

_EDITEUR = "https://www.editeur.org/files/ONIX%203/"
_YOB = "https://raw.githubusercontent.com/yob/onix/master/dtd/2.1r3/"  # mirror of the EDItEUR DTD of release 2.1 rev 03
_DOWNLOADS = {
    "3.0": _EDITEUR + "ONIX_BookProduct_3.0_XSDs+codes_Issue_75.zip",
    "3.0-dtd": _EDITEUR + "ONIX_BookProduct_3.0_DTDs+codes_Issue_75.zip",
    "3.1": _EDITEUR + "ONIX_BookProduct_3.1_XSDs+codes_Issue_75.zip",
}
_DTD21 = [
    "onix-international.dtd", "onix-xhtml.elt", "reference.elt", "xhtml-special.ent", "xhtml-symbol.ent",
    *[f"iso-{name}.ent" for name in "amsa amsb amsc amsn amso amsr box cyr1 cyr2 dia grk3 lat1 lat2 mfrk mopf mscr num pub tech".split()],
]  # fmt: skip
_MAIN_FILES = {
    "3.0": "ONIX_BookProduct_3.0_reference.xsd",
    "3.0-dtd": "ONIX_BookProduct_3.0_reference.dtd",
    "3.1": "ONIX_BookProduct_3.1_short.xsd",
    "2.1": "onix-international.dtd",
}
# the other XSDs of the downloads: flavor -> (directory, file)
_OTHER_XSD = {
    "3.0-short": ("3.0", "ONIX_BookProduct_3.0_short.xsd"),
    "3.1-reference": ("3.1", "ONIX_BookProduct_3.1_reference.xsd"),
}


class SchemasNotFound(RuntimeError):
    pass


def default_dir() -> Path:
    return Path(os.environ.get(ENV) or Path.home() / ".cache" / "langsci" / "onix")


def schema_dir() -> Path:
    """The directory with the schemas; raises SchemasNotFound if they are not there (see `fetch_schemas`)"""
    directory = default_dir()
    missing = [name for name, main in _MAIN_FILES.items() if not (directory / name / main).is_file()]
    if missing:
        raise SchemasNotFound(f"ONIX schemas {missing} not found in {directory}; run fetch_schemas() or validate_onix.py --fetch")
    return directory


def schemas_available() -> bool:
    try:
        schema_dir()
    except SchemasNotFound:
        return False
    return True


def _download(url: str) -> bytes:
    # editeur.org answers 403 to the default Python user agent
    request = urllib.request.Request(url, headers={"User-Agent": "langsci-tools (ONIX validation)"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def fetch_schemas(directory: Path | None = None) -> Path:
    """Download the EDItEUR schemas (network) into `directory` (default: `default_dir()`); returns the directory"""
    directory = Path(directory or default_dir())
    for name, url in _DOWNLOADS.items():
        target = directory / name
        target.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(io.BytesIO(_download(url))) as archive:
            for member in archive.namelist():
                if member.endswith((".xsd", ".dtd")):
                    (target / Path(member).name).write_bytes(archive.read(member))
    target = directory / "2.1"
    target.mkdir(parents=True, exist_ok=True)
    for filename in _DTD21:
        (target / filename).write_bytes(_download(_YOB + filename))
    return directory


_cache: dict = {}


def _schema(kind: str):
    from lxml import etree

    if kind not in _cache:
        directory, name = _OTHER_XSD.get(kind) or (kind, _MAIN_FILES[kind])
        main = schema_dir() / directory / name
        _cache[kind] = etree.DTD(str(main)) if main.suffix == ".dtd" else etree.XMLSchema(etree.parse(str(main)))
    return _cache[kind]


def flavor(root) -> str:
    """Which schema applies to the parsed root element: "3.0", "3.0-dtd", "3.0-short", "3.1" (short tags),
    "3.1-reference" or "2.1"; ValueError if it is none of them"""
    tag = root.tag
    release = root.get("release", "")
    if tag == f"{{{NS_31_SHORT}}}ONIXmessage" and release.startswith("3.1"):
        return "3.1"
    if tag == f"{{{NS_31}}}ONIXMessage" and release.startswith("3.1"):
        return "3.1-reference"
    if tag == f"{{{NS_30_SHORT}}}ONIXmessage" and release.startswith("3.0"):
        return "3.0-short"
    if tag == f"{{{NS_30}}}ONIXMessage" and release.startswith("3.0"):
        return "3.0"
    if tag == "ONIXMessage" and release.startswith("3.0"):
        return "3.0-dtd"
    if tag == "ONIXMessage" and release.startswith("2.1"):
        return "2.1"
    raise ValueError(f"unknown ONIX flavor: root element {tag!r}, release {release!r}")


# libxml2 (lxml) cannot use the ONIX 2.1 DTD: it rejects the content model of Product as "not deterministic". The DTD is
# fine for a real validating parser, so release 2.1 is checked with the Xerces parser of the JDK (`java`, version 11 or newer).
_JAVA_VALIDATOR = """
import java.io.File;
import java.util.ArrayList;
import java.util.List;
import javax.xml.parsers.DocumentBuilder;
import javax.xml.parsers.DocumentBuilderFactory;
import org.xml.sax.ErrorHandler;
import org.xml.sax.SAXParseException;

public class ValidateDtd {
    public static void main(String[] args) throws Exception {
        DocumentBuilderFactory factory = DocumentBuilderFactory.newInstance();
        factory.setValidating(true);
        DocumentBuilder builder = factory.newDocumentBuilder();
        final List<String> errors = new ArrayList<>();
        builder.setErrorHandler(new ErrorHandler() {
            public void warning(SAXParseException e) {}
            public void error(SAXParseException e) { errors.add("line " + e.getLineNumber() + ": " + e.getMessage()); }
            public void fatalError(SAXParseException e) { errors.add("line " + e.getLineNumber() + ": " + e.getMessage()); }
        });
        try {
            builder.parse(new File(args[0]));
        } catch (SAXParseException e) {
            // already reported by the error handler
        }
        for (String error : errors) System.out.println(error);
    }
}
"""


def _validate_with_java(tree, dtd: Path) -> list[str]:
    """Errors of the tree against a DTD, found by the JDK's validating parser"""
    import shutil
    import subprocess
    import tempfile

    from lxml import etree

    if shutil.which("java") is None:
        raise SchemasNotFound("ONIX 2.1 is validated with the JDK (java 11 or newer, `java ValidateDtd.java`); java was not found")
    doctype = f'<!DOCTYPE ONIXMessage SYSTEM "{dtd.resolve().as_uri()}">'
    data = etree.tostring(tree, doctype=doctype, xml_declaration=True, encoding="UTF-8")
    with tempfile.TemporaryDirectory(prefix="onixdtd-") as work:
        (Path(work) / "ValidateDtd.java").write_text(_JAVA_VALIDATOR, encoding="utf-8")
        (Path(work) / "message.xml").write_bytes(data)
        result = subprocess.run(
            ["java", str(Path(work) / "ValidateDtd.java"), str(Path(work) / "message.xml")],
            capture_output=True, text=True, timeout=180,
        )
    if result.returncode != 0:
        raise RuntimeError(f"java failed: {result.stderr.strip()[-500:]}")
    return result.stdout.splitlines()


def validate_tree(tree) -> list[str]:
    """Error messages of an `lxml` tree against the schema that fits its root element; [] if valid"""
    kind = flavor(tree.getroot())
    if kind == "2.1":
        return _validate_with_java(tree, schema_dir() / kind / _MAIN_FILES[kind])
    schema = _schema(kind)
    if schema.validate(tree):
        return []
    return [f"line {error.line}: {error.message}" for error in schema.error_log]


def validate_file(path: str | Path) -> list[str]:
    """Error messages for an ONIX file; [] if it is valid"""
    from lxml import etree

    return validate_tree(etree.parse(str(path)))


def validate_bytes(data: bytes) -> list[str]:
    from lxml import etree

    return validate_tree(etree.parse(io.BytesIO(data)))
