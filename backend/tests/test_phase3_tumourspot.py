"""Phase 3: TumourSpot labels, leave-one-patient-out training and prediction on a new sample."""
import os
import tempfile
import time

os.environ.setdefault("TUMORSPOT_DB_DIR", tempfile.mkdtemp(prefix="tumorspot_test_db_"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database.store import store  # noqa: E402
from app.main import app  # noqa: E402
from app.services.tumourspot.model import WU_PATIENTS, WU_ROOT, labels_from_annotation  # noqa: E402

client = TestClient(app)


def test_annotation_rules():
    assert labels_from_annotation("Invasive cancer + stroma + lymphocytes") == (1, 1, 1)
    assert labels_from_annotation("DCIS") == (1, 0, 0)
    assert labels_from_annotation("Normal + stroma + lymphocytes") == (0, 1, 1)
    assert labels_from_annotation("TLS") == (0, 0, 1)
    assert labels_from_annotation("Adipose tissue") == (0, 0, 0)
    for excluded in ("Artefact", "Uncertain", "", "NA", "Unlabelled"):
        assert labels_from_annotation(excluded) is None


def _wait(job_id: str, timeout: float = 900) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        s = client.get(f"/api/jobs/{job_id}/status").json()
        if s["status"] in ("completed", "failed"):
            return s
        time.sleep(2)
    raise TimeoutError(job_id)


@pytest.fixture(scope="module")
def evaluation():
    if not (WU_ROOT / "metadata").exists():
        pytest.skip("Wu 2021 data not downloaded")
    job = client.post("/api/tumourspot/train").json()
    assert _wait(job["job_id"])["status"] == "completed"
    return client.get("/api/tumourspot/evaluations/latest").json()


def test_every_patient_is_held_out_once(evaluation):
    rows = [r for r in evaluation["per_patient"] if r["variant"] == evaluation["chosen_variant"]]
    assert {r["patient"] for r in rows} == set(WU_PATIENTS)
    for r in rows:
        assert r["auroc"] is None or 0 <= r["auroc"] <= 1


def test_model_is_registered_and_predicts_new_sample(evaluation):
    assert any(m["model_type"] == "spatial_multilabel" for m in store.list("models"))
    assert client.get("/api/overview").json()["trained_models"] >= 1
    job = client.post("/api/tumourspot/predict", json={"dataset_id": "10x_breast_ffpe", "sample_id": "10x_breast_ffpe"}).json()
    assert _wait(job["job_id"])["status"] == "completed"
    pred = client.get(f"/api/tumourspot/predictions/{job['job_id']}").json()
    n = pred["n_spots"]
    assert len(pred["spots"]["p_tumour"]) == n
    assert all(0 <= p <= 1 for p in pred["spots"]["p_immune"])
    assert "No expert labels" in pred["warning"]


def test_held_out_maps_have_truth_and_probabilities(evaluation):
    pid = WU_PATIENTS[-1]
    s = client.get(f"/api/tumourspot/evaluations/{evaluation['job_id']}/patients/{pid}").json()
    assert len(s["x"]) == len(s["p_tumour"]) == len(s["true_tumour"])
    assert set(s["true_tumour"]) <= {0, 1}
    assert client.get(f"/api/tumourspot/evaluations/{evaluation['job_id']}/patients/{pid}/image").status_code == 200
