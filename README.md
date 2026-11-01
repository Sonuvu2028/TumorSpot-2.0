# TumorSpot 2.0

**From Tissue Images to Molecular Insights – Towards Intelligent Cancer Research**

A breast cancer research web app built for the AI4BIOMED26 hackathon (theme: *TumourSpot – how much of each tissue spot is tumour, stroma or immune?*). It runs fully offline on one laptop, CPU only.

> **Disclaimer:** This platform is intended for biomedical research and educational purposes. Its outputs are not intended to replace professional pathological examination or clinical diagnosis.

## What it does

| Module | Question | Data | How it is tested |
|---|---|---|---|
| **TumourSpot** | Does each Visium spot contain tumour, stroma, immune cells? | Wu et al. 2021 atlas: 6 patients, per-spot pathology labels | Leave-one-patient-out (train on 5, test on the 6th) |
| **Spatial transcriptomics** | QC → normalise → Seurat v3 genes → PCA → UMAP → Leiden → tissue maps → Squidpy neighbourhoods | Wu 2021 + 10x Visium breast samples | Clusters compared with expert labels (ARI/NMI) |
| **Histopathology** | Is a breast tissue image benign or malignant? Where did the model look? | BreakHis: 7,909 images, 82 patients | Patient-level train/validation/test split |
| **Multimodal** | Can the H&E patch of a spot predict its gene signature? Does adding genes help? | 10x Block A Section 1 (image and genes from the same section) | Spatial block cross-validation |
| **Reports** | PDF + CSV + .h5ad exports of the real stored results | All of the above | – |

## Start it

Double-click **`start_tumorspot.bat`**, then open <http://localhost:8000>.
First-time setup (Python, packages, data download) is described in [docs/INSTALLATION.md](docs/INSTALLATION.md).

## Project layout

```
tumorspot-2/
├── backend/            FastAPI app (app/api = routes, app/services = science, tests/)
├── frontend/           React + Vite + Tailwind + TypeScript dashboard
├── data/               downloaded public datasets, processed results, JSON database (db/)
├── models/             trained checkpoints and pretrained weights
├── reports/            generated PDF reports
├── scripts/            download_data.ps1
└── docs/               INSTALLATION, API, MODEL and DATASET documentation
```

## Documentation

- [Installation](docs/INSTALLATION.md)
- [API](docs/API_DOCUMENTATION.md) (live, interactive docs at <http://localhost:8000/docs>)
- [Models](docs/MODEL_DOCUMENTATION.md)
- [Datasets](docs/DATASET_DOCUMENTATION.md)
- [Demo guide for the Final](docs/DEMO_GUIDE.md)

## Changes from the PRD (and why)

- **Breast cancer only**, at the team's request. The PRD's ovarian spatial dataset was replaced by breast cancer Visium data.
- **A TumourSpot module was added**: the hackathon theme, answered with expert labels and leave-one-patient-out testing.
- **JSON document store instead of MongoDB.** MongoDB is not installed on the demo laptop; the store keeps the PRD's collections and fields (`backend/app/database/store.py`), so swapping to MongoDB means re-implementing one class.
- **Not built (yet):** user accounts/login, Docker, whole-slide (SVS/NDPI) reading, attention-based fusion. The app says so where relevant.

## AI assistance

Code and documentation were drafted with Claude Code (Anthropic) and checked by the team.
