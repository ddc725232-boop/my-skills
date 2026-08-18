# Phase 4 attempt tracking and stop-loss

## Source of truth

Persist attempts and blockers only in `.vibe/attempts.json`. Never store attempt history in project state, Issues, long-term documents, or default Context Packs.

Each valid attempt records its target, cycle, approach identity, whether it is distinct, hypothesis, actual change, verification profile, compact structured evidence, outcome, failure reason, risk flags, and timestamp. Require all evidence fields; a failed attempt without a failure reason is invalid. Refuse to persist `SUCCEEDED` before the task-type evidence gate passes.

## Distinct approaches

Normalize `approach-key` when supplied, otherwise hypothesis plus change. Rephrased approaches with similarity >= 0.84 share one approach identity. Persist every attempt for audit, but count unique failed approach identities only once per recovery cycle.

## Stop-loss rules

- 0–1 distinct failures: continue inside existing boundaries.
- 2 distinct failures: return Risk Warning.
- 3 distinct failures: create an active Blocker.
- One user-authorized retry creates a new cycle and permits exactly one distinct approach; if that approach fails, block again.

Create a Blocker immediately for an external platform/API limit, high-risk dependency, small Bug requiring broad refactor, growing scope, new regressions, changed files outside task boundaries, or explicit execution-boundary breach.

Text rules are deterministic fallbacks; explicit context facts and changed-file lists remain preferred evidence.

## Blocker state

When blocked:

- mark current task Blocked;
- mark linked Issue Blocked;
- mark milestone status BLOCKED only when the blocker prevents the milestone outcome; otherwise block only the current task and linked Issue;
- persist `BLOCKER_GATE`;
- reject new attempt records until the Blocker is resolved.

A bare “continue” never resolves a Blocker.

## User choices

Present only plain-language fields: current blocker, attempts tried, why further work is costly, recommendation, and:

- A / DOWNGRADE: replace the objective with a smaller explicit objective; resume task and linked Issue.
- B / SKIP: mark task Skipped and return linked Issue to Inbox for later work.
- C / RETRY: resume and authorize one bounded distinct approach.

When a verified attempt succeeds, mark task Done and linked Issue Verify. If required evidence is missing, record no successful Attempt and keep task and linked Issue in Verify. Do not automatically mark an Issue Done without verification acceptance.

## Local history

`attempt-history` filters by current task or explicit selected Issue. `route-context` excludes attempts by default and includes filtered history only with `--include-attempts`. Never load the entire attempts file into an Agent Context.
