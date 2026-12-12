# Public Repository Security & Build-Readiness Audit (`PUBLIC_REPO_AUDIT.md`)

**Target Repository**: `https://github.com/24f3002017/tds-p2-autonomous-agent-kit`  
**Baseline Audited Commit**: `e447d21f6b7546f70d24673e071366257a2820c4` (`main`, 27 files)  
**Audit Scope**: Source-code-level data leakage check, adversarial security review of `kit/` & `scripts/`, AI coding agent build-readiness review, technical consistency audit, documentation cross-linking, and clean-clone reproducibility verification.

---

## 1. Executive Summary

An independent source-code audit of `tds-p2-autonomous-agent-kit` confirmed **zero unintended leakage** of private credentials, session files, production IPs, chat/user IDs, database answers, or host paths across all 27 published files and 32 Git objects.

The adversarial security and build-readiness audit uncovered **4 concrete code/script hardening issues** and **4 AI-build-readiness documentation gaps**—all fixed and verified in the working tree:
- Fixed a `.lstrip("./")` prefix-stripping bug in `kit/github_policy.py` that failed to block `.github/workflows/` paths, and blocked `+refspec` / `.git/` hook writes.
- Fixed keyword-precedence misclassification in `kit/protocol_classifier.py` where opened questions mentioning words like `"incorrect"` or `"try again"` could trigger `ANSWER_REJECTED`.
- Closed a comment-line bypass (`"fake"`) in `scripts/audit_repo_secrets.py` and added Base64/Hex/hardlink/Git-blob inspection.
- Added hardlink (`st_nlink > 1`), IPv4-mapped IPv6 (`::ffff:127.0.0.1`), embedded-URL-credential, archive-bomb/zip-slip, and DNS-pinning defenses to `kit/sandbox_policy.py`.
- Created root [`AGENTS.md`](AGENTS.md), prominent AI quick-start prompt & troubleshooting in [`README.md`](README.md), configurable provider identifier decoupling, complete `LifecycleStore` parity, and **9 synthetic walkthroughs** in [`ARCHITECTURE.md`](ARCHITECTURE.md).

---

## 2. Files Inspected

- **Published Baseline (`27` files)**: `.env.example`, `.gitignore`, `LICENSE`, `README.md`, `BUILD.md`, `ARCHITECTURE.md`, `SECURITY.md`, `TESTS.md`, `BENCHMARK_REPORT.md`, `AWS_DEPLOYMENT.md`, `requirements.txt`, `kit/__init__.py`, `kit/github_policy.py`, `kit/lifecycle_store.py`, `kit/protocol_classifier.py`, `kit/router_policy.py`, `kit/sandbox_policy.py`, `kit/telegram_policy.py`, `scripts/audit_repo_secrets.py`, `scripts/bootstrap_aws_ubuntu.sh`, `scripts/healthcheck.py`, `scripts/tds-agent.service.example`, `tests/__init__.py`, `tests/test_agent_contract_template.py`, `tests/test_github_and_routing.py`, `tests/test_protocol_and_lifecycle.py`, `tests/test_telegram_and_secrets.py`.
- **Added During Audit**: [`AGENTS.md`](AGENTS.md), `PUBLIC_REPO_AUDIT.md` (this report).

---

## 3. Data Leakage Audit Findings

- **Local Cross-Comparison Without Exposure**: Performed an automated in-memory check comparing all files, hidden files, filenames, and all 32 Git objects against production `secrets/*`, SQLite task answers, EC2 infrastructure IPs, PEM key filenames, and Base64/Hex encoded variants.
  - Hidden files present: only `.gitignore` and `.env.example`.
  - Symlinks/Hardlinks present: `0`.
  - Unintended literal or encoded secret/answer/IP matches: **`0`**.
  - Only expected non-secret context match: references to public course bot username `@tdsiitmbot` (also public in upstream reference kit).
  - Intentional owner Git metadata (`Mustafa Nadim <24f3002017@ds.study.iitm.ac.in>`) preserved unchanged per instruction.

---

## 4. Security Findings (Classified by Severity)

| Severity | Finding | Resolution Applied | Verification |
|---|---|---|---|
| **HIGH** | `kit/github_policy.py` used `norm.lstrip("./")`, stripping `.` from `.github/workflows/ci.yml` -> `github/workflows/ci.yml` and failing to block workflow pushes | Replaced with `while clean.startswith("./"): clean = clean[2:]`; added blocks for `+refspec`, `--all`, `--tags`, `--force-if-includes`, `-c`, `.git/` hooks, and `../` traversal | `test_github_and_routing.py` (`test_public_only_repo_creation_and_existing_repo_isolation`) |
| **MEDIUM** | `kit/protocol_classifier.py` evaluated error/rejection phrases (`"incorrect"`, `"try again"`) before checking opened-question structure (`Reply to submit to <slug>`, `/answer`) | Moved `is_opened` structural evaluation ahead of feedback/error phrases and added group `/games` entry parsing | `test_protocol_and_lifecycle.py` (`test_opened_prompt_containing_feedback_words_still_classified_as_question`) |
| **MEDIUM** | `kit/sandbox_policy.py` did not block hardlinks (`st_nlink > 1`) or unwrap IPv4-mapped IPv6 (`::ffff:127.0.0.1`), and omitted archive-bomb checks | Added `st_nlink > 1` hardlink check, `.ipv4_mapped` IPv6 unwrapping, credential-in-URL/internal-TLD blocks, `resolve_and_validate_url()`, and `check_archive_member_safety()` | `test_telegram_and_secrets.py` (`test_hardlinks_ipv4_mapped_ipv6_urlsafe_b64_and_archive_attacks_blocked`) |
| **MEDIUM** | `scripts/audit_repo_secrets.py` exempted entire lines matching `"fake"` or `"EXAMPLE"`, missing co-located secrets, Base64/Hex, and Git blobs | Removed broad line exemption (strictly exempting only `^github_pat_EXAMPLE_[A-Z0-9_]+$` per token); added Base64/URL-safe Base64/Hex decoding, hardlink detection, and `git cat-file` blob scanning | `test_github_and_routing.py` (`test_secret_scanner_catches_fake_comment_trick_with_encoded_token`) |
| **LOW** | `kit/telegram_policy.py` Base64 regex omitted URL-safe Base64 (`-`/`_`) and decoded PII scans | Updated `_decoded_variants()` to include URL-safe Base64 and scan PII patterns across decoded variants; clarified `outgoing=True` userbot owner-command rule | `test_telegram_and_secrets.py` |
| **LOW** | `scripts/bootstrap_aws_ubuntu.sh` omitted enabling `chrony`/`docker` services and weekly Docker cleanup cron matching `AWS_DEPLOYMENT.md` | Added `systemctl enable --now chrony docker` and `/etc/cron.weekly/tds-docker-prune` | `bash -n scripts/bootstrap_aws_ubuntu.sh` |

---

## 5. Documentation & AI Build-Readiness Findings

- **Missing Root AI Entrypoint**: Added comprehensive [`AGENTS.md`](AGENTS.md) specifying reading order, `kit/` vs custom-build split, 6 implementation phases, configurable model variables, security gates, completion criteria, blocker handling, and owner-approval requirements.
- **Missing Copy-Paste AI Prompt & Troubleshooting**: Added AI Quick Start prompt, Troubleshooting guide, and GitHub topic metadata to [`README.md`](README.md).
- **Model Identifier Coupling**: Separated configurable `PRIMARY_MODEL` / `SECONDARY_MODEL` env parameters from permanent architectural invariants across `AGENTS.md` and `BUILD.md`.
- **Schema & Walkthrough Gaps**: Added `question_events`, `attempts`, indexes, `is_paused()`, `set_paused()`, `claim_next_task()`, `record_outbound_message()`, and `recover_interrupted()` to `kit/lifecycle_store.py`, plus **9 complete synthetic walkthroughs** to [`ARCHITECTURE.md`](ARCHITECTURE.md).

---

## 6. Clean-Clone Reproducibility & Exact Test Accounting

Verified inside a fresh clone + isolated `.venv` (`/tmp/tds-published-clone` and `/tmp/tds-kit-clean-audit`, deleted after checks):
- `git clone https://github.com/24f3002017/tds-p2-autonomous-agent-kit.git` + `scripts/audit_repo_secrets.py`: **CLEAN**.
- `pip install --dry-run -r requirements.txt` + `telethon` / `python-dotenv` install: **PASS (`0` dependency conflicts)**.
- `py_compile kit/*.py scripts/*.py tests/*.py`: **PASS**.
- `bash -n scripts/bootstrap_aws_ubuntu.sh`: **PASS**.
- Markdown internal link check (`8` docs) & `.env.example` check (`17` keys): **`0` broken links, PASS**.
- **Public Standalone Kit Suite (`tests/`)**: **22 PASS, 0 FAIL, 1 SKIPPED** (`test_agent_exports_required_entrypoints` skips cleanly without `TDS_AGENT_MODULE`, `0.063s`).
- **Historical & Reconciled Production Benchmark (`BENCHMARK_REPORT.md`)**: **128 total checks** -> **121 PASS**, **0 FAIL**, **7 NOT APPLICABLE** (`A10`, `B4`, `D1`, `D4`, `D5`, `E8`, `F1`), **0 DEFERRED** (standalone local `E2` deferred reconciled via EC2 runtime audit; **27/27** conversation lifecycle tests PASS; **7/7** Telegram self-test/audit suites PASS; 24-hour stability wait explicitly disclosed as waived).

---

## 7. Remaining Limitations

1. **Application-Level vs Credential-Level Isolation**: A Telethon userbot session has account-wide privileges on Telegram's server, and a fine-grained GitHub `Contents` PAT cannot restrict itself away from existing repos at GitHub's API layer unless replaced with per-`repo_id` 1-hour GitHub App installation tokens.
2. **Host `docker` Group & Provider Outbound Network**: Spawning sandbox containers requires `docker` group membership on the host service user, and `agy` requires outbound HTTPS (`443`) to Google inference APIs.
3. **External Agent Runtime Scope**: By design, `tds-p2-autonomous-agent-kit` ships policy modules, store schemas, scripts, and Tier 1 tests rather than complete `agent.py`/`providers/`/`sandbox/` runtime glue.
4. **Course Sharing Compliance**: MIT licensing applies to kit documentation, utilities, scripts, and tests; users must independently respect IIT Madras TDS course policies regarding what may be shared or submitted.

---

## 8. Evidence-Based Audit Scores

| Category | Score | Explicit Deduction Basis |
|---|---|---|
| **Data Privacy** | **9.5 / 10** | `-0.5`: Client-side pre-commit/pre-push hook is not auto-installed, so future maintainers must remember to run `scripts/audit_repo_secrets.py`. |
| **Security Architecture** | **8.5 / 10** | `-1.0`: Inherent server-side privilege of Telegram userbot sessions, optional fine-grained PAT scope vs GitHub App tokens, and unrestricted provider `443` egress; `-0.5`: host `docker` group membership needed on the VM. |
| **Documentation Completeness** | **9.0 / 10** | `-1.0`: Provider CLI wrapper internals (`codex app-server` / Antigravity CLI flags) remain specifications in `BUILD.md` rather than shipped binaries/Dockerfiles because upstream CLI flags evolve. |
| **AI Agent Build Readiness** | **9.0 / 10** | `-1.0`: Downstream builder still adapts provider subprocess adapters to installed CLI versions; all schemas, state machines, security gates, and contracts are explicit. |
| **Reproducibility** | **9.0 / 10** | `-1.0`: Tier 1 tests and dependency resolution reproduce identically in any fresh clone (`22/22` + `1` skip), while Tier 2 integration tests require user-supplied credentials and an implemented `agent.py`. |
| **Technical Consistency** | **9.5 / 10** | `-0.5`: `.env.example` consolidates variables that production deployments split across three `chmod 600` files under `secrets/`. |
| **Repository Presentation** | **9.0 / 10** | `-1.0`: Concise engineering formatting without automated GitHub Actions CI workflows configured yet. |

---

## 9. Publication Readiness Verdict

**READY FOR COMMIT & PUSH UPON OWNER APPROVAL.** All security, privacy, consistency, and clean-clone reproducibility checks pass cleanly on the updated local kit without altering production systems or leaking private information.
