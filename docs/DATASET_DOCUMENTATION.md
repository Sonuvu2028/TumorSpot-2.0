# Datasets

All data is **public**, **breast cancer only**, downloaded by `scripts/download_data.ps1`, and stays on the local computer. No patient data is sent to any online service.

| ID in the app | Dataset | Size | Licence | Used for |
|---|---|---|---|---|
| `wu2021_breast_visium` | Wu et al. 2021 breast cancer spatial atlas, Visium, 6 patients (Zenodo 4739739) | ~0.2 GB | CC BY 4.0 | Main spatial dataset; expert labels for TumourSpot |
| `10x_breast_block_a_s1` | 10x Visium Human Breast Cancer, Block A Section 1 (Space Ranger 1.1.0) | ~37 MB | CC BY 4.0 | New input; matched sample for Multimodal |
| `10x_breast_block_a_s2` | 10x Visium Human Breast Cancer, Block A Section 2 | ~37 MB | CC BY 4.0 | New input (next section of the same block) |
| `10x_breast_ffpe` | 10x Visium FFPE Human Breast Cancer (Space Ranger 1.3.0) | ~21 MB | CC BY 4.0 | New input (different patient, FFPE) |
| `10x_breast_block_a_s1_fullres` | Full-resolution H&E (24,240 × 24,240 px TIFF) of Block A Section 1 | 1.7 GB | CC BY 4.0 | Multimodal image patches |
| `breakhis` | BreakHis v1 (Spanhol et al. 2016): 7,909 images, 82 patients, 40X/100X/200X/400X | 4.1 GB | Free for research with citation | Histopathology |

## Wu et al. 2021 (expert labels)

- 6 primary breast cancers: 4 TNBC (1142243F, 1160920F, CID4465, CID44971), 2 ER+ (CID4290, CID4535).
- About 15,600 spots. Each spot has a pathology annotation, e.g. *"Invasive cancer + stroma + lymphocytes"*, *"Stroma"*, *"Lymphocytes"*, *"DCIS"*, *"Necrosis"*, *"Normal glands + lymphocytes"*, *"TLS"*, *"Artefact"*, *"Uncertain"*.
- **Data quirk:** `matrix.mtx.gz` files are named `.gz` but are plain text; the loader checks the real file format.
- HER2+ tumours are not in the Visium part of this atlas.

**How annotations become yes/no answers** (`backend/app/services/tumourspot/model.py`):

| Answer | Rule |
|---|---|
| Tumour | mentions "Invasive cancer", "DCIS" or "Cancer trapped" |
| Stroma | mentions "stroma" |
| Immune | mentions "lymphocytes" or "TLS" |
| Left out | Artefact, Uncertain, unlabelled |

Necrosis, adipose tissue and normal ducts/glands count as "no" for the types they do not mention.

## BreakHis

- File names encode the class, subtype, patient and magnification, e.g. `SOB_B_A-14-22549AB-100-001.png` → benign, adenosis, patient `A-14-22549AB`, 100X.
- Verified after download: 7,909 PNG images, 82 patients, 2,480 benign and 5,429 malignant images (matches the publication).
- **Data quirk:** a few images are 700 × 456 px instead of 700 × 460 px; training resizes all images to one fixed size.

## Validation in the app

Uploaded and built-in spatial samples are checked for: matching barcodes between the matrix and the tissue positions, spots inside the tissue image, presence of scale factors, and duplicate gene names (PRD FR-7). Results are shown on the *Summary* tab of every spatial analysis.

## Citations

- Wu SZ, Al-Eryani G, Roden DL, et al. A single-cell and spatially resolved atlas of human breast cancers. *Nature Genetics* 53, 1334–1347 (2021).
- Spanhol FA, Oliveira LS, Petitjean C, Heutte L. A dataset for breast cancer histopathological image classification. *IEEE Trans Biomed Eng* 63(7), 1455–1462 (2016).
- 10x Genomics public Visium datasets: Human Breast Cancer (Block A Sections 1 and 2); Human Breast Cancer (FFPE).

## Considered, not used (future work)

BACH (10.4 GB, no-derivatives licence), BRACS (registration, very large slides), CAMEO-Breast on Hugging Face (needs manual access approval; non-commercial licence), HER2+ spatial datasets.
