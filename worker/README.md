# External GPU worker

The API server stores jobs and videos. A separate GPU machine claims queued jobs and performs inference.

## Contract

1. Poll `GET https://YOUR_DOMAIN/api/worker/next` with header `X-Worker-Token`.
2. If `job` is null, wait before polling again.
3. Generate an MP4 using the job prompt and settings.
4. Upload the MP4 as multipart field `video` to `POST /api/worker/jobs/{id}/complete`.
5. On error, POST JSON `{"error":"..."}` to `/api/worker/jobs/{id}/fail`.

Do not expose the worker token in frontend code or commit it to GitHub.

## Colab testing

The included `colab_worker.py` demonstrates API polling and upload. It intentionally leaves the model-loading/inference function as a clearly marked integration point: CogVideoX versions, pipelines and VRAM requirements need to be tested against the actual Colab GPU/runtime. Do not assume every free Colab session has enough GPU memory or stable uptime.

For first connectivity testing, set the API to `GENERATION_MODE=external` and start the backend. The production worker should run on a dedicated GPU host with a persistent process.
