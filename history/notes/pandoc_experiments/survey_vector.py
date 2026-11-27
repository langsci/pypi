"""What are the WMF/EMF pictures and OLE objects of the odt corpus made of? (is a conversion to TikZ/pgfplots conceivable?)

    python survey_vector.py [--corpus test_input] > survey_vector.jsonl; then summarised on stdout by the second half.

For every file in `Pictures/` and `ObjectReplacements/` of every odt: the format (by magic number, not by suffix), and for WMF/EMF the kinds of drawing records it holds:
bitmap (raster image inside the metafile), vector (lines, polygons, curves, rectangles, ellipses), text (text records), other. For every `Object N/` directory: the root
element of its content.xml (math, chart, table, text document) or `ole` for a binary object.
"""
import argparse, collections, json, struct, sys, zipfile
from pathlib import Path
from lxml import etree

WMF_BITMAP = {0x0F43, 0x0B41, 0x0940, 0x0922, 0x0B23, 0x0D32, 0x0F40}
WMF_VECTOR = {0x0325, 0x0324, 0x0538, 0x041B, 0x0418, 0x0213, 0x0214, 0x0817, 0x081A, 0x0619, 0x061C, 0x061D, 0x0626, 0x0627, 0x041F}
WMF_TEXT = {0x0521, 0x0A32, 0x0104}
EMF_BITMAP = {76, 77, 78, 79, 80, 81, 114, 116}
EMF_VECTOR = {2, 3, 4, 5, 6, 7, 8, 9, 42, 43, 44, 45, 46, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100}
EMF_TEXT = {83, 84, 108}


def sniff(data: bytes) -> str:
    if data[:4] == b"\xd7\xcd\xc6\x9a" or data[:6] in (b"\x01\x00\x09\x00\x00\x03", b"\x02\x00\x09\x00\x00\x03"):
        return "wmf"
    if len(data) > 44 and data[40:44] == b" EMF":
        return "emf"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:4] in (b"GIF8",):
        return "gif"
    if data[:4] == b"%PDF":
        return "pdf"
    if data[:5] == b"<?xml" or data[:4] == b"<svg":
        return "svg" if b"<svg" in data[:600] else "xml"
    if data[:2] == b"BM":
        return "bmp"
    if data[:4] == b"\xd0\xcf\x11\xe0":
        return "ole2"
    return "other"


def wmf_kinds(data: bytes) -> collections.Counter:
    kinds = collections.Counter()
    pos = 22 if data[:4] == b"\xd7\xcd\xc6\x9a" else 0
    pos += 18
    while pos + 6 <= len(data):
        size, func = struct.unpack_from("<IH", data, pos)
        if size < 3:
            break
        kinds["bitmap" if func in WMF_BITMAP else "vector" if func in WMF_VECTOR else "text" if func in WMF_TEXT else "other"] += 1
        if func == 0:
            break
        pos += size * 2
    return kinds


def emf_kinds(data: bytes) -> collections.Counter:
    kinds = collections.Counter()
    pos = 0
    while pos + 8 <= len(data):
        kind, size = struct.unpack_from("<II", data, pos)
        if size < 8:
            break
        kinds["bitmap" if kind in EMF_BITMAP else "vector" if kind in EMF_VECTOR else "text" if kind in EMF_TEXT else "other"] += 1
        if kind == 14:
            break
        pos += size
    return kinds


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", type=Path, default=Path(__file__).parents[3] / "test_input")
    options = parser.parse_args()
    for odt in sorted((options.corpus / "odt").glob("*.odt")):
        try:
            z = zipfile.ZipFile(odt)
        except zipfile.BadZipFile:
            continue
        for name in z.namelist():
            row = None
            if name.startswith(("Pictures/", "ObjectReplacements/")) and not name.endswith("/"):
                data = z.read(name)
                fmt = sniff(data)
                kinds = wmf_kinds(data) if fmt == "wmf" else emf_kinds(data) if fmt == "emf" else collections.Counter()
                drawing = [k for k in ("bitmap", "vector", "text") if kinds[k]]
                row = {"odt": odt.name, "name": name, "format": fmt, "bytes": len(data), "records": dict(kinds), "content": "+".join(drawing)}
            elif name.endswith("/content.xml") and name.startswith("Object "):
                try:
                    root = etree.fromstring(z.read(name), parser=etree.XMLParser(resolve_entities=False, huge_tree=True, recover=True))
                    row = {"odt": odt.name, "name": name, "format": "object", "root": etree.QName(root).localname, "ns": etree.QName(root).namespace}
                except Exception:  # noqa: BLE001
                    row = {"odt": odt.name, "name": name, "format": "object", "root": "unreadable"}
            elif name.startswith("Object ") and "/" not in name and not name.endswith("/"):
                row = {"odt": odt.name, "name": name, "format": "ole-binary", "kind": sniff(z.read(name)), "bytes": z.getinfo(name).file_size}
            if row:
                print(json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    main()
