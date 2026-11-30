---
name: define-work
description: Turns a request into a design document and the first decisions-ledger rows, before any code is written. Use when the operator asks to build, add, change or design something whose intent, scope or constraints are not yet settled ("I want to add…", "what should we build", "help me think this through", "let's design this"), or asks to brainstorm, scope or spec a change.
---

# Define Work

This skill answers "what should we build". It writes `design.md` and the
first ledger rows. It does not plan or build, and it opens no pull request.

Read `../work-graph/references/process-common.md` ("common §n") one time
in the session. `graph-format.md` beside it is "format §n".

## Procedure

1. **Size** the request (common §4). Small work gets no design: follow the
   Small flow.

2. **Recon.** Read the project instructions, the repo profile (common §7),
   and the code and the docs where the request lands. Answer from the repo
   what the repo can answer.

3. **Decide.** Build the whole design from the request and the recon.
   - Each operator statement is decided: record it as an `approved` row
     (common §5).
   - Apply the row test to each open choice. A choice that passes is a
     `proposed` row with your recommendation. The rest are mechanics.
   - Ask no question. The gate reviews the rows.
   - When the recon contradicts the request, write a row with the evidence
     and your resolution.

4. **Write `design.md`** in the program's directory (format §1). The
   project's template wins. Otherwise cover:
   - intent;
   - goals and non-goals;
   - the behaviour and the interfaces;
   - the seams where a test drives each behaviour;
   - alternatives rejected, each with its reason;
   - acceptance, as checks a command can decide.

   The design is the size of the request: each mechanism the request did
   not ask for names the failure it prevents and its cost. Each limit,
   timeout, expiry or deletion rule cites the operator request it comes
   from; one with no source is removed. List no expected file paths: the
   node contracts hold Files.

5. **Write `decisions.md`** by hand, in the form of common §5. Row D1 is
   "The design and the graph as pushed", `proposed`.

6. **Commit and push** the two files on a work branch (create one on the
   default branch).

7. **Hand over.**
   - When the request includes planning or building, continue with
     plan-work now. Gate 1 runs there.
   - When the request ends at the design, run the gate on the design's
     rows (common §6). D1 stays `proposed` until Gate 1.

Nothing is built before Gate 1.
