"""Bounded config reads and same-directory atomic replacement, without raw error text."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .types import HarnessError

MAX_CONFIG_BYTES = 16 * 1024 * 1024


def assert_regular(path: Path) -> None:
    for ancestor in (path, *path.parents):
        if ancestor.is_symlink() or ancestor.is_junction():
            raise HarnessError("unsafe_path", "Symbolic links and junctions are not managed", path)
    if path.exists() and not path.is_file():
        raise HarnessError("unsafe_path", "Configuration path is not a regular file", path)


def read_text(path: Path) -> str | None:
    assert_regular(path)
    try:
        if not path.exists():
            return None
        if path.stat().st_size > MAX_CONFIG_BYTES:
            raise HarnessError("file_too_large", "Configuration exceeds the supported size", path)
        return path.read_bytes().decode("utf-8")
    except UnicodeError:
        raise HarnessError("invalid_encoding", "Configuration must use UTF-8", path) from None
    except OSError:
        raise HarnessError("file_unavailable", "Configuration could not be read", path) from None


def write_text(path: Path, text: str | None) -> None:
    assert_regular(path)
    if text is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".ferry-{uuid4().hex}.tmp")
    try:
        with temporary.open("xb") as stream:
            stream.write(text.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def exclusive_lock(path: Path) -> Iterator[None]:
    import msvcrt

    path.parent.mkdir(parents=True, exist_ok=True)
    assert_regular(path)
    with path.open("a+b") as stream:
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise HarnessError(
                "operation_busy", "Another Harness operation is in progress"
            ) from None
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
