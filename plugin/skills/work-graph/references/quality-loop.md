# Quality loop

A variant of execute-work. Read this file when the operator asks for the
quality loop ("run the quality loop", "continuous quality", "quality
ratchet", "architecture ratchet", "keep auditing and refactoring").

The quality loop is a graph whose nodes come from an architecture audit, not
from a written spec. It lifts structural health one step per cycle and never
lets it slide back. Everything in execute-work and in `process-common.md`
applies; only the source of acceptance and the node lifecycle change.

- **Acceptance** comes from the audit. A node is a confirmed finding; its
  Spec field is the finding id and its place in the audit report; its
  Acceptance is the finding's own analysis showing it resolved, plus a
  verdict that the change preserved behavior.
- **The header** records the cycle number and the phase (AUDIT, REMEDIATE or
  RE-AUDIT).
- **Durable state** is the audit's project map, `remediation-log.md`
  (append-only, one row per verified step, keyed to a finding id) and the
  graph.

The cycle:

1. **AUDIT.** Audit the architecture. Create one node per confirmed
   actionable finding,
   in remediation priority order (cycles > god classes > high coupling > dead code),
   with edges where one fix depends on another (a cycle break before the
   split of a module in that cycle), each with its contract
   (`graph-format.md` §4) and its Capability (`process-common.md` §8). Table
   order is the order in which ready nodes start. If there is no confirmed
   actionable finding and the trend is stable, stop and report.
2. **REMEDIATE.** Run the graph (execute-work §1). Each node makes the
   structural change its finding calls for, then confirms the changed
   functions preserved behavior. A verdict of unsafe or unknown blocks the
   node. A verdict that needs review, unsafe or unknown, or any defect
   outside the dependency graph, is a found issue (execute-work §4): the
   audit cannot see it, so the graph is its only record.
3. **RE-AUDIT.** Audit again. A finding marked resolved that the structure
   contradicts is a regression and becomes a new node. Increase the cycle
   number and return to step 2.

The audit's refuted findings are carried forward, never dropped. A
quality-loop graph has no authority-spec chain and no per-node premise check
(the audit is the premise check); say so in its header.
