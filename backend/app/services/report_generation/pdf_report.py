"""PDF research report (PRD module 5) built only from results stored by earlier analyses.

Sections whose analysis has not been run say so instead of showing anything invented.
"""
from __future__ import annotations

import io
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Callable

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import cm  # noqa: E402
from reportlab.platypus import (Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,  # noqa: E402
                                TableStyle)

from ...config import APP_NAME, REPORTS_DIR, TAGLINE
from ...database.store import store

BRAND = colors.HexColor("#be185d")
INK = colors.HexColor("#111a2e")
styles = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=styles["Heading1"], textColor=INK, fontSize=17, spaceAfter=8)
H2 = ParagraphStyle("h2", parent=styles["Heading2"], textColor=BRAND, fontSize=13, spaceBefore=10, spaceAfter=6)
BODY = ParagraphStyle("body", parent=styles["BodyText"], fontSize=9.2, leading=12.5)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, leading=10, textColor=colors.HexColor("#475569"))


def _latest(analysis_type: str) -> dict | None:
    rs = sorted(store.list("results", analysis_type=analysis_type), key=lambda r: r["created_at"], reverse=True)
    return rs[0] if rs else None


def _table(rows: list[list], col_widths=None, header=True) -> Table:
    t = Table([[Paragraph(escape(str(c)), SMALL) for c in r] for r in rows], colWidths=col_widths,   # "H&E" must stay literal
              repeatRows=1 if header else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
             ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")))
    t.setStyle(TableStyle(style))
    return t


def _fig(fig, width_cm: float = 16) -> Image:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    w, h = fig.get_size_inches()
    return Image(buf, width=width_cm * cm, height=width_cm * cm * h / w)


def _fmt(v, d=3):
    return "n/a" if v is None or (isinstance(v, float) and np.isnan(v)) else (f"{v:.{d}f}" if isinstance(v, float) else str(v))


# ---------------------------------------------------------------- sections
def _datasets() -> list:
    out = [Paragraph("1. Datasets", H2)]
    rows = [["Dataset", "Type", "Status", "Licence", "Citation / source"]]
    for d in sorted(store.list("datasets"), key=lambda d: d["dataset_id"]):
        m = d.get("metadata", {})
        rows.append([d["dataset_name"], d["dataset_type"], d["validation_status"], m.get("license", ""),
                     m.get("citation") or m.get("source", "")])
    out.append(_table(rows, [4.2 * cm, 2.6 * cm, 1.6 * cm, 2.2 * cm, 6.4 * cm]))
    return out


def _spatial() -> list:
    out = [Paragraph("2. Spatial transcriptomics", H2)]
    results = sorted(store.list("results", analysis_type="spatial_analysis"), key=lambda r: r["created_at"], reverse=True)
    latest: dict[str, dict] = {}
    for r in results:
        latest.setdefault(r["result_metadata"]["sample_id"], r)
    if not latest:
        return out + [Paragraph("No spatial analysis has been run yet.", BODY)]
    for sid, r in list(latest.items())[:4]:
        m = r["result_metadata"]
        q, p = m["qc"], m["parameters"]
        out.append(Paragraph(f"<b>Sample {sid}</b> ({m['dataset_id']}) · job {r['job_id']}", BODY))
        out.append(Paragraph(
            f"QC: {q['spots_after']} of {q['spots_before']} spots kept, {q['genes_after']} genes; median counts "
            f"{q['median_counts']:.0f}, median genes {q['median_genes']:.0f}, median mitochondrial {q['median_pct_mt']:.1f}%. "
            f"Parameters: min_counts {p['min_counts']}, min_genes {p['min_genes']}, max_pct_mt {p['max_pct_mt']}, "
            f"Seurat v3 HVG {m['n_hvg']}, scale max {p['scale_max']}, PCA {m['n_pcs_used']}, neighbours {p['n_neighbors']}, "
            f"Leiden resolution {p['resolution']}, {p['nhood_perms']} permutations, seed {p['seed']}.", BODY))
        la = m.get("label_agreement")
        if la:
            out.append(Paragraph(f"Clusters vs expert labels: ARI {la['ari']:.3f}, NMI {la['nmi']:.3f} ({la['spots_compared']} spots).", BODY))
        top = ", ".join(f"{a['gene']} ({a['total_counts']:,})" for a in m["abundance_top20"][:6])
        out.append(Paragraph(f"Most abundant genes ({m['abundance_rule']}): {top}. High abundance does not imply a biomarker.", BODY))
        goi = "; ".join(f"{g['gene']}: rank {g['rank']}" if g["present"] else f"{g['gene']}: not in data after QC"
                        for g in m["genes_of_interest"])
        out.append(Paragraph(f"Genes of interest: {goi}.", SMALL))
        try:
            import scanpy as sc
            a = sc.read_h5ad(m["processed_path"])
            fig, axes = plt.subplots(1, 3, figsize=(15, 4.6))
            if m["image_path"]:
                axes[0].imshow(plt.imread(m["image_path"]))
            xy = a.obsm["spatial"] * m["image_scale"]
            codes = a.obs["cluster"].cat.codes.to_numpy()
            axes[0].scatter(xy[:, 0], xy[:, 1], c=codes, cmap="tab20", s=4)
            axes[0].set_title("Leiden clusters on tissue"); axes[0].axis("off")
            axes[1].scatter(a.obsm["X_umap"][:, 0], a.obsm["X_umap"][:, 1], c=codes, cmap="tab20", s=3)
            axes[1].set_title("UMAP"); axes[1].set_xticks([]); axes[1].set_yticks([])
            z = np.array(m["nhood"]["zscore"])
            lim = np.abs(z).max() or 1
            im = axes[2].imshow(z, cmap="RdBu_r", vmin=-lim, vmax=lim)
            axes[2].set_xticks(range(len(z)), m["nhood"]["clusters"]); axes[2].set_yticks(range(len(z)), m["nhood"]["clusters"])
            axes[2].set_title("Neighbourhood enrichment (z)"); fig.colorbar(im, ax=axes[2], shrink=0.8)
            out.append(_fig(fig))
        except Exception as exc:  # the report must still be produced
            out.append(Paragraph(f"(Figures unavailable: {exc})", SMALL))
        out.append(Spacer(1, 6))
    return out


def _tumourspot() -> list:
    out = [Paragraph("3. TumourSpot: tumour / stroma / immune per spot", H2)]
    r = _latest("tumourspot_training")
    if not r:
        return out + [Paragraph("The TumourSpot model has not been trained yet.", BODY)]
    m = r["result_metadata"]
    out.append(Paragraph(
        f"Ground truth: per-spot pathology annotation of Wu et al. 2021 (6 patients). Evaluation: leave-one-patient-out. "
        f"Model: {m['model']}. Chosen variant: <b>{m['chosen_variant']}</b> ({m['chosen_rule']}).", BODY))
    s = pd.DataFrame(m["summary"])
    rows = [["Variant", "Label", "AUROC mean ± sd", "F1 mean", "Balanced acc."]]
    for _, x in s.iterrows():
        rows.append([x["variant"], x["label"], f"{_fmt(x['auroc_mean'])} ± {_fmt(x['auroc_std'])}", _fmt(x["f1_mean"]),
                     _fmt(x["balanced_accuracy_mean"])])
    out.append(_table(rows, [3.5 * cm, 2.2 * cm, 4 * cm, 2.5 * cm, 3 * cm]))
    fig, ax = plt.subplots(figsize=(8, 3.2))
    for i, v in enumerate(s["variant"].unique()):
        sub = s[s["variant"] == v].set_index("label").reindex(["tumour", "stroma", "immune"])
        ax.bar(np.arange(3) + i * 0.27, sub["auroc_mean"], 0.27, yerr=sub["auroc_std"], label=v, capsize=2)
    ax.axhline(0.5, ls="--", c="grey"); ax.set_xticks(np.arange(3) + 0.27, ["tumour", "stroma", "immune"])
    ax.set_ylim(0, 1); ax.set_ylabel("AUROC (unseen patient)"); ax.legend(fontsize=8)
    out.append(_fig(fig, 13))
    out.append(Paragraph("Annotation rules: " + "; ".join(f"{k}: {v}" for k, v in m["annotation_rules"].items()), SMALL))
    return out


def _histo() -> list:
    out = [Paragraph("4. Histopathology: BreakHis benign vs malignant", H2)]
    r = _latest("histopathology_training")
    if not r:
        return out + [Paragraph("The histopathology model has not been trained yet.", BODY)]
    m = r["result_metadata"]
    t, p = m["test_image_level"], m["test_patient_level"]
    out.append(Paragraph(f"{m['architecture']}. {m['image_preprocessing']}. Patient-level split; patients shared between "
                         f"splits: {sum(m['overlap_check'].values())}. Best epoch {m['best_epoch']} chosen on validation patients.", BODY))
    rows = [["Level", "Accuracy", "Precision", "Recall", "F1", "ROC-AUC", "n"],
            ["Test images", _fmt(t["accuracy"]), _fmt(t["precision"]), _fmt(t["recall"]), _fmt(t["f1"]), _fmt(t["roc_auc"]), t["n"]],
            ["Test patients", _fmt(p["accuracy"]), _fmt(p["precision"]), _fmt(p["recall"]), _fmt(p["f1"]), _fmt(p["roc_auc"]), p["n"]]]
    for mag, v in m["test_by_magnification"].items():
        rows.append([f"Images {mag}", _fmt(v["accuracy"]), _fmt(v["precision"]), _fmt(v["recall"]), _fmt(v["f1"]), _fmt(v["roc_auc"]), v["n"]])
    out.append(_table(rows))
    u = m["uncertainty"]
    out.append(Paragraph(f"Uncertain band {u['band']}: {u['share_flagged_uncertain'] * 100:.1f}% of test images flagged; "
                         f"accuracy on the rest {_fmt(u['accuracy_on_confident'])} vs {_fmt(u['accuracy_all'])} overall.", BODY))
    h = pd.DataFrame(m["history"])
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.4))
    axes[0].plot(h["epoch"], h["train_loss"], label="train"); axes[0].plot(h["epoch"], h["val_loss"], label="validation")
    axes[0].axvline(m["best_epoch"], ls="--", c="grey"); axes[0].set_title("Loss"); axes[0].legend()
    cm_ = np.array(t["confusion_matrix"])
    axes[1].imshow(cm_, cmap="Blues")
    for (i, j), v in np.ndenumerate(cm_):
        axes[1].text(j, i, str(v), ha="center", va="center")
    axes[1].set_xticks([0, 1], ["pred benign", "pred malignant"]); axes[1].set_yticks([0, 1], ["true benign", "true malignant"])
    axes[1].set_title("Confusion matrix (test images)")
    out.append(_fig(fig, 15))
    inf = _latest("histopathology_inference")
    if inf:
        im = inf["result_metadata"]
        try:
            from PIL import Image as PILImage
            import base64
            orig = PILImage.open(io.BytesIO(base64.b64decode(im["original_png"])))
            heat = PILImage.open(io.BytesIO(base64.b64decode(im["heatmap_png"])))
            fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
            axes[0].imshow(orig); axes[0].set_title(f"Input: {im['filename']}"); axes[0].axis("off")
            axes[1].imshow(orig); axes[1].imshow(heat, alpha=0.45); axes[1].axis("off")
            axes[1].set_title(f"Grad-CAM · {im['label']} (P malignant {im['p_malignant']:.2f})")
            out.append(_fig(fig, 14))
            out.append(Paragraph("Grad-CAM shows where the model looked; it is not a tumour outline.", SMALL))
        except Exception:
            pass
    out.append(Paragraph("Limitations: " + " ".join(m["limitations"]), SMALL))
    return out


def _multimodal() -> list:
    out = [Paragraph("5. Multimodal integration (matched section)", H2)]
    r = _latest("multimodal_integration")
    if not r:
        return out + [Paragraph("Not run yet. Unmatched datasets are never combined.", BODY)]
    m = r["result_metadata"]
    out.append(Paragraph(f"Sample {m['sample']} ({m['n_spots']} spots). {m['method']}", BODY))
    rows = [["Signature", "Modality", "Pearson r mean ± sd", "R² mean"]]
    for x in m["summary"]:
        rows.append([x["signature"], x["modality"], f"{x['r_mean']:.3f} ± {x['r_sd']:.3f}", f"{x['r2_mean']:.3f}"])
    out.append(_table(rows, [3 * cm, 3.5 * cm, 4.5 * cm, 3 * cm]))
    helps = ", ".join(f"{k}: {'yes' if v else 'no'}" for k, v in m["fusion_beats_genes_only"].items())
    out.append(Paragraph(f"Fusion better than genes alone (by more than 0.01 r): {helps}.", BODY))
    out.append(Paragraph("Limitations: " + " ".join(m["limitations"]), SMALL))
    return out


def build(progress: Callable[[float, str], None], report_id: str) -> Path:
    from ...api.system import software_versions
    path = REPORTS_DIR / f"{report_id}.pdf"
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm,
                            topMargin=1.5 * cm, bottomMargin=1.5 * cm, title=f"{APP_NAME} research report")
    story = [Paragraph(f"{APP_NAME} · Research report", H1),
             Paragraph(f"<i>{TAGLINE}</i>", BODY),
             Paragraph(f"Generated {datetime.now():%d %b %Y %H:%M} · report id {report_id}", SMALL),
             Spacer(1, 10)]
    for pct, label, fn in ((10, "Datasets", _datasets), (30, "Spatial", _spatial), (55, "TumourSpot", _tumourspot),
                           (70, "Histopathology", _histo), (85, "Multimodal", _multimodal)):
        progress(pct, f"Writing section: {label}")
        story += fn()
    story += [PageBreak(), Paragraph("6. Software versions and reproducibility", H2),
              _table([["Package", "Version"]] + [[k, v] for k, v in software_versions().items()], [6 * cm, 5 * cm]),
              Paragraph("Every analysis stores its dataset, parameters, random seed and output files in data/db and data/processed.", SMALL)]
    progress(95, "Rendering PDF")
    doc.build(story)
    return path
