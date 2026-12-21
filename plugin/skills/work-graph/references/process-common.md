# Process common

Shared rules for define-work, plan-work, execute-work and deliver-work, cited as "common §n" (`graph-format.md` is "format §n").

## 1. Rules need the operator's approval

- Add no rule the operator has not approved. A rule is anything that can refuse, block, gate, count, budget or slow work.
- A citation is the operator's quoted words with date, a project instruction file, or an approved ledger row (§5). Agent-written files and session memory are never citations.
- A rule without a citation is deleted, not debated.
- Propose a rule as a `proposed` row: the rule, the failure it prevents with evidence, its cost and gain.
- A skill's own rules are its defaults.
- A review finding never adds scope, an Acceptance command or a rule.
- Adding words to these skills requires removing as many. A test enforces the 5,000-word limit.
- Prefer the cheapest check that decides the question.

## 2. Precedence

Each layer wins over the next: the operator's live message; the repo rule file and files it names; approved ledger rows; the skill.

## 3. Ownership

The operator defines the terms and "done". The author (controller in execution) owns the work and mechanics. Commit and push each artifact when written and after each change. Never tell the operator what to type at the end of a step, except the hand-over prompt of define-work and plan-work.

## 4. The line and the sizes

1. define-work interviews the operator and writes `design.md` and initial rows.
2. plan-work writes `graph.md`, `nodes/<id>.md` and rows.
3. Gate 1 approves the rows and freezes the design and graph.
4. execute-work writes commits on one work branch, the Log, `backlog.md` and rows.
5. One branch review gives ranked findings and one fix pass.
6. Gate 2 approves new rows.
7. deliver-work closes the program, opens one PR and runs one CI round.

Each stage reads only the artifacts of the stage before it and audits no earlier stage.

State the size in one sentence. **Small** work fits one session: no design, graph or ledger file; implement test-first on a work branch, then run deliver-work, which runs the review, and list author calls in the PR body. **Standard** work runs the full line.

## 5. The decisions ledger

`decisions.md` is the one place for decisions.

- Table: `| ID | Date | Decision | By | Reason | State |`. IDs: `D1`, `D2`, …. `By`: `operator` or `author`.
- States: `proposed` (author's recommendation, waits for a gate), `approved YYYY-MM-DD "<operator's words>"`, `open` (waits for the operator), `replaced by D<n>`.
- Append-only: only State changes. A changed decision is a new row naming the replaced row.
- D1 is `"The design and the graph as pushed"` and is never replaced (`decide --replaces D1` is refused): if rejected, correct the design/graph, then approve D1.
- **Row test:** record a choice only when it changes what the operator gets or is expensive to reverse. Mechanics (structure, order, names, node size, test method, fixing a finding) get no row and are never a question.
- Operator statements are decided: record `By operator`, `approved`; never re-ask.
- Before Gate 1, unsettled choices are `proposed` rows with recommendations. In execution, the author decides, records a `proposed` row and continues; Gate 2 reviews it.
- `open` rows are for merges or destructive/irreversible actions outside the work branch. Independent work continues; execution never calls a blocking question tool.
- `decide`, `approve` and `check` accept `graph.md` or `decisions.md` directly, before it exists or after `close` deletes it.

## 6. The gates

Gate 1 ends plan-work; Gate 2 follows the review fix pass before the PR opens. When a request ends at the design, gate the design's non-D1 `proposed` rows then.

- **Guided review.** Order: (1) product behaviour, (2) hard to reverse, (3) scope cuts and non-goals, (4) the rest as one block. Each row is one line with its recommendation, worded so "yes" approves it. The operator answers by id.
- Record answers with `approve`. A rejected row gets a replacing row; correct the design, the graph, or (at Gate 2) the code and floor before closing the gate.
- Gate 2 also shows `backlog.md` lines.
- D1 is approved last: `approve` refuses D1 while another row is `proposed`; `start` refuses until D1 and every header-cited ledger row are `approved`. A request to run a graph never approves unseen rows.
- **Frozen.** After Gate 1 an agent never rewrites the design, a contract or an Acceptance. One exception: a triage solution (execute-work §3) that changes a node's contract or Acceptance—apply it, record a `proposed` row with `decide` naming the change, and continue (Gate 2 shows it). Any other change needs an approved row first, then append under `## Changes` in `design.md` or edit the contract citing the row id while keeping original text.

## 7. The repo profile and the checks

`docs/agents/profile.md` holds `keep-check`, `floor`, `test-count` and `backlog` (the product backlog for `close`, or `none`); without it, `## Verification floor` in `graph.md` holds the floor. `REVIEW.md` holds repo review rules. Nodes run only scoped checks covering touched files. The full floor runs once on the final head after the fix pass, and again only if the head changes. On floor failure, fix what the work caused once and re-run; a remaining failure goes to triage (execute-work §3). A check executing zero tests is not a pass.

## 8. Capabilities

- `lookup`: read-only work.
- `mechanical`: small edits fully decided by the contract.
- `implementation`: ordinary implementation from a complete contract.
- `judgment`: choices left to the implementer; shared code; concurrency, security or data-loss risk; review and triage.

The session maps each capability to its subagent.

## 9. The review

One whole-branch review runs at graph completion (in deliver-work for Small work) with one fix pass, never repeated.

- **Reviewer:** one fresh `judgment` subagent (`brief --kind review`): find defects with location, failure, evidence and proposed severity; start no agent; run no mutation test; do not attack the test harness.
- **Probes** (implementer and reviewer): entry points, partial write failures, state ownership, malformed input at new boundaries, seams with recent work.
- **Triage:** controller confirms each finding and ranks it. A refuted finding and reason become a `proposed` row (§5; PR body line in Small work).
- **Severity:** `high`: wrong result, lost data, leaked secret/data, blocked rollback, or missing/wrong required design behaviour (`REVIEW.md` may redefine `high`). `medium`: other real defect. `low`: text, names, style, test strength, spec wording.
- **Fix pass:** one implementer fixes `high` and `medium` findings test-first on the work branch; `low` findings go to `backlog.md`. An unclosed `high`/`medium` finding goes to triage (execute-work §3) and is fixed.
- After fix pass and floor (§7): `log "completion review: <sha>"`.

## 10. Waiting and status

Wait on completion notifications; do not poll. Base every status claim on `report` or this session's output. Report anything unrun as not run.

## 11. The tool

`python3 <skills dir>/work-graph/scripts/work_graph.py <command> <graph.md> …`

Every command takes `--dry-run`. Commands that commit (`start`, `keep`, `drop`, `log`, `decide`, `approve`) push the work branch (`--no-push` skips); `archive` and `close` edit files without committing. Only the tool writes state, except migrating a legacy blocked row (`check` explains).

| Command | Does |
|---|---|
| `check` | Validates `graph.md` + `decisions.md`, or standalone `decisions.md`. |
| `ready`, `status` | Scheduled nodes; state counts, ready set, schedule, stuck nodes. |
| `start <id> [--resume]` | Refuses until Gate 1 passes and `worktrees=` is gitignored. Opens `<work-branch>--<id>` (or re-attaches missing checkout with `--resume`). Runs no check. |
| `keep <id>` | Merges work tip into node branch, runs Acceptance + `keep-check`, fast-forwards, sets `DONE`, archives, cleans up. Failure logs an attempt. |
| `drop <id> --reason "<text>"` | Sets `DROPPED(<text>)`, cleans up checkout/branch, warns on stuck dependents. |
| `decide "<text>" --by operator\|author --reason "<text>" [--open] [--replaces D<n>] [--words "<words>"]` | Appends a `decisions.md` row; accepts `graph.md` or `decisions.md`. |
| `approve <ids\|all> --words "<words>"` | Approves waiting rows (D1 last); accepts `graph.md` or `decisions.md`. |
| `log "<entry>"` | Appends a dated Log entry. |
| `brief <id> --kind implement\|triage`, `brief --kind review` | Prints pointer briefs (with spec and decisions). |
| `report` | States, closed nodes, decisions, backlog, branch, reviewed head, floor, PR state. |
| `archive` | Moves excess closed rows and old Log entries to `history.md`. |
| `close [--approval "<words>"] [--sweep [--repo <dir>]]` | Prints ledger summary, carries unfinished nodes to `backlog.md`, hands open lines to the product backlog, deletes graph files (format §1); `--sweep` closes other unreferenced finished programs. |
