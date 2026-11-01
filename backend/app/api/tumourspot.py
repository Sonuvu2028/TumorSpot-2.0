"""TumourSpot API: train + leave-one-patient-out evaluation, and predictions on new samples."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from ..config import DATA_DIR
from ..database.store import new_id, now_iso, store
from ..services import jobs
from ..services.spatial_analysis import io as sio
from ..services.tumourspot import model as ts

router = APIRouter(prefix="/api/tumourspot", tags=["tumourspot"])


class PredictRequest(BaseModel):
    dataset_id: str
    sample_id: str


@router.get("/status")
def status() -> dict:
    return {"module": "TumourSpot", "implemented": True}


def _completed(analysis_type: str) -> list[dict]:
    out = []
    for r in store.list("results", analysis_type=analysis_type):
        out.append(r)
    return sorted(out, key=lambda r: r["created_at"], reverse=True)


@router.post("/train")
def train() -> dict:
    if not all((ts.WU_ROOT / "metadata" / f"{p}_metadata.csv").exists() for p in ts.WU_PATIENTS):
        raise HTTPException(409, "The Wu 2021 dataset is not downloaded yet (needed for expert labels).")
    holder: dict = {}

    def work(progress):
        out = ts.train_and_evaluate(progress, holder["job_id"])
        m = out["result_metadata"]
        store.insert("models", {
            "model_id": new_id("model"), "model_name": "TumourSpot spot classifier",
            "model_type": "spatial_multilabel", "architecture": f"{m['model']} · variant '{m['chosen_variant']}'",
            "checkpoint_path": m["checkpoint"], "dataset_version": "wu2021_breast_visium (Zenodo 4739739)",
            "evaluation_metrics": out["metrics"], "training_parameters": {"seed": m["seed"], "patients": ts.WU_PATIENTS},
            "model_version": now_iso(), "job_id": holder["job_id"], "task": "tumour / stroma / immune presence per spot",
        }, "model_id")
        return out

    job = jobs.submit("tumourspot_training", "wu2021_breast_visium", {"evaluation": "leave-one-patient-out"}, work)
    holder["job_id"] = job["job_id"]
    return job


@router.get("/evaluations/latest")
def latest_evaluation() -> dict:
    results = _completed("tumourspot_training")
    if not results:
        raise HTTPException(404, "No TumourSpot model has been trained yet.")
    r = results[0]
    return {**r["result_metadata"], "metrics": r["metrics"], "job_id": r["job_id"], "created_at": r["created_at"]}


def _evaluation(job_id: str) -> dict:
    for r in _completed("tumourspot_training"):
        if r["job_id"] == job_id:
            return r["result_metadata"]
    raise HTTPException(404, f"No TumourSpot evaluation '{job_id}'")


def _safe_file(path: str | None) -> Path:
    if not path:
        raise HTTPException(404, "No tissue image for this sample.")
    p = Path(path).resolve()
    if not p.is_relative_to(DATA_DIR.resolve()):
        raise HTTPException(403, "File outside the data folder.")
    return p


def _spot_payload(df: pd.DataFrame, image: dict) -> dict:
    def column(s: pd.Series) -> list:
        if s.dtype.kind == "b":
            return s.tolist()
        if s.dtype.kind in "iuf":
            return [None if pd.isna(v) else round(float(v), 4) for v in s]
        return s.astype(str).tolist()

    payload = {c: column(df[c]) for c in df.columns if c != "barcode"}
    payload["spot_diameter_px"] = image["spot_diameter_fullres"] * image["scale"]
    payload["has_image"] = image["path"] is not None
    if image["path"]:
        from PIL import Image
        with Image.open(image["path"]) as im:
            payload["image_size"] = list(im.size)
    return payload


@router.get("/evaluations/{job_id}/patients/{patient}")
def held_out_patient(job_id: str, patient: str) -> dict:
    m = _evaluation(job_id)
    if patient not in m["patients"]:
        raise HTTPException(404, f"Unknown patient '{patient}'")
    df = pd.read_csv(Path(m["oof_dir"]) / f"oof_{patient}.csv")
    return _spot_payload(df, m["patients"][patient]["image"])


@router.get("/evaluations/{job_id}/patients/{patient}/image")
def held_out_image(job_id: str, patient: str) -> FileResponse:
    m = _evaluation(job_id)
    if patient not in m["patients"]:
        raise HTTPException(404, f"Unknown patient '{patient}'")
    return FileResponse(_safe_file(m["patients"][patient]["image"]["path"]))


@router.post("/predict")
def predict(req: PredictRequest) -> dict:
    models = sorted(store.list("models", model_type="spatial_multilabel"), key=lambda m: m["model_version"], reverse=True)
    if not models:
        raise HTTPException(409, "Train the TumourSpot model first.")
    if not any(s["dataset_id"] == req.dataset_id and s["sample_id"] == req.sample_id for s in sio.list_samples()):
        raise HTTPException(404, "Sample not available.")
    ckpt = models[0]["checkpoint_path"]
    holder: dict = {}
    job = jobs.submit("tumourspot_prediction", req.dataset_id, {"sample_id": req.sample_id, "model_id": models[0]["model_id"]},
                      lambda progress: ts.predict(ckpt, req.dataset_id, req.sample_id, progress, holder["job_id"]))
    holder["job_id"] = job["job_id"]
    return job


@router.get("/predictions")
def list_predictions() -> list[dict]:
    return [{"job_id": r["job_id"], "dataset_id": r["dataset_id"], "sample_id": r["result_metadata"]["sample_id"],
             "created_at": r["created_at"], "metrics": r["metrics"]} for r in _completed("tumourspot_prediction")]


def _prediction(job_id: str) -> dict:
    for r in _completed("tumourspot_prediction"):
        if r["job_id"] == job_id:
            return r["result_metadata"]
    raise HTTPException(404, f"No TumourSpot prediction '{job_id}'")


@router.get("/predictions/{job_id}")
def prediction(job_id: str) -> dict:
    m = _prediction(job_id)
    df = pd.read_csv(m["predictions_path"])
    return {**{k: v for k, v in m.items() if k not in ("predictions_path",)}, "spots": _spot_payload(df, m["image"])}


@router.get("/predictions/{job_id}/image")
def prediction_image(job_id: str) -> FileResponse:
    return FileResponse(_safe_file(_prediction(job_id)["image"]["path"]))


@router.get("/predictions/{job_id}/csv")
def prediction_csv(job_id: str) -> Response:
    m = _prediction(job_id)
    return Response(Path(m["predictions_path"]).read_text(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="tumourspot_{m["sample_id"]}.csv"'})
