from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..database.store import store
from ..services import dataset_registry

router = APIRouter(prefix="/api/datasets", tags=["datasets"])


@router.get("")
def list_datasets() -> list[dict]:
    dataset_registry.refresh()
    return sorted(store.list("datasets"), key=lambda d: (not d.get("builtin"), d["dataset_id"]))


@router.get("/{dataset_id}")
def get_dataset(dataset_id: str) -> dict:
    doc = store.get("datasets", dataset_id)
    if doc is None:
        raise HTTPException(404, f"Dataset '{dataset_id}' not found")
    return doc


@router.delete("/{dataset_id}")
def delete_dataset(dataset_id: str) -> dict:
    doc = store.get("datasets", dataset_id)
    if doc is None:
        raise HTTPException(404, f"Dataset '{dataset_id}' not found")
    if doc.get("builtin"):
        # PRD 11.3: preserve raw input files; built-in public datasets are never deleted from the app.
        raise HTTPException(400, "Built-in public datasets cannot be deleted from the app.")
    store.delete("datasets", dataset_id)
    return {"deleted": dataset_id}
