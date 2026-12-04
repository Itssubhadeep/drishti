"""Evidence integrity helpers.

Every collected record is serialised to canonical JSON (sorted keys, no extra
whitespace, UTF-8) and hashed with SHA-256. The same record always gives the
same hash, so any later change to stored evidence is detectable.
"""
import hashlib
import json
from typing import Any


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def sha256_hex(data: str | bytes) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def hash_record(obj: Any) -> str:
    return sha256_hex(canonical_json(obj))
