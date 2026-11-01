"""Built-in public datasets. Each is registered in the store with its real on-disk status.

Nothing here is invented: a dataset is "available" only when the download script has written its
.complete marker (so half-downloaded files never count). Otherwise it shows "partial"/"missing"
with the command that downloads it (scripts/download_data.ps1).
"""
from __future__ import annotations

from pathlib import Path

from ..config import DATA_DIR
from ..database.store import now_iso, store

DOWNLOAD_HINT = "Run: powershell -ExecutionPolicy Bypass -File scripts\\download_data.ps1"

BUILTIN = [
    {
        "dataset_id": "wu2021_breast_visium",
        "dataset_name": "Wu et al. 2021 breast cancer spatial atlas (6 patients)",
        "cancer_type": "Breast",
        "dataset_type": "spatial_visium_annotated",
        "root": "spatial/wu2021",
        "required": [".complete", "metadata", "spatial", "filtered_count_matrices"],
        "metadata": {
            "role": "Main spatial dataset; per-spot pathology labels used to train and test the TumourSpot module",
            "patients": 6, "subtypes": ["TNBC", "ER+"], "platform": "10x Genomics Visium",
            "source": "Zenodo record 4739739", "license": "CC BY 4.0",
            "citation": "Wu SZ et al. A single-cell and spatially resolved atlas of human breast cancers. Nat Genet 53, 1334–1347 (2021).",
        },
    },
    {
        "dataset_id": "10x_breast_block_a_s1",
        "dataset_name": "10x Visium Human Breast Cancer, Block A Section 1",
        "cancer_type": "Breast",
        "dataset_type": "spatial_visium",
        "root": "spatial/10x_breast_block_a_s1",
        "required": [".complete", "filtered_feature_bc_matrix.h5", "spatial/scalefactors_json.json"],
        "metadata": {
            "role": "Unlabelled new input (different lab); matched full-resolution H&E used by the multimodal module",
            "platform": "10x Genomics Visium (fresh frozen)", "source": "10x Genomics public datasets (Space Ranger 1.1.0)",
            "license": "CC BY 4.0", "citation": "10x Genomics. Human Breast Cancer (Block A Section 1), Visium Spatial Gene Expression.",
        },
    },
    {
        "dataset_id": "10x_breast_block_a_s2",
        "dataset_name": "10x Visium Human Breast Cancer, Block A Section 2",
        "cancer_type": "Breast",
        "dataset_type": "spatial_visium",
        "root": "spatial/10x_breast_block_a_s2",
        "required": [".complete", "filtered_feature_bc_matrix.h5", "spatial/scalefactors_json.json"],
        "metadata": {
            "role": "Unlabelled new input: next section of the same tumour block",
            "platform": "10x Genomics Visium (fresh frozen)", "source": "10x Genomics public datasets (Space Ranger 1.1.0)",
            "license": "CC BY 4.0", "citation": "10x Genomics. Human Breast Cancer (Block A Section 2), Visium Spatial Gene Expression.",
        },
    },
    {
        "dataset_id": "10x_breast_ffpe",
        "dataset_name": "10x Visium FFPE Human Breast Cancer",
        "cancer_type": "Breast",
        "dataset_type": "spatial_visium",
        "root": "spatial/10x_breast_ffpe",
        "required": [".complete", "filtered_feature_bc_matrix.h5", "spatial/scalefactors_json.json"],
        "metadata": {
            "role": "Unlabelled new input: different patient and FFPE preparation",
            "platform": "10x Genomics Visium (FFPE)", "source": "10x Genomics public datasets (Space Ranger 1.3.0)",
            "license": "CC BY 4.0", "citation": "10x Genomics. Human Breast Cancer (FFPE), Visium Spatial Gene Expression.",
        },
    },
    {
        "dataset_id": "10x_breast_block_a_s1_fullres",
        "dataset_name": "Full-resolution H&E of 10x Block A Section 1",
        "cancer_type": "Breast",
        "dataset_type": "multimodal_image",
        "root": "multimodal",
        "required": ["10x_breast_block_a_s1_fullres.tif", "10x_breast_block_a_s1_fullres.tif.complete"],
        "metadata": {
            "role": "Matched H&E for the multimodal module (same tissue section as 10x_breast_block_a_s1)",
            "source": "10x Genomics public datasets", "license": "CC BY 4.0",
        },
    },
    {
        "dataset_id": "breakhis",
        "dataset_name": "BreakHis breast histopathology (82 patients)",
        "cancer_type": "Breast",
        "dataset_type": "histopathology",
        "root": "histopathology",
        "required": [".complete", "BreaKHis_v1"],
        "metadata": {
            "role": "Benign vs malignant image classification with patient-level splits",
            "patients": 82, "images": 7909, "magnifications": ["40X", "100X", "200X", "400X"],
            "source": "https://www.inf.ufpr.br/vri/databases/breast-cancer-histopathological-database-breakhis/",
            "license": "Free for research use with citation",
            "citation": "Spanhol FA et al. A dataset for breast cancer histopathological image classification. IEEE TBME 63(7), 1455–1462 (2016).",
        },
    },
]


def _status(root: Path, required: list[str]) -> str:
    if all((root / r).exists() for r in required):
        return "available"
    return "partial" if root.exists() and any(root.iterdir()) else "missing"


def refresh() -> list[dict]:
    """Re-check every built-in dataset on disk and update the store."""
    out = []
    for spec in BUILTIN:
        root = DATA_DIR / spec["root"]
        status = _status(root, spec["required"])
        existing = store.get("datasets", spec["dataset_id"]) or {}
        metadata = dict(spec["metadata"])
        computed = existing.get("metadata", {}).get("computed")   # facts measured by earlier analyses
        if computed:
            metadata["computed"] = computed
        doc = {
            "dataset_id": spec["dataset_id"],
            "dataset_name": spec["dataset_name"],
            "cancer_type": spec["cancer_type"],
            "dataset_type": spec["dataset_type"],
            "file_paths": {"root": str(root)},
            "metadata": metadata,
            "upload_date": existing.get("upload_date") or now_iso(),
            "validation_status": status,
            "builtin": True,
            "how_to_get": None if status == "available" else DOWNLOAD_HINT,
        }
        out.append(store.upsert("datasets", spec["dataset_id"], doc))
    return out
