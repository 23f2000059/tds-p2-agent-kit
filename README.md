# TDS Project 2 agent kit: build guide + test suite

A spec and a ~200-check test suite for building a **safe, always-on Telegram agent** that solves
IIT Madras *Tools in Data Science* Project 2 tasks from `@tdsiitmbot` on your own account,
using the Gemini API at runtime.

The agent code is in `agent.py`; [`BUILD.md`](BUILD.md) and [`TESTS.md`](TESTS.md) describe its safety rules,
configuration, and acceptance tests.

## Why the tests matter
The agent runs as **your Telegram account** while you sleep. A careless build can:
reply to strangers, post in your groups, leak your login session or API keys, trust a poisoned web page,
or invent a GitHub URL. Every one of those has a test here.

## Quick start
```bash
git clone https://github.com/<you>/<this-repo> my-agent && cd my-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                     # set GEMINI_API_KEY and Telegram API values; never commit .env
python setup.py                          # type Telegram login code only in this terminal
python agent.py
python tests/test_guard.py               # then test_approvals, test_github, scenarios, security_audit
```

## What's inside
| Path | |
|---|---|
| [`BUILD.md`](BUILD.md) | Architecture, free/paid stack options, the exact interface the tests need, behaviour + security rules, owner commands, a ready prompt for your AI coding agent, 24/7 server setup |
| [`TESTS.md`](TESTS.md) | Every test file, every scenario (T01–T12, H01–H13 in the real P2 formats, L01–L12), the security audit sections, running them from Telegram (`!hardtest`, `!alltests`), how to add your own |
| `tests/` | The test suite (fake Telegram + fake bot; live suite for real web/GitHub) |
| `kit/compat.py` | For non-Claude builds: SDK-compatible `tool()` decorator, `ok()`, OpenAI-style tool schemas, bubblewrap sandbox runner |
| `scripts/server.sh` | Laptop-side helper for the server: status, trail, logs, restart, deploy, ssh |
| `.env.example` | All settings with comments |

## Golden rules
1. Never paste your Telegram login code, session file, `.env` or tokens into any chat (AI or human).
2. Keep **your agent's** repo **private**. `.env`, `secrets/` and `*.session` stay out of git (the audit checks every commit).
3. Only one running copy per Telegram login.
4. After the project, terminate the server and revoke the tokens you used.
5. Follow the course's rules on what you may share and reuse for Project 2.

## License
MIT. Use it, change it, share it.
