"""Read and validate shadow verification policy from trusted Git objects."""
import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import tarfile
import tempfile
import time
import tomllib
from pathlib import Path, PurePosixPath


def execute_local(argv, cwd, runner=subprocess.run, count_format='auto', kind='test',
                  timeout=300, nonempty_tests=False):
    """Run an explicit command and retain its output and test-count evidence."""
    if not isinstance(argv, (list, tuple)) or not argv or any(not isinstance(arg, str) or not arg for arg in argv):
        raise ValueError('expected a nonempty argument vector')
    try:
        result = runner(list(argv), cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        timeout=timeout, check=False)
    except subprocess.TimeoutExpired as error:
        return {'status': 'unknown', 'log': error.output or b'', 'test_count': None, 'reason': 'test execution timed out'}
    except OSError:
        return {'status': 'unknown', 'log': b'', 'test_count': None}
    log = result.stdout or b''
    if result.returncode:
        return {'status': 'failed', 'log': log, 'test_count': None}
    if count_format == 'exit-code':
        return {'status': 'passed' if kind != 'test' or nonempty_tests else 'unknown',
                'log': log, 'test_count': None}
    patterns = {'python': rb'(?m)^Ran (\d+) tests? in ',
                'rust': rb'(?m)^test result: ok\. (\d+) passed;'}
    formats = patterns if count_format == 'auto' else (count_format,)
    counts = []
    if 'python' in formats:
        matches = list(re.finditer(patterns['python'], log))
        for index, match in enumerate(matches):
            end = matches[index + 1].start() if index + 1 < len(matches) else len(log)
            summary = re.search(rb'(?m)^OK(?: \(([^\n]*)\))?\s*$', log[match.end():end])
            if summary:
                excluded = sum(int(value) for value in re.findall(
                    rb'(?:skipped|expected failures)=(\d+)', summary.group(1) or b''))
                counts.append(max(0, int(match.group(1)) - excluded))
            elif int(match.group(1)) == 0:
                counts.append(0)
    if 'rust' in formats:
        counts.extend(int(value) for value in re.findall(patterns['rust'], log))
    count = sum(counts) if counts else None
    return {'status': 'passed' if kind != 'test' or count else 'unknown', 'log': log, 'test_count': count}


class TopologyError(ValueError):
    """The pinned verification topology is missing or invalid."""


def _object(repo, revision, path):
    _path(path)
    result = subprocess.run(['git', '-C', str(repo), 'ls-tree', revision, '--', path], capture_output=True, check=False)
    expected = path.encode()
    lines = result.stdout.splitlines()
    if result.returncode or len(lines) != 1 or b'\t' not in lines[0]:
        raise TopologyError(f'missing object: {path}')
    meta, name = lines[0].split(b'\t', 1)
    if name != expected or not meta.startswith((b'100644 blob ', b'100755 blob ')):
        raise TopologyError(f'unsafe object: {path}')
    blob = meta.split()[2].decode('ascii')
    data = subprocess.run(['git', '-C', str(repo), 'cat-file', 'blob', blob], capture_output=True, check=False)
    if data.returncode or len(data.stdout) > 1024 * 1024:
        raise TopologyError(f'invalid object: {path}')
    return data.stdout


def _path(value):
    if not isinstance(value, str) or not value or '\\' in value or '\x00' in value:
        raise TopologyError('invalid path')
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in ('.', '..') for part in value.split('/')) or str(path) != value or value.startswith('-'):
        raise TopologyError(f'unsafe path: {value}')
    return value


def _table(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= value.keys() or value.keys() - set(required) - set(optional):
        raise TopologyError('invalid fields')
    return value


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise TopologyError('expected nonempty string')
    return value


def _list(value, nonempty=True):
    if not isinstance(value, list) or (nonempty and not value):
        raise TopologyError('expected list')
    for item in value:
        _text(item)
    if len(value) != len(set(value)):
        raise TopologyError('duplicate list item')
    return value


def _enum(value, allowed):
    if value not in allowed:
        raise TopologyError('unsupported value')


def _ids(items, fields, optional=()):
    if not isinstance(items, list) or not items:
        raise TopologyError('expected entries')
    ids = set()
    for item in items:
        _table(item, fields, optional)
        name = _text(item['id'])
        if name in ids:
            raise TopologyError('duplicate id')
        ids.add(name)
    return ids


def validate_topology(policy, adr, read_evidence):
    try:
        topology = tomllib.loads(policy.decode('utf-8'))
        adr_text = adr.decode('utf-8')
    except (UnicodeError, tomllib.TOMLDecodeError) as exc:
        raise TopologyError('invalid policy or ADR') from exc
    _table(topology, ('meta', 'receipt', 'reconciliation', 'runners', 'tiers', 'fallbacks', 'targets', 'equivalence_groups'))
    meta = _table(topology['meta'], ('schema', 'adr', 'provider', 'downgrade', 'mode'))
    if type(meta['schema']) is not int or meta['schema'] != 1:
        raise TopologyError('unsupported schema')
    _path(meta['adr'])
    _enum(meta['provider'], ('act-lite', 'act101', 'none'))
    _enum(meta['downgrade'], ('degrade', 'fail-closed'))
    _enum(meta['mode'], ('shadow',))
    receipt = _table(topology['receipt'], ('mode', 'bind', 'cache'))
    _enum(receipt['mode'], ('best-effort',))
    if set(_list(receipt['bind'])) != {'base', 'tree', 'topology'}:
        raise TopologyError('invalid receipt binding')
    _path(receipt['cache'])
    reconciliation = _table(topology['reconciliation'], ('strategy', 'max_attempts'))
    _enum(reconciliation['strategy'], ('manual',))
    if type(reconciliation['max_attempts']) is not int or reconciliation['max_attempts'] < 1:
        raise TopologyError('invalid retry count')
    anchors = {}
    for number, line in enumerate(adr_text.splitlines(), 1):
        match = re.match(r'^#{1,6}\s+(.+?)\s*#*\s*$', line)
        if match:
            key = '#' + re.sub(r'[^\w -]', '', match.group(1).lower()).replace(' ', '-')
            if key in anchors:
                raise TopologyError('ambiguous ADR anchor')
            anchors[key] = {'path': meta['adr'], 'line': number, 'heading': match.group(1)}
    for required in ('#context', '#decision', '#tier-justification', '#deferred-decisions', '#retirement-record'):
        if required not in anchors:
            raise TopologyError(f'missing ADR section {required}')
    def anchor(value):
        if not isinstance(value, str) or value not in anchors:
            raise TopologyError('missing ADR anchor')
    runners = _ids(topology['runners'], ('id', 'roots', 'targeted', 'full', 'target_format', 'test_mapping', 'adr'), ('count_format', 'nonempty_tests'))
    for runner in topology['runners']:
        _enum(runner.get('count_format', 'auto'), ('auto', 'python', 'rust', 'exit-code'))
        if not isinstance(runner.get('nonempty_tests', False), bool):
            raise TopologyError('nonempty_tests must be a boolean')
        for root in _list(runner['roots']):
            _path(root)
        for command in ('targeted', 'full'):
            for arg in _list(runner[command]):
                if '{' in arg or '}' in arg:
                    if command != 'targeted' or arg != '{target}':
                        raise TopologyError('unsupported placeholder')
        _enum(runner['target_format'], ('file',))
        mapping = runner['test_mapping']
        if not isinstance(mapping, dict) or not mapping:
            raise TopologyError('missing test mapping')
        for source, tests in mapping.items():
            _path(source)
            for test in _list(tests):
                _path(test)
        anchor(runner['adr'])
    tiers = _table(topology['tiers'], ('local', 'integration', 'async'))
    for name, tier in tiers.items():
        fields = ('execution', 'checks', 'kind', 'runners', 'trigger', 'provider', 'adr')
        _table(tier, fields + (('cadence',) if name == 'async' else ()))
        _enum(tier['execution'], ('manual', 'automatic'))
        _enum(tier['kind'], ('test', 'build', 'smoke'))
        _enum(tier['provider'], ('optional', 'required', 'none'))
        _text(tier['trigger'])
        _list(tier['checks'])
        if not set(_list(tier['runners'])) <= runners:
            raise TopologyError('unknown runner')
        if name == 'async':
            _text(tier['cadence'])
        anchor(tier['adr'])
    fallbacks = _table(topology['fallbacks'], ('full_local', 'integration'))
    for value in fallbacks.values():
        anchor(value)
    targets = _ids(topology['targets'], ('id', 'configuration'), ('argv',))
    configurations = {}
    for target in topology['targets']:
        configurations[target['id']] = _text(target['configuration'])
        if 'argv' in target:
            for arg in _list(target['argv']):
                if '{' in arg or '}' in arg:
                    raise TopologyError('unsupported placeholder')
    if not isinstance(topology['equivalence_groups'], list):
        raise TopologyError('expected entries')
    if topology['equivalence_groups']:
        _ids(topology['equivalence_groups'], ('id', 'targets', 'configuration', 'scope', 'evidence', 'assumptions', 'unknowns'))
    for group in topology['equivalence_groups']:
        members = _list(group['targets'])
        if len(members) < 2 or not set(members) <= targets:
            raise TopologyError('invalid group targets')
        scope = set(_list(group['scope']))
        config = _text(group['configuration'])
        if any(configurations[target] != config for target in members):
            raise TopologyError('configuration mismatch')
        _list(group['assumptions'], nonempty=False)
        if _list(group['unknowns'], nonempty=False):
            raise TopologyError('unknowns prevent equivalence')
        for path in _list(group['evidence']):
            _path(path)
            evidence = read_evidence(path)
            if not isinstance(evidence, bytes) or not evidence.strip():
                raise TopologyError('missing evidence')
            try:
                record = tomllib.loads(evidence.decode('utf-8'))
            except (UnicodeError, tomllib.TOMLDecodeError) as exc:
                raise TopologyError('malformed evidence') from exc
            _table(record, ('configuration', 'targets', 'scope', 'findings', 'platform_differences', 'unknowns'))
            if (record['configuration'] != config or set(_list(record['targets'])) != set(members)
                    or set(_list(record['scope'])) != scope):
                raise TopologyError('evidence does not cover group')
            if _list(record['platform_differences'], nonempty=False) or _list(record['unknowns'], nonempty=False):
                raise TopologyError('differences or unknowns prevent equivalence')
            findings = record['findings']
            if not isinstance(findings, list) or not findings:
                raise TopologyError('missing findings')
            for finding in findings:
                _table(finding, ('source', 'scope', 'targets', 'configuration', 'result'))
                source = _path(finding['source'])
                if not read_evidence(source):
                    raise TopologyError('missing finding source')
                if (set(_list(finding['scope'])) != scope or set(_list(finding['targets'])) != set(members)
                        or finding['configuration'] != config or finding['result'] != 'equivalent'):
                    raise TopologyError('conflicting finding')
    return topology, anchors


def changed_paths(repo, base, candidate):
    """Return both sides of renames, including deleted paths, without reading the worktree."""
    revisions = []
    for revision in (base, candidate):
        if not isinstance(revision, str) or not revision or revision.startswith('-'):
            raise TopologyError('invalid revision')
        result = subprocess.run(
            ['git', '-C', str(repo), 'rev-parse', '--verify', '--end-of-options', revision + '^{commit}'],
            capture_output=True, check=False,
        )
        if result.returncode:
            raise TopologyError('missing commit')
        revisions.append(result.stdout.strip().decode('ascii'))
    result = subprocess.run(
        ['git', '-C', str(repo), 'diff', '--no-renames', '--name-only', '-z', *revisions, '--'],
        capture_output=True, check=False,
    )
    if result.returncode:
        raise TopologyError('cannot compute changed paths')
    return sorted(os.fsdecode(path) for path in result.stdout.split(b'\0') if path)


def changed_records(repo, base, candidate):
    """Return change kinds and both paths of detected renames from pinned commits."""
    revisions = []
    for revision in (base, candidate):
        if not isinstance(revision, str) or not revision or revision.startswith('-'):
            raise TopologyError('invalid revision')
        result = subprocess.run(
            ['git', '-C', str(repo), 'rev-parse', '--verify', '--end-of-options', revision + '^{commit}'],
            capture_output=True, check=False,
        )
        if result.returncode:
            raise TopologyError('missing commit')
        revisions.append(result.stdout.strip().decode('ascii'))
    result = subprocess.run(
        ['git', '-C', str(repo), 'diff', '--find-renames', '--name-status', '-z', *revisions, '--'],
        capture_output=True, check=False,
    )
    if result.returncode:
        raise TopologyError('cannot compute changed records')
    fields = iter(result.stdout.split(b'\0')[:-1])
    records = []
    try:
        for raw_status in fields:
            status = raw_status.decode('ascii')[0]
            first = os.fsdecode(next(fields))
            if status in ('R', 'C'):
                records.append({'status': status, 'old_path': first, 'path': os.fsdecode(next(fields))})
            else:
                records.append({'status': status, 'path': first})
    except (StopIteration, UnicodeError, IndexError) as exc:
        raise TopologyError('invalid changed records') from exc
    return records


def load_topology(repo, base_ref):
    repo = Path(repo).resolve()
    if not isinstance(base_ref, str) or not base_ref or base_ref.startswith('-'):
        raise TopologyError('invalid base reference')
    resolved = subprocess.run(['git', '-C', str(repo), 'rev-parse', '--verify', '--end-of-options', base_ref + '^{commit}'], capture_output=True, text=True, check=False)
    if resolved.returncode:
        raise TopologyError('missing base commit')
    base = resolved.stdout.strip()
    tree_result = subprocess.run(['git', '-C', str(repo), 'rev-parse', '--verify', base + '^{tree}'], capture_output=True, text=True, check=False)
    if tree_result.returncode:
        raise TopologyError('missing base tree')
    policy = _object(repo, base, '.zygo/verification.toml')
    try:
        parsed = tomllib.loads(policy.decode('utf-8'))
        adr_path = parsed['meta']['adr']
    except (UnicodeError, tomllib.TOMLDecodeError, KeyError, TypeError) as exc:
        raise TopologyError('invalid policy') from exc
    adr = _object(repo, base, adr_path)
    topology, anchors = validate_topology(policy, adr, lambda path: _object(repo, base, path))
    return {'base': base, 'tree': tree_result.stdout.strip(), 'policy_hash': hashlib.sha256(policy).hexdigest(), 'topology': topology, 'adr_anchors': anchors}


def _resolve(repo, revision, kind):
    if not isinstance(revision, str) or not revision or revision.startswith('-'):
        raise TopologyError('invalid revision')
    result = subprocess.run(
        ['git', '-C', str(repo), 'rev-parse', '--verify', '--end-of-options', revision + '^{' + kind + '}'],
        capture_output=True, text=True, check=False,
    )
    if result.returncode:
        raise TopologyError('missing ' + kind)
    return result.stdout.strip()


def impact(repo, paths, executable=None):
    """Return verified dependents, or an explicit unknown when evidence is incomplete."""
    unknown = {'status': 'unknown', 'files': [], 'reason': 'impact evidence unavailable or incomplete'}
    if not paths:
        return unknown
    argv = [executable or 'act-lite', '--workspace', str(repo), 'analyze', 'impact',
            '--include-tests', '--limit', '1000', '--max-depth', '1000']
    for path in paths:
        argv.extend(['--focus', path])
    try:
        result = subprocess.run(argv, cwd=repo, capture_output=True, text=True, check=False, timeout=60)
        if result.returncode:
            return unknown
        data = json.loads(result.stdout)
        details = data['details']
        incomplete = data['incomplete']
        counts = incomplete['counts']
        findings = data['findings']
        if (data['analysis'] != 'impact' or data['complete'] is not True
                or data['truncated'] is not False or incomplete['truncated'] is not False
                or not isinstance(findings, list) or type(data['total']) is not int
                or data['total'] != len(findings) or data['total'] > 1000
                or data['status'] != ('findings' if findings else 'no_findings')
                or details['focus_total'] != len(paths) or details['focus'] != paths
                or details['focus_not_analyzed_total'] != 0 or details['focus_not_analyzed'] != []
                or details['focus_files_not_analyzed_total'] != 0
                or details['focus_files_not_analyzed'] != []
                or details['max_depth'] != 1000
                or any(type(counts[key]) is not int or counts[key] != 0
                       for key in ('skipped_files', 'parse_failures', 'unresolved', 'limits_hit', 'failed_inputs'))
                or any(incomplete[key] != [] for key in ('skipped_files', 'parse_failures', 'unresolved', 'limits_hit'))
                or details['relationships']['unresolved'] != 0):
            return unknown
        files = []
        for finding in findings:
            file = finding['file']
            if (not isinstance(file, str) or not file or finding['reaches'] not in paths
                    or type(finding['depth']) is not int or not 0 < finding['depth'] < 1000):
                return unknown
            _path(file)
            files.append(file)
        if len(files) != len(set(files)):
            return unknown
        return {'status': 'complete', 'files': sorted(files)}
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
        return unknown


def _within(path, root):
    return path == root or path.startswith(root.rstrip('/') + '/')


def _configuration(path):
    name = Path(path).name.lower()
    return (name.startswith('.') or name.endswith(('.toml', '.yaml', '.yml', '.json', '.ini', '.cfg', '.lock'))
            or name in ('makefile', 'dockerfile', 'cargo.lock', 'gemfile', 'package-lock.json', 'yarn.lock'))


def select_runners(repo, runners, paths, changes, evidence):
    """Select explicit mapped tests; fall back whenever coverage is uncertain."""
    affected = sorted(set(paths) | set(evidence['files']))
    coverage = {runner['id']: [path for path in affected
                if any(_within(path, root) for root in runner.get('roots', []))]
                for runner in runners}
    uncovered = not paths or not affected or any(not any(path in coverage[r['id']] for r in runners)
                                    for path in affected)
    if uncovered:
        selected = runners
    else:
        selected = [runner for runner in runners if coverage[runner['id']]]
    recommendations = []
    for runner in selected:
        relevant = coverage[runner['id']]
        unsafe = (uncovered or evidence['status'] != 'complete'
                  or any(change['status'] not in ('A', 'M') for change in changes)
                  or any(_configuration(path) for path in relevant))
        tests = set()
        for path in relevant:
            matches = [mapped for root, mapped in runner.get('test_mapping', {}).items()
                       if _within(path, root)]
            if not matches:
                unsafe = True
            for mapped in matches:
                tests.update(mapped)
        for test in tests:
            file = (Path(repo) / test).resolve()
            if not file.is_relative_to(Path(repo).resolve()) or not file.is_file():
                unsafe = True
        targeted = runner.get('targeted', [])
        if not tests or targeted.count('{target}') != 1 or runner.get('target_format') != 'file':
            unsafe = True
        if unsafe:
            reason = ('empty diff or uncovered paths' if uncovered else
                      'impact evidence incomplete; cross-runner dependents unknown' if evidence['status'] != 'complete' else
                      'coverage or impact is uncertain')
            recommendations.append({'runner': runner['id'], 'argv': runner['full'],
                                    'reason': reason})
        else:
            for test in sorted(tests):
                recommendations.append({'runner': runner['id'],
                    'argv': [test if arg == '{target}' else arg for arg in targeted],
                    'test': test, 'reason': 'explicit test mapping'})
    return recommendations


def target_plan(topology, recommendations, impact_result, policy_commit, candidate):
    """Group only tests supported by evidence pinned to the candidate itself."""
    targets = [target['id'] for target in topology['targets']]
    configurations = {target['id']: target.get('configuration') for target in topology['targets']}
    tests = []
    unknowns = set()
    for recommendation in recommendations:
        remaining = list(targets)
        eligible = (policy_commit == candidate and impact_result['status'] == 'complete'
                    and recommendation.get('test') is not None)
        if eligible:
            for group in topology.get('equivalence_groups', []):
                members = group['targets']
                if recommendation['test'] not in group['scope'] or not set(members) <= set(remaining):
                    continue
                tests.append({**recommendation, 'target': members[0], 'covered_targets': list(members),
                              'configuration': group['configuration'], 'evidence': group['evidence'],
                              'assumptions': group['assumptions'],
                              'reason': 'validated candidate-pinned equivalence evidence'})
                remaining = [target for target in remaining if target not in members]
        if remaining:
            reason = 'equivalence evidence does not cover the selected candidate and test scope'
            unknowns.add(reason)
            for target in remaining:
                tests.append({**recommendation, 'target': target, 'covered_targets': [target],
                              'configuration': configurations[target],
                              'reason': '; '.join(filter(None, (recommendation.get('reason'), reason)))})
    def artifacts(kind):
        return [{'target': target, 'configuration': configurations[target],
                 'reason': f'{kind} required separately for each target'} for target in targets]
    return {'tests': tests, 'builds': artifacts('build'), 'smoke': artifacts('smoke'),
            'unknowns': sorted(unknowns)}


def plan(repo, base_ref, candidate, policy_ref=None, act_lite=None):
    """Return a plan based on verified impact and explicit test mappings."""
    repo = Path(repo).resolve()
    base = _resolve(repo, base_ref, 'commit')
    candidate = _resolve(repo, candidate, 'commit')
    if _resolve(repo, 'HEAD', 'commit') != candidate:
        raise TopologyError('checkout does not match candidate')
    status = subprocess.run(['git', '-C', str(repo), 'status', '--porcelain', '--untracked-files=all'],
                            capture_output=True, check=False)
    if status.returncode or status.stdout:
        raise TopologyError('candidate checkout is not clean')
    ancestry = subprocess.run(['git', '-C', str(repo), 'merge-base', '--is-ancestor', base, candidate],
                              capture_output=True, check=False)
    if ancestry.returncode:
        raise TopologyError('base is not an ancestor of candidate')
    tree = _resolve(repo, candidate, 'tree')
    policy = load_topology(repo, policy_ref if policy_ref is not None else base)
    topology = policy['topology']
    paths = changed_paths(repo, base, candidate)
    meta = topology.get('meta', {'provider': 'act-lite', 'downgrade': 'degrade'})
    impact_result = (impact(repo, paths, act_lite) if meta['provider'] == 'act-lite'
                     else {'status': 'unknown', 'files': [], 'reason': 'impact provider unavailable'})
    if paths and impact_result['status'] != 'complete' and meta['downgrade'] == 'fail-closed':
        raise TopologyError('impact provider unavailable or incomplete')
    changes = changed_records(repo, base, candidate)
    recommendations = select_runners(repo, topology['runners'], paths, changes, impact_result)
    target_checks = target_plan(topology, recommendations, impact_result, policy['base'], candidate)
    if paths and impact_result['status'] != 'complete':
        target_checks['unknowns'].append('cross-runner dependents are unknown because impact evidence is incomplete')
    targets = {target['id']: target for target in topology['targets']}
    runners = {runner['id']: runner for runner in topology['runners']}
    for check in target_checks['tests']:
        target = targets[check['target']]
        if 'argv' in target:
            check['argv'] = target['argv'] + check['argv']
            check['explicit_target'] = True
        check['count_format'] = runners[check['runner']].get('count_format', 'auto')
        check['nonempty_tests'] = runners[check['runner']].get('nonempty_tests', False)
    return {
        'bindings': {'base': base, 'candidate': candidate, 'tree': tree,
                     'policy': policy['base'], 'policy_hash': policy['policy_hash']},
        'changed_paths': paths,
        'impact': impact_result,
        'changes': changes,
        'recommendations': recommendations,
        'targets': [target['id'] for target in topology['targets']],
        'target_checks': target_checks,
        'unknowns': target_checks['unknowns'],
    }


def _clean_candidate(repo, candidate, base_ref, base, policy_ref, policy):
    status = subprocess.run(['git', '-C', str(repo), 'status', '--porcelain', '--untracked-files=all'],
                            capture_output=True, check=False)
    return (not status.returncode and not status.stdout
            and _resolve(repo, 'HEAD', 'commit') == candidate
            and _resolve(repo, base_ref, 'commit') == base
            and _resolve(repo, policy_ref, 'commit') == policy)


def verify(repo, policy_ref, base_ref, candidate, log_dir, act_lite=None, ci=False, approve_full=False):
    result = {'schema': 1, 'policy_digest': None, 'tree': None, 'result': 'unknown',
              'selection': 'full', 'reason': '', 'failed': [], 'logs': []}
    selection_reasons = []
    if ci:
        result['reason'] = 'CI execution requires an isolated runner'
        return result
    try:
        repo = Path(repo).resolve()
        log_dir = Path(log_dir).resolve()
        if log_dir.is_relative_to(repo):
            raise TopologyError('log directory must be outside the checkout')
        selected = plan(repo, base_ref, candidate, policy_ref, act_lite)
        bindings = selected['bindings']
        result['policy_digest'] = bindings['policy_hash']
        result['tree'] = bindings['tree']
        checks = selected['target_checks']['tests']
        if not checks:
            result['reason'] = 'no test checks selected'
            return result
        full = any('test' not in check for check in checks)
        selection_reasons = sorted({check['reason'] for check in checks if 'test' not in check and check.get('reason')})
        if full and not approve_full:
            result['reason'] = 'full test scope requires separate approval'
            return result
        result['selection'] = 'full' if full else 'mapped'
        if any(check['configuration'] != 'default' and not check.get('explicit_target') for check in checks):
            result['reason'] = 'unsupported target configuration'
            return result
        # A target name alone does not specify how to run that target.
        if len(selected['targets']) > 1 and any(len(check['covered_targets']) == 1 and not check.get('explicit_target') for check in checks):
            result['reason'] = 'target-specific execution is unsupported'
            return result
        if not _clean_candidate(repo, bindings['candidate'], base_ref, bindings['base'], policy_ref, bindings['policy']):
            raise TopologyError('candidate or base changed before execution')
        log_dir.mkdir(parents=True, exist_ok=True)
        statuses = []
        unknown_reasons = []
        deadline = time.monotonic() + 300
        for index, check in enumerate(checks):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                statuses.append('unknown')
                unknown_reasons.append('verification time budget exhausted')
                break
            options = {'timeout': remaining}
            if check.get('count_format', 'auto') != 'auto':
                options['count_format'] = check['count_format']
            if check.get('nonempty_tests', False):
                options['nonempty_tests'] = True
            execution = execute_local(check['argv'], repo, **options)
            file = log_dir / f'verification-{index}.log'
            file.write_bytes(execution['log'])
            result['logs'].append({'runner': check['runner'], 'file': file.name})
            statuses.append(execution['status'])
            if execution['status'] == 'unknown' and execution.get('reason'):
                unknown_reasons.append(execution['reason'])
            if execution['status'] == 'failed':
                result['failed'].append(check['runner'])
        if not _clean_candidate(repo, bindings['candidate'], base_ref, bindings['base'], policy_ref, bindings['policy']):
            raise TopologyError('candidate or base changed during execution')
        result['result'] = ('failed' if 'failed' in statuses else
                            'unknown' if 'unknown' in statuses else 'passed')
        result['reason'] = {'passed': 'all selected tests passed', 'failed': 'selected tests failed',
                            'unknown': 'test execution or count is unknown'}[result['result']]
        if unknown_reasons:
            result['reason'] += '; ' + '; '.join(sorted(set(unknown_reasons)))
    except (TopologyError, OSError, ValueError) as exc:
        result['result'] = 'unknown'
        result['reason'] = str(exc)
    finally:
        if selection_reasons:
            result['reason'] += '; full selection: ' + '; '.join(selection_reasons)
    return result


def inspect_receipt(repo, base_ref, candidate, input_path, policy_ref=None):
    """Inspect advisory receipt data; matching data never authorizes a skip."""
    result = {'status': 'unknown', 'reason': '', 'trusted': False, 'skip': False}
    try:
        repo = Path(repo).resolve()
        base = _resolve(repo, base_ref, 'commit')
        candidate = _resolve(repo, candidate, 'commit')
        tree = _resolve(repo, candidate, 'tree')
        policy = load_topology(repo, policy_ref if policy_ref is not None else base)
        ancestry = subprocess.run(['git', '-C', str(repo), 'merge-base', '--is-ancestor', base, candidate],
                                  capture_output=True, check=False)
        if ancestry.returncode:
            raise TopologyError('base is not an ancestor of candidate')
        try:
            with open(input_path, 'rb') as source:
                raw = source.read(65537)
        except FileNotFoundError:
            result['reason'] = 'missing receipt'
            return result
        if len(raw) > 65536:
            raise ValueError('receipt exceeds size limit')
        def unique_pairs(pairs):
            obj = {}
            for key, value in pairs:
                if key in obj:
                    raise ValueError('duplicate receipt field')
                obj[key] = value
            return obj
        receipt = json.loads(raw, object_pairs_hook=unique_pairs)
        fields = {'schema', 'base', 'tree', 'policy_hash', 'provider', 'gates', 'custody'}
        if not isinstance(receipt, dict) or set(receipt) != fields or type(receipt['schema']) is not int or receipt['schema'] != 1:
            raise ValueError('invalid receipt schema')
        if any(not isinstance(receipt[k], str) or not receipt[k] for k in ('base', 'tree', 'policy_hash', 'provider')):
            raise ValueError('invalid receipt bindings')
        custody = receipt['custody']
        if (not isinstance(custody, dict) or set(custody) != {'work_unit', 'intent', 'workspace'}
                or any(not isinstance(v, str) or not v for v in custody.values())):
            raise ValueError('invalid receipt custody')
        gates = receipt['gates']
        if (not isinstance(gates, list) or not gates or any(
                not isinstance(g, dict) or set(g) != {'check', 'status'}
                or not isinstance(g['check'], str) or not g['check']
                or g['status'] not in ('passed', 'failed', 'unknown') for g in gates)):
            raise ValueError('invalid receipt gates')
        expected = {'base': base, 'tree': tree, 'policy_hash': policy['policy_hash'],
                    'provider': policy['topology']['meta']['provider']}
        stale = [key for key, value in expected.items() if receipt[key] != value]
        result['status'] = 'stale' if stale else 'matching-but-untrusted'
        result['reason'] = 'stale bindings: ' + ', '.join(stale) if stale else 'receipt has no trusted attestation'
        result['checks'] = gates
        payload = json.dumps(receipt, sort_keys=True, separators=(',', ':')).encode()
        result['trailer'] = 'Zygo-Receipt: ' + base64.b64encode(payload).decode('ascii')
        # Cache only when Git already ignores this path; never change ignore policy.
        cache = repo / '.zygo/cache/last-receipt.json'
        ignored = subprocess.run(['git', '-C', str(repo), 'check-ignore', '-q', '--',
                                  '.zygo/cache/last-receipt.json'], capture_output=True, check=False)
        result['cached'] = False
        if ignored.returncode == 0 and cache.resolve().is_relative_to(repo):
            try:
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_bytes(payload + b'\n')
                result['cached'] = True
            except OSError:
                pass
    except (TopologyError, OSError, ValueError, TypeError, UnicodeError) as exc:
        result['reason'] = str(exc)
    return result


def _snapshot_impact(repo, revision, paths, executable=None):
    if not paths:
        return {'status': 'complete', 'files': []}
    try:
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / 'snapshot.tar'
            with archive.open('wb') as output:
                result = subprocess.run(['git', '-C', str(repo), 'archive', '--format=tar', revision],
                                        stdout=output, stderr=subprocess.PIPE, check=False, timeout=60)
            if result.returncode or archive.stat().st_size > 256 * 1024 * 1024:
                raise ValueError('snapshot unavailable or too large')
            snapshot = Path(directory) / 'tree'
            snapshot.mkdir()
            with tarfile.open(archive) as source:
                members = source.getmembers()
                if any(not (item.isfile() or item.isdir()) for item in members):
                    raise ValueError('snapshot contains links or special files')
                source.extractall(snapshot, filter='data')
            return impact(snapshot, paths, executable)
    except (OSError, ValueError, tarfile.TarError, subprocess.SubprocessError):
        return {'status': 'unknown', 'files': [], 'reason': 'snapshot impact unavailable'}


def _custody_claims(repo, previous, base):
    try:
        result = subprocess.run(['git', '-C', str(repo), 'log', '--format=%H%x00%B%x00',
                                 previous + '..' + base], capture_output=True, check=False, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return []
    if result.returncode or len(result.stdout) > 1024 * 1024:
        return []
    fields = result.stdout.split(b'\0')
    claims = []
    for index in range(0, len(fields) - 1, 2):
        commit = fields[index].strip().decode('ascii', errors='replace')
        message = fields[index + 1].decode('utf-8', errors='replace')
        for encoded in re.findall(r'(?m)^Zygo-Receipt: ([A-Za-z0-9+/=]+)\s*$', message):
            try:
                if len(encoded) > 87384:
                    continue
                receipt = json.loads(base64.b64decode(encoded, validate=True))
                custody = receipt['custody']
                if (isinstance(custody, dict) and set(custody) == {'work_unit', 'intent', 'workspace'}
                        and all(isinstance(value, str) and value for value in custody.values())):
                    claims.append({'commit': commit, 'custody': custody, 'trusted': False})
            except (ValueError, TypeError, KeyError):
                continue
    return claims


def reconcile(repo, base_ref, candidate, previous_base, act_lite=None):
    """Compare immutable histories without changing the checkout or authorizing Git actions."""
    repo = Path(repo).resolve()
    base = _resolve(repo, base_ref, 'commit')
    candidate = _resolve(repo, candidate, 'commit')
    previous = _resolve(repo, previous_base, 'commit')
    policy = load_topology(repo, base)
    old_policy = load_topology(repo, previous)
    adr = policy['topology']['meta']['adr']
    old_adr = old_policy['topology']['meta']['adr']
    drift = (policy['policy_hash'] != old_policy['policy_hash'] or adr != old_adr
             or _object(repo, base, adr) != _object(repo, previous, old_adr))
    ancestry = [subprocess.run(['git', '-C', str(repo), 'merge-base', '--is-ancestor', previous, rev],
                               capture_output=True, check=False).returncode for rev in (base, candidate)]
    if any(code not in (0, 1) for code in ancestry):
        raise TopologyError('cannot determine ancestry')
    winning = changed_paths(repo, previous, base)
    own = changed_paths(repo, previous, candidate)
    winner_impact = _snapshot_impact(repo, base, winning, act_lite)
    self_impact = _snapshot_impact(repo, candidate, own, act_lite)
    intersection = sorted((set(winning) | set(winner_impact['files'])) &
                          (set(own) | set(self_impact['files'])))
    unknowns = []
    if any(ancestry):
        unknowns.append('previous base is not an ancestor of both histories')
    if drift:
        unknowns.append('verification topology drift')
    if any(item['status'] != 'complete' for item in (winner_impact, self_impact)):
        unknowns.append('impact evidence incomplete')
    status = 'unknown' if unknowns else ('overlap' if intersection else 'disjoint')
    return {'status': status, 'bindings': {'base': base, 'candidate': candidate, 'previous_base': previous},
            'winning': {'changed': winning, 'impact': winner_impact},
            'self': {'changed': own, 'impact': self_impact}, 'intersection': intersection,
            'topology_drift': drift, 'custody_claims': _custody_claims(repo, previous, base),
            'unknowns': unknowns, 'max_attempts': policy['topology']['reconciliation']['max_attempts'],
            'advice': ('Escalate to the operator.' if status == 'unknown' else
                       'Review overlapping paths and untrusted intent claims.' if status == 'overlap' else
                       'Candidate is disjoint; a clean rebase and fresh verification are still required.')}


def render(topology_path, adr_path, output):
    """Write inactive shadow proposals without changing existing files."""
    topology_path = Path(topology_path).resolve(strict=True)
    root = topology_path.parent.parent.resolve()
    if topology_path.parent.name != '.zygo':
        raise TopologyError('topology must be inside .zygo')

    def read_file(path):
        resolved = (root / _path(path)).resolve(strict=True)
        if not resolved.is_relative_to(root) or not resolved.is_file():
            raise TopologyError('unsafe proposal reference')
        data = resolved.read_bytes()
        if len(data) > 1024 * 1024:
            raise TopologyError('proposal reference too large')
        return data

    policy = topology_path.read_bytes()
    parsed = tomllib.loads(policy.decode('utf-8'))
    expected_adr = (root / _path(parsed['meta']['adr'])).resolve(strict=True)
    if Path(adr_path).resolve(strict=True) != expected_adr:
        raise TopologyError('ADR path does not match topology')
    topology, anchors = validate_topology(policy, read_file(parsed['meta']['adr']), read_file)
    details = {'targets': topology['targets'], 'equivalence_groups': topology['equivalence_groups'],
               'fallbacks': topology['fallbacks'], 'tiers': topology['tiers'], 'adr_anchors': anchors,
               'safeguards': 'Retain all existing checks, separate builds and smoke checks for every shipped target. Differing or unknown semantics require affected-target checks; if affected targets are unknown, check all applicable targets.'}
    notes = '# Proposal details: ' + json.dumps(details, sort_keys=True, separators=(',', ':')) + '\n'
    integration = '''# Inactive proposal: review before installing; existing required checks remain unchanged.
name: Verification shadow proposal
on:
  workflow_dispatch:
    inputs:
      candidate:
        description: Candidate commit SHA (optional)
        required: false
        type: string
permissions:
  contents: read
jobs:
  shadow-plan:
    if: github.ref == format('refs/heads/{0}', github.event.repository.default_branch)
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683
        with:
          fetch-depth: 0
          persist-credentials: false
      - name: Plan using trusted default branch code
        env:
          CANDIDATE: ${{ inputs.candidate }}
        run: |
          base="$(git rev-parse HEAD)"
          candidate="${CANDIDATE:-$base}"
          case "$candidate" in *[!0-9a-f]*|'') exit 1;; esac
          test "${#candidate}" -eq 40
          git worktree add --detach "$RUNNER_TEMP/candidate" "$candidate"
          python3 "$GITHUB_WORKSPACE/plugin/skills/ci-verify/scripts/verification.py" plan --repo "$RUNNER_TEMP/candidate" --base-ref "$base" --policy-ref "$base" --candidate "$candidate" --act-lite /usr/local/bin/act-lite
'''
    async_proposal = '''# Inactive async proposal; no event or runnable job is installed.
# Subject to approval: full sweep and end-to-end checks, correlated with the merged
# commit. Receipts are untrusted hints and never waive checks. Preserve all existing
# workflows and run builds and smoke checks separately for every shipped target.
# Use the trusted default-branch runtime plan interface before any approved sweep:
# python3 plugin/skills/ci-verify/scripts/verification.py plan --repo . --base-ref "$base" --policy-ref "$base" --candidate "$merged_commit"
'''
    destination = Path(output)
    destination.mkdir(parents=True, exist_ok=True)
    files = {'integration.yml.disabled': notes + integration, 'async.yml.disabled': notes + async_proposal}
    created = []
    try:
        for name, content in files.items():
            path = destination / name
            with path.open('x', encoding='utf-8', newline='\n') as stream:
                created.append(path)
                stream.write(content)
    except OSError:
        for path in created:
            path.unlink()
        raise
    return {'files': sorted(files), 'status': 'proposed'}


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command', required=True)
    command = sub.add_parser('plan')
    command.add_argument('--repo', required=True)
    command.add_argument('--base-ref', required=True)
    command.add_argument('--candidate', required=True)
    command.add_argument('--policy-ref')
    command.add_argument('--act-lite')
    command = sub.add_parser('verify')
    command.add_argument('--repo', required=True)
    command.add_argument('--base-ref', required=True)
    command.add_argument('--candidate', required=True)
    command.add_argument('--policy-ref', required=True)
    command.add_argument('--log-dir', required=True)
    command.add_argument('--act-lite')
    command.add_argument('--ci', action='store_true')
    command.add_argument('--approve-full', action='store_true')
    command = sub.add_parser('receipt')
    command.add_argument('--repo', required=True)
    command.add_argument('--base-ref', required=True)
    command.add_argument('--candidate', required=True)
    command.add_argument('--policy-ref')
    command.add_argument('--input', required=True)
    command = sub.add_parser('reconcile')
    command.add_argument('--repo', required=True)
    command.add_argument('--base-ref', required=True)
    command.add_argument('--candidate', required=True)
    command.add_argument('--previous-base', required=True)
    command.add_argument('--act-lite')
    command = sub.add_parser('render')
    command.add_argument('--topology', required=True)
    command.add_argument('--adr', required=True)
    command.add_argument('--output', required=True)
    args = parser.parse_args()
    if args.command == 'render':
        try:
            result = render(args.topology, args.adr, args.output)
        except (TopologyError, OSError, UnicodeError, tomllib.TOMLDecodeError, KeyError, TypeError) as exc:
            print(json.dumps({'error': str(exc)}))
            return 1
        print(json.dumps(result, sort_keys=True))
        return 0
    if args.command == 'reconcile':
        try:
            result = reconcile(args.repo, args.base_ref, args.candidate, args.previous_base, args.act_lite)
        except TopologyError as exc:
            print(json.dumps({'error': str(exc)}))
            return 1
        print(json.dumps(result, sort_keys=True))
        return 0
    if args.command == 'receipt':
        result = inspect_receipt(args.repo, args.base_ref, args.candidate, args.input, args.policy_ref)
        print(json.dumps(result, sort_keys=True))
        return 0 if result['status'] == 'matching-but-untrusted' else 1
    if args.command == 'verify':
        result = verify(args.repo, args.policy_ref, args.base_ref, args.candidate,
                        args.log_dir, args.act_lite, args.ci, args.approve_full)
        print(json.dumps(result, sort_keys=True))
        return 0 if result['result'] == 'passed' and not result['failed'] else 1
    try:
        result = plan(args.repo, args.base_ref, args.candidate, args.policy_ref, args.act_lite)
    except TopologyError as exc:
        print(json.dumps({'error': str(exc)}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
