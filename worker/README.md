# External GPU worker — CogVideoX-2B

The studio VPS stores jobs and MP4 files. This worker runs CogVideoX-2B inference on a separate CUDA GPU (Google Colab or a dedicated GPU host). Do not install PyTorch, Diffusers or model weights on the 2 GB VPS.

## Connected features

- Model: `THUDM/CogVideoX-2b`
- Text-to-video inference using Diffusers
- Lazy model loading when the first job arrives
- GPU memory reduction with model CPU offload and VAE slicing/tiling
- Step progress reported to the dashboard
- MP4 encoding with FFmpeg, aspect-ratio crop, 24 fps output and 480p/720p export
- Automatic job failure reporting and reconnecting API poll loop

The model's native render is approximately six seconds at 720×480 and 8 fps. The worker converts it to the requested aspect ratio and output size. Shorter requests are trimmed; longer requests hold the final frame to reach the selected duration. 720p is an upscale, not native 720p model inference.

Only `CogVideoX-2B` is connected. Other model names in the dashboard are not connected yet and will fail with a clear message.

## Google Colab setup

A ready-to-run notebook is included: [Open AI Studio CogVideoX Worker in Colab](https://colab.research.google.com/github/Kingkamarasl/aistudio/blob/improvements/deployment-hardening/worker/AI_Studio_CogVideoX_Worker.ipynb). Add the two Colab secrets described below, select a GPU runtime, and run the notebook cells.

1. Alternatively, open a new Colab notebook and select **Runtime → Change runtime type → T4 GPU** (or a better CUDA GPU if available).
2. Upload/clone this repository or upload the `worker` folder.
3. Install dependencies:

```python
!pip install -r worker/requirements.txt
```

4. Add two Colab secrets (left sidebar key icon):
   - `API_URL`: your public studio origin, e.g. `https://studio.example.com`
   - `WORKER_TOKEN`: the same random token configured in the VPS `.env`
5. Start the worker:

```python
from google.colab import userdata
import os
os.environ["API_URL"] = userdata.get("API_URL")
os.environ["WORKER_TOKEN"] = userdata.get("WORKER_TOKEN")
%run worker/colab_worker.py
```

Keep the notebook session running while you submit jobs. Free Colab sessions can disconnect, have changing GPU availability and may run out of VRAM; they are suitable for experiments, not reliable 24/7 processing. The first job downloads model weights and can take a while.

## Environment options

- `VIDEO_MODEL_ID` (default `THUDM/CogVideoX-2b`)
- `VIDEO_STEPS` (default `30`; lower values are faster but may reduce quality)
- `POLL_SECONDS` (default `10`)
- `LOG_LEVEL` (default `INFO`)

Never commit worker tokens, Hugging Face tokens, or Colab secrets to GitHub.
