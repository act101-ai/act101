---
name: plan-work
description: Plans work as a resumable work graph of vertical-slice nodes with contracts, dependencies and one acceptance command each, cut from a design, validated, and approved by the operator at Gate 1. Use when the operator asks to write a plan, plan a change, break work down or turn a spec into tasks before writing code ("write a plan", "plan this", "implementation plan", "break this down"), or to create or set up a work loop, work graph or tracker ("create a work loop for this spec", "set up a tracker", "make this resumable").
---

# Plan Work

This skill answers "how do we build this design". It cuts `design.md` into
a work graph and ends with Gate 1. It does not run the graph, and it opens
no pull request.

Read `../work-graph/references/process-common.md` ("common §n") and
`../work-graph/references/graph-format.md` ("format §n") one time in the
session.

## Procedure

1. **Entry.** Small work (common §4) gets no graph: follow the Small flow.
   When the program has no `design.md`, run define-work first. When it has
   a graph already, add the new work to that graph.

2. **Read** `design.md`, `decisions.md`, the project instructions and the
   repo profile (common §7). When the project declares a workflow that the
   work adopts, record it in the header's **Workflows:** line.

3. **Cut the nodes as vertical slices.** Each node answers "what can be
   demonstrated when this node is done". Then make a merge pass: join a
   node that cannot be demonstrated alone with the node that needs it.

4. **Draw the edges.** An edge exists only for a real dependency: a node
   consumes what another node produces, or changes a file that node
   creates.

5. **Choose the capability** of each node (common §8).

6. **Write the header** (format §2) and **the contracts** (format §4) from
   the templates. Open rows beyond the 25 that `graph.md` allows go to
   `backlog.md` (`../work-graph/references/full-machinery.md`).

7. **Write the rows.** Each choice of the plan that passes the row test is
   a `proposed` row, written with `decide` (common §5).

8. **Check** these three, and correct what they find:
   - every design requirement maps to a node;
   - every cited file and symbol was opened;
   - `check` exits 0.

9. **Commit and push** the graph files on the work branch. Make sure that
   version control ignores the worktrees directory.

10. **Gate 1** (common §6). Give the operator the branch, the design path
    and the graph path, then show the rows.

11. **Hand over.** When the request includes running the graph, continue
    with execute-work now. Any session can continue
    with "resume the work in `<graph path>`".
