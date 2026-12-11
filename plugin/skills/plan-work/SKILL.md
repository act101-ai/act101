---
name: plan-work
description: Plans work as a resumable work graph of vertical-slice nodes with contracts, dependencies and one acceptance command each, cut from a design, validated, and approved by the operator at Gate 1. Use when the operator asks to write a plan, plan a change, break work down or turn a spec into tasks before writing code ("write a plan", "plan this", "implementation plan", "break this down"), or to create or set up a work loop, work graph or tracker ("create a work loop for this spec", "set up a tracker", "make this resumable").
---

# Plan Work

Answers "how do we build this design". Cuts `design.md` into a work graph and ends at Gate 1. Does not run the graph or open a PR.

Read `../work-graph/references/process-common.md` ("common §n") and `../work-graph/references/graph-format.md` ("format §n") once per session.

## Procedure

1. **Entry.** Small work (common §4) gets no graph: follow the Small flow. Without `design.md`, run define-work first. If a graph already exists, add the new nodes to it and record the added scope as a `proposed` row in `decisions.md`.

2. **Read** `design.md`, `decisions.md`, project instructions and repo profile (common §7). Record any adopted project workflow in the header's **Workflows:** line.

3. **Cut vertical slices.** Each node answers "what can be demonstrated when done". Then merge any node that cannot be demonstrated alone into the node that needs it.

4. **Draw edges** only for real dependencies: consuming another node's output, or changing a file it creates/changes.

5. **Assign capabilities** (common §8).

6. **Write the header** (format §2) and **contracts** (format §4) from the templates. Open rows beyond 25 go to `backlog.md` (`../work-graph/references/full-machinery.md`).

7. **Record choices.** Each plan choice passing the row test is a `proposed` row via `decide` (common §5).

8. **Verify** and fix:
   - every design requirement maps to a node;
   - every cited file and symbol was opened;
   - `work_graph.py check <graph.md>` exits 0.

9. **Commit and push** the plan by the operator's procedure (instruction files). Ensure `.gitignore` ignores the `worktrees=` directory (`start` enforces it).

10. **Gate 1** (common §6). Give the operator the branch, design path and graph path, then run guided review on the waiting rows. Wait for the operator's answers and record them with `approve` before step 11.

11. **Hand over.** Never offer to start the work or continue into execute-work. After Gate 1 closes, print this prompt for a new session:

    ```
    run the work graph in <graph path> on branch <branch>
    ```
