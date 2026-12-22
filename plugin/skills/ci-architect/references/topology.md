# Topology and proposals

The reference runtime requires Python 3.11 or later and uses only the standard library. From the repository root run:

```sh
python3 plugin/skills/ci-verify/scripts/verification.py render --topology .zygo/topology.toml --adr docs/adr/0001.md --output proposals
```

The topology must be in `.zygo`; `--adr` must resolve to its `meta.adr` path. References must resolve to files inside the repository root. The output directory receives `integration.yml.disabled` and `async.yml.disabled`. Existing files are not overwritten. Output is deterministic for the same inputs; these are proposals, not installed workflows. The integration proposal calls the trusted runtime `plan` interface. The async proposal is comments only, without an event or runnable job. Neither grants receipt waivers or permission to execute candidate code.

## Schema version 1

Use TOML. The root has exactly `meta`, `receipt`, `reconciliation`, `runners`, `tiers`, `fallbacks`, `targets` and `equivalence_groups`.

- `meta`: `schema = 1`, repository-relative `adr`, `provider` (`act-lite`, `act101` or `none`), `downgrade` (`degrade` or `fail-closed`) and `mode = "shadow"`.
- `receipt`: `mode = "best-effort"`, `bind` containing `base`, `tree` and `topology`, and repository-relative `cache`. Receipts do not waive checks.
- `reconciliation`: `strategy = "manual"` and positive integer `max_attempts`.
- `runners`: array of tables with unique `id`, nonempty `roots`, `targeted` and `full` argument arrays, `target_format = "file"`, nonempty `test_mapping` from source paths to test path arrays, and `adr` heading anchor. Only `targeted` accepts the standalone `{target}` argument. Optional `count_format` is `auto`, `python`, `rust` or `exit-code`. For `exit-code`, set `nonempty_tests = true` only when the trusted runner contract guarantees that at least one test runs; otherwise a zero exit code remains unknown. A crate-scoped runner must name its crate in both its full and targeted argument arrays; roots and mappings do not add command-line scope.
- `tiers`: `local`, `integration` and `async` tables each have `execution` (`manual` or `automatic`), nonempty `checks`, `kind` (`test`, `build` or `smoke`), nonempty runner IDs, `trigger`, `provider` (`optional`, `required` or `none`) and `adr` anchor. Async also has `cadence`. These settings do not activate a workflow.
- `fallbacks`: `full_local` and `integration`, each an ADR anchor.
- `targets`: array of tables with unique `id`, `configuration` and optional `argv` array without placeholders.
- `equivalence_groups`: array, possibly empty. Each table has unique `id`, at least two target IDs, common `configuration`, nonempty `scope` and `evidence` paths, `assumptions` and empty `unknowns` arrays.

When impact evidence is incomplete and downgrade is `degrade`, select the full commands of the runners whose roots cover the known changed and affected paths. Cross-runner dependents remain unknown and are reported; this selection does not prove parity or waive checks. Select every runner for an empty diff or an uncovered path. `fail-closed` still rejects incomplete impact for a nonempty diff. Full local execution requires separate approval.

The ADR must contain headings `Context`, `Decision`, `Tier justification`, `Deferred decisions` and `Retirement record`. References use their lowercase hyphenated anchors, such as `#tier-justification`. Anchors must be unambiguous.

Each equivalence evidence file is TOML with `configuration`, `targets`, `scope`, `findings`, `platform_differences` and `unknowns`. Configuration, targets and scope must match the group; differences and unknowns must be empty. Each finding has `source`, `scope`, `targets`, `configuration` and `result = "equivalent"`; its source must exist and its coverage must match. Keep assumptions and evidence reviewable. Missing evidence is not equivalence. Target-specific code, conditional compilation, flags, features, native dependencies, operating system APIs, environment, paths, binary interfaces and toolchain differences can invalidate grouping. Check affected targets; when they cannot be determined, check the broader applicable set. Record the fallback and reason in the ADR and topology.

Test equivalence does not prove an artifact builds, packages or runs. Keep separate builds and smoke checks for every shipped target. Preserve all existing checks, triggers, platforms, required names and failure conditions pending evidence and separate approval. Use the ci-audit release inventory to compare pre-publication and post-publication options, tag and manual dispatch, costs, unknowns, approval and rollback. A published immutable tag requires fix-forward, not replacement. The renderer is advisory and does not establish production parity or protection.
