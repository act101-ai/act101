---
name: ci-verify
description: "Plans and runs local verification from a pinned policy and inspects advisory receipts. Use when asked to verify a candidate checkout."
---

# CI verify

This skill is standalone. `act-lite` is optional: pass its executable with
`--act-lite` when available. Missing or incomplete impact data can produce a
conservative plan or an error, as the pinned policy requires.

This is shadow guidance only. A plan, local result, or receipt does not replace
required checks and never permits a trusted skip.

## Plan and verify

Use `python3` to run `scripts/verification.py` in this skill directory. Set
`REPO` to the checkout, `BASE` to its ancestor commit, `CANDIDATE` to its
checked-out commit, and `POLICY` to the trusted policy commit. The candidate
checkout must be clean. Use an absolute log directory outside the checkout.

```sh
python3 "$SKILL_DIR/scripts/verification.py" plan --repo "$REPO" --base-ref "$BASE" --candidate "$CANDIDATE" --policy-ref "$POLICY"
python3 "$SKILL_DIR/scripts/verification.py" verify --repo "$REPO" --base-ref "$BASE" --candidate "$CANDIDATE" --policy-ref "$POLICY" --log-dir "$LOG_DIR"
```

`plan` defaults the policy to the base if `--policy-ref` is omitted. `verify`
requires `--policy-ref`. Add `--act-lite PATH` to either command when needed.
Inspect the JSON result and logs. `verify` returns an unknown result if the
full test scope needs approval; obtain separate approval before adding
`--approve-full`. `--ci` does not run checks: it returns unknown because CI
execution requires an isolated runner. Unknown or failed results are not passes.

## Inspect a receipt

```sh
python3 "$SKILL_DIR/scripts/verification.py" receipt --repo "$REPO" --base-ref "$BASE" --candidate "$CANDIDATE" --policy-ref "$POLICY" --input "$RECEIPT"
```

`--policy-ref` is optional and defaults to the base. A matching receipt is
still untrusted: its `trusted` and `skip` fields are false. Stale, missing, or
invalid receipts cannot authorize a skip either. The command can emit a trailer
and best-effort cache an ignored receipt; neither is trusted proof. Run the
required checks independently.

## Reconcile histories

Compare the winning base and candidate against their previous common base:

```sh
python3 "$SKILL_DIR/scripts/verification.py" reconcile --repo "$REPO" --base-ref "$BASE" --candidate "$CANDIDATE" --previous-base "$PREVIOUS_BASE"
```

Optionally add `--act-lite PATH` for impact evidence. Without complete impact
results, reconciliation reports `unknown`. Inspect the JSON status, changed and
impact paths, intersection, topology drift, unknowns, and maximum attempts.
`unknown` requires operator escalation. For `overlap`, review the paths and
untrusted custody claims. `disjoint` still requires a clean rebase and fresh
verification. Custody claims are not trusted proof.

This advice does not authorize or perform Git actions. Do not automatically
rebase, merge, push, or skip required checks based on this result.
