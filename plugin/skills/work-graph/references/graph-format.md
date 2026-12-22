# Work graph format

Work graphs have nodes (work units) and edges (dependencies), cited as "format §n". Templates: `graph-template.md`, `node-template.md`.

## 1. Files

Program files live in `docs/work/<program>/` unless the project sets another convention:

- `design.md`: the design.
- `decisions.md`: the decisions ledger (common §5).
- `graph.md`: header, node table and Log.
- `nodes/<id>.md`: one node contract.
- `history.md`: archived rows and Log entries.
- `backlog.md`: unfixed findings and carried items, one line each.

Node branches change none of these files (`keep` refuses it).

A merged delivery PR closes the program: `close` carries each node not `DONE` or `DROPPED` (in `graph.md` or `history.md`) to `backlog.md` as an open line with its contract text, adds a closeout row to `decisions.md` when carrying nodes (`approved` with `--approval`, else `proposed`), moves open `backlog.md` lines to the product backlog, then deletes `graph.md`, `history.md`, `nodes/` and `backlog.md` if it has no open line. `decisions.md` and `design.md` stay. An open backlog line is a list item neither struck through (`~~text~~`) nor checked (`[x]`).

The product backlog is `backlog` in `docs/agents/profile.md`, else `backlog.md` beside the program; with neither, or `none`, nothing moves. Place moved lines under a program and date heading; skip duplicates, report closed lines as dropped.

With `--sweep`, `close` also closes other finished programs (`docs/*/<program>/graph.md` or siblings with `<!-- work-graph -->`), unless open program files name their `graph.md`, `history.md` or `nodes/`.

## 2. The header

- **Goal:** one sentence.
- **Authority:** `design.md` and any other spec files.
- **Run:** `parallel=<n>` or `off`, `worktrees=<git-ignored dir>`, `disk-per-node=<n>G` or `—`. Defaults: `parallel=3`, `disk-per-node=—`.
- **Ledger:** optional external node ledger (§6).
- **Workflows:** optional adopted project workflows.
- **Global constraints:** inherited requirements with exact values.
- **Verification floor:** exact project checks (fallback if `docs/agents/profile.md` lacks `floor`).

Each header rule (**Ledger:**, **Workflows:**, each Global constraints item) needs a citation: a project instruction file, an **Authority:** file, a double-quoted quote with `YYYY-MM-DD`, or an active ledger row id (`D<n>`, approved before `start`).

## 3. The node table

Columns: ID, Node, Depends, State, Capability, Refs (`graph-template.md`). Refs holds commits, checkout and `attempts=<n>`. Nodes may carry a neutral `size=N` tag in Node or Refs, summed by `close`. Existing `N 🥟` tags remain readable. The total has no unit unless a display symbol is available from `$ZYGO_SESSION_DIR/work-size.json` or `zygo work-size --json`. Zygo is optional; the symbol does not change the stored size.

- IDs: uppercase letters, optional `-`, digits (`N3`, `HUD-12`); never reused.
- States: `TODO`, `IN-PROGRESS`, `DONE`, `DROPPED(evidence)`. Set only by the tool (`start`, `keep`, `drop`; common §11).
- Caps: 600 chars per row, 300 per Log entry.
- Capability: from common §8.

## 4. The node contract

Each open node has `nodes/<id>.md`, without a plan (the implementer plans). Write `—` for empty fields.

- **Spec:** design section.
- **Files:** created or changed paths. Open nodes sharing a file need a dependency path.
- **Consumes:** `` `name` (ID) `` items from ancestors; each producer lists `name` under Produces.
- **Produces:** names and exact signatures for downstream nodes.
- **Seams:** optional public interface or entry point where tests drive behaviour.
- **Acceptance:** one backticked command testing behaviour, then `→` and pass result. Never `—`; never pin text (comments, messages, line counts). Review findings never add commands.
- **Premises:** optional assumptions that may fail at execution, with actions per outcome (including unrunnable checks).

## 5. The ready set

A `TODO` node with all dependencies `DONE` is ready. Schedule `IN-PROGRESS` nodes, then ready nodes in table order up to `parallel`, skipping those whose Files overlap a scheduled node. Run scheduled nodes concurrently in separate checkouts.

## 6. Another node ledger

On operator request, an external ledger replaces the node table (`ledgers.md`).

## 7. A valid graph

Valid when `check` exits 0. `graph.md` holds at most 25 closed rows and 14 days of Log; `keep`, `drop` and `archive` trim excess to `history.md`.
