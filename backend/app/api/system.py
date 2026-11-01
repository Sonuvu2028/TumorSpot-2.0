"""Health, overview numbers and settings. All numbers come from the store or the disk."""
from __future__ import annotations

import importlib.metadata as md
import platform

from fastapi import APIRouter

from ..config import APP_NAME, DISCLAIMER, MAX_UPLOAD_MB, PROJECT_ROOT, RANDOM_SEED, TAGLINE
from ..database.store import store
from ..services import dataset_registry

router = APIRouter(prefix="/api", tags=["system"])

PACKAGES = ["fastapi", "scanpy", "squidpy", "anndata", "torch", "torchvision", "scikit-learn", "numpy", "pandas"]


def software_versions() -> dict[str, str]:
    versions = {"python": platform.python_version()}
    for p in PACKAGES:
        try:
            versions[p] = md.version(p)
        except md.PackageNotFoundError:
            versions[p] = "not installed"
    return versions


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "app": APP_NAME}


@router.get("/overview")
def overview() -> dict:
    datasets = dataset_registry.refresh() + [d for d in store.list("datasets") if not d.get("builtin")]
    jobs = store.list("jobs")
    # Spots analysed = latest completed analysis per (dataset, sample), so re-runs are not double counted.
    latest: dict[tuple, dict] = {}
    for r in store.list("results", analysis_type="spatial_analysis"):
        key = (r["dataset_id"], r["result_metadata"].get("sample_id"))
        if key not in latest or r["created_at"] > latest[key]["created_at"]:
            latest[key] = r
    spots = sum(int(r["metrics"].get("n_spots", 0)) for r in latest.values())
    genes = max((int(r["metrics"].get("n_genes", 0)) for r in latest.values()), default=0)
    return {
        "app": APP_NAME,
        "tagline": TAGLINE,
        "disclaimer": DISCLAIMER,
        "datasets_total": len(datasets),
        "datasets_available": sum(d["validation_status"] == "available" for d in datasets),
        "spatial_spots_analysed": spots,
        "max_genes_in_a_dataset": genes,
        "jobs_total": len(jobs),
        "jobs_completed": sum(j["status"] == "completed" for j in jobs),
        "jobs_running": sum(j["status"] in ("queued", "running") for j in jobs),
        "jobs_failed": sum(j["status"] == "failed" for j in jobs),
        "trained_models": len(store.list("models")),
        "reports": len(store.list("reports")),
        "recent_jobs": sorted(jobs, key=lambda j: j["created_at"], reverse=True)[:6],
    }


@router.get("/models")
def list_models() -> list[dict]:
    """Model registry (PRD 9.5): every trained model with its checkpoint and evaluation metrics."""
    return sorted(store.list("models"), key=lambda m: m["model_version"], reverse=True)


@router.get("/settings")
def settings() -> dict:
    return {
        "project_root": str(PROJECT_ROOT),
        "storage": "JSON document store (data/db/*.json); MongoDB-compatible fields, see docs",
        "compute": "CPU only",
        "random_seed": RANDOM_SEED,
        "max_upload_mb": MAX_UPLOAD_MB,
        "software_versions": software_versions(),
        "disclaimer": DISCLAIMER,
    }
