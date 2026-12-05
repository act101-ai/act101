---
name: execute-work
description: Runs a work graph to completion, with each ready node implemented test-first in its own checkout, one whole-branch review with one fix pass, and Gate 2. Use when the operator asks to run, resume, continue or execute a plan, work loop, work graph or tracker ("run the graph", "resume the work loop", "continue the remediation loop", "execute the plan", "resume the work in docs/work/&lt;program&gt;/graph.md"), or for the quality loop ("run the quality loop", "continuous quality", "quality ratchet", "architecture ratchet", "keep auditing and refactoring").
---

# Execute Work

This skill runs an existing work graph: the nodes, the review and Gate 2.
It does not plan, and it opens no pull request.

Read `../work-graph/references/process-common.md` ("common §n") and
`../work-graph/references/graph-format.md` ("format §n") one time in the
session. When the session offers a tool named `work_begin`, `work_verdict`
or `compact`, read `../work-graph/references/session-tools.md`. For the
quality loop, read `../work-graph/references/quality-loop.md`. When the
header has a **Findings:** line or `graph.md` holds more than 25 open rows,
read `../work-graph/references/full-machinery.md`.

Execution asks the operator nothing: a choice is a row in `decisions.md` (common §5).

## 1. Resume

1. **Find the graph:** an explicit path; else
   `docs/work/<program>/graph.md` for a named program; else the `graph.md`
   under `docs/work/` with open nodes and the newest Log entry. With none,
   say that there is nothing to run.
2. Run `check` and `status`.
3. When Gate 1 is not closed, run it now (common §6).
4. Push the work branch.
5. For each `open` row that the operator has approved, do what the row
   states (§3).
6. Remove a checkout left for a `DONE` or `DROPPED` node.
7. Run each node that `ready` lists (§2). An `IN-PROGRESS` node continues
   in its checkout, from its commits.

## 2. One node

1. **Start.** Run `start <id>`. When the header sets `disk-per-node`, check
   the free disk first.
2. **Attempt.** One fresh implementer works in the checkout, from
   `brief <id> --kind implement`, with the node's capability. It checks the
   contract's Premises against the live code and takes the action the
   contract gives. It works test-first and reports the failing and the
   passing output. It changes a dependency or a lockfile only when the
   contract names it. It runs scoped checks only (common §7), and the node's
   Acceptance before it reports.
3. **Keep.** Run `keep <id>`. A merge conflict at `keep` is not an attempt:
   resolve it on the node branch and run `keep` again.

A session that cannot delegate runs the nodes itself, one at a time.

## 3. Attempts

- A node gets 3 attempts in total. The count is never reset.
- A failed `keep` is one attempt. Escalate, do not iterate: a fresh
  `judgment` subagent finds its root cause and edits no file. Its brief:
  the node's brief, the node branch, each attempt's Log and failure output.
- Log each attempt: `log "<id> attempt <n>: <what was tried>; <cause>"`.
  The next attempt continues on the same branch, from that cause.
- The third failure sets `BLOCKED`, keeps the branch and the checkout, and
  adds an `open` row; Gate 2 shows its cause. The other nodes continue.
- When a premise is gone, run `block <id> --reason "<evidence>"`.
- The controller does not change, split or start again a `BLOCKED` node.
  After the operator approves the row, it makes the change that the row
  states by hand edit (for example a new node, and the old node
  `DROPPED(replaced by <id>, D<n>)`), then runs `check`.

## 4. Found issues

A defect that stops the node's Acceptance is fixed in the node. Everything
else is one line in `backlog.md`. A node gets no new scope.

## 5. Graph completion

When no node can run and none is in progress:

1. Run the review (a `judgment` subagent), the triage and the fix pass
   (common §9).
2. Run the full floor on the final head, then record the review
   (common §7, §9).
3. Run Gate 2 (common §6).
4. Apply the Gate 2 answers to the `open` rows (§3) and run the nodes that
   become ready. Such a node gets no second review: its Acceptance covers
   it, and the floor runs again.
5. Continue with deliver-work when the request includes delivery and no
   node is `TODO`.

## 6. Branches

On the default branch, create a work branch before the first commit. Push
every commit. Merge the base into the work branch
only for a conflict.

## 7. Report

At each stop the report comes from `report` (common §10).
