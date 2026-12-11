---
name: execute-work
description: Runs a work graph to completion, with each ready node implemented test-first in its own checkout, one whole-branch review with one fix pass, and Gate 2. Use when the operator asks to run, resume, continue or execute a plan, work loop, work graph or tracker ("run the graph", "resume the work loop", "continue the remediation loop", "execute the plan", "resume the work in docs/work/<program>/graph.md"), or for the quality loop ("run the quality loop", "continuous quality", "quality ratchet", "architecture ratchet", "keep auditing and refactoring").
---

# Execute Work

Runs an existing work graph: nodes, review and Gate 2. Does not plan or open a PR.

Read `../work-graph/references/process-common.md` ("common §n") and `../work-graph/references/graph-format.md` ("format §n") once per session. If the session offers `work_begin`, `work_verdict` or `compact`, read `../work-graph/references/session-tools.md`. For the quality loop, read `../work-graph/references/quality-loop.md`. If the header has a **Findings:** line or `graph.md` holds more than 25 open rows, read `../work-graph/references/full-machinery.md`.

Execution asks the operator nothing: choices go in `decisions.md` (common §5).

## 1. Resume

1. **Find the graph:** explicit path; else `docs/work/<program>/graph.md`; else the `graph.md` under `docs/work/` with open nodes and newest Log entry. If none, report nothing to run.
2. Run `check` and `status`.
3. If Gate 1 is not closed, run it now (common §6).
4. Push the work branch.
5. Act on any operator-approved `open` rows (merges or irreversible external actions).
6. Remove any stale checkout for a `DONE` or `DROPPED` node.
7. Run each node listed by `ready` (§2). An `IN-PROGRESS` node continues in its checkout from its commits (if the checkout is missing, re-attach it with `start <id> --resume`).

## 2. One node

1. **Start.** Run `start <id>`. Check free disk first if `disk-per-node` is set.
2. **Attempt.** One fresh implementer works in the checkout from `brief <id> --kind implement` at the node's capability: checks Premises against live code, works test-first (keeping failing and passing output), touches dependencies/lockfiles only if contracted, runs scoped checks (common §7) and Acceptance before reporting.
3. **Keep.** Run `keep <id>`. Merge conflicts at `keep` count no attempt: resolve on the node branch and re-run `keep`.

Without delegation, run nodes yourself one at a time.

## 3. Failures

Never split, replace, defer, drop or plan a node again; failures escalate to triage.

- A failed `keep` logs the attempt and keeps the node `IN-PROGRESS`. A gone premise is a failure too: send the premise evidence as the failure (using the next attempt number from Refs).
- Send a fresh triage subagent (`judgment`) `brief <id> --kind triage` plus: (1) failure output, (2) node contract and Acceptance, (3) prior attempt Log entries. It edits no file.
- It inspects the failure as a mechanical, implementation, judgment and a design problem, returning `root cause:` and `proposed solution:`.
- Log it: `log "<id> attempt <n>: <solution tried>; <cause>"`. Implement the proposed solution on the same node branch. Repeat until Acceptance passes, with no limit on attempts.
- If the solution needs a choice or changes the node's contract/Acceptance: update `nodes/<id>.md` on the work branch, run `check`, commit/push, merge the work branch into the node branch so the checkout sees the change, record a `proposed` row with `decide` (common §6), and continue.
- If the root cause requires an operator action outside the work branch, record an `open` row (`common §5`) and continue independent nodes.

## 4. Found issues

Fix defects stopping the node's Acceptance in the node; record everything else as one line in `backlog.md`. Add no scope.

## 5. Graph completion

When no node can run and none is in progress:

1. Run the review (`judgment` subagent), triage and fix pass (common §9).
2. Run the full floor on the final head, then record the review (common §7, §9).
3. Run Gate 2 (common §6).
4. Apply Gate 2 answers: fix any rejected `proposed` row in code, act on approved `open` rows, run newly `ready` nodes (no second review; Acceptance covers them), and re-run the floor if the head changed.
5. Continue with deliver-work when delivery was requested and no node is `TODO`.

## 6. Branches

On the default branch, create a work branch before committing. Push every commit.

## 7. Report

Every stop report comes from `report` (common §10).
