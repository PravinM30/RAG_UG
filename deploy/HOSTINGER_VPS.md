# Deploy on a Hostinger VPS

One server runs everything with Docker: **Caddy** (HTTPS) → **Next.js** frontend + **FastAPI** backend → **Qdrant**.
Caddy gets a free Let's Encrypt certificate automatically. Only ports 80 and 443 are open to the internet.

## 0. What you need

- A Hostinger **KVM VPS with at least 4 GB RAM** (KVM 2 with 8 GB is comfortable for heavy PDFs). Choose the **Ubuntu 24.04 with Docker** template, or plain Ubuntu 24.04.
- A domain or subdomain, e.g. `rag.yourdomain.com`
- A **DeepInfra API key** (deepinfra.com → Dashboard → API keys). It powers both the answers and the image/chart descriptions, so it's the only key you need

## 1. Point your domain at the VPS

In your DNS settings (Hostinger hPanel → Domains → DNS, or wherever your domain lives) add an **A record**:

| Type | Name | Value |
|---|---|---|
| A | `rag` (or `@` for the root domain) | your VPS IP address |

Wait until `ping rag.yourdomain.com` shows the VPS IP (usually a few minutes).

## 2. Prepare the server

SSH in (`ssh root@YOUR_VPS_IP`), then:

```bash
# Docker (skip if you picked the "Ubuntu with Docker" template)
curl -fsSL https://get.docker.com | sh

# Firewall: SSH + web only
ufw allow OpenSSH && ufw allow 80 && ufw allow 443/tcp && ufw allow 443/udp && ufw --force enable

# 2 GB swap, a safety net while large PDFs are processed
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab
```

If Hostinger's own firewall is enabled for the VPS (hPanel → VPS → Security → Firewall), allow ports 80 and 443 there too.

## 3. Get the code and configure it

```bash
git clone https://github.com/PravinM30/RAG_UG.git && cd RAG_UG

cp .env.example .env
nano .env                       # DOMAIN=rag.yourdomain.com

cp backend/.env.example backend/.env
nano backend/.env               # DEEPINFRA_API_KEY=...  ACCESS_CODE=pick-a-code
```

The only lines you must fill in `backend/.env`:

```ini
DEEPINFRA_API_KEY=your-deepinfra-key
ACCESS_CODE=pick-a-code-for-testers
```

The defaults already use DeepInfra for everything: `DEEPINFRA_MODEL` writes answers and
`DEEPINFRA_VISION_MODEL` describes images, charts and scanned pages. Leave `ANTHROPIC_API_KEY` empty.
Leave `QDRANT_URL`, `DATA_DIR` and `CORS_ORIGINS` as they are. The compose file sets them.

## 4. Start it

```bash
docker compose -f docker-compose.prod.yml --env-file .env up -d --build
docker compose -f docker-compose.prod.yml ps          # all services "running"
docker compose -f docker-compose.prod.yml logs -f caddy   # watch the certificate being issued
```

The first build takes 5 to 10 minutes. Then open **https://rag.yourdomain.com**.

## Already running Caddy for other sites?

If `docker compose ... up` fails with **"port 80 is already in use"** and `ss -ltnp | grep :80` shows `caddy`,
your server already has Caddy serving other websites. Keep it, and plug the app into it:

```bash
# 1. Tell compose to skip the bundled Caddy and publish the app on localhost ports 3100/8100
echo "COMPOSE_FILE=docker-compose.prod.yml:deploy/docker-compose.host-caddy.yml" >> .env
ss -ltn | grep -E ':(3100|8100) ' || echo "ports free"   # if taken, set FRONTEND_PORT / BACKEND_PORT in .env

# 2. Start the app (the bundled Caddy container is removed)
docker compose up -d --build --remove-orphans
docker rm -f rag_ug-caddy-1 2>/dev/null || true

# 3. Add a site block to your existing Caddy
cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.bak
sed "s/rag.example.com/$(grep ^DOMAIN= .env | cut -d= -f2)/" deploy/Caddyfile.host-snippet >> /etc/caddy/Caddyfile
caddy validate --config /etc/caddy/Caddyfile && systemctl reload caddy
```

With `COMPOSE_FILE` in `.env`, plain `docker compose ...` commands (and `./deploy/update.sh`) use the right files.

## Day-to-day

| Task | Command (from the `RAG_UG` folder) |
|---|---|
| Update to the latest code | `./deploy/update.sh` |
| See logs | `docker compose -f docker-compose.prod.yml logs -f backend` |
| Restart | `docker compose -f docker-compose.prod.yml restart` |
| Back up uploads and index | `./deploy/backup.sh` (writes to `./backups`) |
| Change keys or limits | edit `backend/.env`, then `docker compose -f docker-compose.prod.yml up -d` |

Containers restart on their own after a crash or a server reboot.

## Settings worth knowing (`backend/.env`)

| Setting | Default | What it does |
|---|---|---|
| `ACCESS_CODE` | empty | Testers must enter this code first. Set it before sharing the link, so strangers can't spend your API credits |
| `MAX_DOCS_PER_SESSION` | 5 | Files per tester |
| `MAX_UPLOAD_MB` | 100 | Largest file. Caddy caps request bodies at 110 MB, so raise both together (`deploy/Caddyfile`) |
| `INGEST_CONCURRENCY` | 1 | PDFs processed at the same time. Raise to 2 on 8 GB+ |
| `DEEPINFRA_MODEL` | `deepseek-ai/DeepSeek-V4-Flash-0731` | Model that writes answers. Any DeepInfra chat model works |
| `DEEPINFRA_VISION_MODEL` | `Qwen/Qwen3-VL-235B-A22B-Instruct` | Model that describes images, charts and scanned pages. Any DeepInfra vision model works |
| `CAPTION_IMAGES` | `true` | Set `false` to skip image descriptions (images are then found by their surrounding text only) |

## Troubleshooting

- **Browser shows a certificate error or the site doesn't load:** DNS isn't pointing at the VPS yet, or port 80/443 is blocked. Check `docker compose -f docker-compose.prod.yml logs caddy`.
- **"Can't reach the backend":** `docker compose -f docker-compose.prod.yml logs backend`. Usually a typo in `backend/.env`.
- **Answers fail with a DeepInfra error:** check `DEEPINFRA_API_KEY` and that the account has credit.
- **Images show "Surrounding text" instead of a description:** captioning failed or is off. Check `docker compose -f docker-compose.prod.yml logs backend | grep -i caption`.
- **Server runs out of memory on huge PDFs:** keep `INGEST_CONCURRENCY=1`, add swap, or move to a bigger plan.
