---
name: ci-migrate
description: Propose a reversible migration of existing continuous integration checks using parity evidence.
---

# CI migration

This skill proposes a migration; it does not change checks or grant approval. It works without act-lite or act101. Use ordinary file search and the included Python scripts.

1. Use the audit's prioritized migration recommendations, including structural cost savings or unknowns, evidence, prerequisites, rollback and risk for the operator to accept. Do not repeat the audit when its evidence is available or add checks by default. Fill only the evidence gaps needed for the proposed slices. Separate tests from shipped-target builds and smoke checks. Prepare observed and recommended JSON arrays using the record fields and evidence rules in `plugin/skills/ci-audit/SKILL.md`. Use the same base and candidate trees for each comparison. Do not infer equivalence from matching names alone.
2. From the skills repository root, run `python3 plugin/skills/ci-migrate/scripts/migration.py --observed PATH --recommended PATH --output NEW_DIRECTORY`. The output directory must not exist. The script reads `ci-audit/scripts/parity.py` and writes `parity.json`, `proposal.json`, `graph.md`, three node files and `approvals.md`. It does not alter the input files or legacy checks.
3. Review the findings and unknowns. A `blocked` status prohibits retirement. An `evidence required` status is not approval or proof of parity. Grouping candidates apply only to test execution; keep each shipped-target build and smoke check separate. When target coverage is uncertain, retain the broader coverage.
4. Turn the recommendations into an incremental plan, ordered by priority and prerequisites. Follow the proposed sequence for each slice: prepare a shadow proposal without changing legacy checks; collect real paired runs over an operator-chosen representative window; resolve every mismatch and unknown; then propose each exact retirement slice. Fixtures are not production evidence. Choose the window and resource sizing for the project; do not assume a fixed unit or duration.
5. For each slice, record its evidence, parity window, current required workflow settings, an architecture decision record (ADR) retirement row, explicit operator approval and a rollback plan in `approvals.md`. A proposal never grants approval. Do not retire blocked coverage or make changes before explicit approval. Rollback must restore the exact legacy checks, triggers, cadence and required settings, then verify their restoration before closing rollback.
