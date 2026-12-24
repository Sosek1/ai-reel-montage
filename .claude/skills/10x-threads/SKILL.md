---
name: 10x-threads
description: How a 10x chain step runs inside a Claude project thread (cloud) instead of a terminal session. Use at the start of any thread opened for a 10x step, before invoking the step's own skill, and when closing that thread.
---

# 10x steps in project threads

One thread is one session of the `10x-chain`. The chain, its order and its models do not change;
this skill only replaces what the step skills assume about a terminal. Where the two disagree
about how to ask, hand over or finish, this file wins. Where they disagree about the work itself,
the step skill wins.

## Roles

- **Coordinator** (the project chat): opens a thread for a step after the user agrees, sets its
  model, and passes on the closing message of the previous step. It has no checkout, so it only
  knows what threads tell it.
- **Step thread**: runs exactly one step, writes its artifact, closes with the block below.
- **Repository**: the only handoff. A new thread sees neither the chat nor other threads.

## Opening a step

1. Take the step, the change-id and the repository from the opening message. If one is missing
   and the repository does not settle it, ask. Do not guess and do not do two steps.
2. `git fetch origin main` and start from its tip. Read the artifacts the step consumes. If one
   is missing on `main`, stop and say so: the previous step was not closed.
3. Compare the running model with the table in `CLAUDE.md`. If it differs, say so in the closing
   message; do not switch it yourself.
4. Invoke the step's skill with the change-id.

## Replacing terminal assumptions

| The skill says | In a thread |
|---|---|
| `AskUserQuestion`, one choice | A decision card: one question, 2-4 options, one recommended |
| `AskUserQuestion`, `multiSelect` or more than 4 options | A numbered list in a message; the user answers with numbers |
| Several questions in one call | One card at a time; end the turn and wait for each answer |
| Skill's recommended option on a question about *how* to run (e.g. subagent or this context) | Take it and say so; do not ask |
| Print to the terminal | A reply in the thread. Plain output reaches nobody |
| Copy the next command to the clipboard, `/clear` | Skip. The closing block replaces it |
| "Tell the user to open a session" | The closing block; the coordinator asks the user |
| Task / subagent | Allowed where the step skill calls for it |

A question the skill marks as the user's decision is never answered on the user's behalf, even
when they are away. The thread waits.

`/10x-shape`, `/10x-prd` and `/10x-plan` are conversations: expect many waits, and commit partial
artifacts at the skill's own checkpoints so that a lost container loses nothing.

## Implementation threads

- One thread carries all phases of one plan. Each phase uses `/10x-tdd` or `/10x-implement`, as
  the plan says, and is committed and pushed before the next begins.
- Stop at a phase's Manual rows: attach what has to be watched or clicked and wait for the
  verdict. Never tick a Manual row yourself.
- Triage of a review belongs to the review thread, not to a new one.

## What the cloud container lacks

- Git-ignored inputs. A test that needs them must be reported as **not run**, never as passed,
  and the gate that needs it stays open.
- Exa and Context7, unless their connectors are attached. Use the built-in web search and official
  documentation instead, and name the source used in the research file.

## Closing a step

1. The artifact is complete, and `change.md` has the right `status`.
2. Commit naming the step and push to `main`. If the push is refused, push the thread's branch,
   open a pull request and say that the step closes only when it is merged.
3. Send one last message in the thread, in the user's language, with exactly these facts:

   ```
   Krok <krok> dla <change-id> jest skończony.
   Wynik: <ścieżka> na main, commit <sha>.
   Otwarte: <decyzje, ręczne sprawdzenia i testy nieuruchomione, albo "nic">.
   Następny krok: <krok>, model <model>.
   ```

4. Stop. Do not start the next step and do not ask for its thread to be opened.
