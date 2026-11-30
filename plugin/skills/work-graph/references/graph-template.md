# Graph template

Copy the block to `docs/work/<program>/graph.md`. Fill each `<slot>`. Delete
an optional line that is not used. The fields are in `graph-format.md` §2.

```markdown
# <Program> Work Graph

<!-- work-graph -->

**Goal:** <one sentence>
**Authority:** design.md
**Run:** parallel=3 · worktrees=.worktrees/<program>/ · disk-per-node=—
**Ledger:** <name> — see ledger.md (<citation>)
**Workflows:** <what it governs> — <citation>

## Global constraints

- <requirement, with its exact value> — <citation>

## Verification floor

- <surface>: <check>

## Nodes

| ID | Node | Depends | State | Capability | Refs |
|----|------|---------|-------|------------|------|
| N1 | <what the node delivers> | — | TODO | implementation | — |

## Log

| Date | Event |
|------|-------|
| <YYYY-MM-DD> | Graph created from design.md. |
```
