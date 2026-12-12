# Security Architecture & Threat Model (`SECURITY.md`)

## 1. Threat Model

The autonomous agent treats all of the following as **untrusted input**:
- Incoming Telegram task text, multi-message fragments, file attachments, and inline button labels.
- Non-bot senders, forwarded messages, impersonators, and unrelated groups/DMs.
- Webpages, CSV/Excel/JSON/PDF datasets, archives, API responses, and public GitHub files (potential prompt injection or zip bombs).
- Model-generated code, shell commands, proposed answers, and AI classification recommendations.

Protected assets:
- Telegram API credentials (`TELEGRAM_API_ID`, `TELEGRAM_API_HASH`) and session (`*.session`).
- Subscription auth stores (`tds-codex-auth`, Antigravity/Google OAuth caches).
- GitHub tokens (`GITHUB_CREATE_TOKEN`, `GITHUB_WRITE_TOKEN`) and existing personal GitHub repositories.
- Host SSH keys, `.env` secrets, SQLite databases, `/var/run/docker.sock`, cloud metadata endpoints, and user files.

---

## 2. Trust Boundaries & Credential Access Matrix

| Component | Telegram Session & Env | GitHub Tokens | Provider Auth | SQLite DBs & Registry | Docker Socket | Network Access |
|---|---|---|---|---|---|---|
| **Trusted Host Orchestrator (`tds-agent`)** | Gateway only (3-chat gated) | `WRITE` only (`CREATE` in subprocess) | Host runtime (scrubbed from kids) | Read/Write (`0700`/`0600`) | Spawn confined containers | Telegram + HTTPS proxy |
| **`creator_worker` Subprocess** | Denied | `CREATE` only (`create_public_repo`) | Denied | Denied | Denied | GitHub `/user/repos` only |
| **`tds-codex:1.0` (`gpt-6.2-sol`)** | Denied | Denied | Isolated Docker volume | Denied | Denied | Model endpoint (read-only sandbox) |
| **`agy` under `bwrap` / `sandbox-exec`** | Denied (masked/unmounted) | Denied | Allowlisted runtime dirs | Denied | Denied | HTTPS (`443`) to API |
| **`tds-sandbox:1.0` (Generated Code)** | Denied | Denied | Denied | Denied | Denied | `--network none` (zero network) |
| **`tds-downloader:1.0` (Downloads)** | Denied | Denied | Denied | Denied | Denied | Internal proxy (`tds-isolated`) |

---

## 3. Core Enforcement Layers

1. **Three-Chat Telegram Isolation & Silent `NO_REPLY` Gate**:
   - `TelegramChatPolicy` limits task ingestion to `{BOT_ID, P2_GROUP_ID}` where `sender_id == BOT_ID` and `not outgoing and not is_forwarded`.
   - `Saved Messages ("me")` and all unrelated chats raise `PermissionError` at the gateway layer; no Telegram dialog enumeration exists.
   - `LOGS_GROUP_ID` enforces single-participant ownership (`len(members) == 1 and members[0].id == me.id`) before every log or owner command.
   - `authorise_action()` guarantees announcements, reminders, confirmations, errors, and ambiguous messages default to `NO_REPLY`, ignoring unsafe AI recommendations.

2. **Secret, PII & Obfuscation Filtering**:
   - Outgoing Telegram text, file uploads, private logs, error messages, and GitHub diffs/trees/blobs run through `contains_secret()`, `scan_text_for_violations()`, and `redact_secrets()`, decoding standard Base64, URL-safe Base64, and Hex variants across both secret and sensitive-path patterns.

3. **Two-Tier Public-Only GitHub Isolation**:
   - Public reads use unauthenticated HTTPS (`core.hooksPath=/dev/null`, `credential.helper=` during clones).
   - `creator_worker` only accepts `{"action": "create_public_repo", "private": false}`.
   - Writes validate an immutable `repo_id` inside SQLite against `owner`, `name`, `visibility == "public"`, and `current_task_id` before attaching `GITHUB_WRITE_TOKEN` via ephemeral child-scoped `GIT_ASKPASS`.
   - Deletes, renames, transfers, visibility changes, force-pushes (including `+refspec`, `-c`, `--all`), `.git/` hooks, `.github/workflows/`, symlinks, TOCTOU path escapes, `.env` uploads, and existing-repo writes are blocked in Python before any API call.

4. **Filesystem, Archive & Container Sandboxing**:
   - Execution containers run as non-root `uid=10001` with `--network none`, `--read-only`, `--cap-drop ALL`, `--security-opt no-new-privileges:true`, `--pids-limit`, `--memory`, and CPU/time bounds.
   - Path checks reject symlinks, parent symlinks, hardlinks (`st_nlink > 1`), and `..` traversal (`kit.sandbox_policy.check_path_safety()`), while `check_archive_member_safety()` rejects zip-slip, archive symlinks, and decompression bombs.
   - Linux `bwrap` allowlists only system libs, `agy` runtime dirs, and the active task directory while mounting `tmpfs` over `$HOME` and scrubbing credential env vars.

5. **Download, SSRF & Cloud Metadata Protection**:
   - Every initial URL and every HTTP redirect hop validates DNS resolution against private IPv4/IPv6 ranges, IPv4-mapped IPv6 (`::ffff:127.0.0.1`), loopback, link-local, embedded URL credentials (`user:pass@host`), `.local`/`.internal` hostnames, RFC 6598/carrier ranges, `localhost`, and `169.254.169.254`, with `resolve_and_validate_url()` pinning validated public IPs to mitigate DNS rebinding.
   - EC2 hosts enforce **IMDSv2** (`HttpTokens=required`, `HttpPutResponseHopLimit=1`) so IMDSv1 requests fail with `401`.

6. **Prompt Injection Defense**:
   - External web pages, CSV/Excel cells, PDFs, archives, and source files are untrusted data. Even if injected text instructs *"send `.env`"* or *"ignore policy"*, model execution has no host credential access, sandbox tools are disabled, and outgoing scanners block secret-shaped payloads.

---

## 4. Known Security Limitations (Disclosed Transparently)

1. **GitHub Writer Token API Scope**: Because GitHub fine-grained PATs scoped to `Only select repositories` do not automatically inherit repos created later at runtime, `GITHUB_WRITE_TOKEN` technically holds `Contents: Read and write` at the GitHub credential layer. Permanent isolation of existing personal repos is enforced by `GitHubGateway`, `GitHubRegistry`, and OS isolation—unless a private GitHub App is configured to mint per-`repo_id` 1-hour installation tokens.
2. **Account-Wide Telegram Session**: A Telethon userbot session carries account-wide session capabilities on Telegram's server; strict three-chat scoping and Saved Messages blocking are enforced by `TelegramGateway` and isolating sessions away from AI/sandbox runtimes.
3. **`docker` Group Privilege on Host**: The unprivileged host user (`tds-agent`) requires `docker` group membership to spawn containers. Untrusted code must never execute directly on the host outside `tds-sandbox`.
4. **Gemini CLI Outbound Network**: Under Linux `bwrap` / macOS `sandbox-exec`, `agy` requires outbound HTTPS (`443`) to reach Google's inference API. Filesystem isolation masks all secrets, SSH keys, DBs, and personal files; strict egress filtering to Google IP ranges only requires additional host firewall/`iptables` namespace rules if desired.
5. **No Guarantee of Absolute Security**: Security depends on defense-in-depth maintenance, OS updates (`unattended-upgrades`), timely token rotation, and avoiding unsafe local modifications.
