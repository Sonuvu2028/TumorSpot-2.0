"""Spatial transcriptomics API (PRD section 10)."""
from __future__ import annotations

import io
import shutil
import zipfile
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import scanpy as sc
from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from scipy import sparse

from ..config import DATA_DIR, MAX_UPLOAD_MB, UPLOAD_DIR
from ..database.store import new_id, now_iso, store
from ..services import jobs
from ..services.spatial_analysis import io as sio
from ..services.spatial_analysis import pipeline

router = APIRouter(prefix="/api/spatial", tags=["spatial"])


class AnalyzeRequest(BaseModel):
    dataset_id: str
    sample_id: str
    params: dict = Field(default_factory=dict)


@router.get("/status")
def status() -> dict:
    return {"module": "Spatial transcriptomics", "implemented": True}


@router.get("/samples")
def samples() -> list[dict]:
    return sio.list_samples()


@router.get("/defaults")
def defaults() -> dict:
    return pipeline.DEFAULT_PARAMS


@router.post("/analyze")
@router.post("/preprocess")   # PRD name; runs the full pipeline (QC → clustering → enrichment) as one job
def analyze(req: AnalyzeRequest) -> dict:
    if not any(s["dataset_id"] == req.dataset_id and s["sample_id"] == req.sample_id for s in sio.list_samples()):
        raise HTTPException(404, f"Sample '{req.sample_id}' of dataset '{req.dataset_id}' is not available.")
    unknown = set(req.params) - set(pipeline.DEFAULT_PARAMS)
    if unknown:
        raise HTTPException(422, f"Unknown parameters: {sorted(unknown)}")
    holder: dict = {}

    def work(progress):
        return pipeline.run(req.dataset_id, req.sample_id, req.params, progress, holder["job_id"])

    job = jobs.submit("spatial_analysis", req.dataset_id, {"sample_id": req.sample_id, **req.params}, work)
    holder["job_id"] = job["job_id"]
    return job


@router.get("/results")
def list_results() -> list[dict]:
    out = []
    for r in store.list("results", analysis_type="spatial_analysis"):
        m = r["result_metadata"]
        out.append({"job_id": r["job_id"], "dataset_id": r["dataset_id"], "sample_id": m["sample_id"],
                    "created_at": r["created_at"], "metrics": r["metrics"],
                    "has_expert_labels": m.get("label_agreement") is not None})
    return sorted(out, key=lambda x: x["created_at"], reverse=True)


def _result(job_id: str) -> dict:
    job = store.get("jobs", job_id)
    if job is None or job["analysis_type"] != "spatial_analysis":
        raise HTTPException(404, f"No spatial analysis job '{job_id}'")
    if job["status"] != "completed":
        raise HTTPException(409, f"Job is {job['status']}; results are not ready.")
    return store.get("results", job["result_id"])


@lru_cache(maxsize=4)
def _adata(path: str) -> sc.AnnData:
    return sc.read_h5ad(path)


@router.get("/results/{job_id}")
def result(job_id: str) -> dict:
    r = _result(job_id)
    return {**r["result_metadata"], "metrics": r["metrics"], "job_id": job_id, "created_at": r["created_at"]}


@router.get("/results/{job_id}/spots")
def spots(job_id: str) -> dict:
    m = _result(job_id)["result_metadata"]
    a = _adata(m["processed_path"])
    xy = a.obsm["spatial"] * m["image_scale"]
    out = {
        "x": xy[:, 0].round(2).tolist(), "y": xy[:, 1].round(2).tolist(),
        "cluster": a.obs["cluster"].astype(str).tolist(),
        "umap1": a.obsm["X_umap"][:, 0].round(3).tolist(), "umap2": a.obsm["X_umap"][:, 1].round(3).tolist(),
        "total_counts": a.obs["total_counts"].round(0).tolist(),
        "n_genes": a.obs["n_genes_by_counts"].tolist(),
        "pct_mt": a.obs["pct_counts_mt"].round(2).tolist(),
        "spot_diameter_px": m["spot_diameter_fullres"] * m["image_scale"],
        "image_size": m["validation"].get("image_size_px"),
        "has_image": m["image_path"] is not None,
    }
    if "expert_label" in a.obs:
        out["expert_label"] = a.obs["expert_label"].astype(str).tolist()
    return out


@router.get("/results/{job_id}/qc")
def qc(job_id: str) -> dict:
    m = _result(job_id)["result_metadata"]
    df = pd.read_csv(Path(m["processed_path"]).parent / "qc_all_spots.csv", index_col=0)
    return {"total_counts": df["total_counts"].tolist(), "n_genes": df["n_genes_by_counts"].tolist(),
            "pct_mt": df["pct_counts_mt"].round(2).tolist(), "qc_pass": df["qc_pass"].astype(bool).tolist(),
            "thresholds": {k: m["parameters"][k] for k in ("min_counts", "min_genes", "max_pct_mt")}}


@router.get("/results/{job_id}/image")
def image(job_id: str) -> FileResponse:
    m = _result(job_id)["result_metadata"]
    if not m["image_path"]:
        raise HTTPException(404, "This sample has no tissue image.")
    path = Path(m["image_path"]).resolve()
    if not path.is_relative_to(DATA_DIR.resolve()):
        raise HTTPException(403, "Image outside the data folder.")
    return FileResponse(path)


@router.get("/results/{job_id}/genes")
def genes(job_id: str, q: str = "", limit: int = 30) -> list[str]:
    a = _adata(_result(job_id)["result_metadata"]["processed_path"])
    names = a.var_names
    if q:
        up = q.upper()
        starts = [g for g in names if g.upper().startswith(up)]
        contains = [g for g in names if up in g.upper() and not g.upper().startswith(up)]
        return (sorted(starts) + sorted(contains))[:limit]
    return sorted(names)[:limit]


def _gene_frame(job_id: str, gene: str) -> tuple[pd.DataFrame, sc.AnnData]:
    a = _adata(_result(job_id)["result_metadata"]["processed_path"])
    if gene not in a.var_names:
        raise HTTPException(404, f"Gene '{gene}' is not in this dataset after QC "
                                 "(not measured, or detected in too few spots).")
    col = a[:, gene]
    log = col.X.toarray().ravel() if sparse.issparse(col.X) else np.asarray(col.X).ravel()
    raw = col.layers["counts"]
    raw = raw.toarray().ravel() if sparse.issparse(raw) else np.asarray(raw).ravel()
    df = pd.DataFrame({"barcode": a.obs_names, "cluster": a.obs["cluster"].astype(str).to_numpy(),
                       "log_norm_expression": log, "raw_counts": raw})
    return df, a


@router.get("/results/{job_id}/gene/{gene}")
def gene_expression(job_id: str, gene: str) -> dict:
    df, a = _gene_frame(job_id, gene)
    by = df.groupby("cluster", observed=True)["log_norm_expression"]
    summary = [{"cluster": c, "mean": float(s.mean()), "median": float(s.median()),
                "pct_detected": float(100 * (s > 0).mean()), "spots": int(len(s))} for c, s in by]
    return {"gene": gene, "values": df["log_norm_expression"].round(3).tolist(),
            "cluster": df["cluster"].tolist(),
            "summary": {"mean": float(df["log_norm_expression"].mean()),
                        "pct_spots_detected": float(100 * (df["raw_counts"] > 0).mean()),
                        "total_raw_counts": int(df["raw_counts"].sum())},
            "per_cluster": sorted(summary, key=lambda d: int(d["cluster"]))}


@router.get("/results/{job_id}/gene/{gene}/csv")
def gene_csv(job_id: str, gene: str) -> Response:
    df, _ = _gene_frame(job_id, gene)
    return Response(df.to_csv(index=False), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{gene}_{job_id}.csv"'})


@router.get("/results/{job_id}/export/{kind}")
def export(job_id: str, kind: str):
    m = _result(job_id)["result_metadata"]
    name = f"{m['sample_id']}_{job_id}"
    if kind == "h5ad":
        return FileResponse(m["processed_path"], filename=f"{name}.h5ad")
    a = _adata(m["processed_path"])
    if kind == "spots_csv":
        df = a.obs[[c for c in ("cluster", "expert_label", "total_counts", "n_genes_by_counts", "pct_counts_mt")
                    if c in a.obs]].copy()
        df["x_fullres_px"], df["y_fullres_px"] = a.obsm["spatial"][:, 0], a.obsm["spatial"][:, 1]
        df["umap1"], df["umap2"] = a.obsm["X_umap"][:, 0], a.obsm["X_umap"][:, 1]
        body = df.to_csv(index_label="barcode")
    elif kind == "markers_csv":
        rows = [{"cluster": c, **g} for c, gl in m["cluster_markers"].items() for g in gl]
        body = pd.DataFrame(rows).to_csv(index=False)
    elif kind == "abundance_csv":
        body = pd.DataFrame(m["abundance_top20"]).to_csv(index=False)
    else:
        raise HTTPException(404, "Unknown export. Use h5ad, spots_csv, markers_csv or abundance_csv.")
    return Response(body, media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}_{kind}.csv"'})


@router.post("/upload")
async def upload(file: UploadFile = File(...)) -> dict:
    """Upload a Visium sample: a .zip of Space Ranger output (h5 + spatial/) or an .h5ad file."""
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in (".zip", ".h5ad"):
        raise HTTPException(415, "Upload a .zip (Space Ranger output) or an .h5ad file.")
    data = await file.read()
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"File is larger than {MAX_UPLOAD_MB} MB.")
    dataset_id = new_id("upload")
    dest = UPLOAD_DIR / dataset_id
    dest.mkdir(parents=True)
    try:
        if suffix == ".zip":
            root = dest.resolve()
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                for member in zf.infolist():
                    target = (dest / member.filename).resolve()
                    if not target.is_relative_to(root):
                        raise HTTPException(400, f"Unsafe path in zip: {member.filename}")
                    if member.is_dir() or target.suffix.lower() not in {".h5", ".csv", ".json", ".png", ".jpg"}:
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(zf.read(member))
            sample = sio.load_10x_folder(dest)
            fmt = "10x"
        else:
            (dest / "sample.h5ad").write_bytes(data)
            sample = sio.load_h5ad(dest / "sample.h5ad")
            fmt = "h5ad"
    except HTTPException:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    except Exception as exc:
        shutil.rmtree(dest, ignore_errors=True)
        raise HTTPException(422, f"Could not read this sample: {exc}") from exc

    v = sample.validation
    doc = {"dataset_id": dataset_id, "dataset_name": f"Uploaded: {file.filename}", "cancer_type": "Breast",
           "dataset_type": "spatial_visium", "file_paths": {"root": str(dest)},
           "metadata": {"role": "User-uploaded sample", "format": fmt, "validation": v,
                        "source": "Uploaded by the user", "license": "As provided by the uploader"},
           "upload_date": now_iso(), "validation_status": "available" if v["valid"] else "invalid",
           "builtin": False}
    store.insert("datasets", doc, "dataset_id")
    return doc
