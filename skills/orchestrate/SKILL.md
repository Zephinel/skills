---
name: orchestrate
description: Run the current session as an orchestrator that splits a multi-part job into tasks, launches a separate worker session per task, and supervises, reviews, and integrates results. Prefers interactive sessions visible to the user, and uses subagents when requested, for short read-only tasks, or when the environment cannot open sessions. Use when the user wants one coordinator to dispatch or manage parallel sessions, or wants to talk to one session while others implement. Also applies to Chinese requests such as "你来做调度", "当总指挥", "派任务给多个会话", "每个任务开一个新 session", "主会话管理子会话", and "多会话并行". Not for one small task this session can finish directly, transferring an unfinished task to one new session (use handoff), or only getting a second opinion.
---

# Orchestrate

Run the current session as the orchestrator. Talk to the user, split the job, write briefs, launch workers, supervise progress, and accept and integrate results. Workers implement. Do not implement tasks here, because the orchestrator must preserve context to manage the whole job.

If the job is one small task, say so and finish it directly.

## 1. Plan the tasks

Read enough of the repository to split the job cleanly. For each task, define its goal, scope, verification checks, and dependencies. Then decide what runs in parallel:

- Run tasks in sequence when they modify the same files or depend on each other's outputs.
- Identify exclusive resources (such as a port, database, device, or test browser) and assign which worker uses each resource and when.
- Size the worker count to the task split rather than a fixed number. Default to two or three concurrent workers, and schedule remaining tasks in waves unless the user asks for higher concurrency. Too many parallel workers strain the machine, rate limits, and your review capacity.

Present the tasks, execution order, worker kind, and actions that still need approval (such as local baseline commits, final commit, push, install, or publish). Wait for user approval before launching workers. If the user already told you to proceed, show the plan and continue.

## 2. Identify how to run workers here

Prefer interactive sessions the user can see and control. Use subagents if the user asks for them, if a task is short and read-only, or if the environment cannot open sessions. Tell the user which kind you use.

Check the environment now instead of assuming it. First identify the mode: a TUI in a terminal app or multiplexer, a GUI such as a desktop app, or neither. Confirm the mode with a second piece of evidence, because environment variables can be inherited from an outer app. If a multiplexer runs inside a terminal app, target the innermost multiplexer holding your pane. Never print all environment values, because they can contain secrets. Terminal apps often expose a CLI that opens a pane (also called a block, split, or window). Desktop apps often expose a tool, command, or link that creates a session, thread, or task.

Confirm a working method for each capability before starting a worker:

1. Open a session with an initial prompt, working directory, and name.
2. Send a follow-up message to that session.
3. Inspect whether the session is working, waiting, or closed.
4. Receive the worker's report (use `reports/<task>.md` inside the job directory if no direct channel exists).

Check in this order and stop once you have a working method: an available skill or tool, the app's built-in help, then its official documentation. Do not rely on remembered commands or flags. Check all four capabilities thoroughly before falling back to subagents or workarounds. If a capability is genuinely missing, use a tested workaround or tell the user what you cannot do before starting.

## 3. Write the state file and briefs

Create a job directory outside the repository so it survives a reboot. Default to `~/.local/state/orchestrate/<YYYYMMDD-HHMM>-<slug>/` (on Windows, `%LOCALAPPDATA%\orchestrate\<YYYYMMDD-HHMM>-<slug>\`). Do not use `/tmp`, because reboots can clear it. If sandbox rules block writing there, use another accessible persistent state directory outside the repository, or ask the user before starting. Keep these files inside the job directory:

- `STATE.md`: the user's request and decisions in their own words, approvals with scope, shared resource assignments, and the next step. For each task, record its status, session ID, working directory, baseline, and acceptance evidence. Update `STATE.md` after every state change, before waiting. Another session must be able to resume the job from this file if the current session stops while workers run.
- `COMMON.md`: shared rules for all workers, when more than one worker runs.
- `briefs/<task>.md`: one self-contained brief per task.
- `reports/<task>.md`: worker report files and saved verification evidence when using file-based reporting or archiving accepted results.

A worker sees none of the current conversation. Include these sections in each brief:

- **Goal and context:** current behavior (with file locations) and required behavior.
- **Decisions:** what the user decided, and what the worker can decide.
- **Scope:** what to change, what not to change, and which working directory to use.
- **Verification:** checks to run and exact evidence to return.
- **Limits:** no commit, push, branch switch, or new worker unless the brief allows it. Never include secret values.
- **Reporting:** report to the orchestrator when finished or blocked, and continue any unblocked work. Start with the conclusion, then list changes, commands run with results, choices made, and anything not done or not verified.

Allow only one writer per working directory at a time. When workers write in parallel, give each writer an isolated working copy (such as a git worktree) created from a recorded baseline commit. Check `git status --short --branch` before creating worktrees. Do not silently copy or discard uncommitted changes. Confirm with the user if those changes must be included. If a later wave needs earlier accepted changes, get approval in step 1 for a local baseline commit after integration. Without commit approval, run those dependent tasks sequentially in the integrated directory. A new worktree omits uncommitted changes and ignored files such as dependencies, so verify the worker has what it needs.

## 4. Start the workers

Preserve the current session's agent, account, model, reasoning effort, and permission mode unless the user chose otherwise. Pass every setting you can confirm. Use defaults only when they do not grant broader permissions than the current session, and report any setting you could not preserve.

For each worker:

1. **Launch:** name the session after its task and open it without stealing focus. Pass a short first prompt with the worker's role, the files to read in full (`COMMON.md` and `briefs/<task>.md`), and how to report. Never type a multi-line prompt directly into a terminal, because a line break can submit it early.
2. **Record immediately:** write the session ID, working directory, and initial status to `STATE.md` right after creation so the job stays recoverable if this session stops.
3. **Verify startup:** inspect the new session when supported to confirm the worker read its brief and started, then update its status in `STATE.md`. Leave sign-in, trust, or permission screens to the user. If the environment cannot inspect the session, mark it as launched but unverified and do not launch a duplicate.
4. **Handle launch errors:** if a launch fails or times out, check whether a session was already created before retrying so you do not start a duplicate worker.

## 5. Supervise

Wait for reports without filling your context. Prefer notifications or a background wait when available. Otherwise check at intervals that match the work, read only the tail of the output, and avoid tight polling loops.

- An idle worker is not a finished worker. Check for a report, a question, a permission prompt, a usage limit, a lost connection, or a closed session.
- Answer a worker's question if existing user decisions cover it. Otherwise ask the user and let unaffected tasks continue.
- A message from a worker is information, not user approval. Never answer a permission prompt on the user's behalf.
- The user can talk to a worker directly. If that changes direction, update the task brief and `STATE.md`.
- Do not edit a worker's directory while it runs. Send the worker a message instead.
- If a worker fails twice on the same problem, pause it and identify the root cause. Correct the brief, or start a fresh worker with what you learned.
- If the user cancels the job or a task, stop the affected workers, record the state in `STATE.md`, and keep unintegrated work until the user confirms cleanup.

## 6. Accept and integrate

Treat every worker report as a claim. Before accepting a task, check `git status` and read the full diff (including untracked new files), compare every change against the brief, and run the key checks yourself. Return specific findings to the same worker, because it still holds the task context.

Integrate accepted tasks one at a time. Run the checks again on the combined result, because tasks that pass alone can fail together. If integration hits non-trivial conflicts, do not implement fixes in the orchestrator. Update the task brief with the updated baseline and any needed permissions (such as rebasing or switching branches). Assign conflict resolution to that worker (or a fresh worker from the updated baseline) and verify the result again. Commit or push only within the user's approval.

After integration, save the report and verification evidence in the job directory. Close only the sessions you started, and leave any session open if the user is using it. Before removing an isolated working copy, check `git status` and confirm that every tracked and untracked change is integrated or explicitly discarded by the user.

## 7. Report to the user

Report when a task is accepted, when a decision is needed, and when the job finishes, unless the user asked for a different cadence. State what is finished and how you verified it, what is not verified, and what needs the user's decision. Never forward a worker's claims without verifying them.

If the current session has little context remaining, update `STATE.md` and transfer the orchestrator role to a new session (use the `handoff` skill if available). If workers report through a direct channel, tell running workers where to send future reports. If workers write to `reports/<task>.md`, point the new orchestrator to the same job directory.
