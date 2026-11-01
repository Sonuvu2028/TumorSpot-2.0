# API documentation

Base URL: `http://localhost:8000`. Interactive documentation (try every endpoint): <http://localhost:8000/docs>.

Long analyses never run inside an HTTP request: they return a **job** immediately. Poll `GET /api/jobs/{job_id}/status` until `status` is `completed` or `failed`. One job runs at a time (RAM protection); others wait in the queue.

Errors are JSON: `{"detail": "plain-English message"}` with a matching HTTP status (400 bad input, 404 not found, 409 not ready / missing prerequisite, 413 too large, 415 wrong file type, 422 unreadable file).

## System

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Server is up |
| GET | `/api/overview` | Dashboard numbers, all computed from stored results |
| GET | `/api/settings` | Paths, seed, upload limit, software versions |
| GET | `/api/models` | Model registry (PRD 9.5) |

## Datasets

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/datasets` | All datasets with their real on-disk status (`available` / `partial` / `missing`) |
| GET | `/api/datasets/{dataset_id}` | One dataset |
| DELETE | `/api/datasets/{dataset_id}` | Remove an uploaded dataset (built-in public data cannot be deleted) |

## Jobs

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/jobs` | All jobs, newest first |
| GET | `/api/jobs/{job_id}` | Job + its result |
| GET | `/api/jobs/{job_id}/status` | Status, progress %, message, error |
| POST | `/api/jobs/selftest` | 3-second job that checks the job system only |

## Spatial transcriptomics

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/spatial/samples` | Analysable samples (Wu patients, 10x samples, uploads) |
| GET | `/api/spatial/defaults` | Default parameters |
| POST | `/api/spatial/analyze` (alias `/preprocess`) | Body `{dataset_id, sample_id, params}` → job running QC → normalisation → HVG → PCA → neighbours → UMAP → Leiden → Squidpy enrichment |
| POST | `/api/spatial/upload` | Multipart file: `.zip` of Space Ranger output or `.h5ad` → validated new dataset |
| GET | `/api/spatial/results` | Finished analyses |
| GET | `/api/spatial/results/{job_id}` | Summary: QC, parameters, PCA variance, clusters, markers, enrichment, abundance, label agreement |
| GET | `/api/spatial/results/{job_id}/spots` | Per-spot coordinates, clusters, UMAP, QC, expert labels |
| GET | `/api/spatial/results/{job_id}/qc` | QC values for all spots before filtering |
| GET | `/api/spatial/results/{job_id}/image` | Tissue image |
| GET | `/api/spatial/results/{job_id}/genes?q=` | Gene name search |
| GET | `/api/spatial/results/{job_id}/gene/{gene}` | Expression per spot + per-cluster summary |
| GET | `/api/spatial/results/{job_id}/gene/{gene}/csv` | Same as CSV |
| GET | `/api/spatial/results/{job_id}/export/{kind}` | `h5ad`, `spots_csv`, `markers_csv`, `abundance_csv` |

## TumourSpot

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/tumourspot/train` | Job: leave-one-patient-out evaluation of 3 variants + final model on all 6 patients |
| GET | `/api/tumourspot/evaluations/latest` | Metrics per variant/label/patient, top features, rules |
| GET | `/api/tumourspot/evaluations/{job_id}/patients/{patient}` | Held-out predictions + expert truth per spot |
| GET | `/api/tumourspot/evaluations/{job_id}/patients/{patient}/image` | Tissue image |
| POST | `/api/tumourspot/predict` | Body `{dataset_id, sample_id}` → job applying the latest model |
| GET | `/api/tumourspot/predictions` | Finished predictions |
| GET | `/api/tumourspot/predictions/{job_id}` | Summary + per-spot probabilities |
| GET | `/api/tumourspot/predictions/{job_id}/image` / `/csv` | Image / per-spot CSV |

## Histopathology

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/histopathology/dataset` | BreakHis counts by class, magnification, subtype, split |
| POST | `/api/histopathology/train` | Job: feature extraction + training + test evaluation |
| GET | `/api/histopathology/evaluations/latest` | Test metrics (image, patient, per magnification), curves, uncertainty |
| GET | `/api/histopathology/test-images` / `/test-images/{index}` | Images from unseen test patients (demo) |
| POST | `/api/histopathology/analyze` (alias `/upload`) | Multipart image (PNG/JPG/TIFF, ≤ 50 MB) → job: prediction + Grad-CAM |
| GET | `/api/histopathology/results/{job_id}` | Prediction, probability, label (benign / malignant / uncertain), images |
| GET | `/api/histopathology/heatmap/{job_id}` | Grad-CAM PNG |

## Multimodal

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/multimodal/status` | Whether matched data is available, and why not if not |
| POST | `/api/multimodal/train` (aliases `/register`, `/extract-features`) | Job: registration check, image + gene features, fusion, spatial-block evaluation |
| GET | `/api/multimodal/results/latest` | Metrics, maps, cross-modal correlation, registration gallery |
| GET | `/api/multimodal/image` | Tissue image |

## Reports

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/reports/generate` | Job: PDF report from the latest stored results |
| GET | `/api/reports` | Generated reports |
| GET | `/api/reports/{report_id}` / `/download` | Report record / PDF file |

## Differences from the PRD endpoint list

- `/api/spatial/clustering`, `/visualize` and `/neighborhood-enrichment` are part of one `/analyze` job (one pipeline, one set of parameters, one saved result).
- `/api/multimodal/predict` is not separate: predictions are produced inside the cross-validated `/train` job.
- No authentication (single-user local app); see the README.
