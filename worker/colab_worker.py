"""
CogVideoX-2B GPU worker for Google Colab or a dedicated CUDA machine.

Required environment:
  API_URL=https://your-studio-domain
  WORKER_TOKEN=<same secret configured on the API>

Install worker/requirements.txt in a CUDA-enabled environment. The VPS does
not need PyTorch, Diffusers, model weights, or any GPU dependencies.
"""
import hashlib
import logging
import os
import subprocess
import tempfile
import time
from pathlib import Path

import requests

API_URL = os.environ["API_URL"].rstrip("/")
WORKER_TOKEN = os.environ["WORKER_TOKEN"]
MODEL_ID = os.getenv("VIDEO_MODEL_ID", "THUDM/CogVideoX-2b")
STEPS = int(os.getenv("VIDEO_STEPS", "30"))
POLL_SECONDS = int(os.getenv("POLL_SECONDS", "10"))
HEADERS = {"X-Worker-Token": WORKER_TOKEN}
SESSION = requests.Session()
SESSION.headers.update(HEADERS)
PIPELINE = None

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("aistudio-worker")

OUTPUT_SIZES = {
    "480p": {"16:9": (854, 480), "9:16": (480, 854), "1:1": (480, 480)},
    "720p": {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (720, 720)},
}


def api_post(path, **kwargs):
    response = SESSION.post(f"{API_URL}{path}", timeout=60, **kwargs)
    response.raise_for_status()
    return response.json()


def update_progress(job_id, progress):
    try:
        api_post(f"/api/worker/jobs/{job_id}/progress", json={"progress": progress})
    except requests.RequestException as exc:
        log.warning("Could not report progress for %s: %s", job_id, exc)


def load_pipeline():
    global PIPELINE
    if PIPELINE is not None:
        return PIPELINE

    import torch
    from diffusers import CogVideoXPipeline

    if not torch.cuda.is_available():
        raise RuntimeError("No CUDA GPU is available. Run this worker in a GPU runtime.")
    log.info("Loading %s on %s", MODEL_ID, torch.cuda.get_device_name(0))
    torch.backends.cuda.matmul.allow_tf32 = True
    PIPELINE = CogVideoXPipeline.from_pretrained(
        MODEL_ID,
        torch_dtype=torch.float16,
        use_safetensors=True,
    )
    PIPELINE.enable_model_cpu_offload()
    PIPELINE.vae.enable_slicing()
    PIPELINE.vae.enable_tiling()
    return PIPELINE


def make_progress_callback(job_id):
    last_sent = {"step": -1}

    def callback(_pipeline, step_index, _timestep, callback_kwargs):
        if step_index == 0 or step_index == STEPS - 1 or step_index - last_sent["step"] >= 3:
            percent = min(95, 8 + int(((step_index + 1) / STEPS) * 87))
            update_progress(job_id, percent)
            last_sent["step"] = step_index
        return callback_kwargs

    return callback


def render_mp4(job, output_path):
    import torch
    from diffusers.utils import export_to_video

    model = job.get("model", "CogVideoX-2B")
    if model != "CogVideoX-2B":
        raise ValueError(f"{model} is not connected yet. Select CogVideoX-2B; other model choices are placeholders.")

    ratio = job.get("aspect_ratio", "16:9")
    resolution = job.get("resolution", "480p")
    duration = int(job.get("duration", 5))
    if ratio not in OUTPUT_SIZES["480p"] or resolution not in OUTPUT_SIZES:
        raise ValueError("Unsupported aspect ratio or resolution in this job.")
    if duration < 2 or duration > 10:
        raise ValueError("Duration must be between 2 and 10 seconds.")

    pipe = load_pipeline()
    seed = int.from_bytes(hashlib.sha256(job["id"].encode()).digest()[:4], "big")
    generator = torch.Generator(device="cuda").manual_seed(seed)
    update_progress(job["id"], 8)

    result = pipe(
        prompt=job["prompt"],
        num_videos_per_prompt=1,
        num_inference_steps=STEPS,
        num_frames=49,
        guidance_scale=6.0,
        generator=generator,
        callback_on_step_end=make_progress_callback(job["id"]),
    )
    frames = result.frames[0]
    if not frames:
        raise RuntimeError("The model returned no video frames.")

    width, height = OUTPUT_SIZES[resolution][ratio]
    with tempfile.TemporaryDirectory(prefix="aistudio-render-") as temp_dir:
        raw_path = Path(temp_dir) / "model-output.mp4"
        export_to_video(frames, str(raw_path), fps=8)
        import imageio_ffmpeg

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        vf = (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},fps=24,"
            f"tpad=stop_mode=clone:stop_duration={max(0, duration - 6)}"
        )
        command = [
            ffmpeg, "-y", "-i", str(raw_path), "-vf", vf, "-t", str(duration),
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output_path),
        ]
        completed = subprocess.run(command, capture_output=True, text=True, timeout=900)
        if completed.returncode != 0:
            raise RuntimeError("FFmpeg export failed: " + completed.stderr[-1200:])
    return output_path


def generate_video(job):
    with tempfile.TemporaryDirectory(prefix="aistudio-job-") as temp_dir:
        output_path = Path(temp_dir) / f"{job['id']}.mp4"
        render_mp4(job, output_path)
        update_progress(job["id"], 97)
        with output_path.open("rb") as handle:
            response = SESSION.post(
                f"{API_URL}/api/worker/jobs/{job['id']}/complete",
                files={"video": (f"{job['id']}.mp4", handle, "video/mp4")},
                timeout=(30, 1800),
            )
        response.raise_for_status()
        log.info("Completed job %s", job["id"])


def process_job(job):
    job_id = job["id"]
    try:
        log.info("Starting job %s (%s)", job_id, job.get("model"))
        generate_video(job)
    except Exception as exc:
        log.exception("Job %s failed", job_id)
        try:
            api_post(f"/api/worker/jobs/{job_id}/fail", json={"error": str(exc)[:500]})
        except requests.RequestException:
            log.exception("Could not report failure for %s", job_id)


def run():
    log.info("Worker online. API: %s | model: %s", API_URL, MODEL_ID)
    while True:
        try:
            response = SESSION.get(f"{API_URL}/api/worker/next", timeout=60)
            response.raise_for_status()
            job = response.json().get("job")
            if job:
                process_job(job)
            else:
                time.sleep(POLL_SECONDS)
        except requests.RequestException as exc:
            log.warning("API connection problem: %s", exc)
            time.sleep(min(60, POLL_SECONDS * 3))


if __name__ == "__main__":
    run()
