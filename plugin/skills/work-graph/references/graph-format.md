# Work graph format

The format of a work graph: nodes (units of work) and edges
(dependencies). It is cited as "format §n" (`process-common.md` is
"common §n"). The templates are `graph-template.md` and `node-template.md`.

## 1. Files

The files of a program are in `docs/work/<program>/` unless the project has
a convention.

- `design.md`: the design.
- `decisions.md`: the decisions ledger (common §5).
- `graph.md`: the header, the node table and the Log.
- `nodes/<id>.md`: the contract of one node.
- `history.md`: archived rows and Log entries.
- `backlog.md`: what was found and is not fixed now, one line each.

A node branch changes none of these files.

## 2. The header

- **Goal:** one sentence.
- **Authority:** `design.md` and each other spec file.
- **Run:** `parallel=<n>` or `off`, `worktrees=<git-ignored dir>`,
  `disk-per-node=<n>G` or `—`. Defaults: `parallel=3`, `disk-per-node=—`.
- **Findings:** optional. The findings machinery (`full-machinery.md`).
- **Ledger:** optional. Another node ledger (§6).
- **Workflows:** optional. Each adopted project workflow.
- **Global constraints:** the requirements that every node inherits, with
  exact values.
- **Verification floor:** the project's exact checks.

A header rule line (**Ledger:**, **Workflows:**, each Global constraints
line) needs a citation: an instruction-file path, a file that
**Authority:** names, a quotation in double quotes with its date
(YYYY-MM-DD), or a ledger row id (`D<n>`).

## 3. The node table

The columns are ID, Node, Depends, State, Capability and Refs
(`graph-template.md`). Refs holds the commits, the checkout and
`attempts=<n>`.

- An id is one or more capital letters, an optional `-`, then one or more
  digits (`N3`, `HUD-12`). An id is never used again.
- States: `TODO`, `IN-PROGRESS`, `DONE`, `BLOCKED(reason)`,
  `DROPPED(evidence)`. The tool sets them (common §11); `DROPPED` is a hand
  edit.
- A row is at most 600 characters; a Log entry at most 300.
- Capability is from common §8.

## 4. The node contract

Each node has a contract in `nodes/<id>.md`. It holds no plan: the
implementer plans. Write `—` for a field with nothing to list.

- **Spec:** the design section.
- **Files:** what the node creates or changes. Two nodes that share a file
  have a dependency path between them.
- **Consumes:** each name the node uses from a node it depends on, with
  that node's id. That node lists the name under Produces.
- **Produces:** each name that later nodes can use, with its exact
  signature.
- **Seams:** the public interface or entry point where a test drives the
  behaviour.
- **Acceptance:** one command, in backticks, that tests behaviour, then `→`
  and the result that means pass. It is never `—`. It never pins text (doc
  comments, messages, counts of output lines). A review finding never adds
  a command to it.
- **Premises:** optional. Each premise that can fail at execution, with the
  action for each outcome. A check that the executor cannot run is an
  outcome too.

## 5. The ready set

A node is ready when its state is `TODO` and every dependency is `DONE`.
The schedule is the `IN-PROGRESS` nodes, then the ready nodes in table
order, up to `parallel`, without a node whose Files overlap a scheduled
node. Scheduled nodes run at the same time, each in its own checkout.

## 6. Another node ledger

When the operator asks for another node ledger, it
replaces the node table (`ledgers.md`).

## 7. A valid graph

A graph is valid when `check` exits 0. `graph.md` holds at most 25 closed
rows and 14 days of Log; `keep` and `archive` move the rest to
`history.md`. The cap on open rows is in `full-machinery.md`.
