"""The ONIX validator (langsci.catalog.export.onixvalidate): flavor detection offline, the checks themselves when the
EDItEUR schemas are available (LANGSCI_ONIX_SCHEMAS or ~/.cache/langsci/onix; `validate_onix.py --fetch` downloads them)."""

import subprocess
import sys
from pathlib import Path

import pytest

lxml = pytest.importorskip("lxml")
from lxml import etree  # noqa: E402

from langsci.catalog.export import onixvalidate  # noqa: E402

SCRIPT = Path(__file__).parent.parent / "scripts" / "exports" / "validate_onix.py"
needs_schemas = pytest.mark.skipif(not onixvalidate.schemas_available(), reason="EDItEUR ONIX schemas not available (validate_onix.py --fetch)")


def root_of(text: str):
    return etree.fromstring(text.encode())


@pytest.mark.parametrize(
    "text, expected",
    [
        (f'<ONIXMessage release="3.0" xmlns="{onixvalidate.NS_30}"/>', "3.0"),
        ('<ONIXMessage release="3.0"/>', "3.0-dtd"),
        (f'<ONIXmessage release="3.1" xmlns="{onixvalidate.NS_31_SHORT}"/>', "3.1"),
        (f'<ONIXMessage release="3.1" xmlns="{onixvalidate.NS_31}"/>', "3.1-reference"),
        (f'<ONIXmessage release="3.0" xmlns="{onixvalidate.NS_30_SHORT}"/>', "3.0-short"),
        ('<ONIXMessage release="2.1"/>', "2.1"),
    ],
)
def test_flavor_is_chosen_by_root_element_and_release(text, expected):
    assert onixvalidate.flavor(root_of(text)) == expected


@pytest.mark.parametrize("text", ['<ONIXMessage release="4.0"/>', '<ONIXmessage release="3.1"/>', "<html/>"])
def test_unknown_flavors_are_refused(text):
    with pytest.raises(ValueError, match="unknown ONIX flavor"):
        onixvalidate.flavor(root_of(text))


def test_missing_schemas_are_reported_with_the_way_to_get_them(tmp_path, monkeypatch):
    monkeypatch.setenv(onixvalidate.ENV, str(tmp_path))
    assert not onixvalidate.schemas_available()
    with pytest.raises(onixvalidate.SchemasNotFound, match="fetch"):
        onixvalidate.schema_dir()


@needs_schemas
def test_a_message_without_product_is_invalid_and_errors_are_readable(tmp_path):
    message = tmp_path / "empty.xml"
    message.write_text(f'<ONIXMessage release="3.0" xmlns="{onixvalidate.NS_30}"><Header/></ONIXMessage>', encoding="utf-8")
    errors = onixvalidate.validate_file(message)
    assert errors and errors[0].startswith("line ")


@needs_schemas
def test_script_reports_invalid_files_and_exit_status(tmp_path):
    bad = tmp_path / "bad.xml"
    bad.write_text('<ONIXMessage release="2.1"><Header/></ONIXMessage>', encoding="utf-8")
    result = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path)], capture_output=True, text=True)
    assert result.returncode == 1 and f"INVALID {bad}" in result.stdout and "0 of 1 files valid" in result.stdout


def test_script_help_and_usage_error(tmp_path):
    assert subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True).returncode == 0
    nothing = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True)
    assert nothing.returncode == 2 and "usage" in nothing.stderr
