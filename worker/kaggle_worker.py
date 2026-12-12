"""
Kaggle GPU worker for LTX-2.5 through the official ComfyUI workflow.

The VPS remains a lightweight queue/API. ComfyUI runs locally in the Kaggle
notebook; this process claims jobs, submits an LTX-2.5 graph, and uploads MP4s.
"""
import hashlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

import requests

API_URL = os.environ["API_URL"].rstrip("/")
WORKER_TOKEN = os.environ["WORKER_TOKEN"]
COMFYUI_URL = os.getenv("COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")
COMFYUI_OUTPUT = Path(os.getenv("COMFYUI_OUTPUT", "/kaggle/working/ComfyUI/output"))
POLL_SECONDS = int(os.getenv("POLL_SECONDS", "8"))
WORKFLOW_URL = os.getenv(
    "LTX25_WORKFLOW_URL",
    "https://raw.githubusercontent.com/Comfy-Org/workflow_templates/main/templates/video_ltx2_5_t2v.json",
)
COMFY_HEADERS = {"Content-Type": "application/json"}
SESSION = requests.Session()
SESSION.headers.update({"X-Worker-Token": WORKER_TOKEN})
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("aistudio-ltx25-worker")

SAVE_NODE_ID = "999999"
MODEL_FILES = {
    "unet_name": "ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors",
    "video_vae": "ltx-2.5-video-vae-bf16.safetensors",
    "audio_vae": "ltx-2.5-audio-vae-bf16.safetensors",
    "clip_name": "gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors",
    "upscale_model": "ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors",
    "prompt_enhance_model": "gemma4_e2b_it_int8_convrot.safetensors",
}
MODEL_DIRS = {
    "unet_name": "diffusion_models",
    "video_vae": "vae",
    "audio_vae": "vae",
    "clip_name": "text_encoders",
    "upscale_model": "latent_upscale_models",
    "prompt_enhance_model": "text_encoders",
}
MODEL_SIZES = {
    "480p": {
        "16:9": (960, 544),
        "9:16": (544, 960),
        "1:1": (704, 704),
    },
    "720p": {
        "16:9": (1280, 736),
        "9:16": (736, 1280),
        "1:1": (1024, 1024),
    },
}
OUTPUT_SIZES = {
    "480p": {"16:9": (960, 540), "9:16": (540, 960), "1:1": (704, 704)},
    "720p": {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (1024, 1024)},
}


def api_post(path, **kwargs):
    response = SESSION.post(f"{API_URL}{path}", timeout=60, **kwargs)
    response.raise_for_status()
    return response.json()


def update_progress(job_id, progress):
    try:
        api_post(f"/api/worker/jobs/{job_id}/progress", json={"progress": max(5, min(99, int(progress)))})
    except requests.RequestException as exc:
        log.warning("Could not update progress for %s: %s", job_id, exc)


def wait_for_comfyui():
    log.info("Waiting for ComfyUI at %s", COMFYUI_URL)
    deadline = time.time() + 600
    while time.time() < deadline:
        try:
            response = requests.get(f"{COMFYUI_URL}/object_info", timeout=10)
            response.raise_for_status()
            info = response.json()
            required = {
                "LTXVSequenceParallelMultiGPUPatcher",
                "UNETLoader",
                "CLIPLoader",
                "SaveVideo",
            }
            missing = sorted(required.difference(info))
            if missing:
                raise RuntimeError(
                    "ComfyUI is running, but required LTX-2.5 nodes are missing: "
                    + ", ".join(missing)
                    + ". Check the Lightricks ComfyUI-LTXVideo extension and restart ComfyUI."
                )
            log.info("ComfyUI is ready; %s node types are registered.", len(info))
            return info
        except requests.ConnectionError:
            time.sleep(5)
    raise RuntimeError("ComfyUI did not become ready within 10 minutes. Check comfyui.log.")


def load_workflow():
    response = requests.get(WORKFLOW_URL, timeout=60)
    response.raise_for_status()
    workflow = response.json()
    subgraphs = workflow.get("definitions", {}).get("subgraphs", [])
    for subgraph in subgraphs:
        if subgraph.get("name") == "Text to Video (LTX-2.5)":
            return subgraph
    raise RuntimeError("The official ComfyUI template did not contain the LTX-2.5 text-to-video subgraph.")


def widget_schema_names(node, node_info):
    input_info = node_info.get("input", {})
    schema = {}
    schema.update(input_info.get("required", {}))
    schema.update(input_info.get("optional", {}))
    socket_by_name = {item.get("name"): item for item in node.get("inputs", [])}
    simple_types = {"INT", "FLOAT", "STRING", "BOOLEAN", "COMBO", "COMFY_DYNAMICCOMBO_V3"}
    names = []
    for name, spec in schema.items():
        kind = spec[0] if isinstance(spec, (list, tuple)) and spec else None
        socket = socket_by_name.get(name)
        if (socket and socket.get("widget")) or (socket is None and kind in simple_types):
            names.append(name)
    return names


def build_api_prompt(job, object_info):
    subgraph = load_workflow()
    ratio = job.get("aspect_ratio", "16:9")
    resolution = job.get("resolution", "480p")
    duration = int(job.get("duration", 5))
    if ratio not in OUTPUT_SIZES["480p"] or resolution not in OUTPUT_SIZES:
        raise ValueError("Unsupported aspect ratio or resolution.")
    if duration not in (5, 6, 8, 10):
        raise ValueError("LTX-2.5 currently supports the studio duration presets: 5, 6, 8 or 10 seconds.")

    width, height = MODEL_SIZES[resolution][ratio]
    seed = int.from_bytes(hashlib.sha256(job["id"].encode()).digest()[:4], "big")
    external_values = {
        "prompt": job["prompt"],
        "prompt_enhance": False,
        "duration": duration,
        "width": width,
        "height": height,
        "seed": seed,
        "frame_rate": 24,
        "unet_name": MODEL_FILES["unet_name"],
        "video_vae": MODEL_FILES["video_vae"],
        "audio_vae": MODEL_FILES["audio_vae"],
        "clip_name": MODEL_FILES["clip_name"],
        "upscale_model": MODEL_FILES["upscale_model"],
        "prompt_enhance_model": MODEL_FILES["prompt_enhance_model"],
    }

    links = {link["id"]: link for link in subgraph.get("links", [])}
    external_link_values = {}
    for external in subgraph.get("inputs", []):
        label = external.get("label") or external.get("name")
        if label not in external_values:
            continue
        for link_id in external.get("linkIds", []):
            external_link_values[link_id] = external_values[label]

    prompt_graph = {}
    for node in subgraph.get("nodes", []):
        class_type = node["type"]
        if class_type not in object_info:
            raise RuntimeError(f"ComfyUI node type is not installed: {class_type}")
        node_info = object_info[class_type]
        widget_names = widget_schema_names(node, node_info)
        widget_values = node.get("widgets", node.get("widgets_values", [])) or []
        widget_map = dict(zip(widget_names, widget_values))
        api_inputs = {}

        for socket in node.get("inputs", []):
            name = socket["name"]
            link_id = socket.get("link")
            if link_id is not None:
                if link_id in external_link_values:
                    api_inputs[name] = external_link_values[link_id]
                else:
                    link = links.get(link_id)
                    if link is None:
                        raise RuntimeError(f"Workflow link {link_id} is missing.")
                    if link["origin_id"] == subgraph.get("inputNode", {}).get("id", -10):
                        raise RuntimeError(f"Unmapped external workflow input on node {node['id']}.{name}.")
                    api_inputs[name] = [str(link["origin_id"]), int(link["origin_slot"])]
            elif name in widget_map:
                api_inputs[name] = widget_map[name]

        for name, value in widget_map.items():
            api_inputs.setdefault(name, value)

        # The official template includes an optional prompt enhancer. Keep it
        # disabled for lower memory use; its loader remains wired for validation.
        if class_type == "LTXVSequenceParallelMultiGPUPatcher":
            api_inputs["torch_compile"] = False

        prompt_graph[str(node["id"])] = {
            "class_type": class_type,
            "inputs": api_inputs,
            "_meta": {"title": node.get("title", class_type)},
        }

    output_link_id = subgraph["outputs"][0]["linkIds"][0]
    output_link = links[output_link_id]
    prompt_graph[SAVE_NODE_ID] = {
        "class_type": "SaveVideo",
        "inputs": {
            "filename_prefix": f"aistudio/{job['id']}",
            "format": "auto",
            "format.codec": "auto",
            "video": [str(output_link["origin_id"]), int(output_link["origin_slot"])],
        },
        "_meta": {"title": "AI Studio MP4 output"},
    }
    return prompt_graph


def find_video_file(history_entry):
    outputs = history_entry.get("outputs", {})
    for node_output in outputs.values():
        if not isinstance(node_output, dict):
            continue
        for key in ("videos", "gifs", "images"):
            for item in node_output.get(key, []) or []:
                if not isinstance(item, dict) or not item.get("filename"):
                    continue
                if item.get("type", "output") != "output":
                    continue
                path = COMFYUI_OUTPUT / item.get("subfolder", "") / item["filename"]
                if path.is_file():
                    return path
    raise RuntimeError("ComfyUI finished but did not return a saved video file.")


def submit_to_comfyui(job, object_info):
    graph = build_api_prompt(job, object_info)
    response = requests.post(
        f"{COMFYUI_URL}/prompt",
        json={"prompt": graph, "client_id": str(uuid.uuid4())},
        timeout=120,
    )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("prompt_id"):
        raise RuntimeError("ComfyUI rejected the workflow: " + json.dumps(payload)[:1500])
    prompt_id = payload["prompt_id"]
    log.info("Submitted LTX-2.5 workflow %s for job %s", prompt_id, job["id"])

    started = time.time()
    last_progress = 10
    while True:
        time.sleep(8)
        response = requests.get(f"{COMFYUI_URL}/history/{prompt_id}", timeout=30)
        response.raise_for_status()
        history = response.json().get(prompt_id)
        if history:
            status = history.get("status", {})
            if status.get("status_str") == "error":
                raise RuntimeError("ComfyUI generation failed: " + json.dumps(status)[:1500])
            if status.get("completed"):
                update_progress(job["id"], 94)
                return find_video_file(history)
        elapsed = time.time() - started
        progress = min(90, 12 + int(elapsed // 30))
        if progress > last_progress:
            update_progress(job["id"], progress)
            last_progress = progress


def make_mp4(source_path, job_id, job):
    import imageio_ffmpeg

    output_path = Path(tempfile.gettempdir()) / f"{job_id}-studio.mp4"
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    command = [
        ffmpeg, "-y", "-i", str(source_path),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", str(output_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=900)
    if result.returncode != 0:
        raise RuntimeError("MP4 finalization failed: " + result.stderr[-1500:])
    return output_path


def generate_video(job, object_info):
    source_path = submit_to_comfyui(job, object_info)
    mp4_path = make_mp4(source_path, job["id"], job)
    update_progress(job["id"], 97)
    with mp4_path.open("rb") as handle:
        response = SESSION.post(
            f"{API_URL}/api/worker/jobs/{job['id']}/complete",
            files={"video": (f"{job['id']}.mp4", handle, "video/mp4")},
            timeout=(30, 1800),
        )
    response.raise_for_status()
    log.info("Completed LTX-2.5 job %s", job["id"])
    mp4_path.unlink(missing_ok=True)


def process_job(job, object_info):
    job_id = job["id"]
    try:
        log.info("Starting LTX-2.5 job %s", job_id)
        generate_video(job, object_info)
    except Exception as exc:
        log.exception("Job %s failed", job_id)
        try:
            api_post(f"/api/worker/jobs/{job_id}/fail", json={"error": str(exc)[:500]})
        except requests.RequestException:
            log.exception("Could not report failure for %s", job_id)


def run():
    object_info = wait_for_comfyui()
    log.info("LTX-2.5 worker online. ComfyUI: %s | API: %s", COMFYUI_URL, API_URL)
    while True:
        try:
            response = SESSION.get(f"{API_URL}/api/worker/next", timeout=60)
            response.raise_for_status()
            job = response.json().get("job")
            if job:
                if job.get("model") != "LTX-2.5":
                    api_post(
                        f"/api/worker/jobs/{job['id']}/fail",
                        json={"error": "This studio now supports LTX-2.5 only. Please create a new LTX-2.5 job."},
                    )
                    continue
                process_job(job, object_info)
            else:
                time.sleep(POLL_SECONDS)
        except requests.RequestException as exc:
            log.warning("API connection problem: %s", exc)
            time.sleep(min(60, POLL_SECONDS * 3))


if __name__ == "__main__":
    run()
