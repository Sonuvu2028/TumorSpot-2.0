"""Reports API (PRD section 10 / module 5)."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..database.store import new_id, now_iso, store
from ..services import jobs

router = APIRouter(prefix="/api/reports", tags=["reports"])

ANALYSES = ["spatial_analysis", "tumourspot_training", "histopathology_training", "histopathology_inference",
            "multimodal_integration"]


@router.get("/status")
def status() -> dict:
    return {"module": "Research reports", "implemented": True}


@router.post("/generate")
def generate() -> dict:
    report_id = new_id("report")

    def work(progress):
        from ..services.report_generation.pdf_report import build
        path = build(progress, report_id)
        used = [r["job_id"] for r in store.list("results") if r["analysis_type"] in ANALYSES]
        store.insert("reports", {"report_id": report_id, "dataset_id": "multiple", "analysis_job_ids": used,
                                 "report_path": str(path), "report_type": "pdf", "generated_at": now_iso()}, "report_id")
        return {"result_metadata": {"report_id": report_id, "report_path": str(path)}}

    return jobs.submit("report_generation", None, {"report_id": report_id}, work)


@router.get("")
def list_reports() -> list[dict]:
    return sorted(store.list("reports"), key=lambda r: r["generated_at"], reverse=True)


@router.get("/{report_id}")
def get_report(report_id: str) -> dict:
    r = store.get("reports", report_id)
    if r is None:
        raise HTTPException(404, f"No report '{report_id}'")
    return r


@router.get("/{report_id}/download")
def download(report_id: str) -> FileResponse:
    r = get_report(report_id)
    p = Path(r["report_path"])
    if not p.exists():
        raise HTTPException(404, "Report file is missing on disk.")
    return FileResponse(p, media_type="application/pdf", filename=f"TumorSpot_{report_id}.pdf")
