"""TumourSpot: does each Visium spot contain tumour, stroma and/or immune cells?

Ground truth: the per-spot pathology annotation of Wu et al. 2021 (6 breast cancer patients).
Each annotation is turned into three yes/no answers (a spot can have several).
Evaluation: leave-one-patient-out (train on 5 patients, test on the 6th, for every patient).

Three model variants are compared honestly:
  markers           – 3 features: average log-expression of curated marker genes per tissue type
  genes             – log-expression of ~2,000 genes (variable genes chosen on the training patients only + markers)
  genes+neighbours  – the same, plus the average of the 6 surrounding spots (spatial context)
Features are standardised with the training patients' mean and sd. A side experiment on the same folds
(per-sample z-scores, excluding Necrosis, C = 1.0) scored lower on average, see docs/MODEL_DOCUMENTATION.md.
"""
from __future__ import annotations

import time
from typing import Callable

import joblib
import numpy as np
import pandas as pd
import scanpy as sc
from scipy import sparse
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, balanced_accuracy_score, confusion_matrix, f1_score,
                             precision_score, recall_score, roc_auc_score)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ...config import DATA_DIR, MODELS_DIR, PROCESSED_DIR, RANDOM_SEED
from ..spatial_analysis.io import SpatialSample, load_sample, load_wu2021

LABELS = ["tumour", "stroma", "immune"]
VARIANTS = ["markers", "genes", "genes+neighbours"]
WU_ROOT = DATA_DIR / "spatial" / "wu2021"
WU_PATIENTS = ["1142243F", "1160920F", "CID4290", "CID4465", "CID44971", "CID4535"]

MARKERS = {
    "tumour": ["EPCAM", "KRT8", "KRT18", "KRT19", "KRT7", "CDH1", "CLDN4", "MUC1", "ERBB2", "ESR1", "GATA3", "TFF1"],
    "stroma": ["COL1A1", "COL1A2", "COL3A1", "DCN", "LUM", "ACTA2", "FAP", "PDGFRB", "SPARC", "POSTN"],
    "immune": ["PTPRC", "CD3E", "CD3D", "CD2", "CD8A", "CD4", "CD68", "CD163", "CD14", "MS4A1", "CD79A", "LYZ"],
}
EXCLUDED_ANNOTATIONS = {"", "na", "nan", "unlabelled", "uncertain", "artefact"}


def labels_from_annotation(text: str) -> tuple[int, int, int] | None:
    """'Invasive cancer + stroma + lymphocytes' -> (1, 1, 1). None = not usable for training/testing."""
    t = str(text).strip().lower()
    if t in EXCLUDED_ANNOTATIONS:
        return None
    tumour = any(k in t for k in ("invasive cancer", "dcis", "cancer trapped"))
    stroma = "stroma" in t
    immune = "lymphocyte" in t or "tls" in t
    return int(tumour), int(stroma), int(immune)


ANNOTATION_RULES = {
    "tumour": "annotation mentions 'Invasive cancer', 'DCIS' or 'Cancer trapped'",
    "stroma": "annotation mentions 'stroma'",
    "immune": "annotation mentions 'lymphocytes' or 'TLS' (tertiary lymphoid structure)",
    "excluded": "Artefact, Uncertain and unlabelled spots are left out; Necrosis, Adipose tissue and normal "
                "ducts/glands count as 'no' for the types they do not mention.",
}


# ---------------------------------------------------------------- data preparation
def _prepare(sample: SpatialSample, min_counts: int = 200, min_genes: int = 100) -> sc.AnnData:
    a = sample.adata
    sc.pp.calculate_qc_metrics(a, percent_top=None, log1p=False, inplace=True)
    a = a[(a.obs["total_counts"] >= min_counts) & (a.obs["n_genes_by_counts"] >= min_genes)].copy()
    sc.pp.normalize_total(a, target_sum=1e4)
    sc.pp.log1p(a)
    a.uns["image"] = {"path": str(sample.image_path) if sample.image_path else None, "scale": sample.image_scale,
                      "spot_diameter_fullres": sample.spot_diameter_fullres}
    return a


def hex_adjacency(a: sc.AnnData) -> sparse.csr_matrix:
    """Row-normalised adjacency to the 6 honeycomb neighbours (kNN on coordinates if no array grid)."""
    n = a.n_obs
    if "array_row" in a.obs:
        r, c = a.obs["array_row"].to_numpy(), a.obs["array_col"].to_numpy()
        where = {(ri, ci): i for i, (ri, ci) in enumerate(zip(r, c))}
        rows, cols = [], []
        for i, (ri, ci) in enumerate(zip(r, c)):
            for dr, dc in ((0, -2), (0, 2), (-1, -1), (-1, 1), (1, -1), (1, 1)):
                j = where.get((ri + dr, ci + dc))
                if j is not None:
                    rows.append(i)
                    cols.append(j)
        adj = sparse.csr_matrix((np.ones(len(rows)), (rows, cols)), shape=(n, n))
    else:
        from sklearn.neighbors import NearestNeighbors
        nn = NearestNeighbors(n_neighbors=min(7, n)).fit(a.obsm["spatial"])
        _, idx = nn.kneighbors(a.obsm["spatial"])
        rows = np.repeat(np.arange(n), idx.shape[1] - 1)
        adj = sparse.csr_matrix((np.ones(len(rows)), (rows, idx[:, 1:].ravel())), shape=(n, n))
    deg = np.asarray(adj.sum(axis=1)).ravel()
    deg[deg == 0] = 1
    return sparse.diags(1 / deg) @ adj


def _log_values(a: sc.AnnData, genes: list[str]) -> tuple[np.ndarray, float]:
    """Log-normalised expression in a fixed gene order. Genes missing from the sample are 0 (not detected)."""
    present = [g for g in genes if g in a.var_names]
    x = np.zeros((a.n_obs, len(genes)), dtype=np.float32)
    if present:
        sub = a[:, present].X
        pos = {g: i for i, g in enumerate(genes)}
        x[:, [pos[g] for g in present]] = sub.toarray() if sparse.issparse(sub) else np.asarray(sub)
    return x, 1 - len(present) / max(len(genes), 1)


def features(a: sc.AnnData, genes: list[str], variant: str, adj: sparse.csr_matrix | None = None) -> tuple[np.ndarray, float]:
    if variant == "markers":
        cols, missing = [], []
        for t in LABELS:
            x, miss = _log_values(a, MARKERS[t])
            present = [g in a.var_names for g in MARKERS[t]]
            cols.append(x[:, present].mean(1) if any(present) else np.zeros(a.n_obs))
            missing.append(miss)
        return np.column_stack(cols).astype(np.float32), float(np.mean(missing))
    z, missing = _log_values(a, genes)
    if variant == "genes+neighbours":
        adj = adj if adj is not None else hex_adjacency(a)
        z = np.hstack([z, np.asarray(adj @ z, dtype=np.float32)])
    return z, missing


def gene_panel(train: list[sc.AnnData], common: set[str], n_hvg: int = 500) -> list[str]:
    """Variable genes chosen on the TRAINING patients only (no information from the test patient)."""
    chosen: set[str] = set()
    for a in train:
        sub = a[:, sorted(common)].copy()
        sc.pp.highly_variable_genes(sub, flavor="seurat", n_top_genes=n_hvg)
        chosen |= set(sub.var_names[sub.var["highly_variable"].to_numpy()])
    chosen |= {g for t in LABELS for g in MARKERS[t] if g in common}
    return sorted(chosen)


def _labels(a: sc.AnnData) -> tuple[np.ndarray, np.ndarray]:
    lab = [labels_from_annotation(t) for t in a.obs["expert_label"]]
    usable = np.array([l is not None for l in lab])
    y = np.array([l if l is not None else (0, 0, 0) for l in lab], dtype=int)
    return y, usable


def _new_model():
    """Standardise with the training patients' mean/sd, then L2 logistic regression."""
    return make_pipeline(StandardScaler(),
                         LogisticRegression(C=0.05, class_weight="balanced", max_iter=3000, random_state=RANDOM_SEED))


def _metrics(y: np.ndarray, p: np.ndarray) -> dict:
    pred = (p >= 0.5).astype(int)
    both = len(np.unique(y)) == 2
    return {
        "auroc": float(roc_auc_score(y, p)) if both else None,
        "avg_precision": float(average_precision_score(y, p)) if both else None,
        "f1": float(f1_score(y, pred, zero_division=0)),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "balanced_accuracy": float(balanced_accuracy_score(y, pred)) if both else None,
        "n_positive": int(y.sum()), "n_negative": int(len(y) - y.sum()),
    }


# ---------------------------------------------------------------- training + leave-one-patient-out evaluation
def train_and_evaluate(progress: Callable[[float, str], None], job_id: str) -> dict:
    t0 = time.time()
    data: dict[str, sc.AnnData] = {}
    for i, pid in enumerate(WU_PATIENTS):
        progress(2 + 3 * i, f"Loading patient {pid}")
        data[pid] = _prepare(load_wu2021(WU_ROOT, pid))
    common = set.intersection(*(set(a.var_names) for a in data.values()))
    adj = {pid: hex_adjacency(a) for pid, a in data.items()}
    ys = {pid: _labels(a) for pid, a in data.items()}

    rows, pooled = [], {v: {l: ([], []) for l in LABELS} for v in VARIANTS}
    oof = {}
    best_for_maps = "genes+neighbours"
    for k, test_pid in enumerate(WU_PATIENTS):
        progress(20 + 60 * k / len(WU_PATIENTS), f"Fold {k + 1}/6: testing on unseen patient {test_pid}")
        train_ids = [p for p in WU_PATIENTS if p != test_pid]
        genes = gene_panel([data[p] for p in train_ids], common)
        test_probs = {}
        for variant in VARIANTS:
            xtr = np.vstack([features(data[p], genes, variant, adj[p])[0][ys[p][1]] for p in train_ids])
            ytr = np.vstack([ys[p][0][ys[p][1]] for p in train_ids])
            xte_all = features(data[test_pid], genes, variant, adj[test_pid])[0]
            yte, usable = ys[test_pid]
            for li, label in enumerate(LABELS):
                if len(np.unique(ytr[:, li])) < 2:
                    continue
                model = _new_model().fit(xtr, ytr[:, li])
                p_all = model.predict_proba(xte_all)[:, 1]
                if variant == best_for_maps:
                    test_probs[label] = p_all
                p, y = p_all[usable], yte[usable, li]
                rows.append({"patient": test_pid, "subtype": str(data[test_pid].obs["subtype"].iloc[0]),
                             "variant": variant, "label": label, "n_genes": len(genes) if variant != "markers" else 3,
                             **_metrics(y, p)})
                pooled[variant][label][0].append(y)
                pooled[variant][label][1].append(p)
        a = data[test_pid]
        img = a.uns["image"]
        xy = a.obsm["spatial"] * img["scale"]
        df = pd.DataFrame({"barcode": a.obs_names, "x": xy[:, 0], "y": xy[:, 1],
                           "expert_label": a.obs["expert_label"].to_numpy(), "usable": ys[test_pid][1]})
        for li, label in enumerate(LABELS):
            df[f"true_{label}"] = ys[test_pid][0][:, li]
            df[f"p_{label}"] = test_probs.get(label, np.full(a.n_obs, np.nan))
        oof[test_pid] = {"table": df, "image": img}

    progress(82, "Summarising leave-one-patient-out results")
    per_patient = pd.DataFrame(rows)
    summary = (per_patient.groupby(["variant", "label"])[["auroc", "avg_precision", "f1", "balanced_accuracy"]]
               .agg(["mean", "std"]).round(4))
    summary.columns = [f"{m}_{s}" for m, s in summary.columns]
    summary = summary.reset_index()
    confusion = {}
    for v in VARIANTS:
        confusion[v] = {}
        for label in LABELS:
            if pooled[v][label][0]:
                y = np.concatenate(pooled[v][label][0])
                p = np.concatenate(pooled[v][label][1])
                confusion[v][label] = confusion_matrix(y, (p >= 0.5).astype(int), labels=[0, 1]).tolist()
    mean_auc = summary.groupby("variant")["auroc_mean"].mean()
    chosen = str(mean_auc.idxmax())

    # ---------------------------------------------------------------- final model on all 6 patients
    progress(88, f"Training the final '{chosen}' model on all 6 patients")
    genes_all = gene_panel(list(data.values()), common)
    x_all = np.vstack([features(data[p], genes_all, chosen, adj[p])[0][ys[p][1]] for p in WU_PATIENTS])
    y_all = np.vstack([ys[p][0][ys[p][1]] for p in WU_PATIENTS])
    final = {label: _new_model().fit(x_all, y_all[:, li]) for li, label in enumerate(LABELS)}
    feat_names = (genes_all if chosen != "markers" else [f"{t}_marker_score" for t in LABELS])
    if chosen == "genes+neighbours":
        feat_names = genes_all + [f"{g} (neighbours)" for g in genes_all]
    top_features = {}
    for label, m in final.items():
        coef = m[-1].coef_.ravel()   # weights on standardised features
        order = np.argsort(coef)[::-1]
        top_features[label] = [{"feature": feat_names[i], "weight": float(coef[i])} for i in order[:15]]

    out_dir = PROCESSED_DIR / job_id
    out_dir.mkdir(parents=True, exist_ok=True)
    for pid, o in oof.items():
        o["table"].to_csv(out_dir / f"oof_{pid}.csv", index=False)
    per_patient.to_csv(out_dir / "lopo_per_patient.csv", index=False)
    ckpt = MODELS_DIR / "checkpoints" / f"tumourspot_{job_id}.joblib"
    joblib.dump({"variant": chosen, "genes": genes_all, "models": final, "markers": MARKERS,
                 "labels": LABELS, "trained_on": WU_PATIENTS}, ckpt)

    return {
        "metrics": {f"auroc_{l}": float(summary.loc[(summary["variant"] == chosen) & (summary["label"] == l),
                                                     "auroc_mean"].iloc[0]) for l in LABELS},
        "visualization_paths": [str(out_dir), str(ckpt)],
        "result_metadata": {
            "chosen_variant": chosen,
            "chosen_rule": "variant with the highest mean leave-one-patient-out AUROC across the three labels "
                           "(choosing on the same folds makes this estimate slightly optimistic)",
            "summary": summary.to_dict(orient="records"),
            "per_patient": per_patient.round(4).replace({np.nan: None}).to_dict(orient="records"),
            "confusion_pooled": confusion,
            "top_features": top_features,
            "annotation_rules": ANNOTATION_RULES,
            "markers": MARKERS,
            "patients": {pid: {"subtype": str(data[pid].obs["subtype"].iloc[0]), "spots": int(data[pid].n_obs),
                               "usable_spots": int(ys[pid][1].sum()),
                               "positives": {l: int(ys[pid][0][ys[pid][1], i].sum()) for i, l in enumerate(LABELS)},
                               "image": oof[pid]["image"]} for pid in WU_PATIENTS},
            "n_common_genes": len(common), "n_panel_genes_final": len(genes_all),
            "checkpoint": str(ckpt), "oof_dir": str(out_dir),
            "maps_variant": best_for_maps,
            "model": "Logistic regression (L2, C=0.05, class_weight='balanced'), one per label; "
                     "log-normalised features standardised with the training patients' mean and sd",
            "seed": RANDOM_SEED, "runtime_s": time.time() - t0,
        },
    }


# ---------------------------------------------------------------- applying the final model to any sample
def predict(checkpoint: str, dataset_id: str, sample_id: str, progress: Callable[[float, str], None], job_id: str) -> dict:
    progress(5, "Loading the trained model")
    bundle = joblib.load(checkpoint)
    progress(15, "Loading and normalising the sample")
    a = _prepare(load_sample(dataset_id, sample_id))
    progress(50, "Building features")
    x, missing = features(a, bundle["genes"], bundle["variant"])
    progress(75, "Predicting tumour / stroma / immune for every spot")
    probs = {label: bundle["models"][label].predict_proba(x)[:, 1] for label in LABELS}
    img = a.uns["image"]
    xy = a.obsm["spatial"] * img["scale"]
    df = pd.DataFrame({"barcode": a.obs_names, "x": xy[:, 0], "y": xy[:, 1], **{f"p_{l}": probs[l] for l in LABELS}})
    if "expert_label" in a.obs:
        df["expert_label"] = a.obs["expert_label"].to_numpy()
    out_dir = PROCESSED_DIR / job_id
    out_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_dir / "predictions.csv", index=False)
    in_training = dataset_id == "wu2021_breast_visium" and sample_id in bundle["trained_on"]
    share = {l: float(100 * (probs[l] >= 0.5).mean()) for l in LABELS}
    return {
        "metrics": {f"pct_spots_{l}": share[l] for l in LABELS},
        "visualization_paths": [str(out_dir / "predictions.csv")],
        "result_metadata": {
            "dataset_id": dataset_id, "sample_id": sample_id, "n_spots": int(a.n_obs),
            "pct_spots_predicted": share,
            "mean_probability": {l: float(probs[l].mean()) for l in LABELS},
            "missing_gene_fraction": float(missing),
            "warning": ("This patient was part of the final model's training data, so these maps are not a test. "
                        "Use the leave-one-patient-out view for honest results.") if in_training else
                       ("No expert labels for this sample: maps are model predictions only, no accuracy is claimed."),
            "image": img, "predictions_path": str(out_dir / "predictions.csv"),
            "model_checkpoint": checkpoint, "variant": bundle["variant"],
        },
    }
