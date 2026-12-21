---
name: deliver-work
description: Takes finished work to one pull request and one CI round, and merges or discards only when the operator authorizes it. Use when implementation is complete and the operator asks to finish, wrap up, ship, deliver or open a PR for the work ("open a PR", "ship it", "we're done, wrap this up"), to respond to review feedback on that PR, to merge a finished branch ("merge it", "land it on main") or to discard one.
---

# Deliver Work

Takes a finished branch to one pull request and one CI round.

Read `../work-graph/references/process-common.md` ("common §n") once per session.

## Procedure

1. **Find the work.**
   - **Branch:** current branch unless named. On the default branch, create a work branch before pushing.
   - **Uncommitted changes:** commit only those belonging to the work.
   - **Base:** first that exists: open PR's base; operator/project-declared base; default branch (never the branch's own upstream). If no commits exist after base, say so and stop.
   - **Open graph nodes:** if any node is not `DONE` or `DROPPED`, name them and continue. The PR body lists them as carried to the backlog, and step 3 moves them.

2. **Review,** only when no Log has a `completion review` entry (Small work): run the review (`judgment` subagent), fix pass and full floor (common §9, §7). Without a graph, brief the reviewer with diff range, request, rules and severity scale of common §9; put backlog lines in the PR body.

3. **Close the program,** with a graph. Run `report` first (for step 8), then run
   `work_graph.py close <graph> --sweep --approval "<words>"` and commit its changes on the delivery branch.
   - It carries each node that is not `DONE` or `DROPPED` to `backlog.md`; when any are carried, it adds a closeout row to `decisions.md`.
   - It then moves every open `backlog.md` line to the product backlog and deletes `backlog.md` (format §1); report the counts.
   - A merged delivery PR leaves no `graph.md`, `history.md` or `nodes/` behind (`decisions.md` and `design.md` stay; format §1).
   - `--sweep` also closes each other program of the repository whose nodes are all `DONE` or `DROPPED`, and keeps a program that a still-open program's files name (report kept programs).
   - For `<words>`, quote exactly what the operator wrote to authorize delivery (e.g. "ship it"). Never invent them: omit `--approval` if none were given.
   - Keep the ledger summary of `close` for the PR body and step 8.

4. **Read CI config** once to know what a push triggers. Do not run a local copy of the CI matrix.

5. **Open the PR** once, as ready, after Gate 2 (common §6).
   - Merge base into the work branch only to resolve conflicts.
   - Follow project conventions for title/body; otherwise include what changed, why, checks and results, review result, open items, and a "Ledger" section with the ledger summary of `close`.
   - On rejected push, merge remote commits and push again.

6. **One CI round.** Wait per common §10.
   - On failure, inspect the failing job log; fix work-caused failures test-first, all in one push.
   - At most two fix pushes. Then stop and record an `open` row with `work_graph.py decide <decisions.md> ... --open` (or in the report without a graph).
   - Report unrelated failures with log excerpts.

7. **PR review feedback.** Read all items, verify against code, fix valid ones test-first in one push, and reply to each item where raised.

8. **Report** branch, base, PR link, checks and results, ledger summary of `close`, swept/kept programs, and CI/PR state (from step 3's `report` when a graph existed; common §10).

## After delivery

Merge, discard, force push, branch deletion and checkout removal each require explicit authorization in this session or a project instruction file.

- "Ship it" authorizes the PR, not a merge.
- Before discarding, state what will be lost and get confirmation.
- Never force without authorization.
