"""
groma.stores.records
======================
Records kept one per file (#352), so two clones that add or change different ones merge without a conflict.

A folder can have an older single file with all records in it (``legacy``). It is still read, and is split into
the folder the first time something is written, or by ``req migrate``. Reading never writes.
"""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

from groma.storage import FileStorage, Storage

log = logging.getLogger(__name__)
Record = dict[str, Any]

_PLAIN = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
_RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)")   # Windows cannot have files with these names


def file_name(key: str) -> str:
    """A file name for ``key`` on every system: itself when it is plain, else a readable part and a hash, so
    ``Bob`` and ``bob``, or ``a/b`` and ``a.b``, never share a file and nothing leaves the folder."""
    if _PLAIN.fullmatch(key) and not _RESERVED.fullmatch(key):
        return key
    readable = re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")[:40]
    return f"{readable or 'x'}-{hashlib.sha256(key.encode('utf-8')).hexdigest()[:10]}"


class RecordFolder:
    def __init__(self, folder: Path, key: str, *, legacy: Optional[Path] = None,
                 unpack: Callable[[Any], Iterable[Record]] = lambda data: data if isinstance(data, list) else [],
                 storage: Optional[Storage] = None) -> None:
        self.folder, self.key, self.legacy, self.unpack = folder, key, legacy, unpack
        self.storage: Storage = storage or FileStorage()

    def path(self, key: str) -> Path:
        return self.folder / f"{file_name(key)}.yaml"

    def _old(self) -> list[Record]:
        if self.legacy is None or not self.storage.exists(self.legacy):
            return []
        return [dict(r) for r in self.unpack(self.storage.read(self.legacy)) if isinstance(r, dict) and r.get(self.key)]

    def all(self) -> list[Record]:
        """Every record, in no particular order. One that cannot be read (say, with a merge conflict in it) is
        left out and logged, so it does not hide the others."""
        rows: dict[str, Record] = {}
        try:
            rows.update((str(r[self.key]), r) for r in self._old())
        except Exception as exc:
            log.warning("Could not read %s: %s", self.legacy, exc)
        for path in self.storage.list_yaml(self.folder):
            try:
                row = self.storage.read(path)
                rows[str(row[self.key])] = dict(row)
            except Exception as exc:
                log.warning("Could not read %s: %s", path, exc)
        return list(rows.values())

    def get(self, key: str) -> Optional[Record]:
        return next((r for r in self.all() if str(r[self.key]) == key), None)

    def put(self, row: Record) -> None:
        self.split()
        self.storage.write(self.path(str(row[self.key])), row)

    def delete(self, key: str) -> bool:
        if self.get(key) is None:
            return False
        self.split()
        self.storage.delete(self.path(key))
        return True

    def split(self) -> int:
        """Move the records of the old single file into the folder. A file that cannot be read is an error, and
        stays as it is: carrying on would lose what is in it."""
        if self.legacy is None or not self.storage.exists(self.legacy):
            return 0
        rows = self._old()
        for row in rows:
            path = self.path(str(row[self.key]))
            if not self.storage.exists(path):   # newer than the old file
                self.storage.write(path, row)
        self.storage.delete(self.legacy)
        return len(rows)
