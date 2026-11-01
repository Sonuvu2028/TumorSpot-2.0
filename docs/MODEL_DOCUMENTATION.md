# Models

All numbers below were measured on this laptop with seed 0. The app shows the live values on *Model Performance*, *TumourSpot*, *Histopathology* and *Multimodal*; the PDF report stores them with software versions.

## 1. TumourSpot: tumour / stroma / immune per Visium spot

**Task.** Three yes/no answers per spot (a spot can be several at once): tumour present, stroma present, immune cells present.

**Ground truth.** Per-spot pathology annotation of Wu et al. 2021 (6 patients). Rules: see [DATASET_DOCUMENTATION.md](DATASET_DOCUMENTATION.md).

**Evaluation.** Leave-one-patient-out: for each of the 6 patients, train on the other 5 and score on that patient. The gene panel (variable genes) is chosen on the 5 training patients only. Metrics per held-out patient: AUROC, average precision, F1, precision, recall, balanced accuracy.

**Variants compared.**

| Variant | Features |
|---|---|
| markers | 3 numbers: mean log-expression of curated tumour, stroma and immune marker genes |
| genes | log-expression of ~2,000 genes (500 variable genes per training patient, combined, plus markers) |
| genes+neighbours | the same plus the average of the 6 surrounding spots (spatial context) |

Model: one L2 logistic regression per label (C = 0.05, balanced class weights), features standardised with the training patients' mean and sd. The final model is trained on all 6 patients with the variant that had the best mean leave-one-patient-out AUROC. Choosing the variant on the same folds makes that estimate slightly optimistic; this is stated in the app.

**Design experiment (same 6 folds, mean AUROC over held-out patients).** Run on 31 Oct 2026 before choosing the final design:

| Necrosis excluded | Scaling | Neighbours | C | Tumour | Stroma | Immune | Mean |
|---|---|---|---|---|---|---|---|
| no | across patients | yes | 0.05 | **0.711** | **0.582** | 0.566 | **0.620** |
| yes | across patients | yes | 0.05 | 0.747 | 0.464 | 0.616 | 0.609 |
| yes | across patients | no | 0.05 | 0.681 | 0.529 | 0.605 | 0.605 |
| no | across patients | no | 1.0 | 0.658 | 0.566 | 0.564 | 0.596 |
| no | within each patient | yes | 0.05 | 0.703 | 0.472 | 0.570 | 0.582 |
| no | within each patient | no | 0.05 | 0.689 | 0.447 | 0.568 | 0.568 |

(16 settings were tried; the top rows and the original per-patient setting are shown.) The first row was adopted.

**Final result (job of 31 Oct 2026, 01:23, variant genes+neighbours, 2,407 genes):** mean AUROC over the 6 held-out patients: tumour **0.711 ± 0.181**, stroma **0.584 ± 0.118**, immune **0.567 ± 0.154**. Per patient, tumour AUROC ranges from 0.51 (1142243F) to 0.88 (CID4465, CID44971).

**Honest reading.** Tumour presence is detected moderately well. Stroma and immune are only somewhat better than chance. The main limit is the labels: they describe pathologist-drawn **regions** (for example most of patient 1142243F is one region, "Invasive cancer + stroma + lymphocytes"), not what is inside each 55 µm spot. Some patients have almost no "no" spots for a label, which makes AUROC unstable or impossible to compute for that patient (shown as n/a). Several top-weighted features are non-coding or mitochondrial-like genes (MTRNR2L family, RMRP, AL355075.4), a sign that the model partly uses technical differences between patients. The 0.5 threshold is also poorly calibrated for some patients (very low F1 despite AUROC above 0.5).

**Use on new samples.** The final model is applied to the 10x samples (different lab and preparation). There are no labels there, so the app shows maps and percentages only, with no accuracy claim. Genes missing from a new sample are treated as not detected; the share of missing genes is reported.

## 2. Spatial transcriptomics pipeline (not a trained model)

QC (min counts 200, min genes 100, max mitochondrial 30%, genes in ≥ 10 spots) → counts kept in `layers["counts"]` → normalise to 10,000 + log1p → 2,000 highly variable genes (Seurat v3, on raw counts) → scale (clip 10) → PCA (50) → neighbours (10) → UMAP → Leiden (resolution 0.5, igraph) → marker genes per cluster (t-test) → Squidpy neighbourhood enrichment on the Visium honeycomb graph (1,000 permutations). All parameters are adjustable in the app and saved with each result.

## 3. Histopathology: BreakHis benign vs malignant

| Item | Setting |
|---|---|
| Split | By patient, stratified by class, 60/20/20 (train/validation/test); the app shows that no patient is in two splits |
| Input | RGB, resized to 243 × 160 px (BreakHis field shape), ImageNet normalisation |
| Backbone | ResNet18, ImageNet weights, frozen (CPU-only hardware) |
| Head | Linear layer (512 → 2) trained with AdamW (lr 1e-3, weight decay 1e-2), class-weighted cross-entropy, 60 epochs, best epoch chosen on validation AUROC |
| Augmentation | 30% of training images added again as a colour-jittered copy (brightness, contrast, saturation, hue) |
| Output | P(malignant); 0.35–0.65 is reported as "uncertain" |
| Explainability | Grad-CAM on the last convolutional block (layer4) of the same network |

Feature scaling is folded into the final layer, so inference and Grad-CAM use one ordinary ResNet18. Extracted features are cached; a full training run took 396 s on this laptop.

**Split (seed 0):** train 49 patients / 4,560 images; validation 17 / 1,505; test 16 / 1,844. Patients shared between splits: 0.

**Test results (16 unseen patients, job of 31 Oct 2026, 01:30):**

| Subset | Accuracy | AUROC | n |
|---|---|---|---|
| All test images | 0.869 | 0.939 | 1,844 |
| 40X | 0.875 | 0.942 | 441 |
| 100X | 0.873 | 0.939 | 479 |
| 200X | 0.899 | 0.964 | 483 |
| 400X | 0.825 | 0.912 | 441 |
| Per patient (mean probability) | 1.000 | 1.000 | 16 |

Precision 0.908, recall 0.887, F1 0.898 (malignant = positive). Confusion matrix [[540, 107], [135, 1062]] (rows: true benign, true malignant). Best epoch 31 (validation AUROC 0.885). 9.6% of test images fall in the "uncertain" band; accuracy on the remaining images is 0.905. The patient-level 16/16 is encouraging but rests on very few patients.

**Limitations.** One lab, 82 patients; image labels come from the patient diagnosis; frozen ImageNet backbone; reduced resolution; no stain normalisation (augmentation instead). Grad-CAM shows where the model looked, not a tumour outline.

## 4. Multimodal (matched section only)

Sample: 10x Block A Section 1. The full-resolution H&E (24,240 × 24,240 px) and the gene counts come from the same section; Space Ranger coordinates register each spot to the image.

- **Image features:** 224 × 224 px patch centred on each spot → frozen ResNet18 (512 numbers).
- **Gene features:** 2,000 variable genes **after removing every signature gene**.
- **Targets:** tumour, stroma and immune signature scores (mean log-expression of the marker lists).
- **Models:** ridge regression (alpha chosen by internal CV) on 50 PCA components per modality; fusion = both blocks joined (early fusion baseline).
- **Evaluation:** 5 spatial blocks (k-means on spot coordinates); train on 4, score Pearson r and R² on the 5th.

Unmatched data (BreakHis, Wu) is never fused with this sample.

**Result (3,798 spots, job of 31 Oct 2026, 01:46). Mean Pearson r ± sd over the 5 held-out regions:**

| Signature | Image only | Genes only | Image + genes |
|---|---|---|---|
| Tumour | 0.253 ± 0.214 | **0.727 ± 0.128** | 0.712 ± 0.130 |
| Stroma | 0.421 ± 0.165 | **0.892 ± 0.026** | 0.890 ± 0.026 |
| Immune | 0.297 ± 0.202 | **0.866 ± 0.065** | 0.862 ± 0.065 |

**Honest reading.** Generic ImageNet features of a 224 px patch carry only a weak signal about these gene signatures (image-only R² is below 0 on held-out regions, i.e. worse than predicting the average). Other genes predict the signatures well, and adding the image to the genes does **not** improve the result. A pathology-specific image model and higher-resolution patches are the obvious next steps.
