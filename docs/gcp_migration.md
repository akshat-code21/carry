# GCP Instance & Account Migration Runbook

Step-by-step guide to stand up the **Carry (`yt-chatter`)** backend on a fresh GCP VM and account. Every step is ordered to avoid the setup errors encountered during previous migrations (`git`, `docker`, `newgrp`, `rsync`, `cron` missing, `scp` path errors, FinBERT ONNX fallback, Certbot IP/firewall timeouts, and `nginx` SSL pre-cert failure).

> **Architecture on the VM:** A single GCP VM runs all 5 Docker containers defined in [`docker-compose.prod.yml`](../docker-compose.prod.yml) (`postgres` + `pgvector`, `redis`, `api`, `worker`, `beat`) behind host `nginx` + Let's Encrypt TLS. `docker-compose.prod.yml` overrides `DATABASE_URL`, `DATABASE_URL_SYNC`, and `REDIS_URL` to point to the local containers, so **no Cloud SQL or external Redis is needed**.

---

## Pre-Flight: Export DB from Old VM (Optional)

If your old VM is still running and you want to migrate existing data (users, channels, videos, predictions) instead of starting fresh:

```bash
# 1. On the OLD VM — create a compressed dump
docker compose -f /opt/yt-chatter/docker-compose.prod.yml exec -T postgres \
  pg_dump -U yt_chatter yt_chatter | gzip > /tmp/yt_chatter_backup.sql.gz

# 2. On your Mac — download the dump
scp -i ~/.ssh/google_compute_engine akshatsipany@<OLD_VM_IP>:/tmp/yt_chatter_backup.sql.gz ~/Downloads/
```

---

## Step 1: Create the New GCP VM, Static IP & Firewall Rules

1. **Create the VM** in the new GCP project (recommended: `asia-southeast1` or `asia-south1`, `e2-custom-4-8192` — 4 vCPU, 8 GB RAM, 30 GB SSD, **Ubuntu 24.04 LTS**).
   - Check **Allow HTTP traffic** and **Allow HTTPS traffic** under Firewall.
   - Under **Networking → Network interfaces → External IPv4 address**, choose **Reserve static external IP address** (or go to **VPC network → IP addresses** afterwards and click **⋮ → Promote to static IP address** on the **External** row; leave the Internal IP ephemeral).
2. **Ensure TCP ports 80 & 443 are open** (prevents Certbot `Timeout during connect` errors):

   Run from your **Mac** (replace `<NEW_PROJECT_ID>`):
   ```bash
   gcloud compute firewall-rules create allow-http-https \
     --project=<NEW_PROJECT_ID> \
     --direction=INGRESS \
     --priority=1000 \
     --network=default \
     --action=ALLOW \
     --rules=tcp:80,tcp:443 \
     --source-ranges=0.0.0.0/0
   ```
3. Note your new VM's static external IP (`<NEW_VM_IP>`) and SSH in:
   ```bash
   ssh -i ~/.ssh/google_compute_engine akshatsipany@<NEW_VM_IP>
   # Or via gcloud:
   # gcloud compute ssh carry-server --project=<NEW_PROJECT_ID> --zone=<ZONE>
   ```

---

## Step 2: Install All VM Dependencies in One Shot (Ubuntu)

Minimal Ubuntu cloud images may lack `git`, `rsync`, `cron`, `docker`, `nginx`, and `certbot`, and `unattended-upgrades` often holds the `apt` lock right after first boot. Passing `DPkg::Lock::Timeout=60` prevents silent install failures. Run on the **VM**:

```bash
sudo apt-get -o DPkg::Lock::Timeout=60 update && \
sudo DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=60 upgrade -y && \
sudo DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=60 install -y \
  git rsync cron nginx certbot python3-certbot-nginx dnsutils curl

# Enable cron immediately (prevents "crontab: command not found" and missing unit issues)
sudo systemctl enable --now cron

# Install Docker + Compose plugin
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
```

**Apply the `docker` group** by logging out and SSHing back in (or refresh your shell in-place if using GCP Browser SSH):

```bash
exit
# Or, without closing Browser SSH:
# exec sudo su - $USER
```

Verify everything (including `docker ps` to confirm `docker.sock` permission works) before moving on:

```bash
docker ps && docker compose version && git --version && rsync --version && which crontab && nginx -v
```

---

## Step 3: Set Up `/opt/yt-chatter` & Clone the Repository

On the **VM**:

1. Create the project directory with your user as owner:
   ```bash
   sudo mkdir -p /opt/yt-chatter
   sudo chown -R $USER:$USER /opt/yt-chatter
   ```

2. Generate a GitHub SSH key (do **not** prefix with `ssh -i`) and pre-trust `github.com`:
   ```bash
   ssh-keygen -t ed25519 -C "akshatsipany21@gmail.com" -f ~/.ssh/id_ed25519 -N ""
   ssh-keyscan -H github.com >> ~/.ssh/known_hosts
   cat ~/.ssh/id_ed25519.pub
   ```

3. Add the printed public key at **GitHub → Settings → SSH and GPG keys → New SSH key** (or as a Repo Deploy Key), then verify:
   ```bash
   ssh -T git@github.com
   ```

4. Clone the repo from `~` (note the repository uses an underscore: `yt_chatter`):
   ```bash
   cd ~
   git clone git@github.com:akshat-code21/yt_chatter.git /opt/yt-chatter
   cd /opt/yt-chatter
   ```

---

## Step 4: Upload `.env.prod` & Pre-Exported FinBERT ONNX Model

`data/models/finbert/model.onnx` (~438 MB) is not tracked in git. Because `docker-compose.prod.yml` mounts `./data:/app/data` inside containers whose `WORKDIR` is `/app`, missing `model.onnx` on the VM causes the worker to log:
> `ONNX model not found at /app/data/models/finbert/model.onnx. Falling back to downloading from HuggingFace and running export.`

Upload both `.env.prod` and `data/models/finbert/` **before** starting Docker.

1. **On the VM** — create the target directory first (prevents `scp: realpath ... No such file`):
   ```bash
   mkdir -p /opt/yt-chatter/data/models/finbert
   ```

2. **On your Mac** (from `/Users/akshatsipany/Work/yt-chatter`):

   **Option A — Using `gcloud compute scp` (recommended if you SSH via `gcloud` / GCP Console):**
   ```bash
   gcloud compute scp .env.prod carry-server:/opt/yt-chatter/.env.prod --zone=<ZONE> --project=<NEW_PROJECT_ID>
   gcloud compute scp data/models/finbert/* carry-server:/opt/yt-chatter/data/models/finbert/ --zone=<ZONE> --project=<NEW_PROJECT_ID>
   ```

   **Option B — Using `scp` / `rsync` directly:**
   *(If `scp -i ~/.ssh/google_compute_engine` returns `Permission denied (publickey)` on a new GCP account, authorize your Mac's public key on the VM first: run `cat ~/.ssh/google_compute_engine.pub` on Mac, then append it to `~/.ssh/authorized_keys` on the VM.)*
   ```bash
   # Copy .env.prod
   scp -i ~/.ssh/google_compute_engine .env.prod akshatsipany@<NEW_VM_IP>:/opt/yt-chatter/.env.prod

   # Upload FinBERT ONNX model & tokenizer files (rsync works now because Step 2 installed it)
   rsync -avz --progress -e "ssh -i ~/.ssh/google_compute_engine" \
     data/models/finbert/ akshatsipany@<NEW_VM_IP>:/opt/yt-chatter/data/models/finbert/
   ```
   *(Fallback if you prefer `scp`: `scp -r -i ~/.ssh/google_compute_engine data/models/finbert/* akshatsipany@<NEW_VM_IP>:/opt/yt-chatter/data/models/finbert/`)*

> **Note on `.env.prod`:** You do **not** need to edit `DATABASE_URL`, `DATABASE_URL_SYNC`, or `REDIS_URL` in `.env.prod` — `docker-compose.prod.yml` overrides them in its `environment:` block to use the local `postgres` and `redis` containers. Make sure `PUBLIC_BASE_URL=https://carry-api.akshat21.me`, `API_CORS_ORIGINS`, `CLERK_AUTHORIZED_PARTIES`, and your API keys are accurate.

---

## Step 5: Update DNS Before Running Certbot

Certbot validates domain ownership over HTTP (`http://carry-api.akshat21.me/.well-known/acme-challenge/...`). If DNS still points to the old VM IP, Certbot will time out trying to reach the old server.

1. In your DNS provider, update the **A** record:
   | Type | Name | Value |
   |---|---|---|
   | `A` | `carry-api` | `<NEW_VM_IP>` |

   *(If using Cloudflare, keep the record **DNS-only / grey cloud** while issuing the certificate.)*

2. Confirm DNS propagation (from Mac or VM) before proceeding to Certbot:
   ```bash
   dig +short carry-api.akshat21.me
   # Must return <NEW_VM_IP>
   ```

---

## Step 6: Start Docker Stack, Migrate / Restore DB & Verify FinBERT

On the **VM**:

```bash
cd /opt/yt-chatter

# Build and start all 5 containers
docker compose -f docker-compose.prod.yml up -d --build

# Verify all containers are running & healthy
docker ps
```

Confirm FinBERT is visible inside the worker container:
```bash
docker compose -f docker-compose.prod.yml exec worker ls -lh /app/data/models/finbert
```

### Choose Database Initialization Mode

#### Option A: Fresh Database
```bash
# Create tables
docker compose -f docker-compose.prod.yml exec api alembic upgrade head

# Seed theme taxonomy (sectors, industries, themes, ticker mappings)
docker compose -f docker-compose.prod.yml exec api python -m src.pipeline.seed
```

#### Option B: Restore Database from Old VM Backup
Upload `yt_chatter_backup.sql.gz` from your Mac to `/tmp/` on the new VM first:
```bash
# On Mac:
scp -i ~/.ssh/google_compute_engine ~/Downloads/yt_chatter_backup.sql.gz akshatsipany@<NEW_VM_IP>:/tmp/
```
Then on the **VM**:
```bash
# Restore dump into the new Postgres container
gunzip -c /tmp/yt_chatter_backup.sql.gz | \
  docker compose -f docker-compose.prod.yml exec -T postgres psql -U yt_chatter -d yt_chatter

# Apply any newer migrations
docker compose -f docker-compose.prod.yml exec api alembic upgrade head
```

*(Optional)* Re-subscribe channels to YouTube WebSub once HTTPS is live in Step 7:
```bash
docker compose -f docker-compose.prod.yml exec api python scripts/subscribe_all_channels_websub.py
```

---

## Step 7: Configure Nginx & Issue TLS Certificate (Certbot)

> ⚠️ **Do not copy `deploy/nginx.conf` directly before running Certbot.** That file already contains `ssl_certificate /etc/letsencrypt/live/...` directives, so `nginx -t` will fail before Certbot generates those files.

On the **VM**:

1. Create a clean HTTP-only Nginx site config first:
   ```bash
   sudo tee /etc/nginx/sites-available/carry-api > /dev/null <<'EOF'
   server {
       listen 80;
       server_name carry-api.akshat21.me;

       gzip on;
       gzip_types application/json text/plain text/css application/javascript;
       gzip_min_length 256;
       gzip_vary on;

       location / {
           proxy_pass http://127.0.0.1:8000;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;

           proxy_http_version 1.1;
           proxy_set_header Upgrade $http_upgrade;
           proxy_set_header Connection "upgrade";

           proxy_read_timeout 300s;
           proxy_connect_timeout 75s;
       }
   }
   EOF
   ```

2. Enable the site and restart Nginx:
   ```bash
   sudo ln -sf /etc/nginx/sites-available/carry-api /etc/nginx/sites-enabled/
   sudo rm -f /etc/nginx/sites-enabled/default
   sudo nginx -t && sudo systemctl restart nginx
   ```

3. Request the TLS certificate (ensure Step 5 `dig +short` already returns `<NEW_VM_IP>`):
   ```bash
   sudo certbot --nginx -d carry-api.akshat21.me \
     --non-interactive --agree-tos --email akshatsipany21@gmail.com --redirect
   ```

4. Verify end-to-end HTTPS:
   ```bash
   curl -s https://carry-api.akshat21.me
   # Expected: {"status":"ok","service":"yt-chatter","version":"0.1.0"}

   curl -s https://carry-api.akshat21.me/health
   ```

*(Since the frontend on Vercel already points to `https://carry-api.akshat21.me`, no Vercel changes are needed.)*

---

## Step 8: User & Admin Bootstrap (Fresh DB Only)

Signup is open (no invite gate since migration `009_open_signup`).
1. Sign up / sign in on the frontend (`https://carry-fin.vercel.app`).
2. Promote your account to admin either via **Clerk Dashboard → Users → Public metadata** (`{"role": "admin"}`) or on the **VM**:
   ```bash
   docker compose -f docker-compose.prod.yml exec api python scripts/promote_admin.py --email sipanyakshat21@gmail.com
   ```
   *(If a script ever raises `ModuleNotFoundError: No module named 'src'`, add `-e PYTHONPATH=/app` after `exec`.)*

---

## Step 9: Set Up Daily Automated PostgreSQL Backups

On the **VM**:

```bash
sudo mkdir -p /opt/backups && sudo chown $USER:$USER /opt/backups

# Daily 03:00 AM pg_dump (and prune backups older than 14 days)
(crontab -l 2>/dev/null; echo "0 3 * * * docker compose -f /opt/yt-chatter/docker-compose.prod.yml exec -T postgres pg_dump -U yt_chatter yt_chatter | gzip > /opt/backups/yt_chatter_\$(date +\\%Y\\%m\\%d).sql.gz && find /opt/backups -name 'yt_chatter_*.sql.gz' -mtime +14 -delete") | crontab -

# Verify cron entry
crontab -l
```

---

## Step 10: Reconnect GitHub Actions Auto-Deploy

The deploy workflow ([`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml)) SSHes into the VM on pushes to `master`.

1. **On your Mac** — print the GitHub Actions public key and copy the private key to clipboard:
   ```bash
   cat ~/.ssh/gcp_github_actions.pub
   cat ~/.ssh/gcp_github_actions | pbcopy
   ```

2. **On the VM** — authorize the public key:
   ```bash
   mkdir -p ~/.ssh && chmod 700 ~/.ssh
   echo "<PASTE_PUBLIC_KEY_LINE_FROM_ABOVE>" >> ~/.ssh/authorized_keys
   chmod 600 ~/.ssh/authorized_keys
   ```

3. **In GitHub → Repo Settings → Secrets and variables → Actions**, update:
   | Secret | Value |
   |---|---|
   | `GCP_HOST` | `<NEW_VM_IP>` |
   | `GCP_SSH_USER` | `akshatsipany` |
   | `GCP_SSH_KEY` | Paste clipboard (`~/.ssh/gcp_github_actions` private key) |

4. Trigger **Actions → Deploy Backend to GCP → Run workflow** once to confirm CI/CD works cleanly.

---

## Appendix: Emergency & Reset Commands

### Stop Runaway Worker / OpenAI Calls Immediately
```bash
docker compose -f docker-compose.prod.yml stop worker beat
docker compose -f docker-compose.prod.yml exec redis redis-cli flushall
docker compose -f docker-compose.prod.yml exec postgres psql -U yt_chatter -d yt_chatter \
  -c "UPDATE videos SET ingest_status = 'failed' WHERE ingest_status = 'processing';"
# When ready to resume:
docker compose -f docker-compose.prod.yml start worker beat
```

### Wipe Videos or Channels (Clean Slate)
```bash
# Wipe videos only (keep channels, taxonomy, users)
docker compose -f docker-compose.prod.yml exec postgres psql -U yt_chatter -d yt_chatter \
  -c "TRUNCATE videos CASCADE;"

# Wipe BOTH channels and videos (keeps users)
docker compose -f docker-compose.prod.yml exec postgres psql -U yt_chatter -d yt_chatter \
  -c "TRUNCATE channels, videos CASCADE;"

# Always flush queued Celery tasks when wiping DB state
docker compose -f docker-compose.prod.yml exec redis redis-cli flushall
```

### Quick Troubleshooting Reference (Past Errors & Fixes)
| Past Error | Cause | How This Runbook Prevents It |
|---|---|---|
| `git` / `docker` / `rsync` / `crontab: command not found` | Minimal cloud OS image | All installed upfront in **Step 2** |
| `newgrp: command not found` | Minimal shell utilities | Log out (`exit`) and SSH back in, or run `exec sudo su - $USER` (**Step 2**) |
| `permission denied ... /var/run/docker.sock` | `docker` group not added or shell not refreshed | Run `sudo usermod -aG docker $USER`, refresh shell, verify with `docker ps` (**Step 2**) |
| `ssh -i ssh-keygen ...` | Typo prefixing `ssh -i` | Clean `ssh-keygen` command + `ssh-keyscan` (**Step 3**) |
| `/opt/yt-chatter/.git: Permission denied` | `/opt/yt-chatter` owned by `root` | Run `sudo chown -R $USER:$USER /opt/yt-chatter` and `cd ~` before cloning (**Step 3**) |
| `scp: Permission denied (publickey)` | Browser/gcloud SSH didn't add local `~/.ssh/google_compute_engine.pub` | Use `gcloud compute scp` or add `.pub` key to `~/.ssh/authorized_keys` (**Step 4**) |
| `scp: not a regular file` / `realpath ... No such file` | Missing `-r` and target dir | Target dir created first + `rsync` / `gcloud compute scp` (**Step 4**) |
| `ONNX model not found at /app/data/models/finbert/model.onnx` | `model.onnx` not uploaded to VM `./data` mount | Uploaded before starting containers (**Step 4**) |
| Certbot `Timeout during connect` on old IP | DNS A record stale or ports 80/443 blocked | Firewall opened (**Step 1**) & `dig` verified before Certbot (**Step 5**) |
| `nginx -t` fails on missing `.pem` | Using `deploy/nginx.conf` before Certbot runs | HTTP-only config applied first (**Step 7**) |
| `create_invite.py: unrecognized arguments: --role` | Invites never assign roles; signup is open | Use `promote_admin.py` or Clerk metadata (**Step 8**) |
| `ModuleNotFoundError: No module named 'src'` | Running script without repo root on `PYTHONPATH` | Fixed in scripts (`5d49f66`), or pass `-e PYTHONPATH=/app` |
