---
name: ci-architect
description: Design advisory verification topology and inactive workflow proposals.
---

# CI architect

Design continuous integration (CI) changes from the ci-audit inventory and parity report. Read `references/topology.md` for the actual schema and renderer. Work from evidence, not assumptions. `act-lite` and `act101` are optional; when unavailable, use file inspection and conservative path-based recommendations. Record missing evidence and costs as unknown.

Document the context, decision, tier justification, deferred decisions and retirement record in an architecture decision record (ADR). Carry target configurations, evidence, assumptions, unknowns, affected-target fallbacks and reasons into the topology and proposals. Identical source does not establish equivalent target behavior. Preserve distinct builds and smoke checks for each shipped target even when tests are equivalent.

Use the N5 ci-audit release inventory to compare options. Distinguish tag from manual dispatch, checks before publication from checks after publication, platform coverage, measured cost and unknowns. State approval and rollback or fix-forward steps. Manual dispatch does not publish. Do not treat release checks as pull request duplicates.

Render proposals only to a separate output directory. Review their inactive contents; do not install or execute them as part of rendering. Preserve every current trigger, required job name, platform, check and failure condition until real evidence and separate approval support a change. Receipts are untrusted hints, never waivers. The asynchronous proposal remains inactive pending approval. Do not run candidate code in a trusted shadow environment.
