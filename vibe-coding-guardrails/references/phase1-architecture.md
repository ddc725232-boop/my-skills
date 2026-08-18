# Phase 1 architecture and state contracts

## Architecture

Phase 1 is a small deterministic control kernel around Codex's semantic judgment:

```text
user input
    |
Codex extracts user-visible intent and explicit context facts
    |
DecisionEngine: classify -> scale -> risk -> authority -> envelope -> route
    |                                  |
ProjectStateStore                 hard-rule gates
    |
JSONL AuditLog
```

Use the standard-library CLI in `scripts/vibe_guardrails.py`; do not add a service, UI, database, or agent framework in Phase 1.

## Module responsibilities

- `DecisionEngine`: return one structured decision for every input.
- `ProjectStateStore`: atomically maintain project scale, phase, milestone, confirmation, envelope, and active gates.
- `AuditLog`: append the input, decision, reasons, envelope snapshot, and timestamp.
- Codex orchestrator: perform fuzzy intent extraction, explain decisions, and route work through PM, Designer, or Engineer responsibility lenses.

The roles do not own workflow state and may not override gates.

## Project state schema

`.vibe/project_state.json` uses this stable top-level contract:

```json
{
  "schema_version": 1,
  "project": {
    "name": "string",
    "scale": "MICRO | STANDARD | COMPLEX",
    "scale_signals": ["string"]
  },
  "phase": "DISCOVERY | FEASIBILITY | DEVELOPMENT | RELEASED",
  "milestone": {"name": "string", "status": "PLANNED | ACTIVE | BLOCKED | DONE"},
  "confirmation": {
    "mvp_confirmed": false,
    "confirmed_at": "RFC 3339 timestamp | null",
    "proposal_version": "integer | null",
    "scope_ref": "PRODUCT.md"
  },
  "execution_envelope": {
    "goal_ref": "PRODUCT.md",
    "allowed": ["string"],
    "forbidden": ["string"],
    "established_at": "RFC 3339 timestamp | null"
  },
  "active_gates": ["string"],
  "current_task": {
    "owner": "PM | DESIGNER | ENGINEER",
    "objective": "string",
    "relevant_context": ["string"],
    "allowed_changes": ["string"],
    "do_not_change": ["string"],
    "acceptance_criteria": ["string"],
    "expected_output": ["string"],
    "change_size": "QUICK | STANDARD | MAJOR",
    "related_code": ["relative/path"],
    "file_baseline": {"relative/path": {"bytes": 0, "lines": 0}},
    "task_id": "TASK-stable-id",
    "created_at": "RFC 3339 timestamp"
  },
  "updated_at": "RFC 3339 timestamp"
}
```

`current_task` is absent until a task is established. The store rewrites this exact minimal contract and drops unknown top-level fields. Product purpose and scope live in `PRODUCT.md`, not state. Do not persist issue history, attempts, full requirements, design documents, architecture documents, chat transcripts, or source code here. Task fields and boundaries are capped. Invalid enum values or missing required top-level keys must fail closed.

Pending MVP drafts live separately in `.vibe/mvp_proposal.json`. Each compact item keeps its origin (`USER_REQUIREMENT` or `AI_SUGGESTION`) and lifecycle (`PROPOSED` or `CONFIRMED_REQUIREMENT`). A confirmation must explicitly reference the latest proposal version. Proposal edits leave phase in Discovery and must not establish the execution boundary.

## Decision schema

Every decision contains:

```json
{
  "project_scale": "MICRO | STANDARD | COMPLEX",
  "input_type": "PROJECT_IDEA | BUG | FEATURE | UX | IMPROVEMENT | TECH_DEBT | CONTINUE",
  "change_size": "QUICK | STANDARD | MAJOR",
  "route": "ORCHESTRATOR | PM | DESIGNER | ENGINEER",
  "create_issue": true,
  "issue_disposition": "NONE | CURRENT_TASK | DEFER_TO_PHASE_3",
  "requires_confirmation": false,
  "confirmation_reasons": ["string"],
  "risk_flags": ["string"],
  "within_execution_envelope": true,
  "gate": "string | null",
  "confidence": 0.0,
  "reason": "string",
  "stop_loss": {"implementation": "PERSISTED", "failed_approaches": 0, "source": "legacy_context_adapter"},
  "verification_required": false,
  "status_query": false,
  "dashboard_query": false,
  "user_message": "plain-language string"
}
```

For status-query inputs, attach `status_summary` and `beginner_status` as read-only projections from the formal sources of truth. For dashboard queries, return `dashboard_query: true` and let the orchestrator launch the existing read-only Showcase. Do not infer backlog items or completion percentages from conversation text.

`create_issue` and `issue_disposition` are Decision Engine outputs consumed by the Phase 3 Issue System. Issue data remains outside project state in `.vibe/issues.json`.

The `failed_distinct_approaches` decision input remains a compatibility adapter for replaying old Phase 1 decisions. New execution must use Phase 4 `.vibe/attempts.json`; do not drive live stop-loss from an unverified counter.

## Audit event schema

Each `.vibe/run_log.jsonl` line is one complete JSON object:

```json
{
  "schema_version": 1,
  "timestamp": "RFC 3339 timestamp",
  "event": "PROJECT_INITIALIZED | MVP_CONFIRMED | DECISION",
  "user_input": "string",
  "context": {},
  "decision": {},
  "execution_envelope": {},
  "reasoning": {
    "change_size": "string",
    "issue": "string",
    "confirmation": "string",
    "automation": "string",
    "gate": "string"
  }
}
```

Never log secrets or API-key values. Record only that a credential is required.

## Known risks and responsibility overlaps

- Natural-language keyword inference is only a fallback. Codex must pass explicit context facts when meaning is known.
- Payment, API-key, irreversible deletion, obvious scope expansion, common stack migration, and explicit out-of-envelope facts also have deterministic keyword/context gates.
- Envelope membership cannot be proven from free text alone. Ambiguity around scope must fail closed and be phrased as a product choice.
- Scale is monotonic within Phase 1; an accidental early upgrade requires deliberate state repair. This prevents silent under-scoping.
- PM owns whether and what to build; Designer owns interaction; Engineer owns implementation. Product behavior conflicts belong to PM, technical means to Engineer, and value tradeoffs to the user.
- The JSONL log grows without compaction. Rotation and redaction policy are post-V1 concerns, but secrets must never enter it.
- Keep Issue persistence in `.vibe/issues.json`; never place Issue history in project state.
- Raw decisions contain internal labels for logging and regression tests. User-facing responses must use `user_message` or a plain-language paraphrase.
- Skill-maintained JSON and Markdown use strict UTF-8. Every JSON replacement is re-read and strictly parsed; malformed encoding, syntax, or non-standard constants fail closed.

## Minimum test strategy

Test deterministic rules without network access:

- MICRO personal homepage;
- STANDARD AI news tool;
- account plus payment upgrade to COMPLEX and confirmation;
- quick current-task visual adjustment without an issue;
- future search request marked for a later issue without interrupting work;
- bug routed to Engineer and Verify intent;
- architecture replacement gate;
- scope outside the envelope gate;
- state initialization, MVP confirmation, monotonic scale, and JSONL audit persistence.
