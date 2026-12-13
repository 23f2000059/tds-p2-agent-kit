# AI Coding Agent Entry Point (`AGENTS.md`)

Read this file first before modifying files or implementing an autonomous agent using this development kit.

---

## 1. Project Objective

Build an autonomous, fail-closed, 24/7 Telegram task-solving agent that:
- Monitors only an authorised bot DM and one authorised Project 2 group.
- Proactively discovers open tasks using official `/games` commands.
- Classifies every incoming bot message, treats `NO_REPLY` as the default, explains decisions in a private 1-member logs group, and never overwrites previously recorded or manually submitted answers.
- Routes solving through subscription-based **GPT (Primary)** -> **Gemini (Secondary fallback)** without paid API overages, enforcing a 90% quota threshold and a shared 360-second total deadline.
- Executes untrusted code and downloads inside isolated Docker / OS-sandboxed environments.
- Publishes public-only GitHub task repositories through a two-tier isolated gateway without touching existing personal repositories.

---

## 2. Mandatory Reading Order

1. `AGENTS.md` (this file — operational rules, contracts, and completion gate)
2. [`README.md`](README.md) (project scope and stack overview)
3. [`ARCHITECTURE.md`](ARCHITECTURE.md) (16-category classification, 12-state lifecycle, discovery, feedback correlation, routing, recovery)
4. [`SECURITY.md`](SECURITY.md) (threat model, trust boundaries, OS isolation, and disclosed limitations)
5. [`BUILD.md`](BUILD.md) (implementation blueprint, adapters, and schemas)
6. [`TESTS.md`](TESTS.md) (Tier 1 kit tests vs Tier 2 external-agent integration specs)
7. [`AWS_DEPLOYMENT.md`](AWS_DEPLOYMENT.md) (cloud hardening, `systemd`, IMDSv2, headless auth)
8. Reusable modules in [`kit/`](kit/) and [`scripts/`](scripts/)

---

## 3. What Is Provided vs What You Must Build

| Already Implemented in `kit/` & `scripts/` | You Must Build independently |
|---|---|
| `kit/telegram_policy.py` (3-chat policy, owner-cmd auth, secret/PII/base64/hex filters) | `telegram_gateway.py` (Telethon connect, 1-member check, `submit_answer` with `submission_unknown` crash guard, `send_discovery_command`, `discover_click_button`) |
| `kit/protocol_classifier.py` (16-category classifier, `/games` parser, `ActionDecision` & `authorise_action` gate) | `core/conversation.py` (`ConversationOrchestrator` combining pre-coalesce triage, discovery loop, optional read-only AI fallback + cache, and private decision logs) |
| `kit/lifecycle_store.py` (SQLite WAL store: `tasks`, `attempts`, `agent_state`, `questions`, `question_events`, `question_sent_msgs`, `message_decisions`, `classification_cache`) | `agent.py` (async Telethon ingress, selective `MessageCoalescer`, `OwnerCommandRunner`, heartbeat, signal handling) |
| `kit/sandbox_policy.py` (symlink/hardlink/traversal, archive checks, SSRF/IMDS/IPv4-mapped IPv6/DNS-pinning validators, `bwrap` args) | `providers/gpt.py`, `providers/gemini.py`, `core/quota.py`, `core/router.py`, `core/solver.py`, `core/verifier.py` |
| `kit/github_policy.py` (public-only repo policy, immutable `repo_id` & existing-repo lock) | `github_gateway/` (`creator_worker.py` subprocess for `GITHUB_CREATE_TOKEN`, `client.py`, SQLite registry, 17-step scanner) |
| `kit/router_policy.py` (dual-provider policy, efforts, 90% quota check, 360s deadline) | `sandbox/` (`tds-sandbox:1.0` `--network none`, `tds-downloader:1.0`, `tds-proxy:1.0`, `tds-codex:1.0` Dockerfiles & controllers) |
| `scripts/` (`bootstrap_aws_ubuntu.sh`, `healthcheck.py`, `audit_repo_secrets.py`, `tds-agent.service.example`) | Integration tests verifying your complete `agent.py` (`TESTS.md` Tier 2) |

---

## 4. Implementation Phases

1. **Phase 1 — Foundation & Locks**: Initialize SQLite WAL store (`LifecycleStore` schema), single-instance `fcntl` lock, and startup orphaned container/workspace cleanup.
2. **Phase 2 — Trusted Telegram Gateway & Owner Controls**: Build 3-chat enforcement (`TelegramChatPolicy`), 1-member `verify_logs_group()`, `--dry-run` / `--test-agent-only` guards, `OwnerCommandRunner` (`!help`, `!status`, `!health`, `!quota`, `!stats`, `!history`, `!githubstatus`, `!security`, `!functional`, `!githubtest`, `!selftest`, `!stop`, `!resume`, `!restart`), and persistent `paused` kill switch.
3. **Phase 3 — Conversation Orchestration & Discovery**: Integrate `classify_message`, `authorise_action`, `message_decisions`, `classification_cache`, selective pre-coalesce triage, `/games` discovery loop, recorded-answer protection, and correlated rejection retry.
4. **Phase 4 — Isolated Providers & Sandbox Execution**: Build Dockerized GPT (`tds-codex:1.0`) + OS-isolated Gemini (`bwrap` / `sandbox-exec`), quota probes (fail closed at >= 90%), `--network none` code sandbox, and isolated proxy downloader.
5. **Phase 5 — Public-Only GitHub Gateway**: Isolate `GITHUB_CREATE_TOKEN` in a creation-only worker subprocess, enforce `PublicGitHubPolicy` + SQLite `repo_id` registry + secret/PII scanning before pushes.
6. **Phase 6 — Verification & Staged Cloud Bring-Up**: Pass all Tier 1 & Tier 2 tests offline/mocked, pass ungraded `--dry-run` and `--test-agent-only` verification, then deploy to AWS behind `--dry-run` first.

---

## 5. Configurable Model IDs vs Permanent Architectural Rules

- **Configurable Provider Identifiers**: `.env.example` specifies `PRIMARY_MODEL` (currently tested with `gpt-6.2-sol`) and `SECONDARY_MODEL` (currently tested with `gemini-4-hydrogen-high`). Read model identifiers from configuration so CLI/model version updates never require architectural rewrites.
- **Permanent Rules (Non-Negotiable)**:
  - Subscription authentication only (no paid API fallback or overages).
  - Primary effort schedule `medium -> high -> high`; Secondary effort `high`; max 3 attempts per provider.
  - Shared 360-second (6-minute) deadline across queue wait, quota check, attempts, tools, and verification (respecting shorter official deadlines).
  - Fail closed on missing/unreadable quota or >= 90% 5h/weekly consumption.
  - Default incoming-message action is **`NO_REPLY`**; receiving a message from the official bot does **not** automatically authorise solving or replying.

---

## 6. Mandatory Security Boundaries

- Never grant AI models or sandboxed code direct access to Telegram credentials/sessions, GitHub tokens, SSH keys, AWS metadata (`169.254.169.254`), Docker socket, or SQLite databases.
- Never allow AI classification output to override `authorise_action()`, submit without verification, answer unrelated chats/Saved Messages (`"me"`), or modify pre-existing/manual answers or personal GitHub repos.
- Always disclose honestly that application-level allowlists do not remove underlying session/token scope at Telegram or GitHub servers—security relies on OS/container/process isolation plus trusted gateway enforcement.

---

## 7. Testing Requirements & Definition of Completion

A build is complete only when:
1. All Tier 1 kit unit tests pass (`PYTHONPATH=. python3 -m unittest discover -s tests -p "test_*.py" -v`).
2. `python3 scripts/audit_repo_secrets.py` exits `0` (zero secrets, symlinks, hardlinks, forbidden files).
3. Your implemented `agent.py` passes all applicable Tier 2 scenarios (`T01`–`T12`, `L01`–`L12`, `A`–`G`, `GH01`–`GH11`, `OWN01`–`OWN02`, `REV-01`–`REV-05`, `AUD-01`–`AUD-07`, `CONV-01`–`CONV-26`), first with `--dry-run` and `--test-agent-only`.

---

## 8. Deployment Prerequisites & Owner-Approval Gate

- **Stop & Report Blockers**: If authentication fails, an OS sandbox (`bwrap`/`sandbox-exec`) is unavailable, Docker fails, or a security invariant breaks, **stop immediately and report the exact error**. Never weaken security flags, add privileged containers, or fake tests to bypass a blocker.
- **Explicit Owner Approval Required Before**:
  1. Provisioning chargeable cloud resources or upgrading free plans.
  2. Authenticating personal Telegram or GitHub accounts.
  3. Switching from `--dry-run` to live graded autonomous submissions.
  4. Publishing a new public repository or rewriting Git history.
