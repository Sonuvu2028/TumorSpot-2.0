"""Small JSON document store standing in for MongoDB.

One JSON file per collection, same fields as the PRD tables (section 9).
Large data (matrices, images, models) stays on disk; documents only hold paths.
Swapping to MongoDB later means re-implementing this class with the same methods.
"""
from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import DB_DIR

COLLECTIONS = ("datasets", "jobs", "results", "models", "reports")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


class JSONStore:
    def __init__(self, folder: Path = DB_DIR):
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._data: dict[str, dict[str, dict]] = {}
        for name in COLLECTIONS:
            path = self._path(name)
            self._data[name] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def _path(self, name: str) -> Path:
        return self.folder / f"{name}.json"

    def _save(self, name: str) -> None:
        tmp = self._path(name).with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data[name], indent=2, default=str), encoding="utf-8")
        tmp.replace(self._path(name))

    def insert(self, name: str, doc: dict[str, Any], key: str) -> dict:
        with self._lock:
            self._data[name][doc[key]] = doc
            self._save(name)
            return dict(doc)

    def upsert(self, name: str, doc_id: str, doc: dict[str, Any]) -> dict:
        with self._lock:
            merged = {**self._data[name].get(doc_id, {}), **doc}
            self._data[name][doc_id] = merged
            self._save(name)
            return dict(merged)

    def update(self, name: str, doc_id: str, **fields: Any) -> dict | None:
        with self._lock:
            if doc_id not in self._data[name]:
                return None
            self._data[name][doc_id].update(fields)
            self._save(name)
            return dict(self._data[name][doc_id])

    def get(self, name: str, doc_id: str) -> dict | None:
        with self._lock:
            doc = self._data[name].get(doc_id)
            return dict(doc) if doc else None

    def list(self, name: str, **filters: Any) -> list[dict]:
        with self._lock:
            docs = [dict(d) for d in self._data[name].values()]
        return [d for d in docs if all(d.get(k) == v for k, v in filters.items())]

    def delete(self, name: str, doc_id: str) -> bool:
        with self._lock:
            if self._data[name].pop(doc_id, None) is None:
                return False
            self._save(name)
            return True


store = JSONStore()
