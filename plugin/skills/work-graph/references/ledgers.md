# Node ledgers

The default node ledger is the node table in `graph.md`. When the operator
asks for another one (an issue tracker), it stores the node
rows. It is not the decisions ledger (`process-common.md` §5).

`graph.md` keeps the header and the Log; its `## Nodes` section points to
the ledger. Each contract stays in `nodes/<id>.md`, named by the ledger's
id. `ledger.md`, beside `graph.md`, maps each operation:

| Operation | Must do |
|---|---|
| Create | Create a node with its id, its title and a link to `nodes/<id>.md`. |
| Edge | Record a dependency that blocks readiness. |
| State | Set each state of `graph-format.md` §3. |
| Capability, Refs | Record the capability, the commits and the acceptance results. |
| Export | List each node with its id, dependencies, state and capability. |

The ready set is computed from the export. The row caps do not apply, and
archiving moves only old Log entries.

Prove it once on a scratch node: create it, add an edge, move it through
each state, export, run `check`, then delete it. Do not use a mapping that
is not proven.
