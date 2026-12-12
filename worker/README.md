# External GPU worker — LTX-2.5 on Kaggle

The studio VPS remains the lightweight web/API/job queue. LTX-2.5 inference runs in a Kaggle notebook using ComfyUI and Lightricks' official LTX-2.5 workflow. Do not install PyTorch, ComfyUI, or model weights on the 2 GB VPS.

## Runtime design

- Model: LTX-2.5 distilled
- Runtime: ComfyUI on Kaggle GPU T4 x2
- Model weights: official LTX-2.5 ComfyUI INT8 ConvRot transformer and Gemma 4 encoder, plus official video/audio VAEs and spatial upscaler
- Workflow: official Comfy-Org LTX-2.5 text-to-video template
- Output: MP4 with generated audio where returned by the workflow
- Worker contract: claims queued jobs, reports progress, uploads MP4, reports failures

The workflow uses the LTX-2.5 ComfyUI multi-GPU sequence-parallel patcher. Whether both T4s are successfully engaged, and whether the full workflow fits Kaggle's available RAM/storage, must be confirmed by the first real run. Two T4 cards do not present one unified 30 GB GPU.

## Kaggle setup

Open [AI Studio LTX-2.5 Kaggle notebook](https://github.com/Kingkamarasl/aistudio/blob/feature/ltx-2.5-kaggle-worker/worker/AI_Studio_LTX25_Kaggle.ipynb) after importing `worker/AI_Studio_LTX25_Kaggle.ipynb` from this repository.

1. Set the Kaggle accelerator to **GPU T4 x2** and enable Internet.
2. Accept the model license at [Lightricks/LTX-2.5](https://huggingface.co/Lightricks/LTX-2.5).
3. Create a Hugging Face read token and add the Kaggle Secret `HF_TOKEN`.
4. Run notebook cells in order. The local smoke-test cell generates a sample without needing the VPS.
5. Once the VPS API is reachable over HTTPS, add Kaggle Secrets `API_URL` and `WORKER_TOKEN`, then run the final worker cell.

The notebook installs ComfyUI and the LTX node pack without replacing Kaggle's existing PyTorch/CUDA packages, downloads the official lower-VRAM INT8 ConvRot model stack, starts ComfyUI locally, and provides a standalone smoke test before starting this queue worker. The first setup downloads several tens of GB. Kaggle's storage and session time are temporary.

## Worker configuration

- `API_URL`: public HTTPS origin of the studio, without `/api`
- `WORKER_TOKEN`: same secret configured on the VPS
- `COMFYUI_URL`: defaults to `http://127.0.0.1:8188`
- `COMFYUI_OUTPUT`: defaults to `/kaggle/working/ComfyUI/output`
- `POLL_SECONDS`: defaults to `8`

Never commit Hugging Face tokens, worker tokens, or Kaggle secrets.

## Validation status and limitations

This worker is prepared for Kaggle but has **not yet completed an end-to-end LTX-2.5 generation on the user's T4 x2 session**. The first run must validate model access, ComfyUI node compatibility, available disk/RAM, multi-GPU sequence parallel behavior, video/audio export, and upload to the dashboard. If a run fails, preserve the ComfyUI log and the final notebook error output for diagnosis.

The LTX-2.5 model weights are subject to the LTX-2.x Community License. Review and comply with the model license before use.
