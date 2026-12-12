"""
Starter client for a Google Colab GPU worker.
Set API_URL and WORKER_TOKEN in the Colab secrets panel or environment.
Never paste a real worker token into a notebook committed to a public repository.
"""
import os
import time
import requests

API_URL = os.environ["API_URL"].rstrip("/")
WORKER_TOKEN = os.environ["WORKER_TOKEN"]
HEADERS = {"X-Worker-Token": WORKER_TOKEN}

def generate_video(job):
    """
    TODO: Load and run the tested CogVideoX pipeline here.
    Return a local MP4 file path.

    Keep model dependencies on the GPU worker, not on the 2 GB VPS.
    Validate supported resolution, frame count, aspect ratio and VRAM
    for the specific model/runtime before enabling longer generations.
    """
    raise NotImplementedError("Connect your tested CogVideoX inference pipeline here.")

def run():
    print("Worker connected to", API_URL)
    while True:
        response = requests.get(f"{API_URL}/api/worker/next", headers=HEADERS, timeout=60)
        response.raise_for_status()
        job = response.json().get("job")
        if not job:
            time.sleep(10)
            continue
        try:
            mp4_path = generate_video(job)
            with open(mp4_path, "rb") as handle:
                upload = requests.post(
                    f"{API_URL}/api/worker/jobs/{job['id']}/complete",
                    headers=HEADERS,
                    files={"video": (f"{job['id']}.mp4", handle, "video/mp4")},
                    timeout=600,
                )
            upload.raise_for_status()
        except Exception as exc:
            requests.post(
                f"{API_URL}/api/worker/jobs/{job['id']}/fail",
                headers=HEADERS,
                json={"error": str(exc)[:500]},
                timeout=60,
            )
            print("Job failed:", job["id"], exc)

if __name__ == "__main__":
    run()
