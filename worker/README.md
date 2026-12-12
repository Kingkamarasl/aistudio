# External GPU worker

The API stores jobs and generated videos. A separate GPU machine claims queued jobs and performs inference.

## Configure the worker

Set these environment variables on the GPU worker (or in Colab secrets):

- `API_URL`: public origin only, such as `https://studio.example.com` (no trailing slash and no `/api` suffix)
- `WORKER_TOKEN`: the same unique token configured in the VPS `.env`

Never place the worker token in frontend code or commit it to GitHub.

## Worker contract

1. Poll `GET /api/worker/next` with the `X-Worker-Token` header.
2. If `job` is null, wait before polling again.
3. Generate an MP4 using the job prompt and settings.
4. Upload the MP4 as multipart field `video` to `POST /api/worker/jobs/{id}/complete`.
5. On error, POST JSON `{"error":"..."}` to `/api/worker/jobs/{id}/fail`.

The Caddy/Next.js public origin routes these API paths to FastAPI. The API itself is not exposed on a separate public port.

## Colab testing

The included `colab_worker.py` demonstrates polling and upload. Its `generate_video()` function intentionally raises `NotImplementedError`: the tested CogVideoX pipeline must be connected before it can generate videos. Model versions, dependencies and VRAM requirements must be checked against the actual Colab GPU/runtime. Free Colab sessions can disconnect and are not a reliable always-on worker.

The VPS should remain a lightweight control plane; keep model weights and inference dependencies on the GPU worker.
