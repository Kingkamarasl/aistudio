import hashlib
import hmac
import os
import secrets
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

APP_SECRET = os.getenv("APP_SECRET", "")
STUDIO_PASSWORD = os.getenv("STUDIO_PASSWORD", "")
WORKER_TOKEN = os.getenv("WORKER_TOKEN", "")
GENERATION_MODE = os.getenv("GENERATION_MODE", "external").lower()

# Fail closed: never expose a studio using the starter's public default secrets.
if len(APP_SECRET) < 32 or APP_SECRET.startswith("replace-with-"):
    raise RuntimeError("APP_SECRET must be a unique random value of at least 32 characters.")
if len(STUDIO_PASSWORD) < 12 or STUDIO_PASSWORD.startswith("replace-with-"):
    raise RuntimeError("STUDIO_PASSWORD must be unique and at least 12 characters.")
if len(WORKER_TOKEN) < 32 or WORKER_TOKEN.startswith("replace-with-"):
    raise RuntimeError("WORKER_TOKEN must be a unique random value of at least 32 characters.")

DB_PATH = Path(os.getenv("DATABASE_PATH", "./data/studio.db"))
VIDEO_DIR = Path(os.getenv("VIDEO_DIR", "./data/videos"))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
VIDEO_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="AI Video Studio API", version="0.2.0")
origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "").split(",") if x.strip()]
if origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Worker-Token"],
    )

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
          id TEXT PRIMARY KEY, prompt TEXT NOT NULL, model TEXT NOT NULL,
          aspect_ratio TEXT NOT NULL, duration INTEGER NOT NULL, resolution TEXT NOT NULL,
          status TEXT NOT NULL, progress INTEGER NOT NULL DEFAULT 0,
          created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL,
          error TEXT, filename TEXT
        )
        """)
init_db()

def make_session() -> str:
    expiry = int(time.time()) + 60 * 60 * 24 * 7
    payload = f"{expiry}:{secrets.token_hex(12)}"
    sig = hmac.new(APP_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}:{sig}"

def verify_session(token: Optional[str]):
    if not token or not token.startswith("Bearer "):
        raise HTTPException(401, "Please sign in to your studio.")
    try:
        expiry, nonce, sig = token[7:].split(":", 2)
        payload = f"{expiry}:{nonce}"
        expected = hmac.new(APP_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if int(expiry) < int(time.time()) or not hmac.compare_digest(sig, expected):
            raise ValueError()
    except Exception:
        raise HTTPException(401, "Your session expired. Please sign in again.")

def require_worker(token: Optional[str]):
    if not token or not hmac.compare_digest(token, WORKER_TOKEN):
        raise HTTPException(401, "Invalid worker token.")

class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)

class JobRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    model: str = Field(default="CogVideoX-2B", min_length=1, max_length=80)
    aspect_ratio: str = Field(default="16:9", pattern=r"^(16:9|9:16|1:1)$")
    duration: int = Field(default=5, ge=2, le=10)
    resolution: str = Field(default="480p", pattern=r"^(480p|720p)$")

def row_to_dict(row):
    return dict(row)

@app.get("/api/health")
def health():
    return {"status": "ok", "service": "ai-video-studio-api", "generation_mode": GENERATION_MODE}

@app.post("/api/auth/login")
def login(body: LoginRequest):
    if not hmac.compare_digest(body.password, STUDIO_PASSWORD):
        raise HTTPException(401, "Incorrect studio password.")
    return {"token": make_session(), "expires_in": 604800}

@app.get("/api/jobs")
def list_jobs(authorization: Optional[str] = Header(default=None)):
    verify_session(authorization)
    with db() as conn:
        rows = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT 100").fetchall()
    return [row_to_dict(r) for r in rows]

@app.post("/api/jobs")
def create_job(body: JobRequest, authorization: Optional[str] = Header(default=None)):
    verify_session(authorization)
    now = int(time.time())
    job_id = str(uuid.uuid4())
    with db() as conn:
        conn.execute(
            """INSERT INTO jobs
            (id,prompt,model,aspect_ratio,duration,resolution,status,progress,created_at,updated_at)
            VALUES (?,?,?,?,?,?,'queued',0,?,?)""",
            (job_id, body.prompt, body.model, body.aspect_ratio, body.duration, body.resolution, now, now),
        )
    return {"id": job_id, "status": "queued"}

@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str, authorization: Optional[str] = Header(default=None)):
    verify_session(authorization)
    with db() as conn:
        result = conn.execute(
            "UPDATE jobs SET status='cancelled',updated_at=?,error=NULL WHERE id=? AND status='queued'",
            (int(time.time()), job_id),
        )
        if result.rowcount == 0:
            row = conn.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not row:
                raise HTTPException(404, "Job not found.")
            raise HTTPException(409, f"Only queued jobs can be cancelled (current status: {row['status']}).")
    return {"id": job_id, "status": "cancelled"}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str, authorization: Optional[str] = Header(default=None)):
    verify_session(authorization)
    with db() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Job not found.")
    return row_to_dict(row)

@app.get("/api/videos/{job_id}")
def get_video(job_id: str, authorization: Optional[str] = Header(default=None)):
    verify_session(authorization)
    with db() as conn:
        row = conn.execute("SELECT filename,status FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row or row["status"] != "completed" or not row["filename"]:
        raise HTTPException(404, "Video is not available yet.")
    path = VIDEO_DIR / row["filename"]
    if not path.is_file():
        raise HTTPException(404, "Video file is missing.")
    return FileResponse(path, media_type="video/mp4", filename=row["filename"])

@app.post("/api/worker/jobs/{job_id}/complete")
async def complete_job(job_id: str, video: UploadFile = File(...), x_worker_token: Optional[str] = Header(default=None)):
    require_worker(x_worker_token)
    if video.content_type not in ("video/mp4", "application/octet-stream"):
        raise HTTPException(400, "Upload an MP4 video.")
    filename = f"{job_id}.mp4"
    destination = VIDEO_DIR / filename
    total = 0
    try:
        with destination.open("wb") as output:
            while chunk := await video.read(1024 * 1024):
                total += len(chunk)
                if total > 500 * 1024 * 1024:
                    raise HTTPException(413, "Video exceeds 500 MB.")
                output.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        await video.close()

    now = int(time.time())
    with db() as conn:
        result = conn.execute(
            "UPDATE jobs SET status='completed',progress=100,filename=?,updated_at=?,error=NULL WHERE id=?",
            (filename, now, job_id),
        )
        if result.rowcount == 0:
            destination.unlink(missing_ok=True)
            raise HTTPException(404, "Job not found.")
    return {"id": job_id, "status": "completed"}

@app.post("/api/worker/jobs/{job_id}/progress")
def update_job_progress(job_id: str, body: dict, x_worker_token: Optional[str] = Header(default=None)):
    require_worker(x_worker_token)
    try:
        progress = int(body.get("progress", 5))
    except (TypeError, ValueError):
        raise HTTPException(422, "Progress must be an integer.")
    if progress < 5 or progress > 99:
        raise HTTPException(422, "Progress must be between 5 and 99.")
    with db() as conn:
        result = conn.execute(
            "UPDATE jobs SET progress=?,updated_at=? WHERE id=? AND status='processing'",
            (progress, int(time.time()), job_id),
        )
        if result.rowcount == 0:
            row = conn.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not row:
                raise HTTPException(404, "Job not found.")
            raise HTTPException(409, f"Job is not processing (current status: {row['status']}).")
    return {"id": job_id, "status": "processing", "progress": progress}


@app.post("/api/worker/jobs/{job_id}/fail")
def fail_job(job_id: str, body: dict, x_worker_token: Optional[str] = Header(default=None)):
    require_worker(x_worker_token)
    message = str(body.get("error", "Generation failed"))[:500]
    with db() as conn:
        result = conn.execute(
            "UPDATE jobs SET status='failed',error=?,updated_at=? WHERE id=?",
            (message, int(time.time()), job_id),
        )
        if result.rowcount == 0:
            raise HTTPException(404, "Job not found.")
    return {"id": job_id, "status": "failed"}

@app.get("/api/worker/next")
def claim_next_job(x_worker_token: Optional[str] = Header(default=None)):
    require_worker(x_worker_token)
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created_at ASC LIMIT 1").fetchone()
        if not row:
            conn.commit()
            return {"job": None}
        now = int(time.time())
        conn.execute("UPDATE jobs SET status='processing',progress=5,updated_at=? WHERE id=?", (now, row["id"]))
        conn.commit()
    job = dict(row)
    job["status"] = "processing"
    return {"job": job}
