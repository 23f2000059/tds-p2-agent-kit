# Technical Architecture (`ARCHITECTURE.md`)

This document details the runtime dataflow, state machines, isolation boundaries, and reliability guarantees of the TDS P2 Autonomous Agent architecture.

---

## 1. End-to-End Message Ingestion Pipeline

```text
Incoming Telegram Event (BOT_ID / TASK_GROUP only)
  ├─► [1] Sender & Transport Guard (non-outgoing, sender == BOT_ID, not forwarded)
  ├─► [2] Once-Only Check (`message_decisions` PK=(chat_id, message_id))
  │       └─► Already decided -> return immediately (zero duplicate logs/inference)
  ├─► [3] Pre-Coalesce Triage (`classify_message` deterministic check)
  │       ├─► NEW_QUESTION / QUESTION_CONTINUATION -> multi-part coalescer (1.5s window)
  │       └─► Menus / Feedback / Info / Errors -> flush coalescer, dispatch immediately
  ├─► [4] Contextual AI Fallback (only on UNKNOWN_MESSAGE + classification_cache miss)
  ├─► [5] Trusted Orchestrator Gate (`authorise_action`)
  │       ├─► NO_REPLY / UPDATE_STATE_NO_REPLY -> log natural-language decision to LOGS_GROUP
  │       ├─► DISCOVER_OPEN -> parse `/games`, protect answered items, tap `Open` on unattempted
  │       └─► SOLVE_AND_SUBMIT / SOLVE_AND_RETRY -> enqueue task if question not protected
```

### Selective Pre-Coalesce Triage
Rapid multi-message tasks split across consecutive bot messages must merge cleanly, whereas a `/games` menu or `Answer recorded` acknowledgement arriving seconds after a prompt must never merge into an open prompt. Pre-triaging with `classify_message()` before buffering guarantees clean separation.

---

## 2. Sixteen-Category Classification & Silent `NO_REPLY` Policy

Every authorised bot message is mapped to one `MessageCategory`:

| Category Group | Categories | Default `ActionDecision` |
|---|---|---|
| Solvable Tasks | `NEW_QUESTION` | `SOLVE_AND_SUBMIT` (only if not protected/duplicate) |
| Task Metadata | `QUESTION_CONTINUATION`, `QUESTION_UPDATE` | `APPEND_CONTINUATION` / `UPDATE_STATE_NO_REPLY` |
| Discovery & Menus | `QUESTION_LIST`, `COMMAND_RESPONSE` | `DISCOVER_OPEN` (read-only `Open` on unattempted items only) / `NO_REPLY` |
| Submission Outcomes | `ANSWER_RECORDED`, `ANSWER_ACCEPTED`, `ANSWER_FEEDBACK` | `UPDATE_STATE_NO_REPLY` |
| Rejections | `ANSWER_REJECTED` | `SOLVE_AND_RETRY` **only** if correlated to own open submission & retries remain; otherwise `NO_REPLY` |
| Non-Actionable Notices | `QUESTION_REMINDER`, `DEADLINE_UPDATE`, `QUESTION_EXPIRED`, `QUESTION_ALREADY_ANSWERED`, `INFORMATIONAL_MESSAGE`, `ERROR_MESSAGE`, `UNKNOWN_MESSAGE` | `NO_REPLY` / `UPDATE_STATE_NO_REPLY` |

### Independent Orchestrator Authorisation
> **Critical Rule**: Receiving a message from the official bot does **not** automatically authorise solving or replying. Every message defaults to `ActionDecision.NO_REPLY`.

Even if `contextual_ai_classifier` suggests `SOLVE_AND_SUBMIT`, `authorise_action()` checks the resolved category and persistent `questions` state inside trusted Python code and overrides any disallowed recommendation to `NO_REPLY`.

### Natural-Language Private Decision Logging
Every processed event writes a concise natural-language decision explanation to `TDS P2 Agent Logs` (after verifying 1-member privacy) and records it in SQLite `message_decisions`.

---

## 3. Proactive Discovery & Persistent Question Lifecycle

Rather than waiting passively for push messages, the orchestrator polls `/games` (and `/games@bot` in the task group) at startup, reconnect, and periodic cooldown intervals:

```text
DISCOVERED ──► UNANSWERED ──► PROCESSING ──► SOLUTION_VERIFIED
                                                   │
                                                   ▼
   ACCEPTED ◄── ANSWER_RECORDED ◄── SUBMISSION_PENDING ──(crash)──► SUBMISSION_UNKNOWN
                     │                                                    │
             (explicit correlated                                  (reconciled via /games
              bot rejection)                                        before any retry)
                     ▼
               REJECTED ──► RETRY_PENDING ──► UNANSWERED (augmented with official feedback)
```

Terminal / non-solvable states (`EXPIRED`, `CLOSED`) and pre-existing manual answers (`manual_protected=1`) block re-solving and overwriting across both `LifecycleStore` and `TelegramGateway.submit_answer()`.

---

## 4. Feedback Correlation Strategy

Bot acknowledgements and rejections are correlated to the exact question in strict priority order:
1. Explicit slug/key parsed from the feedback message (`slug:...`, `test_agent:...`).
2. `reply_to_msg_id` matched against `question_sent_msgs(chat_id, message_id)` (recorded when the agent sends answers) or `questions.source_msg_id`.
3. Unique open `SUBMISSION_PENDING` / `SUBMISSION_UNKNOWN` question in that `chat_id`.

If **zero or multiple** candidates match ambiguously, `correlate_feedback()` returns `None`, leaving all questions untouched and logging an ambiguous-feedback `NO_REPLY` notice.

---

## 5. Dual-Provider Routing, Execution Sandbox & Verification

1. **Quota Gate (`core/quota.py`)**: Checks both `openai` (`gpt-6.2-sol`) and `google` (`gemini-4-hydrogen-high`) before inference; any provider at `>= 90%` 5h or weekly consumption or unreadable quota is skipped (fail closed).
2. **Reasoning & Fallback**: Attempts `gpt-6.2-sol` up to 3 times (`medium`, `high`, `high`) feeding verification failures back into subsequent prompts; falls back to `gemini-4-hydrogen-high` (`high`) if GPT fails 3 attempts or crosses quota threshold.
3. **Single Deadline**: `remaining_task_deadline()` computes `min(360.0, official_deadline) - queue_elapsed` once at task pickup so retries cannot reset the clock.
4. **Tool Loop & Isolation**:
   - Models run without Telegram/GitHub/AWS secrets (`tds-codex:1.0` container or `bwrap` / `sandbox-exec` allowlist).
   - File downloads execute inside an isolated downloader container via a Squid proxy on `tds-isolated` (`--internal`), blocking private IPs and `169.254.169.254`.
   - Python/SQL/JS runs inside an offline `--network none` sandbox container with resource limits and read-only dataset mounts.
5. **Verification**: Answers pass formatting, constraint, deterministic re-check, and secret/PII scans (`contains_secret`, `scan_text_for_violations`) before submission. Outgoing answers referencing a slug prepend `/answer <slug>` (or `/test_agent`) idempotently if not already formatted, targeting `reply_target_msg_id`.

---

## 6. Reliability, Single Instance & Graceful Shutdown

- **`InstanceLock`**: `fcntl.flock` lock file prevents duplicate agent processes against the same session.
- **Startup Recovery**: Reaps orphaned `tds-sandbox-*`, `tds-download-*`, and `tds-codex-*` containers, clears stale temporary datasets, resets interrupted `processing` tasks (never auto-retrying `submission_unknown`), and refreshes `/games` discovery.
- **Persistent Kill Switch**: `!stop` sets `agent_state.paused = '1'` in SQLite and terminates tracked child processes/containers; `paused` survives VM reboots until `!resume`.
- **Clean Signal Handling**: Shutdown logging catches `asyncio.CancelledError` cleanly so `systemd` exits `0` without spurious failure restarts.

---

## 7. Complete Synthetic Walkthroughs (9 Canonical Scenarios)

All examples below use purely synthetic placeholder identifiers and tasks:

1. **New Unanswered Question**: Bot sends `"Sample Open Task · 2 marks ... Reply to this message to submit to sample-open-task. [sot1]"`. Classifier returns `NEW_QUESTION` (`question_key="slug:sample-open-task"`, `submission_prefix="/answer sample-open-task"`). `authorise_action()` grants `SOLVE_AND_SUBMIT`, records `message_decisions`, logs decision to `LOGS_GROUP`, queues `pending` task, solves inside `tds-sandbox`, formats `/answer sample-open-task <VALUE>`, marks `submission_unknown` -> sends reply -> marks `submitted` (`ANSWER_RECORDED`).
2. **Informational Announcement**: Bot sends `"Good morning everyone!"` or announcement notice. Classifier returns `INFORMATIONAL_MESSAGE`. `authorise_action()` enforces `NO_REPLY`, stores `(chat_id, msg_id)` in `message_decisions`, logs `"I received an announcement from the bot. It does not require an answer or any further action, so I will not reply."` to `LOGS_GROUP`, and sends **0** messages to the bot.
3. **Previously Recorded Answer**: Opened prompt contains `"Attempted · Your current guess is 420"`. Classifier returns `QUESTION_ALREADY_ANSWERED`. `LifecycleStore.upsert_question()` sets `status="ANSWER_RECORDED"`, `manual_protected=1`. `authorise_action()` returns `UPDATE_STATE_NO_REPLY`, logs preservation explanation, and `enqueue_task` refuses any job.
4. **Repeated Reminder**: Bot resends `"Sample Open Task"` with a new `message_id` or `"Reminder: Please review..."`. `classify_message()` matches existing tracked `question_key` (`known_questions`) -> `QUESTION_REMINDER`. `authorise_action()` returns `NO_REPLY` and prevents duplicate solving/submission.
5. **Explicit Answer Rejection**: After an active submission on `"slug:sample-open-task"`, bot replies `"Your answer is unchanged. Expected bare integer."` matching `question_sent_msgs(chat_id, reply_to_msg_id)`. `correlate_feedback()` transitions state to `RETRY_PENDING`, `authorise_action()` returns `SOLVE_AND_RETRY`, and a revised prompt containing the feedback is queued without repeating the rejected output.
6. **Ambiguous Feedback**: Two questions (`slug:q-a`, `slug:q-b`) are simultaneously `SUBMISSION_PENDING` with no `reply_to_msg_id` or slug in `"Wrong answer. Try again."`. `correlate_feedback()` returns `None` (refuses to guess), `authorise_action()` returns `NO_REPLY`, and logs an unclear-feedback notice privately.
7. **Provider Quota Exhaustion**: `check_gpt()` returns `five_hour_used_pct=92.0` (`>= 90%`) or `None`. `RouterPolicy.is_quota_eligible()` returns `(False, ...)`, skipping `PRIMARY_MODEL` cleanly and routing immediately to `SECONDARY_MODEL` (`high` reasoning) under the shared remaining `remaining_task_deadline()` budget.
8. **Proactive `/games` Discovery**: Startup discovery sends `/games` (throttled `min_interval`), parses `parse_games_menu()`: `Completed`/`Attempted` entries are stored as `ANSWER_RECORDED`/`ACCEPTED` (`manual_protected=1`), while only `Not attempted` entries with `Open <Title>` buttons are tapped read-only.
9. **Interrupted `SUBMISSION_UNKNOWN` Recovery**: Process crashes right after `update_status(..., "submission_unknown")` during Telegram send. On restart, `recover_interrupted()` leaves `SUBMISSION_UNKNOWN` untouched (never blindly retrying!). Subsequent `/games` discovery observes `Attempted` for that question, triggering `upsert_question(..., status="ANSWER_RECORDED")` and reconciling the linked task to `submitted`.
