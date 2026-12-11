# Session tools

Read this file only when an optional session harness (such as Bionic) offers `work_begin`, `work_verdict` or `compact`. Skip any absent tool.

## Resume

After `check` passes, call `work_begin` with `unit` set to the program (the
graph's directory name), `round` 1, an empty `check` and no `files`.

## Each node

If the session offers a tool named `compact`,
call `compact` without parameters once before starting each row.
Use its reply text as the P7 record (`done`).

After each `keep`, call `work_verdict` with the node's `unit`
and `round`, `findings` 0 and `verdict`: `keep` or `discard` (a failed
attempt).

## The handoff header

Each handoff begins with these four lines, before the tool's brief:

```
Unit: <program>:<node id>[:<part>]
Round: <n>
Check: <one literal shell command that runs the node's Acceptance, or empty>
Files: <comma-separated repository-relative paths the node may change>
```

Then tell the agent to call `work_begin` first, once, with these four
values, if the session offers that tool.

- A `Unit` segment matches `[A-Za-z0-9][A-Za-z0-9._-]*`, at most 48
  characters.
- The review handoff writes `graph` in place of the node id, with part
  `review` and an empty `Check:` and `Files:`.
- `Round` is the node's attempt number, from 1.
- The triage handoff writes the node id as the unit, the node's `Round`,
  an empty `Check:` and `Files: none`.
- `Files` is the contract's Files. A path that ends in `/` is a directory.
- `Check` has no `&&`, `||`, `;` or pipe in it.
  Run a node's check alone as one command, with at most trailing `2>&1`.
  Do not pipe it through `tee` or `cat`, and do not chain it with a write.
  Bionic accepts optional leading `VAR=value` words only for
  `BIONIC_*`, `RUST_*`, `CARGO_*`, `CI`, `NO_COLOR`, `CLICOLOR*`, and `TERM`;
  optional leading `cd <dir> &&`; the check; optional trailing `2>&1`; and
  optional trailing `; echo "exit=$?"`. A pipe anywhere is no match.
- Graph edits and archive operations are controller chores. They never use a node `Unit:`.
  If a chore needs a header, use `Unit: <program>`.
