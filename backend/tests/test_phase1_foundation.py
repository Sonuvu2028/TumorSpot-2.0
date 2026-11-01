"""Phase 1: API foundation, JSON store and background jobs."""
import os
import tempfile
import time

os.environ["TUMORSPOT_DB_DIR"] = tempfile.mkdtemp(prefix="tumorspot_test_db_")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_datasets_are_registered_with_real_status():
    r = client.get("/api/datasets")
    assert r.status_code == 200
    ids = {d["dataset_id"] for d in r.json()}
    assert {"wu2021_breast_visium", "breakhis", "10x_breast_block_a_s1"} <= ids
    for d in r.json():
        assert d["cancer_type"] == "Breast"
        assert d["validation_status"] in {"available", "partial", "missing"}


def test_builtin_dataset_cannot_be_deleted():
    assert client.delete("/api/datasets/breakhis").status_code == 400


def test_unknown_dataset_is_404():
    assert client.get("/api/datasets/nope").status_code == 404


def test_overview_counts_are_numbers():
    o = client.get("/api/overview").json()
    for key in ("datasets_total", "jobs_total", "trained_models", "spatial_spots_analysed"):
        assert isinstance(o[key], int)
    assert "not intended to replace" in o["disclaimer"]


def test_every_module_reports_its_status():
    for key in ("spatial", "tumourspot", "histopathology", "multimodal", "reports"):
        body = client.get(f"/api/{key}/status").json()
        assert body["implemented"] is True


def test_background_job_runs_to_completion():
    job = client.post("/api/jobs/selftest").json()
    deadline = time.time() + 15
    status = None
    while time.time() < deadline:
        status = client.get(f"/api/jobs/{job['job_id']}/status").json()
        if status["status"] in ("completed", "failed"):
            break
        time.sleep(0.3)
    assert status["status"] == "completed"
    assert status["progress"] == 100.0
    full = client.get(f"/api/jobs/{job['job_id']}").json()
    assert full["result"]["analysis_type"] == "system_selftest"
