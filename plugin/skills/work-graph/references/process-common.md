# Process common

The rules that define-work, plan-work, execute-work and deliver-work share,
cited as "common §n" (`graph-format.md` is "format §n").

## 1. Rules need the operator's approval

- Add no rule the operator has not approved. A rule is anything that can
  refuse, block, gate, count, budget or slow work.
- A citation is the operator's words with their date, a project instruction
  file, or an approved ledger row (§5). A file an agent wrote and session
  memory are never citations.
- A rule without a citation is deleted, not debated.
- Propose a rule as a `proposed` row: the rule, the failure it prevents
  with evidence, its cost, its gain.
- A skill's own rules are its defaults.
- A review finding never adds scope, an Acceptance command or a rule.
- A change that adds words to these skills removes as many. A test enforces
  the 5,000-word limit.
- Prefer the cheapest check that decides the question.

## 2. Precedence

Each layer wins over the next: the operator's live message; the repo rule
file and the files it names; approved ledger rows; the skill.

## 3. Ownership

The operator defines the terms and "done". The author is the session that
holds the conversation (the controller, in execution). The author owns the
work and the mechanics. Commit and push each artifact when it is written
and after each change. Never end a step by telling the operator what to
type.

## 4. The line and the sizes

1. define-work interviews the operator. It writes `design.md` and rows.
2. plan-work writes `graph.md`, `nodes/<id>.md` and rows.
3. Gate 1 approves the rows. It freezes the design and the graph.
4. execute-work writes commits on one work branch, the Log, `backlog.md`
   and rows.
5. The review gives ranked findings and one fix pass.
6. Gate 2 approves the new rows.
7. deliver-work opens one PR and runs one CI round.

Each stage reads only the artifacts of the stage before it, and audits no
earlier stage. The files are in format §1.

State the size in one sentence. **Small** work fits one session: no
design, graph or ledger file. Implement it test-first on a work branch,
then run deliver-work, which runs the review. The author's calls go in the
PR body. **Standard** work runs the full line.

## 5. The decisions ledger

`decisions.md` is the one place for decisions.

- Table: `| ID | Date | Decision | By | Reason | State |`. IDs: `D1`, `D2`,
  …. `By`: `operator` or `author`.
- States: `proposed` (the author's recommendation; it waits for a gate),
  `approved YYYY-MM-DD "<operator's words>"`,
  `open` (the item waits for the operator's word), `replaced by D<n>`.
- Append-only: only the State cell changes. A changed decision is a new
  row that names the row it replaces.
- D1 is "The design and the graph as pushed". Its approval is the design
  approval. D1 is never replaced (`decide --replaces D1` is refused): when
  the operator rejects the design, correct it, then approve D1.
- **Row test:** a choice gets a row only when it changes what the operator
  gets, or is expensive to reverse. Mechanics (structure, order, names, node
  size, how to test, how to fix a finding) get no row and are never a
  question.
- An operator statement is decided.
  Record it `By operator`, `approved`. Do not ask it again.
- Before Gate 1, a choice that the interview did not settle is a
  `proposed` row with a recommendation. In execution, the author decides it, records the
  `proposed` row and continues; the row waits for Gate 2.
- An `open` row is for a merge, a destructive or irreversible action
  outside the work branch, a BLOCKED node, or a requirement that cannot be
  met without a redesign. All work that does not depend on it continues.
  Execution never calls a blocking question tool.
- `decide` and `approve` write the rows (§11); before `graph.md` exists,
  write them by hand.

## 6. The gates

Gate 1 is the last step of plan-work. Gate 2 is after the review's fix pass
and before the PR opens. When a request ends at the design, run the gate on
the design's rows then.

- **Guided review.** Show the rows in this order: (1) product behaviour,
  (2) hard to reverse, (3) scope cuts and non-goals, (4) the rest as one
  block. Each row is one line with the recommendation, worded so that "yes"
  approves it. The operator answers by id.
- Record the operator's words with `approve`. A rejected row gets a
  replacing row; correct the design or the graph before the gate closes.
- Gate 2 also shows each BLOCKED node and the `backlog.md` lines.
- D1 is approved last: `approve` refuses it while another row is
  `proposed`, and `start` refuses until it is `approved`. A request to run
  a graph does not approve rows the operator has not seen.
- **Frozen.** After Gate 1 an agent never rewrites the design, a contract
  or an Acceptance. A change needs a new approved row. Then add one entry
  under `## Changes` at the end of `design.md`, or edit the contract, and
  cite the row id. The original text stays.

## 7. The repo profile and the checks

`docs/agents/profile.md` holds `keep-check`, `floor` and `test-count`.
`REVIEW.md` holds the repo's review rules. Only scoped checks run during a
node: the checks that cover the files the change touched. The full floor
runs one time, on the final head after the fix pass. It runs again only if
the head changed after that. When it fails, fix what the work caused one
time and run it again; a second failure is an `open` row. A check run that executed no test is not a
pass.

## 8. Capabilities

- `lookup`: read-only work.
- `mechanical`: small edits that the contract fully decides.
- `implementation`: ordinary implementation from a complete contract.
- `judgment`: choices left to the implementer; shared code; concurrency,
  security or data-loss risk; the review.

The session maps a capability to its subagent.

## 9. The review

One review of the whole branch runs at graph completion (in deliver-work
for Small work), with one fix pass. Nothing else is reviewed, and it does
not run again.

- **Reviewer.** One `judgment` subagent with a fresh context, briefed by
  `brief --kind review`: find defects; give location, failure, evidence
  and a proposed severity; start no agent; run no mutation test; do not
  attack the test harness.
- **Probes,** for the implementer and the reviewer: entry points that
  reach the change; state after a write fails partway; the owner of each
  piece of state; malformed input at a new boundary; seams with recently
  merged work.
- **Triage.** The controller confirms each finding (reads the code or runs
  a small check) and ranks it. A refuted finding and its reason are a
  `proposed` row (§5); in Small work, a PR body line.
- **Severity.** `high`: a wrong result, lost data, a leaked secret or
  leaked data, a blocked rollback, or a behaviour that the approved design
  requires and that is missing or wrong. `medium`: a real defect that is
  none of these. `low`: text, names, style, test strength, spec wording.
  `REVIEW.md` may redefine `high`.
- **Fix pass.** One implementer fixes the `high` and `medium` findings,
  test-first, as plain commits on the work branch. Each `low` finding is
  one line in `backlog.md`; so is a `high` or `medium` finding that the
  pass did not close, with its severity.
- After the fix pass and the floor (§7): `log "completion review: <sha>"`.

## 10. Waiting and status

Wait on completion notifications; do not poll. Each background agent has a
progress deadline. Each status claim comes from `report` or a result of
this session. Something not run is reported as not run.

## 11. The tool

`python3 <skills dir>/work-graph/scripts/work_graph.py <command> <graph.md> …`

Each command takes `--dry-run`. The tool pushes each
commit it makes (`--no-push` to skip). Only the tool writes state.

| Command | Does |
|---|---|
| `check` | Refuses a graph or a `decisions.md` that is not valid. |
| `ready`, `status` | The nodes to run now; counts per state. |
| `start <id>` | Refuses unless D1 is `approved`. Creates the checkout and the branch `<work-branch>--<id>`. Runs no check. |
| `keep <id>` | Merges the work tip into the node branch, runs the Acceptance and the keep-check there, fast-forwards the work branch, sets `DONE`. A failed check is one attempt; the third sets `BLOCKED`. |
| `block <id> --reason "<text>"` | Sets `BLOCKED(<reason>)`; adds an `open` row. |
| `decide "<decision>" --by operator\|author --reason "<text>" [--open] [--replaces D<n>] [--words "<operator's words>"]` | Appends a row: `proposed`; `open` with `--open`; `approved` with `--words`. |
| `approve <ids or all> --words "<operator's words>"` | Sets the named `proposed` or `open` rows `approved`. Refuses D1 while another row is `proposed`. |
| `log "<entry>"` | Adds a Log entry. |
| `brief <id> --kind implement`, `brief --kind review` | The implementer's brief for a node; the reviewer's brief for the branch. |
| `report` | Nodes and rows by state, backlog lines, branch, last reviewed head, floor command, PR state. |
| `archive` | Moves closed rows and old Log entries to `history.md`. |
