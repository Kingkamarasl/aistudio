# AI Video Studio — Personal Edition

A lightweight personal AI video studio. The VPS hosts the web interface, API, job queue, database and generated files. GPU inference runs separately on a worker (Google Colab for experiments, or a dedicated GPU host later).

## Included

- Premium dark Next.js dashboard with private password login
- FastAPI backend with SQLite job storage
- Job creation, queue status, library and MP4 download endpoints
- Cancel queued jobs and retry failed jobs using their original settings
- Live API availability indicator in the dashboard
- External GPU worker API with CogVideoX-2B inference on a separate CUDA GPU
- Live generation progress from GPU worker callbacks with CogVideoX-2B inference on a separate CUDA GPU
- Live generation progress from GPU worker callbacks
- Docker Compose deployment with Caddy reverse proxy
- Persistent storage for the database and generated videos

> **GPU requirement:** real CogVideoX-2B inference is implemented in the external worker. A CUDA GPU worker must be running and connected before jobs generate videos. The worker is not run on the 2 GB VPS. See `worker/README.md` for Colab setup.

## Architecture

```text
Browser
  |
  v
Caddy (HTTP / HTTPS)
  |
  v
Next.js frontend ---- /api/* proxy ----> FastAPI
                                          |
                                          v
                                      SQLite + videos
                                          ^
                                          |
                                      GPU worker
                                          |
                                  Colab / GPU host
```

The VPS should not run CogVideoX inference. Its 2 GB RAM / 1 vCPU resources are for the lightweight web app and API only.

## Deploy with Docker Compose

### 1. Configure DNS and environment

Point your domain's DNS A record to the VPS IP, then:

```bash
cp .env.example .env
```

Edit `.env` and set:
- `STUDIO_PASSWORD`: a unique password of at least 12 characters
- `APP_SECRET`: a unique random secret of at least 32 characters
- `WORKER_TOKEN`: a different unique random token of at least 32 characters
- `DOMAIN`: your domain name (for example, `studio.example.com`)

Caddy automatically provisions HTTPS when `DOMAIN` is a public domain whose DNS points to this server and ports 80/443 are reachable. For temporary HTTP-only testing by IP, set `DOMAIN=:80` and visit `http://YOUR_SERVER_IP`. Change it to your real domain before production.

Do not commit `.env` to GitHub.

### 2. Start the application

```bash
docker compose up --build -d
docker compose ps
docker compose logs -f --tail=100
```

Open your configured domain. The API is not published as a separate host port: browser requests use the same origin and Next.js proxies `/api/*` to FastAPI inside the Docker network.

### 3. Verify

- Open `https://YOUR_DOMAIN/api/health` (or the HTTP URL during IP testing).
- Sign in with your `STUDIO_PASSWORD`.
- Create a test job and confirm it appears in the library.
- A job will remain queued until a GPU worker is connected and running.

## Local development

Backend:

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

Set `APP_SECRET`, `STUDIO_PASSWORD`, and `WORKER_TOKEN` in your shell before starting the API:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Frontend in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

The local Next.js config proxies `/api/*` to `http://localhost:8000` by default.

## External GPU worker

The worker runs `THUDM/CogVideoX-2b` using Diffusers. It reports step progress and uploads the rendered MP4. The model produces approximately six seconds natively; longer requested clips hold the final frame, and 720p output is upscaled. Only CogVideoX-2B is currently enabled in the model selector. See `worker/README.md` for Google Colab setup.

All worker endpoints require `X-Worker-Token: <WORKER_TOKEN>`.

- `POST /api/jobs/{job_id}/cancel` — cancel a job only while it is still queued
- `GET /api/worker/next` — claim the next queued job
- `POST /api/worker/jobs/{job_id}/progress` — update active generation progress\n- `POST /api/worker/jobs/{job_id}/progress` — update active generation progress
- `POST /api/worker/jobs/{job_id}/complete` — upload an MP4
- `POST /api/worker/jobs/{job_id}/fail` — report an error

Set `API_URL` to the public site origin (for example, `https://studio.example.com`) and `WORKER_TOKEN` to the same secret configured on the API. See `worker/README.md`.

## Security and operations

- The API refuses to start with missing, short or example secrets.
- Keep `.env`, database files, videos and private keys out of Git.
- Caddy handles HTTPS for a correctly configured public domain.
- The API is only exposed inside the Compose network; browser and worker traffic enters through the reverse proxy.
- Video uploads are streamed and capped at 500 MB.
- This is a single-user personal studio with a shared password, not a multi-user SaaS.
- Back up the `studio_data` Docker volume.
- The session token is currently stored in browser local storage; use this as a personal beta, not a hardened public service.

## Current limitations

- CogVideoX-2B runs on an external CUDA worker; free Colab sessions are temporary and GPU availability is not guaranteed.
- The worker starter is not an always-on service; free Colab sessions can disconnect.
- No billing, multi-tenancy, social login or public registration.
- Video storage is on the VPS volume; move it to object storage if the library grows.
