"""Background jobs: long analyses run in a worker thread, never inside an HTTP request.

One worker at a time, because the laptop has 7.4 GB RAM.
A job function receives `progress(percent, message)` and returns a JSON-able result dict.
"""
from __future__ import annotations

import logging
import traceback
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from ..database.store import new_id, now_iso, store

log = logging.getLogger("tumorspot.jobs")
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="job")

ProgressFn = Callable[[float, str], None]
JobFn = Callable[[ProgressFn], dict[str, Any]]


def submit(analysis_type: str, dataset_id: str | None, parameters: dict[str, Any], fn: JobFn) -> dict:
    job = {
        "job_id": new_id("job"),
        "dataset_id": dataset_id,
        "analysis_type": analysis_type,
        "parameters": parameters,
        "status": "queued",
        "progress": 0.0,
        "message": "Waiting for the worker",
        "error_message": None,
        "result_id": None,
        "created_at": now_iso(),
        "started_at": None,
        "completed_at": None,
    }
    store.insert("jobs", job, "job_id")
    _executor.submit(_run, job["job_id"], fn)
    return job


def _run(job_id: str, fn: JobFn) -> None:
    def progress(percent: float, message: str) -> None:
        store.update("jobs", job_id, progress=round(float(percent), 1), message=message)

    store.update("jobs", job_id, status="running", started_at=now_iso(), message="Started")
    job = store.get("jobs", job_id)
    try:
        output = fn(progress)
        result = {
            "result_id": new_id("res"),
            "job_id": job_id,
            "dataset_id": job["dataset_id"],
            "analysis_type": job["analysis_type"],
            "metrics": output.get("metrics", {}),
            "visualization_paths": output.get("visualization_paths", []),
            "result_metadata": output.get("result_metadata", {}),
            "created_at": now_iso(),
        }
        store.insert("results", result, "result_id")
        store.update("jobs", job_id, status="completed", progress=100.0, message="Finished",
                     result_id=result["result_id"], completed_at=now_iso())
    except Exception as exc:  # recorded on the job so the UI can show it (PRD 11.3)
        log.exception("Job %s failed", job_id)
        store.update("jobs", job_id, status="failed", error_message=f"{type(exc).__name__}: {exc}",
                     message="Failed", completed_at=now_iso(), traceback=traceback.format_exc()[-4000:])


def mark_interrupted_jobs() -> None:
    """Jobs left 'running' by a previous server process can never finish; say so."""
    for job in store.list("jobs"):
        if job["status"] in ("queued", "running"):
            store.update("jobs", job["job_id"], status="failed", message="Interrupted",
                         error_message="The server stopped before this job finished. Please run it again.")
