"""Stored tables: written atomically and once, with their provenance (ticket #120;
spec #108 Implementation Decision 8; AGENTS.md "Writes" and "Provenance"; D107).

A stored table is one JSON file, ``{"provenance": …, "table": …}``. It is written to a
temp file beside its path, flushed, read back and checked, then linked into place with
``link(2)``, which fails if the path exists, so two writers can't both win and an
existing file is never replaced. A second write raises :class:`StoredTableExists` and
leaves the first file as it was. The writer returns the file's SHA-256, which the
freeze file and the results record.

Matched tables (:func:`store_matched_set`) hold the matched set's ``to_dict()``
(hourly pairs, nightly medians, counts and reasons) and record the git commit, the
settings hash, the split file's SHA-256, the input store ids and the raw-file
checksums.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from astroseeing.calibration.matching import MatchedSet
from astroseeing.calibration.split import Split
from astroseeing.provenance import provenance


class StoredTableExists(FileExistsError):
    """A stored table is written once: this one exists already and is left unchanged."""


@dataclass(frozen=True)
class StoredTable:
    path: Path
    sha256: str


def dumps(doc: Any) -> bytes:
    """The stored form: sorted keys, two-space indent, no NaN, a final newline."""
    return (json.dumps(doc, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def write_bytes_once(path: Path, data: bytes) -> str:
    """Write ``data`` to ``path`` atomically and once; return its SHA-256."""
    path = Path(path)
    if path.exists() or path.is_symlink():
        raise StoredTableExists(f"{path} exists: a stored table is written once")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    try:
        with open(tmp, "xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if tmp.read_bytes() != data:
            raise OSError(f"read-back of {tmp} failed")
        try:
            os.link(tmp, path)
        except FileExistsError as e:
            raise StoredTableExists(f"{path} exists: a stored table is written once") from e
    finally:
        tmp.unlink(missing_ok=True)
    return hashlib.sha256(data).hexdigest()


def write_once(path: Path, table: Any, *, provenance: Mapping[str, Any]) -> str:
    """Store ``table`` with its ``provenance`` at ``path``, once; return the SHA-256."""
    return write_bytes_once(path, dumps({"provenance": dict(provenance), "table": table}))


def matched_table_name(ms: MatchedSet, label: str | None = None) -> str:
    """``[label_]site_quantity_role.json``: the label names what else the set depends
    on (the Cₙ² model whose J it holds, in the held-out run)."""
    stem = f"{ms.site.name}_{ms.quantity}_{ms.role}"
    return f"{label}_{stem}.json" if label else f"{stem}.json"


def store_matched_set(
    ms: MatchedSet,
    directory: Path,
    *,
    split: Split,
    store_ids: Sequence[str],
    raw_checksums: Mapping[str, str],
    label: str | None = None,
    extra: Mapping[str, Any] | None = None,
) -> StoredTable:
    """Store a matched set once under ``directory`` with its provenance."""
    settings = ms.settings.as_dict()
    record = provenance(
        settings,
        manifest_ids={"input_store_ids": list(store_ids)},
        extra={
            "split_sha256": split.sha256,
            "split_plan": split.plan,
            "input_store_ids": list(store_ids),
            "raw_file_checksums": dict(sorted(raw_checksums.items())),
            **dict(extra or {}),
        },
    )
    path = Path(directory) / matched_table_name(ms, label)
    return StoredTable(path, write_once(path, ms.to_dict(), provenance=record))
