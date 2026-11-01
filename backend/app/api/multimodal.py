"""Multimodal API (PRD section 10). Only runs on spatially matched data."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..config import DATA_DIR
from ..database.store import store
from ..services import jobs
from ..services.multimodal import integration as mm

router = APIRouter(prefix="/api/multimodal", tags=["multimodal"])


@router.get("/status")
def status() -> dict:
    return {"module": "Multimodal integration", "implemented": True, **mm.availability()}


@router.post("/register")
@router.post("/extract-features")
@router.post("/train")
def run() -> dict:
    """Registration check, feature extraction, fusion and evaluation run as one job (PRD endpoints share it)."""
    av = mm.availability()
    if not av["available"]:
        raise HTTPException(409, f"Multimodal analysis is disabled: {av['reason']}")
    holder: dict = {}
    job = jobs.submit("multimodal_integration", "10x_breast_block_a_s1", {"cv": "spatial blocks"},
                      lambda progress: mm.run(progress, holder["job_id"]))
    holder["job_id"] = job["job_id"]
    return job


def _latest() -> dict:
    results = sorted(store.list("results", analysis_type="multimodal_integration"), key=lambda r: r["created_at"], reverse=True)
    if not results:
        raise HTTPException(404, "No multimodal analysis has been run yet.")
    return results[0]


@router.get("/results/latest")
def latest() -> dict:
    r = _latest()
    m = r["result_metadata"]
    df = pd.read_csv(m["spots_path"])
    return {**m, "job_id": r["job_id"], "created_at": r["created_at"],
            "spots": {c: df[c].round(4).tolist() for c in df.columns}}


@router.get("/results/{job_id}")
def result(job_id: str) -> dict:
    r = _latest()
    if r["job_id"] != job_id:
        raise HTTPException(404, "Only the latest multimodal result is kept available.")
    return latest()


@router.get("/image")
def image() -> FileResponse:
    p = Path(_latest()["result_metadata"]["image_path"]).resolve()
    if not p.is_relative_to(DATA_DIR.resolve()):
        raise HTTPException(403, "File outside the data folder.")
    return FileResponse(p)
