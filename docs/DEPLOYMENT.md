# VPS deployment

The Compose stack includes the Next.js frontend, FastAPI API and Caddy reverse proxy. Caddy is the only service published to the host; the API remains private inside the Docker network.

## Setup

1. Install Docker Engine and the Docker Compose plugin.
2. Clone the repository into `/opt/ai-video-studio`.
3. Copy `.env.example` to `.env`.
4. Set unique values for `STUDIO_PASSWORD` (12+ characters), `APP_SECRET` (32+ characters), and `WORKER_TOKEN` (32+ characters).
5. Point your domain's DNS A record to the VPS and set `DOMAIN=your-domain.example`.
6. Run `docker compose up --build -d`.

Caddy automatically requests and renews HTTPS certificates when the domain resolves to this server and inbound ports 80 and 443 are open.

For temporary HTTP testing by IP, set `DOMAIN=:80` and open `http://YOUR_SERVER_IP`. Do not leave the personal studio exposed over plain HTTP for normal use.

## Verify and operate

- Health check: `https://YOUR_DOMAIN/api/health`
- Logs: `docker compose logs -f --tail=100`
- Restart: `docker compose restart`
- Update: `git pull && docker compose up --build -d`

The frontend proxies browser `/api/*` requests to FastAPI using the internal Docker service name. The API does not need a public host port. A GPU worker can call the same public origin through Caddy using its worker token.

## Small VPS guidance

This server is a lightweight control plane only. Keep model weights, inference dependencies and temporary frame files on a separate GPU machine. Monitor disk use and back up the `studio_data` volume regularly.
