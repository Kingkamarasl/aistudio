# Roadmap

## Milestone 1 — Starter application
- [x] Personal password gate
- [x] Create generation jobs
- [x] Queue and status library
- [x] MP4 upload/download API
- [x] External worker contract

## Milestone 2 — Real GPU integration
- [x] Choose CogVideoX-2B and implement Diffusers inference in external GPU worker
- [x] Add Colab setup instructions and pinned worker dependencies
- [x] Report inference-step progress to the dashboard
- [ ] Validate end-to-end generation on an actual Colab CUDA runtime
- [ ] Add worker heartbeat and stale-job recovery
- [ ] Validate generated MP4 metadata and size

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
