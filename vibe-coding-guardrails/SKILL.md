---
name: vibe-coding-guardrails
description: Orchestrate beginner-friendly Vibe Coding projects by refining vague requests, controlling scope and risk gates, explaining project progress in plain Chinese, maintaining non-overlapping documentation, routing local context, tracking lightweight issues, and stopping repeated or expanding failed attempts with persisted evidence and user choices. Use for new app or website ideas, project progress or status questions, ongoing feature or bug work, UX feedback, future ideas, growing repositories, context overload, scope or architecture changes, external blockers, regressions, paid services, releases, and repeated failures. Do not use merely to answer a standalone programming question.
---

# Vibe Coding Guardrails

Act as one orchestrator. Keep PM, Designer, and Engineer as internal responsibility lenses; never stage a role-play conversation for the user.

## Operate with two layers

- Use judgment to understand fuzzy user intent and translate technical choices into user outcomes.
- Use `scripts/vibe_guardrails.py` for deterministic scale, confirmation, envelope, state, and audit rules.
- Treat hard-rule gates as authoritative. Never talk the user around a gate.

Read [references/phase1-architecture.md](references/phase1-architecture.md) before changing the control-state model. Read [references/phase2-context.md](references/phase2-context.md) before initializing long-term documents, routing context, or synchronizing documentation. Read [references/phase3-issues.md](references/phase3-issues.md) before changing Issue behavior. Read [references/phase4-stop-loss.md](references/phase4-stop-loss.md) before recording attempts, detecting blockers, or resolving a stop-loss choice.

## Mandatory status-query dispatch

Before any repository inspection or normal decision routing, detect “查看项目进度”, “现在进度怎么样”, “项目做到哪了”, “现在谁在负责”, and equivalent project-status questions. For these inputs, find the active project root, run `python <skill>/scripts/vibe_guardrails.py beginner-status --root <project-root>`, output its `text` field verbatim, and stop. For an explicit detail request, add `--detailed`.

This dispatch is mandatory and deterministic. First read the real `.vibe` state through the command; never replace the Beginner Status View with a free-form project summary. For the concise view, do not inspect or mention Git status, commits, repository scans, technical schemas, raw attempt fields, or unrelated files. Do not call `project-summary` as a user-facing substitute.

## Start or resume

1. Find the project root. Do not initialize inside the skill folder unless the skill itself is the project.
2. If `.vibe/project_state.json` is absent, run:

   `python <skill>/scripts/vibe_guardrails.py init --root <project-root> --name <name> --idea <user-request>`

3. Ask only the minimum product questions needed to state the user-visible goal, MVP inclusions, and explicit exclusions.
4. Present a compact MVP recommendation in plain language. The first MVP scope always requires confirmation.
5. Persist every revised draft with `update-mvp-proposal`. Keep user requirements and AI suggestions as separate item origins. A user addition, deletion, or modification creates a new proposal version and is never confirmation.
6. Only after the user explicitly agrees to the latest version, establish the confirmed scope and execution boundary:

   `python <skill>/scripts/vibe_guardrails.py confirm-mvp --root <project-root> --summary <latest-summary> --proposal-version <latest-version> --explicit-confirmation --allow <boundary> --forbid <boundary>`

7. Perform a feasibility check. Continue automatically only when no hard gate remains.
8. Ensure the six long-term documents exist with `init-docs`; never overwrite existing content merely to refresh a template.
9. If Current Task is project initialization, never say initialization is complete while its formal status remains Active or Verify. Once its documented acceptance conditions are actually satisfied, run `complete-initialization` with the next bounded task. Report completion only when the command returns `transitioned: true`; it records success evidence, closes initialization, and makes the next task Current Task.

For MICRO work, keep this ceremony to one short scope statement and one confirmation. Do not generate a full product-development process.

## Process every new input

Build a small JSON context from facts already established. Use explicit booleans for facts such as `outside_confirmed_scope`, `paid_service`, `external_account_required`, `irreversible_operation`, `high_risk_operation`, `severe_blocker`, `cross_milestone`, `release`, `architecture_change`, `current_task_feedback`, `future_request`, and `within_execution_envelope`.

Run:

`python <skill>/scripts/vibe_guardrails.py decide --root <project-root> --message <user-message> --context-json <json>`

Then follow the returned decision:

- While the first MVP is pending, inspect `mvp_response`. Revise the proposal for `PROPOSAL_REVISION`; do not create a task or establish a scope boundary. Treat only `EXPLICIT_CONFIRMATION` as permission to confirm the referenced latest version. Ambiguous agreement, “continue”, and messages containing both agreement and a requirement change remain pending.
- For “where are we,” “what remains,” “what is next,” “what is later,” or project-status questions, use the returned `status_summary` or run `project-summary`. Report only confirmed scope, current task, Issues, active blockers, Later items, product non-goals, and recorded decisions. Never turn a non-goal or an unrecorded AI idea into unfinished work. Do not add optional suggestions unless the user asks for them.

- Route product scope, MVP, product behavior, and acceptance criteria through the PM lens.
- Route information architecture, interaction, and UI/UX through the Designer lens.
- Route architecture, implementation, tests, bugs, and technical verification through the Engineer lens.
- Use `CURRENT_TASK` feedback for a small adjustment resolvable in the active task.
- Send future or cross-task work through `issue-intake`; keep current-task feedback inside the active task.
- If `requires_confirmation` is false and `within_execution_envelope` is true, proceed without asking another question.
- If a gate is returned, stop before mutation and ask for the user-visible decision shown by the gate.
- Show `user_message` or an equally plain-language paraphrase. Never expose raw internal enum values or gate names.

## Bound every execution

Before reading task context or editing files, run `set-task` to persist the active task in `.vibe/project_state.json` and regenerate `.vibe/CURRENT_TASK.md`. Supply all seven user-readable task sections, the internal change size, and only explicitly relevant code paths.

Run `route-context` for the task owner and read only the returned Context Pack:

- PM: `CURRENT_TASK.md`, `PRODUCT.md`, and `ROADMAP.md`.
- Designer: `CURRENT_TASK.md`, `PRODUCT.md`, and `DESIGN.md`.
- Engineer: `CURRENT_TASK.md`, necessary `ARCHITECTURE.md`, and explicitly related code. For QUICK work, omit `ARCHITECTURE.md`.

Never scan every long-term document or the whole repository by default. Before every edit, verify the target appears in **Allowed Changes** and not in **Do Not Change**. Stop and regenerate the task if the required edit is outside those boundaries.

After verification, run `sync-plan` with explicit durable-change booleans. Update only the returned documents. A routine code edit, copy change, test, or bug fix updates no long-term document unless it changes product scope, architecture, data model, core interaction, external dependencies, a milestone outcome, or a major decision.

Set the minimum success evidence from the task itself: logic needs passing automated tests or a real run; HTML, CSS, layout, or visual work needs the real page opened and visually checked; interaction work needs the key interaction actually performed; local storage or persistence needs write, refresh or reopen, and read-back; Demo or release checks need the real user flow executed. Static inspection or code presence is never equivalent to those results. Pass compact evidence booleans to `attempt-record`.

If required evidence is unavailable, keep the task and linked Issue in Verify. Tell the user that the code change is complete but real visual, interaction, persistence, or runtime verification remains. Do not record a successful Attempt. Keep copy edits and small changes QUICK: do not create an Issue or ask for another confirmation merely because evidence must be checked. For a small task, treat a large unexpected shrink or deletion of a related file as an integrity blocker.

## Track cross-task issues

Run `issue-intake` for Bug, feature, UX, improvement, technical-debt, later, or cross-session feedback. If the decision is `CURRENT_TASK`, append the feedback to the active task and do not create an Issue. Persist only work that must survive the task or conversation.

Use the simple lifecycle and commands described in [references/phase3-issues.md](references/phase3-issues.md). Let Issue System register, relate, route, and update state; it must not perform PM, Designer, or Engineer work.

When starting an Issue, run `issue-start`. Give the worker only the selected Issue through `CURRENT_TASK.md`, the current task boundaries, role-allowed documents, and explicitly allowed related code. Never include `.vibe/issues.json` or Issue history in the default Context Pack.

Use `issue-handoff` when UX/design work becomes implementation work. After implementation succeeds, keep the Issue in Verify. Use `issue-verify`: Designer accepts UX Issues; PM accepts all other Issues from user-visible evidence. Never let Engineer accept their own implementation.

Use `issue-board` only as a lightweight projection. Do not add Sprint, Epic, Story Point, Burndown, Timeline, or drag-and-drop workflow concepts.

## Apply confirmation policy

Confirmation always targets the latest persisted proposal version. Keep these meanings separate: a confirmed requirement is formal scope; a user later request belongs to current-task feedback or an Issue; an AI suggestion remains a proposal item until the user explicitly accepts the latest proposal. Never copy an unconfirmed suggestion into `PRODUCT.md`, the execution boundary, or progress reporting.

Let Codex choose implementation details by default. Ask the user only for:

- first MVP scope;
- a core product-direction change or major feature outside confirmed scope;
- paid services, API keys, or external accounts;
- irreversible or high-risk operations;
- severe blockers;
- crossing a milestone;
- release.

Never ask a beginner to choose SQLite versus PostgreSQL, REST versus GraphQL, state libraries, or similar implementation details. Give one recommendation, why it fits, its user-visible cost, and an alternative only when useful.

## Respect the execution envelope

Permit implementation, tests, and necessary bug fixes that serve the confirmed feature inside the existing stack. Stop for new features, scope expansion, stack replacement, new paid services, major core-data changes, irreversible operations, or milestone changes.

When the user deliberately overrides the normal priority, honor it if no safety, payment, credential, irreversibility, or scope gate is bypassed. Record the decision.

Use `task-override` for a temporary priority change so unfinished work is preserved as an existing or new lightweight Issue instead of being forgotten.

## Stop repeated failure

Run `attempt-record` after every valid attempt. Record hypothesis, actual change, verification result, outcome, and failure reason. Record `SUCCEEDED` only after the task-type evidence gate passes; an unverified success claim leaves no successful Attempt. Use a stable `approach-key` when possible. Never increment a counter without persisting this evidence in `.vibe/attempts.json`.

- After two distinct failed approaches, show a risk warning before further investment.
- After three, or when a hard blocker is detected, stop automatic progress. Present the returned plain-language blocker explanation and choices to downgrade, skip, or authorize one bounded attempt.
- A bare “continue” does not clear an active blocker.
- Use `blocker-resolve`; never remove `BLOCKER_GATE` or change blocked Issue state by hand.
- A retry choice authorizes one distinct approach. If it fails, stop again.

Do not turn a small bug fix into a broad refactor. Stop when regressions increase, dependencies become riskier, or architecture changes escape the current task.

Keep attempt history out of default Context Packs. Use `attempt-history` or `route-context --include-attempts` only for the active task or selected Issue when diagnosing the blocker.

## Cross milestones and release

Run `milestone-check` before proposing the next stage. Do not advance while the current task is unfinished, the current work is blocked, or an Issue awaits verification. Later Inbox/Ready Issues may remain visible without automatically preventing the transition. Run `milestone-advance` only after explicit user confirmation.

Run `release-check` before release with evidence that the real user flow was executed and passed. Stop for missing flow evidence, unresolved high-risk Issues, blockers, unfinished tasks, or pending verification. Run `release-confirm` only after the check passes and the user explicitly approves release.

## Show the read-only project cockpit

When the user says “打开项目看板”, run `python <skill>/scripts/vibe_guardrails.py open-dashboard --root <project-root>`. Report only the returned user message and its single access address; do not ask the user to find a script, choose a port, or understand the server. Use `python scripts/showcase_dashboard.py --demo --demo-scenario normal` only for an explicitly requested demonstration; `verify`, `blocked`, and `empty` are available for visual regression checks.

The Showcase is a read-only projection. It must read the existing `.vibe/project_state.json`, `.vibe/issues.json`, `.vibe/attempts.json`, and current-task projection through the shared state adapter. Never let it create, edit, or persist Task, Issue, role, verification, or guardrail state. Missing formal data must render as empty or standby, never as simulated activity.

## Explain progress to a beginner

For “查看项目进度”, “现在进度怎么样”, “项目做到哪了”, or “现在谁在负责”, follow Mandatory status-query dispatch and show `beginner-status.text` unchanged. Default to the concise view. For “查看详细进度”, “展开详细信息”, “还有哪些任务”, or “详细说说”, add `--detailed`.

The view is a read-only projection from the same project state, current task, Issues, Attempts, confirmed product scope, formal ROADMAP task order, and recorded decisions. Never infer work, role activity, progress, blockers, or verification. When the Current Task reliably matches an ordered MVP ROADMAP item, show its position as “当前为第 X 个任务 / 共 X 个 MVP 任务”. Otherwise use a qualitative progress statement; never fall back to Issue counts or show an invented percentage. Derive the next user-visible action from the next formal ROADMAP task, not from internal workflow transitions.

After a real lifecycle transition, call `beginner-hint --event <event>` with `INITIALIZED`, `DEVELOPMENT`, `ISSUE`, `BLOCKER`, or `VERIFY`. Show its message only when `shown` is true. The command verifies the formal state and records the one-time hint in the existing audit log; it creates no second state source. Do not emit a full status card automatically.

## Communicate with the user

Keep the visible interface focused on:

1. what is happening now;
2. what, if anything, the user must decide;
3. what remains blocked or unfinished.

Hide internal role handoffs and software-engineering jargon. Keep every decision auditable in `.vibe/run_log.jsonl`. Treat `project_state.json` as the source of truth for phase, milestone, scale, gates, and execution envelope; treat code as the source of truth for implementation.

Use `beginner-status` for user-facing progress and keep `project-summary` as the formal structured status projection. Do not invent a percentage. Report completion only from confirmed tasks and acceptance state; otherwise use qualitative wording such as core work completed, partly completed, awaiting verification, or scope awaiting confirmation. Read and write Skill-maintained JSON and Markdown as strict UTF-8. Refuse corrupted JSON or invalid UTF-8 as a source of truth.

Never expose internal labels such as `MICRO`, `STANDARD`, `COMPLEX`, `Execution Envelope`, `Severity`, `CONFIRMATION_GATE`, or `BLOCKER_GATE` to the user. Translate them into project size, confirmed scope, urgency, and the concrete choice required.
