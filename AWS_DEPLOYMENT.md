# Generic AWS Deployment Guide (`AWS_DEPLOYMENT.md`)

> **Placeholder Notice**: Replace `<YOUR_EC2_HOST>`, `<YOUR_SSH_KEY>`, `<YOUR_SSH_IP>`, and `<YOUR_USER>` with your own values. Never hardcode real server IP addresses, private keys, or credentials into Git repositories.

---

## 1. Instance Sizing & Cost Safeguards (AWS Free Plan / Credits)

- **Compute**: `t3.small` (`x86_64`) or `t4g.small` (`arm64`), Ubuntu 24.04 LTS, 2 vCPUs, 2 GiB RAM + 2 GiB swapfile, 20–25 GiB encrypted `gp3` EBS volume.
- **Cost Controls**:
  - Keep AWS account on Free Plan / promotional credit budget; do **not** enable automatic plan upgrades or paid AI API fallbacks.
  - Configure **AWS Budgets** alerts at **50%** and **80%** of expected usage/credit burn.
  - Enable `journald` cap (`SystemMaxUse=200M`) and a weekly `docker image prune -f` cron job to prevent disk exhaustion.

---

## 2. Cloud Security Checklist Before First Boot

1. **EC2 Security Group**:
   - Inbound: Allow TCP `22` (SSH) **only** from `<YOUR_SSH_IP>/32`.
   - Outbound: Allow HTTPS (`443`) and DNS (`53`).
2. **Instance Metadata Service (IMDSv2)**:
   - Enforce `HttpTokens=required` and `HttpPutResponseHopLimit=1` so containers and subprocesses cannot query `169.254.169.254` via IMDSv1.
3. **SSH Hardening**:
   - Ensure `PermitRootLogin no` and `PasswordAuthentication no` in `/etc/ssh/sshd_config`.

---

## 3. Initial Server Bootstrap

1. **Ensure any local laptop copy of your agent is stopped** (never run two concurrent Telethon sessions against one Telegram account).
2. Run [`scripts/bootstrap_aws_ubuntu.sh`](scripts/bootstrap_aws_ubuntu.sh) on the fresh Ubuntu 24.04 EC2 instance as root to install Python, Docker, `bubblewrap` (`/etc/apparmor.d/bwrap` userns profile), `ufw`, `chrony`, `unattended-upgrades`, 2 GB swap, the `tds-isolated` internal network, and the unprivileged `tds-agent` system account.
3. Build your Docker images as `tds-agent`:
   - Offline execution image (`tds-sandbox:1.0`, `--network none`, unprivileged user)
   - Restricted downloader (`tds-downloader:1.0`) + egress Squid proxy (`tds-proxy:1.0` bridged to `bridge` + `tds-isolated`)
   - Isolated Codex runtime (`tds-codex:1.0` + persistent `tds-codex-auth` volume)
4. Copy your agent source (excluding `.venv`, caches, local DBs) and populate `secrets/` (`chmod 700 secrets`, `chmod 600 secrets/*`) over SSH/SCP (`scp -i <YOUR_SSH_KEY> ... <YOUR_USER>@<YOUR_EC2_HOST>:/opt/tds-p2-agent/`).

---

## 4. Headless Linux Provider Authentication

Do **not** copy macOS keychains to Linux; perform fresh logins on the EC2 host as `tds-agent`:
1. **GPT (`gpt-6.2-sol`)**: Authenticate headless/device login inside the `tds-codex:1.0` container backed by `tds-codex-auth`.
2. **Gemini (`gemini-4-hydrogen-high`)**: Authenticate Antigravity CLI cleanly as `tds-agent` (`su - tds-agent` / `sudo -u tds-agent`), then verify it executes inside `bwrap` with `secrets/` unmounted/masked.
3. Verify both providers report valid 5-hour and weekly quota percentages before enabling tasks.

---

## 5. Systemd Service & Dry-Run Rollout

1. Install [`scripts/tds-agent.service.example`](scripts/tds-agent.service.example) to `/etc/systemd/system/tds-agent.service` (keeping `--dry-run` enabled initially):
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now tds-agent
   sudo systemctl status tds-agent
   ```
2. Verify in your private 1-member Telegram logs group:
   - Agent reports online in `DRY-RUN` mode.
   - `!status`, `!health`, `!quota`, `!security`, `!functional`, `!githubtest`, and `!selftest` succeed under the actual `systemd` user environment.
   - Live ungraded `/test_agent` passes cleanly under `--test-agent-only` or controlled verification.
3. Only after verification passes and you explicitly confirm readiness, remove `--dry-run`, reload `systemd`, restart `tds-agent`, and verify `scripts/healthcheck.py`.

---

## 6. Ongoing Operations & Safe Upgrades

- **SQLite Backups Before Upgrades**: Always stop `tds-agent`, set persistent `paused=1`, use Python `sqlite3`'s `.backup()` API (so WAL frames are flushed cleanly), and verify `PRAGMA integrity_check -> ('ok',)` before applying schema migrations.
- **Emergency Stop**: Send `!stop` in the private logs group to terminate active containers/subprocesses immediately and persist `paused=1` across reboots until `!resume`.
