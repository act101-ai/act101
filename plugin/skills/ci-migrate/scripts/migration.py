#!/usr/bin/env python3
"""Create an advisory brownfield migration graph from audit records."""
import argparse
import importlib.util
import json
from pathlib import Path

AUDIT = Path(__file__).resolve().parents[2] / 'ci-audit/scripts/parity.py'
spec = importlib.util.spec_from_file_location('ci_audit_parity', AUDIT)
parity = importlib.util.module_from_spec(spec)
spec.loader.exec_module(parity)


def generate(observed, recommended, output):
    if not all(isinstance(records, list) and all(isinstance(r, dict) for r in records)
               for records in (observed, recommended)):
        raise ValueError('inputs must be JSON arrays of records')
    report = parity.compare(observed, recommended)
    findings = report['findings']
    blockers = [f for f in findings if f['classification'] in ('unknown', 'false_negative', 'distinct', 'flake')]
    candidates = [f for f in findings if f['classification'] == 'safe_skip_candidate']
    # Empty inputs cannot establish coverage or real paired runs.
    status = 'blocked' if blockers or not observed or not recommended else 'evidence required'
    output.mkdir(parents=True, exist_ok=False)
    (output / 'nodes').mkdir()
    (output / 'parity.json').write_text(json.dumps(report, indent=2) + '\n')
    (output / 'proposal.json').write_text(json.dumps({
        'retirement_status': status, 'blockers': blockers, 'grouping_candidates': candidates,
        'paired_runs': 'unknown', 'approval': 'proposed, not granted',
        'required_settings': 'unknown; record current required workflow settings before retirement',
        'rollback': 'Restore the exact legacy checks, triggers, cadence and required settings; verify them before closing rollback.',
        'target_policy': 'Preserve shipped-target builds and smoke checks separately; group test execution only with evidence.',
    }, indent=2) + '\n')
    (output / 'graph.md').write_text('''# Migration work graph

<!-- work-graph -->

**Goal:** Propose a reversible migration without changing legacy checks.
**Authority:** proposal.json
**Run:** parallel=1 · worktrees=.worktrees/migration/ · disk-per-node=—

## Nodes

| ID | Node | Depends | State | Capability | Refs |
|----|------|---------|-------|------------|------|
| N1 | Shadow | — | TODO | implementation | — |
| N2 | Parity | N1 | TODO | judgment | — |
| N3 | Peel-off | N2 | TODO | judgment | — |

## Log

| Date | Event |
|------|-------|
''')
    nodes = {
        'N1': ('Shadow', '—', '`shadow`', 'Prepare an isolated shadow proposal. Keep legacy checks unchanged.'),
        'N2': ('Parity', '`shadow` (N1)', '`parity evidence`', 'Collect real paired runs for an operator-chosen representative window. Resolve every mismatch and unknown; fixtures are not production evidence.'),
        'N3': ('Peel-off', '`parity evidence` (N2)', '`retirement proposal`', 'For each exact slice, record evidence, current required workflow settings, an ADR retirement row, explicit approval and rollback. Do not retire blocked coverage. Preserve target builds and smoke checks.'),
    }
    for node, (name, consumes, produces, plan) in nodes.items():
        (output / 'nodes' / f'{node}.md').write_text(
            f'# {name}\n\n**Spec:** proposal.json\n**Files:** —\n**Consumes:** {consumes}\n'
            f'**Produces:** {produces}\n**Acceptance:** `test -s {node}-evidence.md` → exit 0 after review\n\n## Plan\n\n{plan}\n')
    (output / 'approvals.md').write_text('''# Proposed approvals

No approval is granted by this proposal. Add a separate row for each exact retirement slice.

| Slice | Evidence and parity window | Current required settings | ADR retirement row | Approval | Rollback |
|-------|----------------------------|---------------------------|--------------------|----------|----------|
| To identify | Unknown | Unknown | Proposed | Not granted | Restore legacy checks, triggers, cadence and required settings |
''')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--observed', required=True, type=Path)
    parser.add_argument('--recommended', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    try:
        observed = json.loads(args.observed.read_text())
        recommended = json.loads(args.recommended.read_text())
        generate(observed, recommended, args.output)
    except (OSError, ValueError, TypeError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
