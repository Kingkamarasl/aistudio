# AI Video Studio — Personal Edition

A lightweight personal text-to-video studio. The VPS hosts the web app, API, job database and generated files. GPU inference runs separately on a worker (initially Google Colab for experimentation).

## Included in this starter

- Next.js dashboard with a dark creative-studio interface
- FastAPI backend and SQLite database
- Password-protected personal access (single shared studio password)
- Job creation, status tracking, video library and MP4 downloads
- Worker API contract with a demo worker
- Colab worker starter notebook and deployment notes
- Docker Compose for a simple single-server deployment

> This is a functional application starter, not a production-ready video inference service. It includes the UI, API, job queue and worker contract. Actual MP4 generation requires connecting a GPU worker.

## Architecture

```text
Browser
  |
  v
Next.js frontend  ----> FastAPI backend ----> SQLite + /data/videos
                              ^
                              |
                       GPU worker API
                              |
                    Google Colab (testing)
```

The VPS should not run CogVideoX inference. Its 2 GB RAM / 1 vCPU resources are intended for the lightweight web app and API only.

## Requirements

- Node.js 20+
- Python 3.11+
- Docker + Docker Compose (optional, recommended for VPS deployment)

## Local development

### 1. Configure environment

```bash
cp .env.example .env
```

Set a long, unique `STUDIO_PASSWORD`, `APP_SECRET`, and `WORKER_TOKEN`.

### 2. Start the backend

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Start the frontend (new terminal)

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. The frontend calls the API at `http://localhost:8000` by default.

## Docker Compose

```bash
cp .env.example .env
# Edit .env and set strong secrets.
docker compose up --build -d
```

Open http://localhost (or your domain after configuring DNS and HTTPS).

## Video generation modes

The backend supports two modes:

- `external`: jobs remain queued for an external GPU worker to claim using the worker API.

The app creates and tracks jobs, but actual video generation requires connecting a GPU worker. The starter does not pretend to generate AI video without a model/runtime.

### Worker API

All worker endpoints require `X-Worker-Token: <WORKER_TOKEN>`.

- `GET /api/worker/next` — claim the next queued job
- `POST /api/worker/jobs/{job_id}/complete` — submit output video
- `POST /api/worker/jobs/{job_id}/fail` — report failure

The worker must upload the generated MP4 to the backend using the completion endpoint. The endpoint accepts a multipart `video` file.

## Google Colab

See `worker/README.md` and `worker/colab_worker.py` for the starter worker integration. Colab free runtimes can disconnect and are intended for interactive testing, not reliable always-on production service. Keep the browser/API available independently of the Colab session.

## Important security notes

- Do not commit `.env`, passwords, tokens, generated videos, SQLite databases, or private keys.
- Change every secret before exposing the app to the internet.
- Put the app behind HTTPS (Caddy or another reverse proxy).
- Restrict worker API access with a long random `WORKER_TOKEN`.
- This initial personal edition uses one shared password, not individual user accounts.
- Back up `/data/studio.db` and `/data/videos`.
- Do not disable SSH password authentication until you have verified key-based access and applied the SSH hardening separately.

## Current limitations

- The included demo worker is for testing the application workflow, not AI generation.
- CogVideoX is not bundled. Its dependencies and GPU memory requirements belong on the separate GPU worker.
- No billing, multi-tenancy, social login, or public registration is included.
- Video files are stored on the VPS volume by default; move them to object storage if the library grows.
