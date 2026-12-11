# Node ledgers

The default node ledger is the `graph.md` node table. On operator request, an issue tracker may store the node rows (separate from `decisions.md`, common §5).

`graph.md` keeps its header and Log; `## Nodes` points to the ledger. Contracts stay in `nodes/<id>.md` named by the ledger id. `ledger.md`, beside `graph.md`, maps each operation:

| Operation | Must do |
|---|---|
| Create | Create a node with id, title and link to `nodes/<id>.md`. |
| Edge | Record a dependency that blocks readiness. |
| State | Set each state of `graph-format.md` §3. |
| Capability, Refs | Record capability, commits and acceptance results. |
| Export | List each node with id, dependencies, state and capability. |

The ready set comes from the export; row caps do not apply, and `archive` trims only old Log entries. Prove the mapping once on a scratch node (create, edge, each state, export, `check`, delete) before use.
