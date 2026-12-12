#!/usr/bin/env python3
"""Plan, run, or score the Claude Code skill-selection checks."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / 'claude-code' / 'skills'
CATALOG = ROOT / 'evals' / 'triggers.jsonl'


def read_catalog(path):
    rows = []
    seen = set()
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if not isinstance(row, dict):
            raise ValueError('each trigger row must be an object')
        case_id, prompt = row.get('id'), row.get('prompt')
        expected, forbidden = row.get('expect'), row.get('must_not')
        if not isinstance(case_id, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', case_id) or case_id in seen:
            raise ValueError(f'invalid or duplicate trigger id: {case_id!r}')
        if not isinstance(prompt, str) or not prompt.strip() or 'expect' not in row:
            raise ValueError(f'{case_id}: a prompt and expect are required')
        if (expected is not None and not isinstance(expected, str)) or not isinstance(forbidden, list):
            raise ValueError(f'{case_id}: invalid expect or must_not')
        if not isinstance(row.get('manual', False), bool):
            raise ValueError(f'{case_id}: manual must be boolean')
        skills = ([expected] if expected is not None else []) + forbidden
        if any(not isinstance(name, str) or not re.fullmatch(r'yb-[a-z0-9-]+', name)
               or not (SKILLS / name / 'SKILL.md').is_file() for name in skills):
            raise ValueError(f'{case_id}: unknown skill')
        if len(set(skills)) != len(skills):
            raise ValueError(f'{case_id}: conflicting or repeated skill')
        seen.add(case_id)
        rows.append(row)
    if not rows:
        raise ValueError('trigger catalog is empty')
    return rows


def score(rows, folder):
    results = []
    for row in rows:
        case_id = row['id']
        if row.get('manual'):
            results.append({'id': case_id, 'status': 'manual_pending', 'observed': [], 'forbidden': []})
            continue
        loaded, completed = set(), False
        try:
            for line in (folder / f'{case_id}.jsonl').read_text(encoding='utf-8').splitlines():
                if not line.strip():
                    continue
                event = json.loads(line)
                if event.get('type') == 'result':
                    completed = event.get('is_error') is False
                if event.get('type') != 'assistant':
                    continue
                for block in event.get('message', {}).get('content', []):
                    if block.get('type') == 'tool_use' and block.get('name') == 'Skill':
                        name = block.get('input', {}).get('skill')
                        if isinstance(name, str):
                            loaded.add(name)
            exit_file = folder / f'{case_id}.run.json'
            if exit_file.exists() and json.loads(exit_file.read_text(encoding='utf-8'))['exit'] != 0:
                completed = False
        except (OSError, ValueError, AttributeError, TypeError, KeyError):
            completed = False
        forbidden = sorted(loaded.intersection(row['must_not']))
        hit = row['expect'] is None or row['expect'] in loaded
        status = ('passed' if hit and not forbidden else 'failed') if completed else 'incomplete'
        results.append({'id': case_id, 'status': status, 'observed': sorted(loaded), 'forbidden': forbidden})
    return results


def execute(rows, args):
    binary = shutil.which(args.claude)
    if binary is None:
        raise ValueError('Claude CLI is missing')
    version = subprocess.run([binary, '--version'], check=True, text=True,
                             capture_output=True, timeout=10).stdout.strip()
    if not version:
        raise ValueError('Claude CLI did not report a version')
    command = [binary, '--print', '--output-format', 'stream-json', '--verbose',
               '--setting-sources', 'project', '--strict-mcp-config',
               '--disallowedTools', 'mcp__*', '--tools', 'Skill', '--no-session-persistence',
               '--model', args.model, '--effort', args.effort,
               '--max-budget-usd', str(args.max_budget_usd)]
    args.folder.mkdir(parents=True)
    (args.folder / 'catalog.jsonl').write_text(
        ''.join(json.dumps(row) + '\n' for row in rows), encoding='utf-8')
    skills_hash = {p.relative_to(SKILLS).as_posix(): sha256(p.read_bytes()).hexdigest()
                   for p in sorted(SKILLS.rglob('*')) if p.is_file()}
    (args.folder / 'run_metadata.json').write_text(json.dumps({
        'host': version, 'model': args.model, 'effort': args.effort, 'command': command,
        'timeout_seconds': args.timeout, 'skills_files': skills_hash,
        'harness_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
    }, indent=2) + '\n', encoding='utf-8')
    for row in rows:
        if row.get('manual'):
            continue
        case_id = row['id']
        with tempfile.TemporaryDirectory(prefix='yb-trigger-') as temporary:
            sandbox = Path(temporary)
            shutil.copytree(SKILLS, sandbox / '.claude' / 'skills')
            with (args.folder / f'{case_id}.jsonl').open('w', encoding='utf-8') as out, \
                 (args.folder / f'{case_id}.stderr').open('w', encoding='utf-8') as err:
                start = monotonic()
                try:
                    exit_code = subprocess.run(command, input=row['prompt'], text=True,
                                               cwd=sandbox, stdout=out, stderr=err,
                                               check=False, timeout=args.timeout).returncode
                except subprocess.TimeoutExpired:
                    exit_code = 'timeout'
                except OSError as error:
                    err.write(str(error) + '\n')
                    exit_code = 'launch failure'
        (args.folder / f'{case_id}.run.json').write_text(json.dumps({
            'exit': exit_code, 'duration_seconds': monotonic() - start,
        }) + '\n', encoding='utf-8')
    return score(rows, args.folder)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    for mode in ('plan', 'score', 'run'):
        sub = modes.add_parser(mode)
        sub.add_argument('--catalog', type=Path)
        sub.add_argument('--case', action='append', help='Select a trigger ID; can be repeated')
        if mode != 'plan':
            sub.add_argument('folder', type=Path)
    run = modes.choices['run']
    run.add_argument('--claude', default='claude')
    run.add_argument('--model', required=True)
    run.add_argument('--effort', required=True)
    run.add_argument('--max-budget-usd', type=float, required=True, help='Estimated cap per invocation')
    run.add_argument('--timeout', type=int, default=90)
    args = parser.parse_args(argv)
    try:
        catalog = args.catalog
        if catalog is None and args.mode == 'score' and (args.folder / 'catalog.jsonl').is_file():
            catalog = args.folder / 'catalog.jsonl'
        rows = read_catalog(catalog or CATALOG)
        if args.case:
            unknown = set(args.case) - {row['id'] for row in rows}
            if unknown:
                raise ValueError(f'unknown case IDs: {sorted(unknown)}')
            rows = [row for row in rows if row['id'] in args.case]
        if args.mode == 'plan':
            print(json.dumps(rows, indent=2))
            return 0
        if args.mode == 'run':
            if not math.isfinite(args.max_budget_usd) or args.max_budget_usd <= 0 or args.timeout <= 0:
                raise ValueError('budget and timeout must be positive and finite')
            report = execute(rows, args)
        else:
            report = score(rows, args.folder)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))
    return int(any(row['status'] not in {'passed', 'manual_pending'} for row in report))


if __name__ == '__main__':
    raise SystemExit(main())
