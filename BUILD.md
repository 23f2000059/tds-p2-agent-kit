# Implementation Guide (`BUILD.md`)

This guide explains how a developer or AI coding agent can build a complete autonomous Telegram task-solving agent around the reusable policies and stores in [`kit/`](kit/) and verify it against [`TESTS.md`](TESTS.md).

---

## 1. Design Principles Before Writing Code

1. **Trusted Code Enforces Boundaries, Never Prompts**: Telegram chat filtering, secret redaction, recorded-answer protection, Docker confinement, URL validation, GitHub write restrictions, and the `NO_REPLY` default must live in trusted Python/OS code—not only in system prompts.
2. **Default Action Is `NO_REPLY`**: The agent is an autonomous task executor, not a conversational chatbot. Only send outbound messages to the bot for verified answers, explicitly permitted rejection retries, or allowlisted discovery commands (`/games`, `/games@bot`, `/start`).
3. **Preserve Previously Recorded Answers**: Any answer already recorded by the bot (including manual user submissions discovered in `/games` or opened prompts) is protected (`manual_protected=1`) and must never be overwritten.
4. **Fail Closed Throughout**: Missing quota metrics, ambiguous rejection feedback, non-public URLs, unknown GitHub repository IDs, unverified private logs groups, or missing OS sandboxes must always block the operation.

---

## 2. Recommended Target Project Layout

```text
my-tds-agent/
├── agent.py                 # Entrypoint: Telethon listener, coalescer, discovery loop, worker
├── telegram_gateway.py      # Trusted 3-chat Telegram gateway, upload scanner, submission_unknown guard
├── core/
│   ├── bot_protocol.py      # Derive from kit/protocol_classifier.py
│   ├── conversation.py      # ConversationOrchestrator (triage, discovery, AI cache, explanations)
│   ├── task_manager.py      # Derive from kit/lifecycle_store.py (SQLite WAL + safe migration)
│   ├── router.py            # Quota-aware GPT -> Gemini router (derive from kit/router_policy.py)
│   ├── solver.py            # Iterative tool-calling loop + official deadline parser
│   ├── verifier.py          # Deterministic + model check + kit/telegram_policy secret/PII filter
│   ├── quota.py             # Codex & Gemini 5h/weekly quota probes (fail closed)
│   ├── owner_commands.py    # Private logs-group !commands, AlertManager, ProcessRegistry
│   └── instance_lock.py     # Single-instance fcntl lock + container/dataset startup recovery
├── providers/
│   ├── gpt.py               # Isolated Dockerized Codex app-server adapter
│   └── gemini.py            # OS-isolated (bwrap / sandbox-exec) Antigravity CLI adapter
├── sandbox/
│   ├── Dockerfile           # Non-root offline execution image
│   ├── executor.py          # Docker runner (--network none, --read-only, --cap-drop ALL)
│   ├── proxy/               # Squid egress proxy on internal network
│   └── downloads/           # Restricted HTTP(S) downloader validating every DNS resolution & hop
├── github_gateway/
│   ├── creator_worker.py    # Isolated subprocess holding GITHUB_CREATE_TOKEN only
│   ├── client.py            # Public-only GitHub client using GITHUB_WRITE_TOKEN + GitHubRepoRecord
│   ├── registry.py          # Persistent SQLite registry of agent-created repo_ids
│   └── scanner.py           # Provenance & 17-step secret/PII upload gate
├── deploy/                  # systemd unit, healthcheck.py, EC2 bootstrap (see scripts/)
├── secrets/                 # chmod 700; files chmod 600 (NEVER committed)
└── tests/                   # Local + self-test suites
```

---

## 3. Step-by-Step Build Plan

### Step A — Telegram Gateway & Strict Three-Chat Allowlist
1. Store `TELEGRAM_API_ID` / `TELEGRAM_API_HASH` in `secrets/telegram.env` (`0600`), `TDS_BOT_ID`, `TDS_P2_GROUP_ID`, `TDS_LOGS_GROUP_ID` in `secrets/allowed_chats.env` (`0600`), and `GITHUB_*` in `secrets/github.env` (`0600`). [`.env.example`](.env.example) shows the unified placeholder schema; keep Telethon session files (`secrets/telegram.session`) strictly isolated from model/container environments.
2. Wrap incoming filtering with `authorised_bot_message(...)` and owner commands with `authorised_owner_command(...)` from [`kit/telegram_policy.py`](kit/telegram_policy.py). Note: in Telethon userbot clients, owner commands you send inside `LOGS_GROUP_ID` often carry `outgoing=True`, so owner authentication validates `chat_id == LOGS_GROUP_ID`, `sender_id == owner_id`, `not is_forwarded`, `via_bot_id is None`, and single-member group check (`len(participants) == 1 and participants[0].id == me.id`).
3. Persist tasks/questions via the 8-table schema implemented in [`kit/lifecycle_store.py`](kit/lifecycle_store.py) (`tasks`, `attempts`, `agent_state`, `questions`, `question_events`, `question_sent_msgs`, `message_decisions`, `classification_cache`) using `claim_next_task()`, `is_paused()`, `set_paused()`, `record_outbound_message()`, and `recover_interrupted()`.
4. Implement crash-safe submission state: mark `submission_unknown` in SQLite **before** awaiting `send_message` / `send_file`, transition to `submitted` only on success, and refuse blind retries if status is `submission_unknown` or already `ANSWER_RECORDED` / `manual_protected`.
5. Support `--dry-run` (blocks all Telegram answer submissions, inline answer clicks, discovery clicks, and GitHub mutations while keeping private logs active) and `--test-agent-only` (permits only ungraded `/test_agent` DM challenges).

### Step B — Conversation Understanding, Silent `NO_REPLY` & Question State Machine
1. Integrate [`kit/protocol_classifier.py`](kit/protocol_classifier.py) and [`kit/lifecycle_store.py`](kit/lifecycle_store.py):
   - Persist every incoming `(chat_id, message_id)` in `message_decisions` so reconnections or replays never cause repeated AI inference, duplicate logs, or duplicate tasks.
   - Pre-triage incoming bot messages **before** multi-message coalescing: only `NEW_QUESTION` and `QUESTION_CONTINUATION` enter the coalescer buffer; menus, confirmations, errors, and reminders bypass coalescing so unrelated messages are never merged together.
   - If classification returns `UNKNOWN_MESSAGE`, optionally call a read-only, tool-free contextual AI classifier, cache the structured result in `classification_cache` keyed by normalized `content_hash`, and pass the result through `authorise_action()`. Never allow AI recommendations to trigger replies on non-question categories or protected tasks.
   - Send a natural-language decision summary (`[CATEGORY -> DECISION] ...`) to the private logs group for every classified event.
2. Implement `run_discovery()` to send `/games` (DM) and `/games@bot` (task group) at startup, after reconnection, and on a cooldown interval (e.g., 15 minutes). Parse menu items via `parse_games_menu()`, mark `Attempted`/`Completed`/`Graded` entries as `manual_protected=1`, and only tap `Open <Title>` for unattempted open entries.

### Step C — Quota-Aware Dual-Provider Router & Iterative Solver
1. Configure **two subscription providers only** via `PRIMARY_MODEL` / `SECONDARY_MODEL` (matching [`kit/router_policy.py`](kit/router_policy.py), currently tested with `gpt-6.2-sol` and `gemini-4-hydrogen-high`):
   - Primary (`openai`): reasoning attempts `medium` -> `high` -> `high` (treat model identifier as configurable, not hardcoded).
   - Secondary (`google`): reasoning `high`.
2. Before each attempt, run subscription quota checks (`check_gpt()`, `check_gemini()`). Fail closed when quota cannot be reliably read or either `5h` or `weekly` usage reaches **90%**.
3. Enforce one shared deadline (`remaining_task_deadline()`, max **360 seconds** including queue waiting, or shorter official deadline) passed through every model turn, dataset download, sandbox execution, and verification call.
4. Keep model tool schemas narrow (`download`, `fetch_web`, `run_python`, `final_answer`, public GitHub helpers) and sanitize tool outputs against prompt injection.

### Step D — Isolated Execution & Network Downloader
1. Never let models execute unsandboxed shell commands on the host:
   - Run `gpt-6.2-sol` (`codex app-server --stdio`) inside a dedicated read-only `--cap-drop ALL` container with `environments: []`, `dynamicTools: []`, `sandbox: "read-only"`, `--disable shell_tool`, and an isolated auth volume.
   - Run `gemini-4-hydrogen-high` CLI inside Linux `bwrap` (`kit.sandbox_policy.build_bwrap_args()`) or macOS `sandbox-exec` allowlisting only runtime directories and the task temp folder while scrubbing credential environment variables.
2. Execute generated Python/SQL/JS inside a `--network none` container (`UID 10001`, `--read-only`, memory/CPU/PID/timeout caps, bounded `stdout`/`stderr`, read-only downloaded dataset mount).
3. Perform all HTTP(S) dataset downloads through an isolated downloader container validating URLs and DNS resolution with [`kit/sandbox_policy.py`](kit/sandbox_policy.py) at every redirect hop.

### Step E — Two-Tier Public-Only GitHub Gateway
1. Separate credentials (`secrets/github.env`): `GITHUB_CREATE_TOKEN` lives exclusively inside an isolated `creator_worker` process; `GITHUB_WRITE_TOKEN` handles routine pushes via ephemeral `GIT_ASKPASS`.
2. Enforce [`kit/github_policy.py`](kit/github_policy.py) + immutable `repo_id` SQLite registry + 17-step provenance/secret/PII/archive scanner before pushing commits, and verify public unauthenticated URL reachability afterward.

### Step F — Owner Commands & Process Control
Implement `OwnerCommandRunner` inside the verified 1-member `LOGS_GROUP_ID`:
- Status & Diagnostics: `!help`, `!status`, `!health`, `!quota`, `!stats`, `!history`, `!githubstatus`
- Self-Testing: `!security`, `!functional`, `!githubtest`, `!selftest` (mutually locked so tests never overlap or submit graded answers)
- Kill Switch & Lifecycle: `!stop` (sets persistent pause in SQLite `agent_state` + terminates active tracked child processes & Docker containers immediately), `!resume`, two-step `!restart` / `!restart confirm`.

---

## 4. Prompt Template for an AI Coding Agent

If you are delegating construction of `agent.py` to an AI coding agent, pass it this kit with:

> Read `README.md`, `BUILD.md`, `ARCHITECTURE.md`, `SECURITY.md`, `TESTS.md`, and `kit/`. Reuse the security policies, 16-category classifier, `NO_REPLY` orchestrator gate, `LifecycleStore`, and `RouterPolicy` directly. Build the runtime adapters in `--dry-run` mode first without storing real secrets in the repo, and verify every applicable suite in `TESTS.md` plus `scripts/audit_repo_secrets.py`.
