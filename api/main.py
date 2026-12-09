"""COP-ilot API (feature 01: skeleton).

Run:  uvicorn api.main:app --reload --port 8000
The web app reaches it through the Vite proxy (/api, /ws), so CORS only needs the dev origin.
Endpoints for later features are listed in memory-bank/productContext.md -> API.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

DEV_ORIGINS = ["http://localhost:5173"]

app = FastAPI(title="COP-ilot", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=DEV_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
