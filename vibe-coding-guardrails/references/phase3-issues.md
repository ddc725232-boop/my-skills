# Phase 3 lightweight Issue System

## Source of truth

Store all Issue data in `.vibe/issues.json`. Never copy Issue arrays into `project_state.json`, long-term documents, or default Context Packs.

Each Issue contains `id`, `title`, `type`, `severity`, `priority`, `size`, `status`, `source`, `owner`, `description`, `acceptance_criteria`, `occurrence`, `related`, `created_at`, and `updated_at`. Do not add Sprint, Epic, Story Point, Burndown, Timeline, comments, attachments, or full change history in Phase 3.

## Intake

- Append small feedback solvable inside the active task to `current_task.relevant_context`; regenerate `CURRENT_TASK.md`; create no Issue.
- Create an Issue only for later work, cross-task work, continuing tracking, or cross-session persistence.
- Route FEATURE and product-scope judgment to PM, UX to Designer, and BUG or TECH_DEBT to Engineer. Route general IMPROVEMENT to Engineer unless explicit product-scope context says PM.

## Lifecycle

Use only `Inbox`, `Ready`, `In Progress`, `Verify`, `Blocked`, `Done`, and `Archived`. Enforce allowed transitions in code. `issue-close` moves to Done, `issue-archive` moves to Archived, and `issue-reopen` returns Done to Ready or Archived to Inbox.

If a high-confidence duplicate reappears after Done, increment occurrence and return it to Ready.

## Deduplication

Compare only active Issues of the same type using normalized title plus description:

- score >= 0.86: merge into the existing Issue and increment occurrence;
- 0.58 <= score < 0.86: create independently and add symmetric Related links;
- score < 0.58: create independently with no link.

These fixed lexical thresholds are intentionally conservative. They do not prove semantic identity. Never merge across Issue types or against Archived Issues.

## Execution context

Start work with `issue-start`. It changes the Issue to In Progress, creates a bounded current task, and returns the normal role-local Context Pack. The selected Issue is represented only in `CURRENT_TASK.md`; do not load `issues.json` or other Issues.

Use `issue-handoff` for real responsibility changes without creating a second Issue. A UX Issue flows Designer proposal -> Engineer implementation -> Designer verification. Other implemented Issues move to Verify and receive PM acceptance based on user-visible behavior. Engineer may provide technical verification evidence but may not accept their own implementation.

## Board projection

Map status without storing a second state:

- Blocked -> Blocked
- Doing -> In Progress
- Waiting/Ready -> Ready and Verify
- Later -> Inbox
- Done -> Done

Return current phase, exact status counts, columns, and Archived count. Keep Archived out of visible columns.
