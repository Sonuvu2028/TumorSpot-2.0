"""Histopathology API (PRD section 10): BreakHis benign vs malignant + Grad-CAM."""
from __future__ import annotations

import base64
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from ..config import DATA_DIR, UPLOAD_DIR
from ..database.store import new_id, now_iso, store
from ..services import jobs

router = APIRouter(prefix="/api/histopathology", tags=["histopathology"])
ALLOWED = {".png", ".jpg", ".jpeg", ".tif", ".tiff"}
MAX_IMAGE_MB = 50
MAX_PIXELS = 12_000 * 12_000   # anything bigger is a whole-slide image (not supported yet)


def _hp():
    from ..services.image_processing import histopathology   # torch is imported only when needed
    return histopathology


@router.get("/status")
def status() -> dict:
    return {"module": "Histopathology", "implemented": True}


@router.get("/dataset")
def dataset_summary() -> dict:
    hp = _hp()
    df = hp.patient_split(hp.index_breakhis())
    return {"images": len(df), "patients": int(df["patient"].nunique()),
            "by_class": df.groupby(df["label"].map({0: "benign", 1: "malignant"})).size().to_dict(),
            "by_magnification": df.groupby("magnification").size().to_dict(),
            "by_subtype": df.groupby("subtype").size().to_dict(),
            "split_patients": df.groupby("split")["patient"].nunique().to_dict()}


@router.post("/train")
def train() -> dict:
    ds = store.get("datasets", "breakhis")
    if not ds or ds["validation_status"] != "available":
        raise HTTPException(409, "BreakHis is not downloaded yet.")
    holder: dict = {}

    def work(progress):
        out = _hp().train(progress, holder["job_id"])
        m = out["result_metadata"]
        store.insert("models", {
            "model_id": new_id("model"), "model_name": "BreakHis ResNet18 benign/malignant",
            "model_type": "histopathology_classifier", "architecture": m["architecture"],
            "checkpoint_path": m["checkpoint"], "dataset_version": "BreakHis v1 (7,909 images, 82 patients)",
            "evaluation_metrics": out["metrics"], "training_parameters": {"seed": m["seed"], "best_epoch": m["best_epoch"],
                                                                          "split": "patient-level 60/20/20"},
            "model_version": now_iso(), "job_id": holder["job_id"], "task": "benign vs malignant",
        }, "model_id")
        return out

    job = jobs.submit("histopathology_training", "breakhis", {"split": "patient-level"}, work)
    holder["job_id"] = job["job_id"]
    return job


def _latest_training() -> dict:
    results = sorted(store.list("results", analysis_type="histopathology_training"), key=lambda r: r["created_at"], reverse=True)
    if not results:
        raise HTTPException(404, "No histopathology model has been trained yet.")
    return results[0]


@router.get("/evaluations/latest")
def latest_evaluation() -> dict:
    r = _latest_training()
    return {**r["result_metadata"], "metrics": r["metrics"], "job_id": r["job_id"], "created_at": r["created_at"]}


@router.get("/test-images")
def test_images(n: int = 12) -> list[dict]:
    """Images from TEST patients (never seen in training), for live demos."""
    df = pd.read_csv(_latest_training()["result_metadata"]["test_predictions"])
    pick = pd.concat([g.sample(min(len(g), n // 2), random_state=1) for _, g in df.groupby("label")])
    return [{"index": int(i), "patient": r["patient"], "magnification": r["magnification"], "subtype": r["subtype"],
             "true_label": "malignant" if r["label"] == 1 else "benign"} for i, r in pick.iterrows()]


@router.get("/test-images/{index}")
def test_image_file(index: int) -> FileResponse:
    df = pd.read_csv(_latest_training()["result_metadata"]["test_predictions"])
    if not 0 <= index < len(df):
        raise HTTPException(404, "No such test image")
    path = Path(df.loc[index, "path"]).resolve()
    if not path.is_relative_to(DATA_DIR.resolve()):
        raise HTTPException(403, "File outside the data folder.")
    return FileResponse(path, media_type="image/png")


async def _read_image(file: UploadFile) -> bytes:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix in (".svs", ".ndpi", ".mrxs"):
        raise HTTPException(415, "Whole-slide formats (SVS/NDPI) are not yet implemented. Export a region as PNG/JPG/TIFF.")
    if suffix not in ALLOWED:
        raise HTTPException(415, "Upload a PNG, JPG or TIFF image.")
    data = await file.read()
    if len(data) > MAX_IMAGE_MB * 1024 * 1024:
        raise HTTPException(413, f"Image is larger than {MAX_IMAGE_MB} MB.")
    from PIL import Image
    import io
    try:
        with Image.open(io.BytesIO(data)) as im:
            w, h = im.size
            im.verify()
    except Exception as exc:
        raise HTTPException(422, f"Not a readable image: {exc}") from exc
    if w * h > MAX_PIXELS:
        raise HTTPException(415, "This looks like a whole-slide image; patch-based WSI analysis is not yet implemented.")
    return data


@router.post("/upload")
@router.post("/analyze")
async def analyze(file: UploadFile = File(...)) -> dict:
    data = await _read_image(file)
    models = sorted(store.list("models", model_type="histopathology_classifier"), key=lambda m: m["model_version"], reverse=True)
    if not models:
        raise HTTPException(409, "Train the histopathology model first.")
    model = models[0]
    upload_id = new_id("img")
    (UPLOAD_DIR / "images").mkdir(parents=True, exist_ok=True)
    stored = UPLOAD_DIR / "images" / f"{upload_id}{Path(file.filename or '.png').suffix.lower()}"
    stored.write_bytes(data)

    def work(progress):
        progress(30, "Running ResNet18 and Grad-CAM")
        out = _hp().predict_with_gradcam(model["checkpoint_path"], data)
        heat = UPLOAD_DIR / "images" / f"{upload_id}_gradcam.png"
        heat.write_bytes(base64.b64decode(out["heatmap_png"]))
        return {"metrics": {"p_malignant": out["p_malignant"]},
                "visualization_paths": [str(stored), str(heat)],
                "result_metadata": {**out, "filename": file.filename, "model_id": model["model_id"],
                                    "heatmap_path": str(heat),
                                    "note": "Grad-CAM shows where the model looked; it is not a tumour outline."}}

    return jobs.submit("histopathology_inference", None, {"filename": file.filename, "model_id": model["model_id"]}, work)


def _inference(job_id: str) -> dict:
    job = store.get("jobs", job_id)
    if job is None or job["analysis_type"] != "histopathology_inference":
        raise HTTPException(404, f"No histopathology analysis '{job_id}'")
    if job["status"] != "completed":
        raise HTTPException(409, f"Job is {job['status']}.")
    return store.get("results", job["result_id"])["result_metadata"]


@router.get("/results/{job_id}")
def result(job_id: str) -> dict:
    return _inference(job_id)


@router.get("/heatmap/{job_id}")
def heatmap(job_id: str) -> Response:
    return FileResponse(_inference(job_id)["heatmap_path"], media_type="image/png", filename=f"gradcam_{job_id}.png")
