---
name: define-work
description: Turns a request into a design document and the first decisions-ledger rows, before any code is written. Use when the operator asks to build, add, change or design something whose intent, scope or constraints are not yet settled ("I want to add…", "what should we build", "help me think this through", "let's design this"), or asks to brainstorm, scope or spec a change.
---

# Define Work

Answers "what should we build". Writes `design.md` and `decisions.md`. Does not plan, build, or open a PR.

Read `../work-graph/references/process-common.md` ("common §n") once per session. `graph-format.md` beside it is "format §n".

## Procedure

1. **Size** the request (common §4). Small work skips design: follow the Small flow.

2. **Recon.** Read project instructions, repo profile (common §7), relevant code/docs, and any prior `design.md` and `decisions.md`. Answer from the repo whatever the repo can answer.

3. **Interview.** Build one picture with the operator (operator holds intent; you hold repo detail).

   Identify what you would have to guess to write the spec. Pick the most foundational guess that others rest on and ask about that one first. Re-evaluate from each answer; do not front-load a questionnaire.

   Before asking, explain the choice and why it matters in plain words, give your recommendation, and state what each option leads to.

   Capture operator statements as `approved` rows (common §5). Stop when you can write the spec without guessing.

4. **Write `design.md`** in the program directory (format §1). Project templates win; otherwise cover:
   - intent;
   - goals and non-goals;
   - behaviour and interfaces;
   - seams where tests drive each behaviour;
   - rejected alternatives with reasons;
   - acceptance as command-decidable checks.

   Size the design to the request: every unrequested mechanism names the failure it prevents and its cost. Every limit, timeout, expiry or deletion rule cites the operator request it came from; remove any without a source. List no implementation file paths (node contracts hold them).

5. **Write `decisions.md`** on a work branch (create one if on the default branch). Record rows with `work_graph.py decide <decisions.md> ...` (common §5, §11; creates D1 `proposed` automatically). If no row besides D1 exists, write the header and D1 `proposed` by hand. Validate with `work_graph.py check <decisions.md>`.

6. **Commit and push** `design.md` and `decisions.md` by the operator's procedure (instruction files).

7. **Hand over.** Never offer to plan or continue into plan-work. If any row besides D1 is `proposed`, run the gate on those rows (common §6) and record answers with `work_graph.py approve <decisions.md>`; D1 stays `proposed`. Commit and push if changed. Print this prompt for a new session:

   ```
   plan the work in <design path> on branch <branch>
   ```

Nothing is built before Gate 1.
