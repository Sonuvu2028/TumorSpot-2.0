"""Spatial transcriptomics pipeline (PRD FR-8 to FR-13), improved from the team's Colab notebook.

Fixes compared with the notebook:
  * Seurat v3 gene selection now runs on raw counts (layers["counts"]), as the method requires.
  * Scaling happens on a copy of the selected genes, so adata.X keeps real log-expression
    for maps and summaries (the notebook overwrote it, which broke later gene plots).
  * "Most abundant gene" is computed from raw counts with a stated rule, not from scaled values.
  * Visium spots use the honeycomb ("grid") neighbour graph.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd
import scanpy as sc
from scipy import sparse
from scipy.stats import norm
from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score

from ...config import PROCESSED_DIR, RANDOM_SEED
from .io import load_sample

DEFAULT_PARAMS = {
    "min_counts": 200,        # spots with fewer total counts are dropped
    "min_genes": 100,         # spots with fewer detected genes are dropped
    "max_pct_mt": 30.0,       # spots above this mitochondrial % are dropped (if MT genes exist)
    "min_cells": 10,          # genes detected in fewer spots are dropped
    "target_sum": 10_000,
    "n_top_genes": 2000,
    "scale_max": 10.0,
    "n_pcs": 50,
    "n_neighbors": 10,
    "resolution": 0.5,
    "nhood_perms": 1000,
    "seed": RANDOM_SEED,
}
GENES_OF_INTEREST = ["OAZ1", "FRMD7", "SAMD11", "ERBB2", "ESR1", "PGR", "MKI67"]


def _dense_sum(x, axis: int) -> np.ndarray:
    return np.asarray(x.sum(axis=axis)).ravel()


def run(dataset_id: str, sample_id: str, params: dict, progress: Callable[[float, str], None], job_id: str) -> dict:
    p = {**DEFAULT_PARAMS, **(params or {})}
    timings: dict[str, float] = {}
    t0 = time.time()

    progress(3, "Loading and validating the sample")
    sample = load_sample(dataset_id, sample_id)
    if not sample.validation.get("valid", False):
        raise ValueError("Sample failed validation: " + "; ".join(sample.validation.get("problems", [])))
    adata = sample.adata
    timings["load_s"] = time.time() - t0

    # ---------------------------------------------------------------- QC (FR-8)
    progress(10, "Quality control")
    adata.var["mt"] = adata.var_names.str.upper().str.startswith("MT-")
    sc.pp.calculate_qc_metrics(adata, qc_vars=["mt"], percent_top=None, log1p=False, inplace=True)
    has_mt = bool(adata.var["mt"].any())
    keep = (adata.obs["total_counts"] >= p["min_counts"]) & (adata.obs["n_genes_by_counts"] >= p["min_genes"])
    if has_mt:
        keep &= adata.obs["pct_counts_mt"] <= p["max_pct_mt"]
    adata.obs["qc_pass"] = keep.to_numpy()
    qc_table = adata.obs[["total_counts", "n_genes_by_counts", "pct_counts_mt", "qc_pass"]].copy()
    n_before = adata.n_obs
    adata = adata[keep.to_numpy()].copy()
    genes_before = adata.n_vars
    sc.pp.filter_genes(adata, min_cells=p["min_cells"])
    if adata.n_obs < 50:
        raise ValueError(f"Only {adata.n_obs} spots passed QC. Loosen the QC thresholds and try again.")

    # ---------------------------------------------------------------- normalise + HVG + scale
    progress(22, "Normalising (counts per 10,000, then log1p)")
    adata.layers["counts"] = adata.X.copy()                       # raw counts preserved (PRD 11.3)
    sc.pp.normalize_total(adata, target_sum=p["target_sum"])
    sc.pp.log1p(adata)
    progress(30, "Selecting highly variable genes (Seurat v3, on raw counts)")
    n_top = int(min(p["n_top_genes"], adata.n_vars))
    sc.pp.highly_variable_genes(adata, flavor="seurat_v3", n_top_genes=n_top, layer="counts")
    hv = adata[:, adata.var["highly_variable"].to_numpy()].copy()
    sc.pp.scale(hv, max_value=p["scale_max"])

    # ---------------------------------------------------------------- dimensionality reduction (FR-9)
    progress(40, "PCA")
    n_pcs = int(min(p["n_pcs"], hv.n_vars - 1, hv.n_obs - 1))
    sc.pp.pca(hv, n_comps=n_pcs, random_state=p["seed"])
    progress(50, "Neighbour graph and UMAP")
    sc.pp.neighbors(hv, n_neighbors=p["n_neighbors"], n_pcs=n_pcs, random_state=p["seed"])
    sc.tl.umap(hv, random_state=p["seed"])
    progress(62, "Leiden clustering")
    sc.tl.leiden(hv, resolution=p["resolution"], flavor="igraph", n_iterations=2, directed=False,
                 random_state=p["seed"])
    adata.obsm["X_pca"] = hv.obsm["X_pca"]
    adata.obsm["X_umap"] = hv.obsm["X_umap"]
    adata.obs["cluster"] = pd.Categorical(hv.obs["leiden"].astype(str),
                                          categories=sorted(hv.obs["leiden"].unique(), key=int))
    variance_ratio = hv.uns["pca"]["variance_ratio"].tolist()
    del hv

    progress(68, "Finding top genes per cluster")
    sc.tl.rank_genes_groups(adata, "cluster", method="t-test", n_genes=10)
    rg = adata.uns["rank_genes_groups"]
    markers = {c: [{"gene": str(g), "logfc": float(lf), "padj": float(pa)}
                   for g, lf, pa in zip(rg["names"][c], rg["logfoldchanges"][c], rg["pvals_adj"][c])]
               for c in adata.obs["cluster"].cat.categories}

    # ---------------------------------------------------------------- neighbourhood enrichment (FR-12)
    progress(75, "Spatial neighbourhood enrichment (Squidpy)")
    import squidpy as sq
    sq.gr.spatial_neighbors(adata, coord_type="grid", n_neighs=6)
    sq.gr.nhood_enrichment(adata, cluster_key="cluster", n_perms=p["nhood_perms"], seed=p["seed"],
                           show_progress_bar=False)
    sq.gr.interaction_matrix(adata, cluster_key="cluster", normalized=False)
    z = np.nan_to_num(adata.uns["cluster_nhood_enrichment"]["zscore"])
    p_approx = 2 * norm.sf(np.abs(z))
    interactions = np.asarray(adata.uns["cluster_interactions"])

    # ---------------------------------------------------------------- abundance from raw counts (FR-11)
    progress(85, "Most abundant genes from raw counts")
    counts = adata.layers["counts"]
    totals = _dense_sum(counts, 0)
    detected = _dense_sum(counts > 0, 0) / adata.n_obs
    order = np.argsort(totals)[::-1]
    grand_total = float(totals.sum())
    rank = np.empty_like(order)
    rank[order] = np.arange(1, len(order) + 1)
    abundance = [{"rank": int(i + 1), "gene": str(adata.var_names[j]), "total_counts": int(totals[j]),
                  "share_of_all_counts_pct": float(100 * totals[j] / grand_total),
                  "spots_detected_pct": float(100 * detected[j])} for i, j in enumerate(order[:20])]
    goi = []
    for g in GENES_OF_INTEREST:
        if g in adata.var_names:
            j = adata.var_names.get_loc(g)
            goi.append({"gene": g, "present": True, "rank": int(rank[j]), "total_counts": int(totals[j]),
                        "spots_detected_pct": float(100 * detected[j])})
        else:
            goi.append({"gene": g, "present": False,
                        "note": "Not in this dataset after QC (not measured or detected in fewer than min_cells spots)."})

    # ---------------------------------------------------------------- agreement with expert labels
    label_agreement = None
    if "expert_label" in adata.obs:
        lab = adata.obs["expert_label"].astype(str)
        mask = ~lab.isin(["Unlabelled", "Uncertain", "Artefact"])
        if mask.sum() > 10:
            label_agreement = {
                "ari": float(adjusted_rand_score(lab[mask], adata.obs["cluster"][mask])),
                "nmi": float(normalized_mutual_info_score(lab[mask], adata.obs["cluster"][mask])),
                "spots_compared": int(mask.sum()),
                "note": "Clusters come from genes only; expert labels come from the H&E image. "
                        "Agreement is measured, not assumed (Unlabelled/Uncertain/Artefact spots excluded).",
                "crosstab": pd.crosstab(adata.obs["cluster"][mask].astype(str), lab[mask]).to_dict(),
            }

    # ---------------------------------------------------------------- save
    progress(92, "Saving processed data")
    out_dir = PROCESSED_DIR / job_id
    out_dir.mkdir(parents=True, exist_ok=True)
    qc_table.to_csv(out_dir / "qc_all_spots.csv")
    for key in ("spatial_neighbors", "cluster_nhood_enrichment", "cluster_interactions"):
        adata.uns.pop(key, None)
    adata.write_h5ad(out_dir / "processed.h5ad")
    timings["total_s"] = time.time() - t0

    sizes = adata.obs["cluster"].value_counts().reindex(adata.obs["cluster"].cat.categories)
    qc_after = adata.obs[["total_counts", "n_genes_by_counts", "pct_counts_mt"]]
    return {
        "metrics": {"n_spots": int(adata.n_obs), "n_genes": int(adata.n_vars),
                    "n_clusters": int(len(sizes)),
                    **({"ari_vs_expert": label_agreement["ari"]} if label_agreement else {})},
        "visualization_paths": [str(out_dir / "processed.h5ad"), str(out_dir / "qc_all_spots.csv")],
        "result_metadata": {
            "dataset_id": dataset_id, "sample_id": sample_id, "parameters": p,
            "validation": sample.validation,
            "image_path": str(sample.image_path) if sample.image_path else None,
            "image_scale": sample.image_scale, "spot_diameter_fullres": sample.spot_diameter_fullres,
            "processed_path": str(out_dir / "processed.h5ad"),
            "qc": {"spots_before": int(n_before), "spots_after": int(adata.n_obs),
                   "genes_before": int(genes_before), "genes_after": int(adata.n_vars),
                   "has_mito_genes": has_mt,
                   "median_counts": float(qc_after["total_counts"].median()),
                   "median_genes": float(qc_after["n_genes_by_counts"].median()),
                   "median_pct_mt": float(qc_after["pct_counts_mt"].median())},
            "pca_variance_ratio": variance_ratio,
            "n_pcs_used": n_pcs, "n_hvg": n_top,
            "clusters": [{"cluster": c, "spots": int(n)} for c, n in sizes.items()],
            "cluster_markers": markers,
            "marker_method": "t-test on log-normalised expression (scanpy rank_genes_groups)",
            "nhood": {"clusters": list(map(str, sizes.index)), "zscore": z.round(3).tolist(),
                      "p_approx": p_approx.tolist(), "interactions": interactions.astype(int).tolist(),
                      "graph": "Visium honeycomb grid, 6 nearest spots (squidpy spatial_neighbors, coord_type='grid')",
                      "null_model": f"{p['nhood_perms']} random permutations of cluster labels over the same graph; "
                                    "z = (observed − mean permuted) / sd permuted. p-values are a two-sided normal "
                                    "approximation of z (shown for orientation, not multiple-testing corrected)."},
            "abundance_top20": abundance,
            "abundance_rule": "Sum of raw UMI counts per gene over all spots that passed QC.",
            "genes_of_interest": goi,
            "label_agreement": label_agreement,
            "timings": timings,
        },
    }
