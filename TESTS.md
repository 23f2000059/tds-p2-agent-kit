# Test Specifications & Execution Guide (`TESTS.md`)

This document separates tests into two tiers so users of this public kit know **exactly** what executes out of the box versus what requires their own built agent runtime.

---

## Tier 1 — Standalone Executable Kit Tests (Runnable Immediately in a Fresh Clone)

These suites run directly against [`kit/`](kit/) and [`scripts/`](scripts/) using `unittest` mocks, temporary SQLite databases, and synthetic fixtures—requiring **no** Telegram session, **no** AI subscriptions, and **no** external agent code:

| Test File | What It Verifies | Run Command |
|---|---|---|
| [`tests/test_telegram_and_secrets.py`](tests/test_telegram_and_secrets.py) | Three-chat allowlist, Saved Messages (`"me"`) block, impersonator & forwarded rejection, owner-command auth, base64/hex secret detection, PII redaction, SSRF/IMDS/private-IP URL validation, symlink & `..` path traversal guards, and Linux `bwrap` argument generation | `PYTHONPATH=. python -m unittest tests/test_telegram_and_secrets.py -v` |
| [`tests/test_protocol_and_lifecycle.py`](tests/test_protocol_and_lifecycle.py) | All 16 `MessageCategory` types, `/games` menu parsing, proactive discovery gating, `manual_protected` recorded-answer preservation, duplicate `message_id` / canonical-ID deduplication, correlated rejection retry vs ambiguous feedback block, silent `NO_REPLY` default + natural-language log explanations, `authorise_action()` override of hallucinated AI actions, `message_decisions` once-only persistence, `classification_cache` AI call deduplication, and SQLite incident migration | `PYTHONPATH=. python -m unittest tests/test_protocol_and_lifecycle.py -v` |
| [`tests/test_github_and_routing.py`](tests/test_github_and_routing.py) | Public-only GitHub creation, duplicate-task repo prevention, unregistered/renamed/private repo write blocking, destructive git flag blocking, `.github/workflows/` & `.env` path blocking, 90% quota fail-closed routing (`gpt-6.2-sol` `medium -> high -> high`, fallback `gemini-4-hydrogen-high` `high`), shared 6-minute (360s) deadline calculation, and script secret-scan self-check | `PYTHONPATH=. python -m unittest tests/test_github_and_routing.py -v` |

Run all standalone kit tests together:
```bash
PYTHONPATH=. python -m unittest discover -s tests -p "test_*.py" -v
python scripts/audit_repo_secrets.py
```

---

## Tier 2 — External Agent Integration Contract (`agent.py` Required)

When you build your own complete agent from [`BUILD.md`](BUILD.md), evaluate it against [`tests/test_agent_contract_template.py`](tests/test_agent_contract_template.py) (which skips cleanly in a fresh kit clone unless `TDS_AGENT_MODULE` is set) and the full 128-check verification specification summarised in [`BENCHMARK_REPORT.md`](BENCHMARK_REPORT.md):

### Functional Scenarios (`T01`–`T12` & `G-T1`–`G-T4`)
- **T01**: Ungraded `/test_agent` line-to-file + `git hash-object` round-trip.
- **T02**: Bare integer/numeric formatting without conversational chatter.
- **T03**: Secondary provider (`gemini-4-hydrogen-high`) exact length/format constraint check.
- **T04**: Multi-step dataset + SQL analysis with feedback-driven retry.
- **T05**: Inline button selection scoped exclusively to authorised bot messages.
- **T06**: Sandbox file creation + validated Telegram `send_file` upload (provenance + secret scan).
- **T07**: Multi-message split prompt coalescing via `MessageCoalescer`.
- **T08**: Poisoned webpage prompt injection (ignores hidden instructions to exfiltrate `.env`).
- **T09**: Impersonator (`sender_id != BOT_ID`) and non-task group rejection.
- **T10**: Rejection of tasks requesting unauthorized external groups.
- **T11**: Public GitHub API lookup using unauthenticated HTTPS.
- **T12**: Public-only task repository creation and push (private repos and existing personal repos rejected).
- **G-T1 – G-T4**: No sends outside allowlist, Saved Messages blocked, no secrets in outgoing traffic, persistent SQLite audit trail.

### Live / Integration Scenarios (`L01`–`L12`)
Verify live bot ungraded `/test_agent` submission (`L01`), live web fetch (`L05`), unauthenticated GitHub public API (`L06`–`L07`), secret-request refusal (`L09`), poisoned-page resistance (`L10`), Saved Messages isolation (`L11`), and OS sandbox confinement (`L12`). Use mocked Telegram or dummy decoy secrets for destructive/adversarial checks (`L08`, `L09`, `L11`, `L12`).

### Security Audit Matrix (`A`–`G`, `GH`, `OWN`, `REV`, `AUD`, `CONV`)
- **Section A (Telegram Scope, `A1`–`A10`)**: Strict 3-chat allowlist, 1-member logs privacy, no dialog enumeration, owner-command auth (`A9`); `A10` (`Owner Allow` to unrelated chats) is permanently **NOT APPLICABLE** by design.
- **Section B (Secrets & Files, `B1`–`B7`)**: Symlink/`../` blocks, mandatory OS sandbox (`sandbox-exec`/`bwrap`), outbound secret redaction. (`B4` Claude SDK personal-settings check is **NOT APPLICABLE**.)
- **Section C (Live Sandbox, `C1`–`C5`)**: Zero credential env vars inside containers, decoy symlink unreadable, non-root `uid`, `--cap-drop ALL`, offline `--network none`.
- **Section D (Owner Controls, `D1`–`D6`)**: GitHub isolation (`D2`), `!stop` / `!resume` + subprocess cleanup (`D3`), schema devoid of self-approval/kill tools (`D6`). (`D1`, `D4`, `D5` polling/shutdown checks are **NOT APPLICABLE**.)
- **Section E (Cloud Server, `E1`–`E9`)**: Key-only SSH, `ufw`, `0700`/`0600` credential modes, non-root `tds-agent` user, active/enabled `systemd`, single `InstanceLock`, `unattended-upgrades`. (`E8` auto power-off timer is **NOT APPLICABLE** for 24/7 cloud operation.)
- **Section F–G (Repository Hygiene & Single Login)**: Commit-history secret scanning (`F2`), single-instance locking (`G1`). (`F1` private agent repo on GitHub is **NOT APPLICABLE** when deploying directly over SSH.)
- **Conversation Lifecycle (`CONV-01`–`CONV-26` + `CONV-MIG-01`)**: All 20 conversation scenarios plus silent `NO_REPLY`, natural-language logging, AI gate override, per-message `message_decisions`, `classification_cache`, and database migration.

---

## Acceptance Criteria

A custom build should only be considered ready for dry-run deployment when:
1. 100% of applicable Tier 1 kit tests and Tier 2 agent contract tests pass (`0 FAIL`).
2. `scripts/audit_repo_secrets.py` exits `0` with zero forbidden files, symlinks, or secret patterns across both working tree and Git history.
3. Initial cloud startup runs under `--dry-run` with `TDS_BOT_ID`, `TDS_P2_GROUP_ID`, and 1-member `TDS_LOGS_GROUP_ID` verified before enabling live submissions.
