"""File storage for evidence, uploads and voice notes.

A stored file is addressed by a URI string kept in `evidence.file_uri`:
- `db://<stored_file id>/<sha256>_<name>` bytes live in the `stored_file` table
  (STORAGE_BACKEND=db, used on Render where the disk is wiped on every restart);
- anything else is a path on local disk (STORAGE_BACKEND=disk, and every row written before
  the db backend existed). Reads accept both whatever backend is configured now.

The trailing `<sha256>_<name>` keeps `Path(uri).name` and `name.partition("_")` working for
the classifier and the file-name display, on every OS.
"""

import hashlib
import mimetypes
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.models import StoredFile

DB_PREFIX = "db://"
DEFAULT_MIME = "application/octet-stream"


class StorageError(LookupError):
    """The file does not exist (or is outside the allowed location)."""


def is_db(uri: str | None) -> bool:
    return bool(uri) and uri.startswith(DB_PREFIX)


def safe_name(name: str | None) -> str:
    base = (name or "").replace(chr(92), "/").rsplit("/", 1)[-1].replace(":", "_")[:120]
    return base or "upload"


def display_name(uri: str | None) -> str:
    """The original file name: the part of the stored name after `<sha256>_`."""
    base = (uri or "").replace(chr(92), "/").rsplit("/", 1)[-1]
    return base.partition("_")[2] or base or "file"


def guess_mime(name: str, mime: str | None = None) -> str:
    return (mime or mimetypes.guess_type(name)[0] or DEFAULT_MIME).split(";")[0]


def put(
    data: bytes, mime: str | None, name: str | None, *, scope: str = "",
    session: Session | None = None,
) -> str:
    """Store the bytes and return their URI. `scope` is the disk sub-folder (the bill id).

    With the db backend the row is added to `session` (flushed, committed by the caller); with no
    session it is committed on its own.
    """
    name = safe_name(name)
    digest = hashlib.sha256(data).hexdigest()
    stored_name = f"{digest}_{name}"
    mime = guess_mime(name, mime)
    if settings.storage_backend == "db":
        def add(db: Session) -> str:
            row = StoredFile(mime=mime, name=name, size=len(data), sha256=digest, data=data)
            db.add(row)
            db.flush()
            return f"{DB_PREFIX}{row.id}/{stored_name}"

        if session is not None:
            return add(session)
        with SessionLocal() as own:
            uri = add(own)
            own.commit()
            return uri
    target = settings.upload_path / scope if scope else settings.upload_path
    target.mkdir(parents=True, exist_ok=True)
    dest = target / stored_name
    dest.write_bytes(data)
    return str(dest)


def _db_id(uri: str) -> str:
    return uri[len(DB_PREFIX):].partition("/")[0]


def get(uri: str, *, confine: bool = False) -> tuple[bytes, str]:
    """Return (bytes, mime). `confine` refuses disk paths outside the upload folder."""
    if is_db(uri):
        with SessionLocal() as session:
            row = session.get(StoredFile, _db_id(uri))
            if row is None:
                raise StorageError(uri)
            return row.data, row.mime or DEFAULT_MIME
    path = Path(uri)
    if confine:
        path = path.resolve()
        if not path.is_relative_to(settings.upload_path.resolve()):
            raise StorageError(uri)
    if not path.is_file():
        raise StorageError(uri)
    return path.read_bytes(), guess_mime(path.name)


def read_bytes(uri: str) -> bytes:
    return get(uri)[0]


def read_text(uri: str, encoding: str = "utf-8-sig", errors: str = "replace") -> str:
    return read_bytes(uri).decode(encoding, errors=errors)
