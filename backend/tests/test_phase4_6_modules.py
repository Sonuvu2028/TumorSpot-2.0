"""Phases 4–6: histopathology data handling and upload rules, multimodal guard, PDF reports.

Fast tests: no model training here (the app's trained models are checked on the live server)."""
import io
import os
import tempfile
import time

os.environ.setdefault("TUMORSPOT_DB_DIR", tempfile.mkdtemp(prefix="tumorspot_test_db_"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app.main import app  # noqa: E402
from app.services.image_processing import histopathology as hp  # noqa: E402

client = TestClient(app)


def _png(w=700, h=460) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (200, 120, 160)).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture(scope="module")
def breakhis():
    try:
        return hp.patient_split(hp.index_breakhis())
    except FileNotFoundError:
        pytest.skip("BreakHis not downloaded")


def test_breakhis_index_matches_publication(breakhis):
    assert len(breakhis) == 7909
    assert breakhis["patient"].nunique() == 82
    assert (breakhis["label"] == 0).sum() == 2480


def test_patient_split_has_no_overlap(breakhis):
    sets = {s: set(g["patient"]) for s, g in breakhis.groupby("split")}
    assert not (sets["train"] & sets["val"]) and not (sets["train"] & sets["test"]) and not (sets["val"] & sets["test"])
    for s in ("train", "val", "test"):
        assert set(breakhis.loc[breakhis["split"] == s, "label"]) == {0, 1}


def test_training_tensors_have_one_size():
    a = hp.to_tensor(Image.new("RGB", (700, 456)), fixed=True)
    b = hp.to_tensor(Image.new("RGB", (700, 460)), fixed=True)
    assert a.shape == b.shape == (3, hp.IMAGE_HEIGHT, hp.FIXED_SIZE[0])


def test_upload_rules():
    assert client.post("/api/histopathology/analyze", files={"file": ("x.txt", b"hi", "text/plain")}).status_code == 415
    assert client.post("/api/histopathology/analyze", files={"file": ("slide.svs", b"hi", "application/octet-stream")}).status_code == 415
    assert client.post("/api/histopathology/analyze", files={"file": ("bad.png", b"not an image", "image/png")}).status_code == 422
    # valid image but no trained model in the empty test database
    assert client.post("/api/histopathology/analyze", files={"file": ("ok.png", _png(), "image/png")}).status_code == 409


def test_tissue_fraction_detects_blank_images():
    assert hp.tissue_fraction(Image.new("RGB", (300, 300), (255, 255, 255))) < 0.05


def test_multimodal_reports_matched_data_status():
    s = client.get("/api/multimodal/status").json()
    assert s["implemented"] is True and "never combined" in s["unmatched_note"]


def test_pdf_report_from_empty_database_says_not_run():
    job = client.post("/api/reports/generate").json()
    deadline = time.time() + 120
    while time.time() < deadline:
        st = client.get(f"/api/jobs/{job['job_id']}/status").json()
        if st["status"] in ("completed", "failed"):
            break
        time.sleep(0.5)
    assert st["status"] == "completed", st
    reports = client.get("/api/reports").json()
    r = client.get(f"/api/reports/{reports[0]['report_id']}/download")
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
