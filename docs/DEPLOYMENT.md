# VPS deployment notes

1. Push this repository to a private GitHub repository first.
2. Connect to the VPS using SSH key authentication.
3. Install Docker Engine and the Compose plugin when ready.
4. Clone the repository into `/opt/ai-video-studio`.
5. Create `.env` from `.env.example`; generate unique secrets, set `GENERATION_MODE=external`, and set `NEXT_PUBLIC_API_URL=https://your-domain.example` before building.
6. Deploy with `docker compose up --build -d`.
7. Put Caddy in front of the frontend and API, enable HTTPS, and route `/api/*` to the API service. Route all other paths to the frontend.
8. Verify `/api/health`, sign in, submit a test job, and check the library.

For Caddy, a basic reverse-proxy arrangement is:

```caddy
your-domain.example {
    handle /api/* {
        reverse_proxy api:8000
    }
    handle {
        reverse_proxy frontend:3000
    }
}
```

If Caddy runs on the host rather than in the Compose network, publish the API on localhost only and adjust the upstream accordingly. Do not expose the API worker endpoints publicly without a strong worker token and HTTPS.

This VPS is a small 2 GB / 1 vCPU instance. Monitor memory and disk use. Keep GPU inference, model weights and temporary frame files off the VPS.
