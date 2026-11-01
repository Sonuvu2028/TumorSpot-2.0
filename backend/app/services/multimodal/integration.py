"""Multimodal integration (PRD module 3) on a truly MATCHED sample: 10x Visium Breast Cancer Block A Section 1.

The full-resolution H&E image and the gene counts come from the same tissue section, and Space Ranger's
spot coordinates place every spot on that image (registration). Unmatched datasets (BreakHis images,
Wu 2021 spots) are never combined with it.

Question: can a spot's tumour / stroma / immune gene-signature score be predicted from
  * the image patch only            (ResNet18 ImageNet features)
  * other genes only                (marker genes removed, so the task is not trivial)
  * both together (early fusion)    (features joined side by side)?
Test: spatial block cross-validation (tissue split into 5 regions; train on 4, test on the 5th),
so neighbouring spots never sit on both sides. Real numbers are reported even if fusion does not help.
"""
from __future__ import annotations

import base64
import io
import time
from typing import Callable

import numpy as np
import pandas as pd
import scanpy as sc
from scipy import sparse
from scipy.stats import pearsonr
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import PCA
from sklearn.linear_model import RidgeCV
from sklearn.metrics import r2_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ...config import DATA_DIR, PROCESSED_DIR, RANDOM_SEED
from ..spatial_analysis.io import load_10x_folder
from ..tumourspot.model import MARKERS

SAMPLE_DIR = DATA_DIR / "spatial" / "10x_breast_block_a_s1"
FULLRES = DATA_DIR / "multimodal" / "10x_breast_block_a_s1_fullres.tif"
FULLRES_DONE = DATA_DIR / "multimodal" / "10x_breast_block_a_s1_fullres.tif.complete"
PATCH = 224
N_BLOCKS = 5
SIGNATURES = ["tumour", "stroma", "immune"]
MODALITIES = ["image only", "genes only", "image + genes"]


def availability() -> dict:
    ok = FULLRES_DONE.exists() and (SAMPLE_DIR / ".complete").exists()
    return {"available": ok, "sample": "10x_breast_block_a_s1",
            "reason": None if ok else "The matched full-resolution H&E image or the 10x Block A Section 1 data is missing.",
            "unmatched_note": "BreakHis images and Wu 2021 spots come from different patients than this section, "
                              "so they are never combined with it (PRD 5.3)."}


def _patches(xy: np.ndarray):
    import tifffile
    img = tifffile.memmap(FULLRES)          # reads only the pixels we touch
    h, w = img.shape[:2]
    half = PATCH // 2
    for x, y in xy.round().astype(int):
        x0, y0 = min(max(0, x - half), w - PATCH), min(max(0, y - half), h - PATCH)
        yield np.asarray(img[y0:y0 + PATCH, x0:x0 + PATCH, :3])


def image_features(xy: np.ndarray, progress, start: float, span: float) -> np.ndarray:
    cache = PROCESSED_DIR / "multimodal_cache" / "block_a_s1_resnet18_224.npy"
    if cache.exists():
        feats = np.load(cache)
        if len(feats) == len(xy):
            progress(start + span, "Image features loaded from cache")
            return feats
    import torch
    from ..image_processing.histopathology import NORMALISE, backbone
    from torchvision.transforms.functional import to_tensor
    net = backbone()
    out, batch = [], []
    with torch.no_grad():
        for i, patch in enumerate(_patches(xy)):
            batch.append(NORMALISE(to_tensor(patch)))
            if len(batch) == 32 or i == len(xy) - 1:
                out.append(net(torch.stack(batch)).numpy())
                batch = []
                progress(start + span * (i + 1) / len(xy), f"Image features: {i + 1}/{len(xy)} spot patches")
    feats = np.vstack(out).astype(np.float32)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.save(cache, feats)
    return feats


def _png(arr: np.ndarray, size: int = 112) -> str:
    from PIL import Image, ImageDraw
    im = Image.fromarray(arr).resize((size, size))
    d = ImageDraw.Draw(im)
    r = size * (177.5 / PATCH) / 2          # Visium spot diameter ~177 px at full resolution
    c = size / 2
    d.ellipse([c - r, c - r, c + r, c + r], outline=(255, 255, 0), width=2)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def run(progress: Callable[[float, str], None], job_id: str) -> dict:
    if not availability()["available"]:
        raise RuntimeError(availability()["reason"])
    t0 = time.time()
    progress(2, "Loading the matched Visium sample")
    sample = load_10x_folder(SAMPLE_DIR)
    a = sample.adata
    sc.pp.calculate_qc_metrics(a, percent_top=None, log1p=False, inplace=True)
    a = a[(a.obs["total_counts"] >= 200) & (a.obs["n_genes_by_counts"] >= 100)].copy()
    sc.pp.normalize_total(a, target_sum=1e4)
    sc.pp.log1p(a)
    xy_full = a.obsm["spatial"]

    # targets: gene-signature scores
    def mean_expr(genes):
        g = [x for x in genes if x in a.var_names]
        m = a[:, g].X
        return np.asarray((m.toarray() if sparse.issparse(m) else m).mean(1)).ravel(), g
    targets, used = {}, {}
    for s in SIGNATURES:
        targets[s], used[s] = mean_expr(MARKERS[s])

    # molecular features: variable genes with ALL signature genes removed
    progress(8, "Selecting molecular features (marker genes excluded)")
    excluded = {g for s in SIGNATURES for g in MARKERS[s]}
    keep = [g for g in a.var_names if g not in excluded]
    sub = a[:, keep].copy()
    sc.pp.highly_variable_genes(sub, flavor="seurat", n_top_genes=2000)
    gx = sub[:, sub.var["highly_variable"].to_numpy()].X
    gx = (gx.toarray() if sparse.issparse(gx) else np.asarray(gx)).astype(np.float32)

    ix = image_features(xy_full, progress, 10, 70)

    progress(82, "Spatial block cross-validation")
    blocks = KMeans(n_clusters=N_BLOCKS, n_init=10, random_state=RANDOM_SEED).fit_predict(xy_full)
    X = np.hstack([ix, gx])
    n_img = ix.shape[1]
    img_cols, gene_cols = list(range(n_img)), list(range(n_img, X.shape[1]))
    alphas = np.logspace(-1, 4, 12)

    def branch(cols):
        return (make_pipeline(StandardScaler(), PCA(n_components=50, random_state=RANDOM_SEED)), cols)

    def model(modality):
        if modality == "image only":
            ct = ColumnTransformer([("img", *branch(img_cols))])
        elif modality == "genes only":
            ct = ColumnTransformer([("gene", *branch(gene_cols))])
        else:
            ct = ColumnTransformer([("img", *branch(img_cols)), ("gene", *branch(gene_cols))])
        return make_pipeline(ct, RidgeCV(alphas=alphas))

    rows, oof = [], {(s, m): np.zeros(len(blocks)) for s in SIGNATURES for m in MODALITIES}
    for b in range(N_BLOCKS):
        tr, te = blocks != b, blocks == b
        for s in SIGNATURES:
            y = targets[s]
            for m in MODALITIES:
                pred = model(m).fit(X[tr], y[tr]).predict(X[te])
                oof[(s, m)][te] = pred
                rows.append({"block": b, "signature": s, "modality": m, "pearson_r": float(pearsonr(y[te], pred)[0]),
                             "r2": float(r2_score(y[te], pred)), "n_test_spots": int(te.sum())})
    per_block = pd.DataFrame(rows)
    summary = per_block.groupby(["signature", "modality"]).agg(
        r_mean=("pearson_r", "mean"), r_sd=("pearson_r", "std"), r2_mean=("r2", "mean")).reset_index()

    progress(92, "Cross-modal correlation and feature maps")
    img_pcs = make_pipeline(StandardScaler(), PCA(n_components=5, random_state=RANDOM_SEED)).fit_transform(ix)
    gene_pcs = make_pipeline(StandardScaler(), PCA(n_components=5, random_state=RANDOM_SEED)).fit_transform(gx)
    cross = np.corrcoef(img_pcs.T, gene_pcs.T)[:5, 5:]

    rng = np.random.default_rng(RANDOM_SEED)
    pick = rng.choice(len(xy_full), size=8, replace=False)
    gallery = [{"spot": int(i), "png": _png(p)} for i, p in zip(pick, _patches(xy_full[pick]))]

    scale = sample.image_scale
    xy = xy_full * scale
    spots = pd.DataFrame({"x": xy[:, 0], "y": xy[:, 1], "block": blocks,
                          "image_pc1": img_pcs[:, 0], "gene_pc1": gene_pcs[:, 0],
                          **{f"true_{s}": targets[s] for s in SIGNATURES},
                          **{f"pred_{s}_{m.replace(' ', '_').replace('+', 'and')}": oof[(s, m)]
                             for s in SIGNATURES for m in MODALITIES}})
    out_dir = PROCESSED_DIR / job_id
    out_dir.mkdir(parents=True, exist_ok=True)
    spots.to_csv(out_dir / "spots.csv", index=False)
    per_block.to_csv(out_dir / "per_block.csv", index=False)

    def r_of(s: str, m: str) -> float:
        return float(summary.loc[(summary["signature"] == s) & (summary["modality"] == m), "r_mean"].iloc[0])

    best = summary.loc[summary.groupby("signature")["r_mean"].idxmax()][["signature", "modality"]]
    fusion_helps = {s: r_of(s, "image + genes") > r_of(s, "genes only") + 0.01 for s in SIGNATURES}
    return {
        "metrics": {f"r_{s}_{m}": r_of(s, m) for s in SIGNATURES for m in MODALITIES},
        "visualization_paths": [str(out_dir / "spots.csv")],
        "result_metadata": {
            "sample": "10x_breast_block_a_s1", "n_spots": int(len(blocks)),
            "summary": summary.round(4).to_dict(orient="records"),
            "per_block": per_block.round(4).to_dict(orient="records"),
            "best_modality": dict(zip(best["signature"], best["modality"])),
            "fusion_beats_genes_only": fusion_helps,
            "signature_genes": used, "n_molecular_features": int(gx.shape[1]), "n_image_features": int(n_img),
            "cross_modal_correlation": {"image_pcs": [f"image PC{i + 1}" for i in range(5)],
                                        "gene_pcs": [f"gene PC{i + 1}" for i in range(5)],
                                        "r": np.round(cross, 3).tolist()},
            "registration": {"fullres_size": [24240, 24240], "patch_px": PATCH, "spot_diameter_fullres": sample.spot_diameter_fullres,
                             "image_scale_hires": scale, "gallery": gallery,
                             "method": "Space Ranger fiducial alignment (spot pixel coordinates in the full-resolution image)"},
            "image_path": str(sample.image_path), "spot_diameter_px": sample.spot_diameter_fullres * scale,
            "spots_path": str(out_dir / "spots.csv"),
            "method": "Ridge regression (alpha by internal CV) on 50 PCA components per modality; "
                      "fusion = both 50-component blocks joined (early fusion baseline). "
                      f"Spatial block CV with {N_BLOCKS} k-means regions of the tissue.",
            "limitations": ["One tissue section from one patient: results may not generalise.",
                            "Targets are marker-gene signature scores, not pathologist labels.",
                            "ImageNet ResNet18 features are generic, not pathology-specific.",
                            "Neighbouring regions still share biology, so block CV is a partial, not complete, guard."],
            "runtime_s": time.time() - t0,
        },
    }
