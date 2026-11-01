"""Paths and settings. Everything lives inside the project folder (no system-wide state)."""
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DB_DIR = Path(os.environ.get("TUMORSPOT_DB_DIR", DATA_DIR / "db"))   # tests point this to a temp folder
PROCESSED_DIR = DATA_DIR / "processed"
UPLOAD_DIR = DATA_DIR / "uploads"
MODELS_DIR = PROJECT_ROOT / "models"
REPORTS_DIR = PROJECT_ROOT / "reports"
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"

APP_NAME = "TumorSpot 2.0"
TAGLINE = "From Tissue Images to Molecular Insights – Towards Intelligent Cancer Research"
DISCLAIMER = ("This platform is intended for biomedical research and educational purposes. "
              "Its outputs are not intended to replace professional pathological examination or clinical diagnosis.")

MAX_UPLOAD_MB = 500
RANDOM_SEED = 0

for _d in (DB_DIR, PROCESSED_DIR, UPLOAD_DIR, MODELS_DIR / "checkpoints", MODELS_DIR / "metadata", REPORTS_DIR):
    _d.mkdir(parents=True, exist_ok=True)
