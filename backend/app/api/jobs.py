from __future__ import annotations

import time

from fastapi import APIRouter, HTTPException

from ..database.store import store
from ..services import jobs

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("")
def list_jobs() -> list[dict]:
    return sorted(store.list("jobs"), key=lambda j: j["created_at"], reverse=True)


@router.get("/{job_id}")
def get_job(job_id: str) -> dict:
    job = store.get("jobs", job_id)
    if job is None:
        raise HTTPException(404, f"Job '{job_id}' not found")
    if job.get("result_id"):
        job["result"] = store.get("results", job["result_id"])
    return job


@router.get("/{job_id}/status")
def job_status(job_id: str) -> dict:
    job = get_job(job_id)
    return {k: job.get(k) for k in ("job_id", "status", "progress", "message", "error_message", "result_id")}


@router.post("/selftest")
def selftest() -> dict:
    """Runs a 3-second job that only checks the job system itself (no science)."""
    def run(progress):
        for i in range(1, 4):
            time.sleep(1)
            progress(i * 33.3, f"Self-test step {i} of 3")
        return {"result_metadata": {"note": "Job system self-test only; no analysis was run."}}

    return jobs.submit("system_selftest", None, {}, run)
