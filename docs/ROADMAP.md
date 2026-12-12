# Roadmap

## Milestone 1 — Starter application
- [x] Personal password gate
- [x] Create generation jobs
- [x] Queue and status library
- [x] MP4 upload/download API
- [x] External worker contract

## Milestone 2 — LTX-2.5 GPU integration
- [x] Replace CogVideoX model selection and API default with LTX-2.5
- [x] Add Kaggle notebook and ComfyUI worker contract
- [x] Use the official LTX-2.5 text-to-video workflow and lower-VRAM INT8 ConvRot model stack
- [x] Preserve worker progress, MP4 upload and failure reporting
- [ ] Validate Kaggle model downloads and ComfyUI node registration on T4 x2
- [ ] Validate actual LTX-2.5 text-to-video plus audio generation
- [ ] Validate upload and playback through the AI Studio dashboard
- [ ] Add worker heartbeat and stale-job recovery

## Milestone 3 — Personal studio polish
- [ ] Prompt presets and negative prompt
- [ ] Generation progress and cancellation
- [ ] Project folders and tags
- [ ] Thumbnail generation
- [ ] Video storage cleanup and backup controls

## Milestone 4 — Production hardening
- [ ] Secure session cookies and CSRF protections
- [ ] Rate limiting and login lockout
- [ ] Upload quotas and media validation
- [ ] Automated backups and monitoring
- [ ] Object storage for larger video libraries
