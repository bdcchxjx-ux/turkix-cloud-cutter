
from pathlib import Path
from uuid import uuid4
import shutil
import subprocess
import threading
import json

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware

ROOT = Path(__file__).resolve().parent.parent
UPLOADS = ROOT / "uploads"
OUTPUTS = ROOT / "outputs"

UPLOADS.mkdir(exist_ok=True)
OUTPUTS.mkdir(exist_ok=True)

app = FastAPI(title="Turkix Cloud Cutter")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

JOBS = {}
LOCK = threading.Lock()


@app.get("/health")
def health():
    return {"ok": True, "service": "Turkix"}


def process_video(job_id, source):
    output = OUTPUTS / f"{job_id}.mp4"

    try:
        with LOCK:
            JOBS[job_id]["status"] = "processing"
            JOBS[job_id]["progress"] = 10
            JOBS[job_id]["message"] = "Analyzing video"

        probe = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "json", str(source)
            ],
            capture_output=True,
            text=True,
            check=True
        )

        duration = float(
            json.loads(probe.stdout)["format"]["duration"]
        )

        if duration < 10:
            raise ValueError("Video is too short")

        clip_length = min(30, duration / 5)
        start_points = [
            duration * 0.10,
            duration * 0.30,
            duration * 0.50,
            duration * 0.70,
            duration * 0.90
        ]

        clips = []

        for index, start in enumerate(start_points):
            clip = OUTPUTS / f"{job_id}_{index}.mp4"

            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-ss", str(start),
                    "-i", str(source),
                    "-t", str(clip_length),
                    "-vf", "scale=1280:-2",
                    "-c:v", "libx264",
                    "-preset", "veryfast",
                    "-c:a", "aac",
                    str(clip)
                ],
                capture_output=True,
                check=True
            )

            clips.append(clip)

            with LOCK:
                JOBS[job_id]["progress"] = 10 + (index + 1) * 15

        list_file = OUTPUTS / f"{job_id}_list.txt"

        with list_file.open("w") as f:
            for clip in clips:
                f.write(f"file '{clip}'\n")

        subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "concat",
                "-safe", "0",
                "-i", str(list_file),
                "-c:v", "libx264",
                "-c:a", "aac",
                "-movflags", "+faststart",
                str(output)
            ],
            capture_output=True,
            check=True
        )

        with LOCK:
            JOBS[job_id]["status"] = "completed"
            JOBS[job_id]["progress"] = 100
            JOBS[job_id]["message"] = "Video created successfully"
            JOBS[job_id]["download_url"] = f"/api/jobs/{job_id}/download"

    except Exception as error:
        with LOCK:
            JOBS[job_id]["status"] = "failed"
            JOBS[job_id]["message"] = str(error)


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

    threading.Thread(
        target=process_video,
        args=(job_id, target),
        daemon=True
    ).start()

    return JOBS[job_id]


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(404, "Job not found")
    return JOBS[job_id]


@app.get("/api/jobs/{job_id}/download")
def download_video(job_id: str):
    from fastapi.responses import FileResponse

    output = OUTPUTS / f"{job_id}.mp4"

    if not output.exists():
        raise HTTPException(404, "Video not ready")

    return FileResponse(
        output,
        media_type="video/mp4",
        filename="turkix_recap.mp4"
    )
