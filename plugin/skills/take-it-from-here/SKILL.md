---
name: take-it-from-here
description: Finishes work that the operator started, from whatever stage it has reached to the final pull request, by running define-work, plan-work, execute-work and deliver-work in sequence in one session with the agent making the decisions. Use when the operator presents partial work (a roadmap, notes, a partial design, a partial or half-run work graph, an undelivered branch) and asks the agent to finish it ("take it from here", "finish this", "carry this through", "take this roadmap to a PR"). Not for a new request with no prior artifact (use define-work).
---

# Take It From Here

Finishes work the operator started. Finds the stage the work has reached, then runs the rest of the line (common §4) in this session, to one final PR. Each stage skill governs its stage; this skill adds only the entry and the overrides below.

Read `../work-graph/references/process-common.md` ("common §n") once per session.

Ask the operator nothing before Gate 2: you make each decision and record it.

## 1. Intent

Read what the operator presented and every file it names. State in one paragraph what the operator has when the work is done. Every later decision serves that paragraph.

## 2. Provenance

Sort each statement in the presented material by its source (common §1).

- **Settled:** the operator's words, a project instruction file, an `approved` row. Never decide these again.
- **Unsettled:** agent-written text, `proposed` rows, everything else. Check each against the live code. Keep what holds. Decide what does not (§4).

For what was done, trust `check`, `status`, `report`, the commits and the PR state over any prose claim. The result is what the material can support: the stage to enter (§3).

## 3. Entry

A roadmap that holds several designs is several programs: order them by dependency and run the line for each.

Enter each program at the first row whose output is missing or fails its check:

| Stage | Output | Check |
|---|---|---|
| define-work | `design.md`, `decisions.md` | the design covers the intent; `check <decisions.md>` passes |
| plan-work | `graph.md`, `nodes/` | `check <graph.md>` passes; every design requirement maps to a node |
| execute-work | every node `DONE` or `DROPPED`, a `completion review` Log entry | `status` |
| deliver-work | the PR, CI green | `report` |

A stage that is partly done is finished, not restarted. Small work (common §4) follows the Small flow from where it stands.

## 4. Overrides

- **No interview** (define-work step 3). Each guess that passes the row test (common §5) is a row: `decide ... --by author` with your choice, its evidence and the option you rejected.
- **No hand-over prompt and no gate at the design** (define-work step 7, plan-work step 11). Continue into the next stage.
- **No stop at Gate 1** (plan-work step 10, execute-work §1). This replaces "A request to run a graph never approves unseen rows" (common §6). When a row is `proposed`, run `approve all --words "<words>"`: quote exactly the operator's words that started this skill. Those words delegate the decisions; they are not the operator's review. An `open` row stays `open`: those words approve no merge and no irreversible action outside the work branch.
- **Gate 2 is the one stop.** Show every row those words approved, every `proposed` row and the `backlog.md` lines. Offer two answers: accept every decision, or review them by id (guided review, common §6). Record the answer in the operator's words:
  - a `proposed` row: `approve`;
  - a row approved already: `log "Gate 2: <ids> accepted: <words>"`;
  - a rejected row: `decide ... --replaces D<n> --by operator --words "<words>"`, then fix it before the final PR.

  Small work has no ledger: show the author calls that go in the PR body and offer the same two answers.

## 5. Delivery

- **One program:** its PR is the final PR.
- **Several programs:** stack them.
  1. Cut a stack base branch at the default branch head. The first program's work branch starts from it, and its PR targets it.
  2. Finish each program through its CI round (deliver-work step 6) before the next one starts. This skill declares each PR's base. A stacked PR opens before Gate 2: this replaces "after Gate 2" (deliver-work step 5), and the Gate 2 of execute-work §5 waits for step 5 below.
  3. The next program's work branch starts from the head of the branch before it, and its PR targets that branch.
  4. Merge each later commit on a lower branch up through every branch above it.
  5. After the last program, run one Gate 2 for all programs.
  6. Open one final PR from the top of the stack to the default branch, and run its CI round. Its body links each stacked PR, carries each Ledger section, and says that the stacked PRs close when it merges.

Never merge a PR. The operator approves and merges the final PR.

## 6. Stops

Stop only at Gate 2, at the final PR, or when no work can continue without access or an operator action recorded as an `open` row.
