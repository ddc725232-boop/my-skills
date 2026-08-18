# Phase 2 context and documentation contract

## Sources of truth

Maintain each fact in exactly one authoritative place:

| Concern | Source of truth | Never duplicate in |
| --- | --- | --- |
| Project phase, milestone status, active gates, current task | `.vibe/project_state.json` | Long-term Markdown files |
| Current task readable projection | `.vibe/CURRENT_TASK.md`, regenerated from state | Long-term Markdown files |
| Product goal, scope, exclusions, durable behavior | `PRODUCT.md` | State, roadmap, design, architecture |
| Actual technical implementation | Code and migrations | Markdown snapshots of implementation |
| Durable architecture and data constraints | `ARCHITECTURE.md` | Project, product, current task |
| Lasting product or technical decisions | `DECISIONS.md` | Status or task logs |

`PROJECT.md` records purpose, users, and delivery constraints. `ROADMAP.md` records planned outcomes, not live milestone status. `DESIGN.md` records durable interactions and UX constraints.

## Long-term document rules

- Create `PROJECT.md`, `PRODUCT.md`, `ROADMAP.md`, `DESIGN.md`, `ARCHITECTURE.md`, and `DECISIONS.md` only when absent.
- Keep headings stable so agents can target the relevant section.
- Store summaries and constraints, not transcripts, issue history, generated code, or current status.
- Append a decision only when it has lasting consequences; include date, decision, reason, and consequences.
- Do not rewrite every document after a task.

## Current task contract

Persist the compact authoritative fields under `current_task` in state and render `.vibe/CURRENT_TASK.md` from them before execution. Require:

- Owner
- Objective
- Relevant Context
- Allowed Changes
- Do Not Change
- Acceptance Criteria
- Expected Output

Also persist internal `change_size`, explicit `related_code`, stable `task_id`, optional `issue_id`, status, and `created_at`. Do not store code contents or long specifications in state.

For small tasks, persist only byte and line-count baselines for explicitly related files. Use them to catch unexpectedly deleted or drastically shortened files; never store file content in state.

An initialization task may close only after deterministic checks confirm the six long-term documents, confirmed product scope, established execution boundary, and ordered roadmap tasks. `complete-initialization` records verified success, logs `INITIALIZATION_COMPLETED`, and replaces the completed initialization task with the next bounded Current Task. Never announce initialization completion while the formal task is still Active or Verify.

## Context Router rules

- Match the requested role to the current task owner; reject mismatches.
- Always include `CURRENT_TASK.md`.
- Include only the role document allowlist.
- Include Engineer code only when explicitly listed and matched by an Allowed Changes path or glob.
- Reject paths outside the project, missing files, and files larger than 64 KiB.
- Do not discover related code by walking the repository. The orchestrator may use a narrow filename/text search to identify candidates before finalizing the task, but may not load the entire repository into context.

## Completion synchronization

Use these exact triggers:

- `scope` -> `PRODUCT.md`
- `architecture` or `data_model` -> `ARCHITECTURE.md`, `DECISIONS.md`
- `core_interaction` -> `DESIGN.md`, `DECISIONS.md`
- `dependency` -> `ARCHITECTURE.md`, `DECISIONS.md`
- `milestone` -> `ROADMAP.md`
- `major_decision` -> `DECISIONS.md`

No trigger means no long-term documentation change.

## Visual acceptance

HTML, CSS, layout, and visual changes cannot pass from static checks alone. Open the page when browser capability exists. Designer-owned and UX work requires recorded Designer visual acceptance before Done; otherwise keep it in Verify. A missing browser or missing visual evidence is incomplete verification, not success.

## Evidence-driven completion

- Logic: passing automated tests or a real run.
- Visual: browser opened plus visual inspection.
- Interaction: key interaction actually operated and passed.
- Persistence: write, refresh or reopen, then read-back.
- Demo or release: real user flow executed and passed.
- Small copy-only edits: a direct source/result check is sufficient and remains QUICK.

Reject a claimed success before writing the Attempt when its evidence is missing. Keep the task in Verify and explain the missing real check in user language.

## Status projection

Build status answers only from `PRODUCT.md` confirmed scope and non-goals, `ROADMAP.md` ordered MVP outcomes, `project_state.json` current task, `.vibe/issues.json`, active blockers in `.vibe/attempts.json`, and recorded entries in `DECISIONS.md`. Use ROADMAP only for the total and order, and current task state for the current position. Keep non-goals separate from unfinished work. Exclude proposal-only AI suggestions and never synthesize a percentage.

Default user-facing progress to the concise Beginner Status View. Expand scope, modification boundaries, issue groups, acceptance requirements, missing checks, and the latest relevant attempt only after an explicit detail request. Translate internal role and state labels into plain Chinese. Record one-time feature-discovery hints as `BEGINNER_HINT_SHOWN` events in the existing audit log rather than adding a second project-state field.

If the current task reliably matches a numbered ROADMAP item, report “当前为第 X 个任务 / 共 X 个 MVP 任务” and name the next numbered outcome as the next project action. If matching is unreliable, use a qualitative statement. Never substitute current Task or Issue counts for overall MVP progress, and never describe an internal verification transition as though the entire project were entering final testing.

Treat the status-view dispatch as an output contract: invoke `beginner-status`, return its `text` verbatim, and stop. Do not perform Git inspection, repository scans, or a free-form summary for a concise status query.
