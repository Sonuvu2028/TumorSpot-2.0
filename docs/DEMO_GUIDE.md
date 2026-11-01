# TumorSpot 2.0: Demo guide for the Final (simple English)

**Start:** double-click `start_tumorspot.bat` → the browser opens <http://localhost:8000>. Start it 10 minutes early. No internet is needed.

## The 5-minute demo

| Time | Who | What to show | What to say |
|---|---|---|---|
| 0:00 | Bio 1 | **Overview** page | "Pathologists judge by eye how much of a breast tumour is cancer, support tissue (stroma) and immune cells. It is slow and experts disagree. TumorSpot measures it from data, and is honest about how well it works." |
| 0:45 | Bio 2 | **Datasets** page | "All public breast cancer data: 6 patients with expert-labelled spots (Wu 2021, Nature Genetics), 82 patients of microscope images (BreakHis), and 10x samples from a different lab as new inputs." |
| 1:15 | IT | **Spatial Transcriptomics** → pick *10x Block A Section 2* → **Run analysis** (new input, ~30 s) → Tissue map, Neighbourhoods | "This is a sample the models never saw. Each dot is a 55 µm spot with ~18,000 genes. The computer groups similar spots and maps them on the tissue." |
| 2:15 | IT | **TumourSpot** → AUROC chart → *Look at one unseen patient* (pick CID4465) | "We train on 5 patients and test on the 6th. Tumour: AUROC 0.71 on average; stroma and immune are only a bit better than chance, and we show why." Then scroll down: **Use the model on a new sample** → 10x sample → Predict. |
| 3:15 | Bio 3 | **Histopathology** → pick a test image → Grad-CAM | "Image AI on 16 patients it never saw: 87% accuracy, AUROC 0.94. Grad-CAM shows where it looked; it is not a tumour outline. When unsure it says *uncertain*." |
| 4:00 | Bio 3 | **Multimodal**, then **Research Reports** → Generate | "On the same tissue slice we check if the image agrees with the genes. Everything ends in a PDF report with methods, numbers, limits and the disclaimer." |
| 4:40 | Bio 1 | Model Performance → Method and limitations | "Our main limits: region-level labels, one lab per dataset, CPU-only image size. Next: more patients and a pathology-specific model." |

## Likely judge questions

**Why is TumourSpot's score only 0.71 / 0.58 / 0.57?**
The expert labels describe whole regions drawn by a pathologist, not each 55 µm spot. One patient is 76% one region ("cancer + stroma + lymphocytes"). We test on a patient the model has never seen, which is the honest but hard way. Scores are reported as measured.

**How do you know you are not cheating?**
TumourSpot: leave-one-patient-out, and the genes are chosen on the training patients only. Histopathology: each patient is in only one of train/validation/test (the app shows 0 shared patients). Multimodal: the tissue is split into regions.

**What is AUROC?**
The chance that the model ranks a random "yes" spot above a random "no" spot. 0.5 = coin flip, 1.0 = perfect.

**What is Grad-CAM?**
A heatmap of which parts of the image pushed the model's decision. It explains the model; it does not outline the tumour.

**Why ResNet18 and not a bigger model?**
It runs on a normal laptop CPU in minutes, offline. A pathology-specific foundation model is listed as future work.

**Why not MongoDB / Docker / login (they are in the PRD)?**
Not installed on the demo laptop. The JSON store keeps the same collections and fields, so it can be swapped later. These are listed in the README.

**Is patient data sent anywhere?**
No. Everything runs locally on public data.

**Which AI tools did you use?**
Claude Code (Anthropic) to draft code and documentation; the team checked the results.

**What would you do next?**
More patients and labs (BACH, BRACS, HER2+ cases), cell-type deconvolution with Wu's single-cell data, a pathology foundation model, and calibrated thresholds per patient.

## If something goes wrong

- Page says it can't reach the backend → the black window was closed; start `start_tumorspot.bat` again.
- A job is stuck or failed → it shows the error; run it again (one job runs at a time).
- Laptop is slow → close Chrome tabs and other apps (7.4 GB RAM).
- Backup: screenshots of every page are in `docs/screenshots/`.
