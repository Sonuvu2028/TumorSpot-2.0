"""TumorSpot 2.0 API.

Run (from backend/):  .venv\\Scripts\\python.exe -m uvicorn app.main:app --port 8000
API docs:             http://localhost:8000/docs
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api import datasets, histopathology, jobs, multimodal, reports, spatial, system, tumourspot
from .config import APP_NAME, FRONTEND_DIST
from .services import dataset_registry
from .services.jobs import mark_interrupted_jobs

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

@asynccontextmanager
async def lifespan(_: FastAPI):
    mark_interrupted_jobs()
    dataset_registry.refresh()
    yield


app = FastAPI(title=f"{APP_NAME} API", version="0.1.0", lifespan=lifespan,
              description="Breast cancer research platform: spatial transcriptomics, histopathology, multimodal.")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])

app.include_router(system.router)
app.include_router(datasets.router)
app.include_router(jobs.router)
app.include_router(spatial.router)
app.include_router(tumourspot.router)
app.include_router(histopathology.router)
app.include_router(multimodal.router)
app.include_router(reports.router)


# The built React app is served from the same port for the one-click demo.
# Unknown non-API paths return index.html so browser refreshes on /datasets etc. keep working.
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404, "Unknown API endpoint")
        file = (FRONTEND_DIST / full_path).resolve()
        if full_path and file.is_file() and file.is_relative_to(FRONTEND_DIST.resolve()):
            return FileResponse(file)
        return FileResponse(FRONTEND_DIST / "index.html")
