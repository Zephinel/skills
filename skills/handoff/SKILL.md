---
name: handoff
description: Hand off an unfinished task to a new interactive session of the same agent. Write a persistent handoff note, detect how the current terminal or GUI app opens sessions, and start the new session with that note. Use when remaining context is too small to finish, or when the user asks to hand off, continue in a fresh session, or move the task to another pane. Also applies to Chinese requests such as "交接", "换个新 session 继续", "开新会话接着做", "新窗格继续", "上下文不够了", and "上下文快满了". Not for delegating a subtask while this session continues, compacting context in place, getting a second opinion, or messaging a running session.
---

# Handoff

Transfer the unfinished task to a new session that can continue without asking the user to repeat context. This skill often runs with little context remaining, so read only what you need and keep command output short.

If the user requested the handoff, start immediately without asking again. If you noticed low context yourself, propose the handoff and wait for approval. If the user asks for a handoff note only, stop after step 1 and share both the note and the file path.

## 1. Write the handoff note

Bring the task to a safe stopping point before writing. Finish or undo any partial edit you started, and do not start new work. Wait for or stop active subagents and background tasks tied to this session so they do not conflict with the new session or terminate early. For independent sessions that must keep running (such as workers started by `orchestrate`), record their IDs and which session owns them. Verify mutable facts (such as the current branch and uncommitted files) with compact commands like `git status --short --branch` instead of relying on memory or full diffs. Do not commit, stash, or push only for the handoff.

Write the handoff note to a new file outside the repository so it survives a reboot and remains readable by the new session. Default to `~/.local/state/handoffs/<YYYYMMDD-HHMM>-<slug>.md` (on Windows, `%LOCALAPPDATA%\handoffs\<YYYYMMDD-HHMM>-<slug>.md`), creating the directory if needed. Do not write to `/tmp`, because reboots can clear it. If sandbox rules block writing there, use another accessible persistent state directory outside the repository, or ask the user for permission to write the default path. If writing outside the repository is denied or impossible, include the full handoff note in your reply and switch to the manual fallback in step 3.

The new session sees none of the current conversation. Write the handoff note in the user's language using the template below, and omit empty sections.

```markdown
# Handoff: <task>

You are continuing an unfinished task from an earlier session. Verify the state below against the actual files, then continue from "Next steps".

## Request
Goal and completion criteria. Quote the user's key requirements and later corrections.

## Decisions and limits
Decisions made and why. What the user has approved (with scope) and what still needs approval.

## State
Working directory, branch, and uncommitted changes.
Done and verified (with how), done but not verified, and in progress.
Processes, panes, or background jobs still running, and which session owns them.

## Ruled out
Approaches that failed or were rejected, and why.

## Next steps
Ordered steps. Make the first step specific enough to start immediately.

## Waiting on the user
Open questions and which steps depend on them.

## Pointers
Key files with line numbers, useful commands, and the current session's ID or transcript path if known.
```

Keep details the new session cannot recover cheaply: intent, decisions, failed attempts, and exact errors. Point to files instead of copying their contents. Name where a secret is stored, but never include its value. Do not present guesses as facts or widen an approval.

## 2. Identify the runtime environment

Check the environment now instead of assuming it. The environment decides how a new session opens. Use evidence from the current session: startup context, available tools and skills, environment variable names, and parent processes. Never print all environment values, because they can contain secrets.

| Mode | How a new session usually opens |
| --- | --- |
| TUI in a terminal app or multiplexer | Most expose a CLI that creates a pane (also called a block, split, or window) and runs the agent CLI inside it. |
| GUI, such as a desktop app or IDE extension | The app usually exposes a tool, command, or link to create a session, thread, or task. |
| Neither, such as a headless or remote run | No visible interactive session can usually be opened here. Use the fallback in step 3. |

- The same agent can have both a TUI and a GUI. Its name alone does not identify the mode.
- Environment variables can be inherited from an outer app. Confirm the mode with a second piece of evidence, such as a status command that identifies your own pane.
- If a multiplexer runs inside a terminal app, target the innermost multiplexer that holds your pane.

Next, determine how this environment opens a session. Check in this order and stop once you have a working method: an available skill or tool for this app, the app's built-in help, then its official documentation. Do not rely on remembered commands or flags, because products share names and versions change. Keep probing bounded to a few short checks so you do not exhaust the remaining context. If no working method appears quickly, use the fallback in step 3.

## 3. Start the new session

Unless the user chose otherwise, preserve these settings from the current session:

- **Agent and mode:** the same agent in the same app, as an interactive session the user can see and control. Do not use a one-shot or print mode.
- **Working directory:** the exact same path, including any active worktree.
- **Account, model, reasoning effort, and permission mode:** pass every value you can confirm. Use defaults only when they do not grant broader permissions than the current session, and report any setting you could not preserve.

Open the new session next to the current pane or session, and leave the current session open.

Pass the full handoff note as the first prompt. In a terminal, check the agent's help for how it accepts an initial prompt. Then start the agent with the prompt read from the handoff file, for example `sh -c 'exec AGENT [OPTIONS] "$(cat "$1")"' sh "HANDOFF_FILE"`. Never type a multi-line prompt directly into a terminal, because a line break can submit it early. If the launch method has length or formatting limits, pass a single-line prompt telling the new session to read the handoff file in full and continue.

Inspect the new session when the environment supports reading its state or output. Confirm that it received the handoff note and started working. A created pane or window is not proof: the agent can wait at a sign-in, trust, or permission screen. Leave those prompts to the user. If the environment cannot inspect the new session's state, report it as launched but unverified and do not launch a second copy. If a launch command fails or times out, verify whether a session was already created before retrying so two sessions do not work on the same task.

**Fallback:** If no working launch method exists, the launch fails, or no handoff file could be written, give the user exact steps to start the new session manually. Include the handoff file path (or the inline handoff note) and state clearly that the handoff has not started.

## 4. Stop here

After the new session launches, it owns the task. Do not continue the task or edit task files in the current session, because two sessions can overwrite each other's changes.

Report to the user:

- where the new session is and its status (running, waiting on a prompt, launched but unverified, or not started)
- the handoff file path (if saved)
- any settings you could not preserve
- any open questions or approvals waiting on the user
