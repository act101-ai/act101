# Work graph format

The format of a work graph: nodes (units of work) and edges (dependencies), cited as "format §n". Templates: `graph-template.md` and `node-template.md`.

## 1. Files

Program files live in `docs/work/<program>/` unless the project sets another convention:

- `design.md`: the design.
- `decisions.md`: the decisions ledger (common §5).
- `graph.md`: header, node table and Log.
- `nodes/<id>.md`: one node contract.
- `history.md`: archived rows and Log entries.
- `backlog.md`: unfixed findings and carried items, one line each.

A node branch changes none of these files (`keep` refuses it).

A merged delivery PR closes the program: `close` carries each node that is not `DONE` or `DROPPED` (in `graph.md` or `history.md`) to `backlog.md` as an open line with its contract text, adds a closeout row to `decisions.md` when any node is carried (`approved` with `--approval`, else `proposed`), moves every open line of `backlog.md` to the product backlog, then deletes `graph.md`, `history.md`, `nodes/` and a `backlog.md` with no open line. `decisions.md` and `design.md` stay. An open backlog line is a list item neither struck through (`~~text~~`) nor checked (`[x]`).

The product backlog is `backlog` of `docs/agents/profile.md`, else a `backlog.md` beside the program; with neither, or `none`, nothing moves. Moved lines go under a heading naming the program and the date; a duplicate is skipped, a closed line reported as dropped.

With `--sweep`, `close` also closes every other finished program (`docs/*/<program>/graph.md` or siblings with `<!-- work-graph -->`), unless an open program's files name its `graph.md`, `history.md` or `nodes/`.

## 2. The header

- **Goal:** one sentence.
- **Authority:** `design.md` and any other spec files.
- **Run:** `parallel=<n>` or `off`, `worktrees=<git-ignored dir>`, `disk-per-node=<n>G` or `—`. Defaults: `parallel=3`, `disk-per-node=—`.
- **Ledger:** optional. External node ledger (§6).
- **Workflows:** optional. Adopted project workflows.
- **Findings:** optional. The findings machinery (`full-machinery.md`).
- **Global constraints:** inherited requirements with exact values.
- **Verification floor:** exact project checks (fallback when `docs/agents/profile.md` has no `floor`).

Every header rule line (**Ledger:**, **Workflows:**, **Findings:**, each Global constraints item) needs a citation: a project instruction file, a file named in **Authority:**, a double-quoted quote with `YYYY-MM-DD`, or an active ledger row id (`D<n>`, approved before `start`).

## 3. The node table

Columns: ID, Node, Depends, State, Capability, Refs (`graph-template.md`). Refs holds commits, checkout and `attempts=<n>`. A node may optionally carry a size tag `N 🥟` in Node or Refs, summed by `close`.

- IDs: uppercase letters, optional `-`, digits (`N3`, `HUD-12`); never reused.
- States: `TODO`, `IN-PROGRESS`, `DONE`, `DROPPED(evidence)`. Set only by the tool (`start`, `keep`, `drop`; common §11).
- Caps: 600 chars per row, 300 per Log entry.
- Capability: from common §8.

## 4. The node contract

Each open node has `nodes/<id>.md`. It holds no plan (the implementer plans). Write `—` for empty fields.

- **Spec:** design section.
- **Files:** paths created or changed. Two open nodes sharing a file need a dependency path.
- **Consumes:** `` `name` (ID) `` items from ancestor nodes; each producer lists `name` under Produces.
- **Produces:** names and exact signatures for downstream nodes.
- **Seams:** optional. Public interface or entry point where tests drive behaviour.
- **Acceptance:** one backticked command testing behaviour, then `→` and pass result. Never `—`; never pins text (comments, messages, line counts). Review findings never add commands.
- **Premises:** optional. Assumptions that may fail at execution, with actions per outcome (including unrunnable checks).

## 5. The ready set

A `TODO` node whose dependencies are all `DONE` is ready. The schedule takes `IN-PROGRESS` nodes, then ready nodes in table order up to `parallel`, skipping any whose Files overlap a scheduled node. Scheduled nodes run concurrently in separate checkouts.

## 6. Another node ledger

On operator request, an external ledger replaces the node table (`ledgers.md`).

## 7. A valid graph

Valid when `check` exits 0. `graph.md` holds at most 25 closed rows and 14 days of Log; `keep`, `drop` and `archive` trim excess to `history.md`. The cap on open rows is in `full-machinery.md`.
