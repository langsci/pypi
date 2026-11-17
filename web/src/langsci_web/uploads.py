"""Checks for everything that comes from the browser: names, sizes, and the structure of an odt file.

Nothing from the client is used as a path. Uploads are stored under fixed names inside a job directory; the client's file
name is only shown, after `display_name`.
"""

import re
import zipfile
from pathlib import Path, PurePosixPath

ODT_MIMETYPE = b"application/vnd.oasis.opendocument.text"


class UserError(Exception):
    """A problem the user can understand and fix; `message` is shown as it is, `status` is the HTTP status"""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def display_name(filename: str | None, limit: int = 80) -> str:
    """A harmless version of a client file name for display: ASCII letters, digits, `.`, `-`, `_` only, at most `limit` characters"""
    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name).strip("._") or "upload"
    return name[:limit]


def save_upload(storage, destination: Path, max_bytes: int) -> int:
    """Write an uploaded file (werkzeug `FileStorage`) to `destination`; returns its size.

    The request is limited by MAX_CONTENT_LENGTH before this is called; the size is checked again, on disk."""
    if storage is None or not getattr(storage, "filename", ""):
        raise UserError("You did not choose a file.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    storage.save(destination)
    size = destination.stat().st_size
    if size == 0:
        raise UserError("The file is empty.")
    if size > max_bytes:
        destination.unlink()
        raise UserError(f"The file is too large (limit {max_bytes // (1024 * 1024)} MB).", 413)
    return size


def check_suffix(filename: str | None, accepted) -> str:
    """The lower-case suffix of the client's file name if it is one of `accepted`, else a UserError saying what is accepted"""
    suffix = Path(display_name(filename)).suffix.lower()
    if suffix not in accepted:
        raise UserError(
            f"Files of type {suffix or '(none)'} are not accepted. Export your file to one of these formats first: "
            f"{', '.join(sorted(accepted))}."
        )
    return suffix


def read_text(raw: bytes | str, max_bytes: int, what: str = "The text") -> str:
    """Decode pasted or uploaded text (UTF-8); refuses control bytes and anything over the limit"""
    data = raw.encode("utf-8") if isinstance(raw, str) else raw
    if len(data) > max_bytes:
        raise UserError(f"{what} is too long (limit {max_bytes // 1024} KB).", 413)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise UserError(f"{what} is not valid UTF-8. Save the file as UTF-8 and try again.") from None
    if "\x00" in text:
        raise UserError(f"{what} contains binary data.")
    return text


def validate_odt(path: Path, max_uncompressed: int, max_entries: int, max_ratio: int) -> None:
    """Refuse a file that is not a well-formed OpenDocument text before any converter sees it.

    Checks: it is a zip; the `mimetype` entry says OpenDocument text; the number of entries, the total uncompressed size and the
    ratio per entry are within the limits (zip bombs); no entry name is absolute or climbs out with `..`."""
    if not zipfile.is_zipfile(path):
        raise UserError("This is not an OpenDocument (odt) file. In LibreOffice or Word, use Save as ... OpenDocument Text.")
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            if len(infos) > max_entries:
                raise UserError("The file has too many parts to be a normal document.")
            total = 0
            for info in infos:
                name = PurePosixPath(info.filename.replace("\\", "/"))
                if name.is_absolute() or ".." in name.parts:
                    raise UserError("The file contains unsafe part names.")
                total += info.file_size
                if info.compress_size and info.file_size / info.compress_size > max_ratio and info.file_size > 1024 * 1024:
                    raise UserError("The file is compressed suspiciously well and was refused.")
            if total > max_uncompressed:
                raise UserError("The document is too large when unpacked.", 413)
            try:
                mimetype = archive.read("mimetype")
            except KeyError:
                raise UserError("This is not an OpenDocument (odt) file: the mimetype entry is missing.") from None
            if mimetype.strip() != ODT_MIMETYPE:
                raise UserError("This is not an OpenDocument text file (odt).")
    except zipfile.BadZipFile:
        raise UserError("The odt file is damaged.") from None
