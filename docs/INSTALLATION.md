# Installation

Tested on Windows 11, AMD Ryzen 5 4600H (6 cores), 7.4 GB RAM, no GPU. About 8 GB of free disk space is needed (put the project on a drive with room; C: is not required).

## 1. Requirements

| Tool | Version used | Notes |
|---|---|---|
| Python | 3.11.9 | Installed at `D:\Tools\Python311` for the demo laptop |
| Node.js + npm | 24.x / 11.x | Only needed to rebuild the frontend |
| Internet | – | Only for the first setup (packages, data, ResNet18 weights) |

## 2. Backend

```powershell
cd tumorspot-2\backend
D:\Tools\Python311\python.exe -m venv .venv
.venv\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 3. Data (about 6 GB, resumable)

```powershell
cd tumorspot-2
powershell -ExecutionPolicy Bypass -File scripts\download_data.ps1
```

Every dataset gets a `.complete` marker when its download and unpacking finish; the app only marks a dataset "available" when that marker exists. Details: [DATASET_DOCUMENTATION.md](DATASET_DOCUMENTATION.md).

## 4. Frontend

```powershell
cd tumorspot-2\frontend
npm install
npm run build        # produces frontend\dist, served by the backend
```

For development with hot reload: `npm run dev` (port 5173, forwards `/api` to port 8000).

## 5. Run

Double-click `start_tumorspot.bat`, or:

```powershell
cd tumorspot-2\backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open <http://localhost:8000>. API docs: <http://localhost:8000/docs>.

## 6. Tests

```powershell
cd tumorspot-2\backend
.venv\Scripts\python.exe -m pytest -q tests
```

Tests use a temporary database, so they never change the dashboard's numbers. The spatial and TumourSpot tests run on the real downloaded data (a few minutes).

## 7. First use (order)

1. **Spatial Transcriptomics** → run an analysis on any sample (about 20–60 s each).
2. **TumourSpot** → *Train & evaluate* (about 2–5 min).
3. **Histopathology** → *Train model* (about 25 min on this CPU; features are cached, so re-runs are fast).
4. **Multimodal** → *Run* (about 10 min the first time; image features are cached).
5. **Research Reports** → *Generate report*.

## Troubleshooting

| Problem | Fix |
|---|---|
| "Cannot reach the TumorSpot backend" | Start the backend (step 5). |
| A dataset shows "partial" | Re-run `scripts\download_data.ps1`; it resumes. |
| A job shows "Interrupted" | The server was stopped during the job; run it again. |
| Slow analyses | Close other programs; one job runs at a time on purpose to protect RAM. |
