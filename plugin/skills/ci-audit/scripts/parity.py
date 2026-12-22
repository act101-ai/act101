#!/usr/bin/env python3
"""Compare evidenced check records without changing either input."""
import argparse
import json
from pathlib import Path

KEY = ('identity', 'context', 'base', 'candidate', 'kind')


def group_key(record):
    return tuple(record.get(k) for k in KEY)


def complete(record):
    return all(record.get(k) for k in (*KEY, 'target', 'config', 'evidence')) and not record.get('evidence_missing')


def equivalent(first, second):
    return (group_key(first) == group_key(second) and first.get('kind') == 'test'
            and complete(first) and complete(second)
            and first.get('config') == second.get('config')
            and first.get('equivalence') and first.get('equivalence') == second.get('equivalence')
            and not first.get('semantics') and not second.get('semantics'))


def compare(observed, recommended):
    findings = []

    def add(label, record, reason):
        findings.append({'classification': label, 'identity': record.get('identity'),
                         'context': record.get('context'), 'kind': record.get('kind'),
                         'target': record.get('target'), 'config': record.get('config'),
                         'evidence': record.get('evidence', []), 'timing': record.get('timing'),
                         'reason': reason})

    timing_unknown = []
    for source, records in (('observed', observed), ('recommended', recommended)):
        for record in records:
            if record.get('timing') is None:
                timing_unknown.append({'source': source, 'identity': record.get('identity'),
                                       'context': record.get('context'), 'target': record.get('target'),
                                       'config': record.get('config')})
    for record in observed + recommended:
        if not complete(record):
            add('unknown', record, 'Missing identity, coverage or evidence')
        if record.get('outcome') == 'flaky':
            add('flake', record, 'Observed flaky outcome')

    for record in recommended:
        matches = [r for r in observed if group_key(r) == group_key(record)]
        exact = [r for r in matches if r.get('target') == record.get('target') and r.get('config') == record.get('config')]
        if exact and complete(record) and any(complete(r) and r.get('semantics') == record.get('semantics') for r in exact):
            add('true_positive', record, 'Matching observed coverage')
        elif complete(record) and (not matches or (all(complete(r) for r in matches) and not exact)):
            add('false_negative', record, 'Recommended coverage not observed in the same context')
        else:
            add('unknown', record, 'Coverage match is not established')

    for record in observed:
        matches = [r for r in recommended if group_key(r) == group_key(record)]
        exact = [r for r in matches if r.get('target') == record.get('target') and r.get('config') == record.get('config')]
        if complete(record) and not exact and not any(equivalent(record, r) for r in matches):
            if all(complete(r) for r in matches):
                add('false_negative', record, 'Observed coverage omitted from recommendation')
            else:
                add('unknown', record, 'Retained coverage is not established')

    for i, first in enumerate(observed):
        for second in observed[i + 1:]:
            if group_key(first) != group_key(second):
                continue
            if equivalent(first, second):
                add('duplicate', second, 'Evidence identifies equivalent test execution')
                retained = any(r.get('target') == first.get('target') and equivalent(first, r) and equivalent(second, r) for r in recommended)
                removed = not any(group_key(r) == group_key(second) and r.get('target') == second.get('target') and r.get('config') == second.get('config') for r in recommended)
                if retained and removed:
                    add('safe_skip_candidate', second, 'Equivalent execution is covered on another target; approval and further evidence required')
            elif first.get('semantics') and second.get('semantics') and first['semantics'] != second['semantics']:
                add('distinct', second, 'Evidence identifies different target semantics')
            else:
                add('unknown', second, 'Equivalence is not established')
    return {'findings': findings, 'timing_unknown': timing_unknown}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--observed', required=True)
    parser.add_argument('--recommended', required=True)
    args = parser.parse_args()
    observed = json.loads(Path(args.observed).read_text())
    recommended = json.loads(Path(args.recommended).read_text())
    if not isinstance(observed, list) or not isinstance(recommended, list):
        parser.error('inputs must be JSON arrays of records')
    print(json.dumps(compare(observed, recommended), indent=2))


if __name__ == '__main__':
    main()
