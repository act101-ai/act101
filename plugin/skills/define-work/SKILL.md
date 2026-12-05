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
   the code and docs where the request lands, and the operator's
   material, with an earlier `design.md` and `decisions.md`. Answer from
   the repo what the repo can answer.

3. **Interview.** You and the operator build one picture of the work. The
   operator holds the intent. You hold the detail of the repo.

   Think about what you would have to guess to write the specification.
   One of those guesses is the most basic: the others rest on it. Ask the
   operator about that one.

   The answer changes the picture, so think again from the new picture.
   What you ask next comes from that, and you do not know it before.

   The operator does not have your context in mind. Say what the choice
   is and why it matters, in plain words, before you ask. Give your
   recommendation and what each answer leads to.

   Record what the operator states as `approved` rows (common §5). You
   are done when you can write the specification without a guess.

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
   from; one with no source is removed. List no file paths: the node
   contracts hold them.

5. **Write `decisions.md`** by hand (common §5). Row D1 is
   `proposed`.

6. **Commit and push** the two files on a work branch (create one on the
   default branch).

7. **Hand over.** When the request includes planning or building,
   continue with plan-work; Gate 1 runs there. Otherwise run the gate on
   the design's rows (common §6); D1 stays `proposed`.

Nothing is built before Gate 1.
