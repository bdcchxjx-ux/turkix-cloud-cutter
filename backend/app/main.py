
from pathlib import Path
from uuid import uuid4
import shutil

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
UPLOADS = ROOT / "uploads"
UPLOADS.mkdir(exist_ok=True)

app = FastAPI(title="Turkix Cloud Cutter")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

JOBS = {}

class JobStatus(BaseModel):
    job_id: str
    status: str
    progress: int = 0
    message: str

@app.get("/health")
def health():
    return {"ok": True, "service": "Turkix"}

@app.post("/api/jobs")
async def upload_video(video: UploadFile = File(...)):
    allowed = {".mp4", ".mov", ".mkv", ".webm"}
    suffix = Path(video.filename or "").suffix.lower()

    if suffix not in allowed:
        raise HTTPException(400, "Unsupported video format")

    job_id = str(uuid4())
    target = UPLOADS / f"{job_id}{suffix}"

    with target.open("wb") as out:
        shutil.copyfileobj(video.file, out)

    JOBS[job_id] = {
        "job_id": job_id,
        "status": "uploaded",
        "progress": 0,
        "message": "Video uploaded successfully"
    }

    return JOBS[job_id]

@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(404, "Job not found")
    return JOBS[job_id]
