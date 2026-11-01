"""Load Visium samples into AnnData and validate them (PRD FR-7).

Supported inputs:
  * 10x Space Ranger folder: *filtered_feature_bc_matrix.h5 + spatial/
  * Wu et al. 2021 layout: filtered_count_matrices/<id>_filtered_count_matrix (MEX),
    spatial/<id>_spatial, metadata/<id>_metadata.csv (per-spot pathology labels)
  * .h5ad file with obsm["spatial"] (image optional)

Raw counts are never modified: they are copied to layers["counts"] by the pipeline.
"""
from __future__ import annotations

import gzip
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import scanpy as sc
from scipy.io import mmread

from ...config import DATA_DIR

POS_COLS = ["barcode", "in_tissue", "array_row", "array_col", "pxl_row_in_fullres", "pxl_col_in_fullres"]


@dataclass
class SpatialSample:
    adata: sc.AnnData
    image_path: Path | None          # hires (or lowres) H&E image
    image_scale: float               # full-res pixel -> image pixel
    spot_diameter_fullres: float
    validation: dict = field(default_factory=dict)


# ------------------------------------------------------------------ discovery
def list_samples() -> list[dict]:
    """Every analysable sample on disk, across built-in and uploaded datasets."""
    from ...database.store import store

    samples = []
    for ds in store.list("datasets"):
        if ds["validation_status"] != "available" or not ds["dataset_type"].startswith("spatial"):
            continue
        root = Path(ds["file_paths"]["root"])
        if ds["dataset_id"] == "wu2021_breast_visium":
            for meta in sorted((root / "metadata").glob("*_metadata.csv")):
                sid = meta.name.replace("_metadata.csv", "")
                first = pd.read_csv(meta, nrows=1)
                samples.append({"dataset_id": ds["dataset_id"], "sample_id": sid,
                                "label": f"Wu 2021 · patient {sid} ({first['subtype'].iloc[0]})",
                                "has_expert_labels": True, "subtype": str(first["subtype"].iloc[0])})
        else:
            samples.append({"dataset_id": ds["dataset_id"], "sample_id": ds["dataset_id"],
                            "label": ds["dataset_name"], "has_expert_labels": False, "subtype": None})
    return samples


# ------------------------------------------------------------------ loaders
def _read_positions(spatial_dir: Path) -> pd.DataFrame:
    for name, header in (("tissue_positions_list.csv", None), ("tissue_positions.csv", 0)):
        f = spatial_dir / name
        if f.exists():
            pos = pd.read_csv(f, header=header)
            pos.columns = POS_COLS
            return pos.set_index("barcode")
    raise FileNotFoundError(f"No tissue_positions file in {spatial_dir}")


def _attach_spatial(adata: sc.AnnData, spatial_dir: Path) -> tuple[sc.AnnData, Path | None, float, float, dict]:
    pos = _read_positions(spatial_dir)
    n_before = adata.n_obs
    in_tissue = pos.index[pos["in_tissue"] == 1]
    keep = adata.obs_names.intersection(in_tissue)
    adata = adata[keep].copy()
    p = pos.loc[adata.obs_names]
    adata.obs["array_row"] = p["array_row"].to_numpy()
    adata.obs["array_col"] = p["array_col"].to_numpy()
    adata.obsm["spatial"] = p[["pxl_col_in_fullres", "pxl_row_in_fullres"]].to_numpy(dtype=float)

    sf = json.loads((spatial_dir / "scalefactors_json.json").read_text())
    if (spatial_dir / "tissue_hires_image.png").exists():
        image, scale = spatial_dir / "tissue_hires_image.png", float(sf["tissue_hires_scalef"])
    elif (spatial_dir / "tissue_lowres_image.png").exists():
        image, scale = spatial_dir / "tissue_lowres_image.png", float(sf["tissue_lowres_scalef"])
    else:
        image, scale = None, 1.0
    checks = {
        "spots_in_matrix": int(n_before),
        "spots_in_tissue_with_coordinates": int(adata.n_obs),
        "barcodes_without_coordinates": int(n_before - len(keep)),
        "has_tissue_image": image is not None,
        "has_scalefactors": True,
    }
    return adata, image, scale, float(sf.get("spot_diameter_fullres", 0.0)), checks


def _validate(sample: SpatialSample, checks: dict) -> dict:
    a = sample.adata
    problems = []
    if a.n_obs == 0:
        problems.append("No spots matched between the expression matrix and the tissue positions.")
    if a.var_names.duplicated().any():
        problems.append("Duplicate gene names (made unique automatically).")
    if sample.image_path is not None:
        from PIL import Image
        with Image.open(sample.image_path) as im:
            w, h = im.size
        xy = a.obsm["spatial"] * sample.image_scale
        outside = int(((xy[:, 0] < 0) | (xy[:, 0] > w) | (xy[:, 1] < 0) | (xy[:, 1] > h)).sum())
        checks["image_size_px"] = [w, h]
        checks["spots_outside_image"] = outside
        if outside:
            problems.append(f"{outside} spots fall outside the tissue image.")
    checks.update({"n_spots": int(a.n_obs), "n_genes": int(a.n_vars), "problems": problems,
                   "valid": not any("No spots" in p for p in problems)})
    return checks


def load_10x_folder(folder: Path) -> SpatialSample:
    h5 = next(iter(sorted(folder.rglob("*filtered_feature_bc_matrix.h5"))), None)
    pos_file = next(iter(sorted(folder.rglob("tissue_positions*.csv"))), None)
    if h5 is None or pos_file is None:
        raise FileNotFoundError("Expected a *filtered_feature_bc_matrix.h5 file and a spatial/ folder (Space Ranger output).")
    adata = sc.read_10x_h5(h5)
    adata.var_names_make_unique()
    adata, image, scale, diam, checks = _attach_spatial(adata, pos_file.parent)
    sample = SpatialSample(adata, image, scale, diam)
    sample.validation = _validate(sample, checks)
    return sample


def _open_maybe_gzip(path: Path):
    """Some public files are named .gz but are plain text (true for Wu 2021 matrix.mtx.gz)."""
    with open(path, "rb") as f:
        is_gzip = f.read(2) == b"\x1f\x8b"
    return gzip.open(path, "rb") if is_gzip else open(path, "rb")


def read_mex(folder: Path) -> sc.AnnData:
    """Read a 10x MEX folder (matrix.mtx, barcodes.tsv, features.tsv), gzipped or not."""
    def find(stem: str) -> Path:
        hits = sorted(folder.glob(f"{stem}*"))
        if not hits:
            raise FileNotFoundError(f"{stem} file missing in {folder}")
        return hits[0]

    with _open_maybe_gzip(find("matrix.mtx")) as f:
        x = mmread(f).T.tocsr().astype(np.float32)          # file is genes x spots
    with _open_maybe_gzip(find("barcodes.tsv")) as f:
        barcodes = pd.read_csv(f, sep="\t", header=None)[0].astype(str).to_numpy()
    with _open_maybe_gzip(find("features.tsv") if list(folder.glob("features.tsv*")) else find("genes.tsv")) as f:
        features = pd.read_csv(f, sep="\t", header=None)
    symbols = features[1] if features.shape[1] > 1 else features[0]
    adata = sc.AnnData(X=x, obs=pd.DataFrame(index=barcodes),
                       var=pd.DataFrame({"gene_ids": features[0].astype(str).to_numpy()}, index=symbols.astype(str).to_numpy()))
    adata.var_names_make_unique()
    return adata


def load_wu2021(root: Path, sample_id: str) -> SpatialSample:
    adata = read_mex(root / "filtered_count_matrices" / f"{sample_id}_filtered_count_matrix")
    adata, image, scale, diam, checks = _attach_spatial(adata, root / "spatial" / f"{sample_id}_spatial")
    meta = pd.read_csv(root / "metadata" / f"{sample_id}_metadata.csv", index_col=0)
    meta = meta.reindex(adata.obs_names)
    adata.obs["patient_id"] = sample_id
    adata.obs["subtype"] = meta["subtype"].astype(str).to_numpy()
    labels = meta["Classification"].fillna("").astype(str).str.strip()
    adata.obs["expert_label"] = labels.replace({"": "Unlabelled", "NA": "Unlabelled", "nan": "Unlabelled"}).to_numpy()
    checks["spots_with_expert_label"] = int((adata.obs["expert_label"] != "Unlabelled").sum())
    sample = SpatialSample(adata, image, scale, diam)
    sample.validation = _validate(sample, checks)
    return sample


def load_h5ad(path: Path) -> SpatialSample:
    adata = sc.read_h5ad(path)
    if "spatial" not in adata.obsm:
        raise ValueError("The .h5ad file has no obsm['spatial'] coordinates.")
    adata.var_names_make_unique()
    sample = SpatialSample(adata, None, 1.0, 0.0)
    sample.validation = _validate(sample, {"has_tissue_image": False, "has_scalefactors": False})
    return sample


def load_sample(dataset_id: str, sample_id: str) -> SpatialSample:
    from ...database.store import store

    ds = store.get("datasets", dataset_id)
    if ds is None:
        raise ValueError(f"Unknown dataset '{dataset_id}'")
    root = Path(ds["file_paths"]["root"])
    if dataset_id == "wu2021_breast_visium":
        return load_wu2021(root, sample_id)
    h5ads = sorted(root.rglob("*.h5ad"))
    if ds.get("metadata", {}).get("format") == "h5ad" and h5ads:
        return load_h5ad(h5ads[0])
    return load_10x_folder(root)


__all__ = ["SpatialSample", "list_samples", "load_sample", "load_10x_folder", "load_wu2021", "load_h5ad", "DATA_DIR"]
