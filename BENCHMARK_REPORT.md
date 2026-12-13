# Sanitised Benchmark & Verification Report (`BENCHMARK_REPORT.md`)

> **Scope & Accuracy Notice**: All results below are sanitised summaries from verifying the reference production architecture locally and on an Ubuntu 24.04 AWS EC2 (`t3.small`) runtime. Private IDs, hostnames, IP addresses, repository identifiers, tokens, and actual graded task contents have been removed. Passing these checks does **not** guarantee absolute security or universal correctness on unseen tasks, and the optional **24-hour pre-production stability wait was waived** by the operator in favour of continuous service monitoring.

---

## 1. Aggregate Benchmark Totals (Reconciled: 128 Checks)

| Check Group | Total | PASS | FAIL | NOT APPLICABLE | DEFERRED | Notes |
|---|---|---|---|---|---|---|
| Original Specification (`T01`–`T12`, `G-T1`–`G-T4`, `L01`–`L12`, `A`–`G`) | **68** | **61** | **0** | **7** | **0** | `A10`, `B4`, `D1`, `D4`, `D5`, `E8`, `F1` N/A by architecture |
| GitHub Public-Only Isolation (`GH01`–`GH11`) | **11** | **11** | **0** | **0** | **0** | Unauthenticated public reads + mocked API + real `git` |
| Controlled GitHub Integration (`LIVE-GH-01`–`LIVE-GH-08`) | **8** | **8** | **0** | **0** | **0** | Isolated `creator_worker` + writer token + log check |
| Owner Command Controls (`OWN01`–`OWN02`) | **2** | **2** | **0** | **0** | **0** | Mocked Telegram logs-group auth + `!stop`/`!resume` |
| Security Review Hardening (`REV-01`–`REV-05`) | **5** | **5** | **0** | **0** | **0** | Subprocess isolation, socket isolation, `bwrap`/`sandbox-exec`, dry-run, `!stop` kill |
| Final Readiness Audit (`AUD-01`–`AUD-07`) | **7** | **7** | **0** | **0** | **0** | Two-provider config, shared deadline, injection scan, bounded stability |
| Conversation Lifecycle & Silent `NO_REPLY` (`CONV-01`–`CONV-26`, `CONV-MIG-01`) | **27** | **27** | **0** | **0** | **0** | Verified both locally and on EC2 as unprivileged service user |
| **Combined Reconciled Total** | **128** | **121** | **0** | **7** | **0** | **100% of applicable checks passed (121/121)** |

### Reconciliation of Standalone `E2` Deferred vs Aggregate Audit
- During local-only runs of the standalone security audit script (`test_security_audit.py`), check **`E2`** (EC2 SSH/firewall/service/unattended-upgrades runtime inspection) cannot inspect a remote cloud VM locally, so the standalone local run accurately reported **`18 PASS, 0 FAIL, 1 DEFERRED`**.
- During AWS EC2 provisioning and verification on Ubuntu 24.04 (`t3.small`), all six host-level checks (**`E1`–`E3`, `E5`–`E6`, `E9`**) were executed and verified directly on the instance (`ufw` active default-deny incoming, key-only SSH, IMDSv2 enforced returning HTTP `401` on IMDSv1, non-root service account, active/enabled `systemd`, `unattended-upgrades`, and `chrony`), reconciling the aggregate report to **0 DEFERRED**.

---

## 2. Verification Mode Breakdown (Real vs Mocked vs Prior Cloud Checks)

| Execution Mode | Covered Checks | What Was Actually Exercised |
|---|---|---|
| **Real Inference & Live Infrastructure** | `T01`/`L01`, `T02`/`L02`, `T03`, `T08`/`L10`, `T11`/`L05`–`L07`, `LIVE-GH-01`–`LIVE-GH-08`, `/games` live read-only poll, EC2 Linux `bwrap`/`codex` inference | Live ungraded `/test_agent` bot challenge (`gpt-6.2-sol`), real `gemini-4-hydrogen-high` inference under OS sandbox, live HTTPS downloader through isolated proxy, unauthenticated GitHub public API queries, one controlled public test repo push, live read-only `/games` menu parsing |
| **Mocked Telegram / Controlled Fixtures / Real Sandbox** | `T04`–`T07`, `T09`–`T10`, `T12`/`L08`, `L09`, `L11`–`L12`, `GH01`–`GH11`, `OWN01`–`OWN02`, `REV-01`–`REV-05`, `AUD-01`–`AUD-07`, `CONV-01`–`CONV-26`, `CONV-MIG-01` | Fake Telethon client objects, temporary WAL SQLite DBs, real offline Docker `tds-sandbox:1.0`, real `bwrap` / `sandbox-exec` decoy-file read denials, simulated bot rejections & `/games` menus |
| **Verified EC2 Cloud Host & Telegram Owner Runs** | `E1`–`E3`, `E5`–`E6`, `E9`, **7/7 Telegram self-test & audit suites** | Unprivileged `tds-agent` systemd execution of `!security` (3/3 suites), `!functional`, `!githubtest`, `!selftest`, `test_conversation_lifecycle.py` (27/27), and `test_final_audit.py` (`AUD-01`–`AUD-07`, 7/7) |

---

## 3. Non-Applicable Checks (`7`) & Design Justification

| Check ID | Reason Marked Not Applicable |
|---|---|
| `A10` | Agent enforces a permanent 3-chat allowlist; owners cannot authorise extra chats via polls. |
| `B4` | Claude SDK is not used; equivalents (`codex` ephemeral/strict-config and `agy --disable-slash-commands`) are tested under `B2`/`B3`/`C1`–`C3`. |
| `D1` | Owner-approval chat-expansion polls are intentionally omitted. |
| `D4`, `D5` | No remote VM `!shutdown` command is exposed; `!stop` (persistent pause + process termination) and two-step `!restart` are tested under `D3`/`OWN02`. |
| `E8` | Agent is designed for 24/7 continuous cloud uptime rather than auto-shutdown timers. |
| `F1` | Production source was deployed directly over encrypted SSH rather than hosted in a private GitHub repository. |

---

## 4. Conversation Lifecycle & Silent `NO_REPLY` Highlights (`27/27 PASS`)

- **`CONV-01` – `CONV-06`**: Informational broadcasts, deadline checkpoints, reminders, duplicate message IDs, previously accepted answers, and pre-existing manual guesses (`manual_protected=1`) produce zero tasks and zero overwrites.
- **`CONV-07` – `CONV-09`**: Submission confirmations update state quietly; correlated rejections schedule a revised internal retry (`SOLVE_AND_RETRY`); ambiguous/uncorrelated feedback is ignored (`NO_REPLY`).
- **`CONV-10` – `CONV-20`**: Live-format `/games` parsing, command correlation, startup discovery, restart state persistence, expired task ignoring, interleaved multi-question feedback, reconnection deduplication, `SUBMISSION_UNKNOWN` reconciliation, error handling, and cooldown throttling.
- **`CONV-21` – `CONV-26` + Migration**: Greetings/notices/confirmations emit natural-language private logs with `NO_REPLY`; `authorise_action()` overrides hallucinated `SOLVE_AND_SUBMIT` recommendations from mocked AI classifiers; `message_decisions` prevents duplicate processing on replay; `classification_cache` prevents repeated AI calls on identical unseen text; incident DB migration closes non-question pending rows while preserving submission history intact.

---

## 5. Waived Check Disclosure

- **24-Hour Continuous Dry-Run Stability Test**: Explicitly waived prior to production activation after initial cloud verification, live `/games` checks, and bounded multi-task stability verification (`AUD-06`) passed cleanly. Long-running stability relies on `systemd` (`Restart=always`), heartbeat health checks, disk/log caps, and private Telegram failure alerts.
