# TDS P2 Autonomous Agent Development Kit

A standalone open-source reference architecture, security specification, safe utility library (`kit/`), deployment toolkit (`scripts/`), and verification suite (`tests/`) for building a 24/7 autonomous Telegram task-solving agent with **GPT-6.2 Sol** (primary) and **Gemini 4 Hydrogen High** (fallback).

> **Public Kit Scope**: This repository intentionally excludes production agent glue (`agent.py`), private credentials, Telegram sessions, databases, actual tasks/answers, and live server identifiers. It gives developers and AI coding agents everything required to build, harden, test, and deploy their own compliant instance.

---

## Key Capabilities

- **Dual-Provider Subscription Architecture**: Primary `gpt-6.2-sol` (Codex inside an isolated container, `medium -> high -> high` reasoning) with automatic fallback to `gemini-4-hydrogen-high` (`high` reasoning inside `bwrap` / `sandbox-exec`).
- **Quota-Aware Routing & Single Task Deadline**: Pre-attempt quota verification failing closed at **>= 90%** 5-hour or weekly usage, enforcing a single shared **6-minute (360s)** maximum deadline across queue wait, all attempts, downloads, tool execution, and verification (or shorter official task deadline).
- **16-Category Classification & Silent `NO_REPLY` Policy**: Deterministic parsing of `@tdsiitmbot` formats plus read-only contextual AI fallback cached by content hash (`classification_cache`), gated by an independent orchestrator policy (`authorise_action()`) whose default is `NO_REPLY`. Announcements, reminders, acknowledgements, errors, and ambiguous messages produce natural-language private logs without replying to the bot.
- **Proactive `/games` Discovery & Recorded-Answer Protection**: Periodic and startup menu discovery (`Open <title>`, `Refresh games`) paired with canonical question identity (`slug:...`, `test_agent:...`, `title:...`), `manual_protected` guards, correlated feedback retries, and `submission_unknown` crash recovery so previously recorded or manual answers are never overwritten.
- **Hardened Execution & Restricted Downloads**: Unprivileged offline execution containers (`--network none`, `--read-only`, `--cap-drop ALL`) plus an isolated downloader/proxy pair rejecting localhost, private IPs, DNS rebinding, unsafe redirects, and AWS metadata endpoints (`169.254.169.254`).
- **Two-Tier Public-Only GitHub Gateway**: Public reads use unauthenticated HTTPS; repository creation is isolated in a dedicated creation-only subprocess (`GITHUB_CREATE_TOKEN`), routine pushes use an immutable `repo_id` registry + 17-step secret/PII/provenance scanner (`GITHUB_WRITE_TOKEN`), and existing personal repositories remain permanently off-limits.
- **Owner Controls & Emergency Kill Switch**: Strict three-chat Telegram allowlist (`BOT_DM`, `TASK_GROUP`, 1-member `LOGS_GROUP`), authenticated owner commands (`!help`, `!status`, `!health`, `!quota`, `!stats`, `!history`, `!githubstatus`, `!security`, `!functional`, `!githubtest`, `!selftest`, `!stop`, `!resume`, `!restart`), and persistent pause across restarts.

---

## Architecture Overview

```mermaid
flowchart TD
    Bot["Authorised Bot (DM & Task Group)"] -->|"authorisation + fwd check"| Triage["Message Classifier (16 Categories) + Coalescer"]
    Triage -->|"UNKNOWN_MESSAGE & cache miss"| AICls["Read-Only Contextual AI + Cache"]
    AICls --> Gate["Trusted Orchestrator Gate (Default: NO_REPLY)"]
    Triage --> Gate
    Gate -->|"Announcement / Reminder / Info / Ambiguous"| Logs["Private 1-Member Logs Group (Decision Explanation)"]
    Gate -->|"NEW_QUESTION / Permitted RETRY"| Store["SQLite WAL Store (questions, message_decisions, tasks)"]
    Store --> Router["Quota-Aware Router (GPT-6.2 Sol -> Gemini 4 Hydrogen High)"]
    Router -->|"Untrusted Code & Data"| Sandbox["Offline Docker Sandbox + Isolated Proxy Downloader"]
    Router -->|"Public Task Repo Only"| GH["Public-Only GitHub Gateway + 17-Step Scanner"]
    Sandbox --> Verifier["Deterministic + Secret/PII Verifier"]
    Verifier -->|"Verified Only + Gate Check"| Gateway["Telegram Gateway -> Authorised Task Chat"]
    Owner["Owner in 1-Member Logs Group"] -->|"!stop / !resume / !selftest"| Gateway
```

---

## Technology Stack

| Layer | Technology |
|---|---|
| Language & Runtime | Python 3.12, `asyncio`, Telethon, SQLite (WAL mode) |
| Primary Model Isolation | `gpt-6.2-sol` via Codex `app-server --stdio` in read-only `--cap-drop ALL` Docker container |
| Secondary Model Isolation | `gemini-4-hydrogen-high` via Antigravity CLI wrapped in Linux `bwrap` / macOS `sandbox-exec` allowlist |
| Code Execution & Data | Docker (`--network none`) with NumPy, Pandas, SciPy, DuckDB, SymPy, `pypdf`, `pdfplumber`, `pytesseract`, Node.js, `geopy`, `shapely` |
| Network & Downloads | Dedicated downloader container routed through Squid proxy on `--internal` Docker network (`tds-isolated`) |
| Cloud Hosting | AWS EC2 (Ubuntu 24.04 LTS, hardened `systemd`, `ufw`, IMDSv2, 2 GB swap, Free Plan) |

---

## Quick Start

1. **Clone and create a virtual environment**:
   ```bash
   git clone https://github.com/<your-username>/tds-p2-autonomous-agent-kit.git
   cd tds-p2-autonomous-agent-kit
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. **Inspect configuration placeholders**:
   ```bash
   cp .env.example .env.local.draft
   # Populate only in restricted secrets/ files (chmod 700 / 600); never commit real secrets.
   ```
3. **Run the standalone kit verification suite & pre-publication secret audit**:
   ```bash
   PYTHONPATH=. python -m unittest discover -s tests -p "test_*.py" -v
   python scripts/audit_repo_secrets.py
   ```
4. **Build your own agent**: Follow [`BUILD.md`](BUILD.md) and [`ARCHITECTURE.md`](ARCHITECTURE.md), then run the full test matrix documented in [`TESTS.md`](TESTS.md).

---

## Benchmark Summary (Sanitised Aggregate Verification)

| Metric | Result | Notes |
|---|---|---|
| Total Documented Checks | **128** | Original 68 specs + 60 architecture, security, GitHub, audit & lifecycle checks |
| Passed | **121** | Zero failures (`0 FAIL`) |
| Not Applicable | **7** | `A10`, `B4`, `D1`, `D4`, `D5`, `E8`, `F1` (documented explicitly in [`BENCHMARK_REPORT.md`](BENCHMARK_REPORT.md)) |
| Deferred (Reconciled) | **0** | Standalone local run left `E2` deferred; resolved during EC2 host audit |
| Conversation Lifecycle Suite | **27/27 PASS** | Verified locally and on Ubuntu 24.04 EC2 runtime |
| Telegram Self-Test / Audit Suites | **7/7 PASS** | Verified on EC2 (`!security`, `!functional`, `!githubtest`, `!selftest`, `AUD-01`–`AUD-07`) |

> **Honest Limitations**: Passing tests does not guarantee absolute security or universal task correctness, and the optional 24-hour pre-production stability wait was waived by the operator in favour of continuous monitoring. See [`SECURITY.md`](SECURITY.md) and [`BENCHMARK_REPORT.md`](BENCHMARK_REPORT.md).

---

## Documentation Index

| Document | Contents |
|---|---|
| [`BUILD.md`](BUILD.md) | Step-by-step guide, database schemas, adapter contracts, and coding-agent build prompt |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | Message pipeline, 16-category classifier, silent `NO_REPLY` gate, `/games` discovery, router, and sandbox design |
| [`SECURITY.md`](SECURITY.md) | Threat model, credential isolation, Telegram/GitHub/network boundaries, prompt-injection defense, and limitations |
| [`TESTS.md`](TESTS.md) | Standalone kit tests vs external-agent contract specs, run commands, and acceptance criteria |
| [`BENCHMARK_REPORT.md`](BENCHMARK_REPORT.md) | Sanitised line-by-line results, real vs mocked breakdown, and `E2` reconciliation |
| [`AWS_DEPLOYMENT.md`](AWS_DEPLOYMENT.md) | Generic AWS Free Plan Ubuntu 24.04 setup, `systemd`, IMDSv2, headless auth, and verification checklist |

---

## Attribution & License

- MIT License — see [`LICENSE`](LICENSE).
- Kit organization and benchmark scenario taxonomy (`T01`–`T12`, `L01`–`L12`, Sections `A`–`G`) inspired by [`22f2000145/tds-p2-agent-kit`](https://github.com/22f2000145/tds-p2-agent-kit) (MIT License). All kit code, policies, lifecycle architecture, and documentation in this repository were written specifically for this dual-provider silent-operation design.
- Follow IIT Madras Tools in Data Science (TDS) academic integrity and course sharing policies when building or running your own agent.
