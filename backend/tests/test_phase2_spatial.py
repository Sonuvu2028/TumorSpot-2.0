"""Phase 2: spatial transcriptomics module, run end to end on the smallest real Wu 2021 sample."""
import os
import tempfile
import time

os.environ.setdefault("TUMORSPOT_DB_DIR", tempfile.mkdtemp(prefix="tumorspot_test_db_"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)


def _wait(job_id: str, timeout: float = 400) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        s = client.get(f"/api/jobs/{job_id}/status").json()
        if s["status"] in ("completed", "failed"):
            return s
        time.sleep(1)
    raise TimeoutError(job_id)


@pytest.fixture(scope="module")
def job_id():
    samples = client.get("/api/spatial/samples").json()
    if not any(s["sample_id"] == "CID4535" for s in samples):
        pytest.skip("Wu 2021 data not downloaded")
    job = client.post("/api/spatial/analyze", json={"dataset_id": "wu2021_breast_visium", "sample_id": "CID4535"}).json()
    status = _wait(job["job_id"])
    assert status["status"] == "completed", status
    return job["job_id"]


def test_unknown_parameter_rejected():
    r = client.post("/api/spatial/analyze", json={"dataset_id": "wu2021_breast_visium", "sample_id": "CID4535",
                                                   "params": {"made_up": 1}})
    assert r.status_code in (404, 422)


def test_result_has_every_prd_output(job_id):
    m = client.get(f"/api/spatial/results/{job_id}").json()
    assert m["qc"]["spots_after"] > 1000
    assert len(m["pca_variance_ratio"]) == m["n_pcs_used"] == 50
    assert m["parameters"]["n_neighbors"] == 10 and m["n_hvg"] == 2000
    assert len(m["clusters"]) >= 2
    k = len(m["nhood"]["clusters"])
    assert len(m["nhood"]["zscore"]) == k and len(m["nhood"]["zscore"][0]) == k
    assert m["abundance_top20"][0]["rank"] == 1
    assert {g["gene"] for g in m["genes_of_interest"]} >= {"OAZ1", "FRMD7", "SAMD11"}
    assert 0 <= m["label_agreement"]["nmi"] <= 1


def test_raw_counts_preserved_and_abundance_reproducible(job_id):
    import scanpy as sc
    m = client.get(f"/api/spatial/results/{job_id}").json()
    a = sc.read_h5ad(m["processed_path"])
    totals = a.layers["counts"].sum(axis=0).A1
    top = a.var_names[totals.argmax()]
    assert top == m["abundance_top20"][0]["gene"]
    assert float(totals.max()) == m["abundance_top20"][0]["total_counts"]


def test_spots_gene_image_and_exports(job_id):
    s = client.get(f"/api/spatial/results/{job_id}/spots").json()
    assert len(s["x"]) == len(s["cluster"]) == len(s["expert_label"])
    assert client.get(f"/api/spatial/results/{job_id}/image").status_code == 200
    g = client.get(f"/api/spatial/results/{job_id}/gene/OAZ1").json()
    assert len(g["values"]) == len(s["x"])
    assert client.get(f"/api/spatial/results/{job_id}/gene/NOT_A_GENE").status_code == 404
    assert "EPCAM" in client.get(f"/api/spatial/results/{job_id}/genes", params={"q": "EPC"}).json()
    for kind in ("spots_csv", "markers_csv", "abundance_csv", "h5ad"):
        assert client.get(f"/api/spatial/results/{job_id}/export/{kind}").status_code == 200


def test_upload_rejects_wrong_type():
    r = client.post("/api/spatial/upload", files={"file": ("x.txt", b"hello", "text/plain")})
    assert r.status_code == 415
