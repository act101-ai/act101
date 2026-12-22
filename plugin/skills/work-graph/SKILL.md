---
name: work-graph
description: The work graph format that plan-work creates and execute-work runs, and the process rules that the work skills share. Load it when you have to read, validate, hand-edit or archive a work graph (graph.md, nodes/<id>.md, decisions.md, history.md, backlog.md), map a graph to another node ledger, or run scripts/work_graph.py (check, ready, status, start, keep, drop, decide, approve, log, brief, report, archive, close).
---

# Work graph

A work graph is the resumable state of a program of work. Under `references/`:

- `process-common.md`: shared rules and commands (§11);
- `graph-format.md`, `graph-template.md`, `node-template.md`: the format;
- `ledgers.md`: external node ledgers;
- `session-tools.md`: optional harness tools (`work_begin`, `work_verdict`, `compact`).

Run `scripts/work_graph.py <command> <graph.md>`.
