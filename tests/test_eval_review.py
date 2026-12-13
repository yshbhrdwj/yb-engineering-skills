"""Exercise the review's eval gates without running a paid model."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class EvalReviewTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def run_script(self, name, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / 'scripts' / name), *map(str, args)],
            cwd=self.root, capture_output=True, text=True, check=False,
        )

    def test_token_gate_requires_cost_evidence_and_allows_quality_improvement(self):
        case = self.root / 'case-rep1'
        checks = ['Find the missing guard', 'Leave the clean guard alone']
        case.mkdir()
        (case / 'eval_metadata.json').write_text(json.dumps({
            'acceptance_version': 2, 'max_tokens_delta': 10, 'assertions': checks,
        }))
        for arm, tokens in [('with_skill', 120), ('without_skill', 100)]:
            folder = case / arm
            (folder / 'outputs').mkdir(parents=True)
            (folder / 'transcript.md').write_text('Model did a review')
            (folder / 'outputs/report.md').write_text('Review results')
            (folder / 'timing.json').write_text(json.dumps({'total_tokens': tokens}))
            (folder / 'run_metadata.json').write_text(json.dumps(dict(
                host='host@1', model='model-1', effort='high', harness_revision='a',
                fixture_revision='b', tool_policy='c',
            )))

        def grade(arm, first, version=2):
            (case / arm / 'grading.json').write_text(json.dumps({
                'acceptance_version': version,
                'expectations': [
                    {'text': checks[0], 'kind': 'seeded_defect', 'passed': first},
                    {'text': checks[1], 'kind': 'trap', 'passed': True},
                ],
            }))

        def summary():
            run = self.run_script('summarize_evals.py', self.root, '--baseline',
                                  'without_skill', '--check-token-budget')
            self.assertTrue(run.stdout, run.stderr)
            return run.returncode, json.loads(run.stdout)

        grade('with_skill', True)
        grade('without_skill', True)
        status, report = summary()
        self.assertEqual(status, 1)
        self.assertEqual(report['token_budget']['failed'], 1)
        self.assertEqual(report['quality']['new']['seeded_defect'], {'passed': 1, 'total': 1})
        self.assertEqual(report['quality']['new']['trap'], {'passed': 1, 'total': 1})
        grade('without_skill', False)
        status, report = summary()
        self.assertEqual(status, 0)
        self.assertEqual(report['token_budget']['passed'], 1)
        grade('without_skill', False, version=1)
        status, report = summary()
        self.assertEqual(status, 1)
        self.assertEqual(report['pairs'], 0)
        self.assertEqual(report['token_budget']['unchecked'], 1)

    def test_trigger_scoring_uses_calls_and_tracks_forbidden_calls(self):
        catalog = self.root / 'triggers.jsonl'
        catalog.write_text('\n'.join(json.dumps(row) for row in [
            {'id': 'positive', 'prompt': 'Review this UI', 'expect': 'yb-frontend-reviewer',
             'must_not': ['yb-mobile-design-system']},
            {'id': 'negative', 'prompt': 'Write a greeting', 'expect': None,
             'must_not': ['yb-code-reviewer']},
        ]))
        transcripts = self.root / 'transcripts'
        transcripts.mkdir()
        def event(content):
            return json.dumps({'type': 'assistant', 'message': {'content': content}}) + '\n'
        def call(skill):
            return {'type': 'tool_use', 'name': 'Skill', 'input': {'skill': skill}}
        finished = json.dumps({'type': 'result', 'is_error': False}) + '\n'
        (transcripts / 'positive.jsonl').write_text(event([
            call('yb-frontend-reviewer'), call('yb-mobile-design-system'),
        ]) + finished)
        (transcripts / 'negative.jsonl').write_text(event([
            {'type': 'text', 'text': 'I loaded yb-code-reviewer'},
        ]) + finished)
        run = self.run_script('run_triggers.py', 'score', '--catalog', catalog, transcripts)
        self.assertEqual(run.returncode, 1)
        self.assertTrue(run.stdout, run.stderr)
        rows = json.loads(run.stdout)
        self.assertEqual([row['status'] for row in rows], ['failed', 'passed'])
        self.assertEqual(rows[0]['forbidden'], ['yb-mobile-design-system'])
        (transcripts / 'negative.jsonl').write_text(event([]))
        run = self.run_script('run_triggers.py', 'score', '--catalog', catalog, transcripts)
        self.assertEqual(json.loads(run.stdout)[1]['status'], 'incomplete')

    def test_trigger_plan_is_offline_and_default_catalog_covers_each_skill(self):
        run = self.run_script('run_triggers.py', 'plan')
        self.assertEqual(run.returncode, 0, run.stderr)
        rows = json.loads(run.stdout)
        released = {'yb-merge-pr', 'yb-release-operator'}
        manifest = json.loads((ROOT / 'skills.json').read_text())['skills']
        for skill in manifest:
            with self.subTest(skill=skill):
                expected = [row for row in rows if row['expect'] == skill]
                self.assertEqual(len(expected), 10)
                self.assertTrue(all(row.get('manual', False) == (skill in released) for row in expected))
                self.assertGreaterEqual(sum(skill in row['must_not'] for row in rows), 10)

    def test_explicit_trigger_runner_records_host_and_continues_after_a_failure(self):
        catalog = self.root / 'triggers.jsonl'
        rows = [dict(id=name, prompt=prompt, expect=None, must_not=['yb-code-reviewer'])
                for name, prompt in [('failed', 'fail on this'), ('success', 'plain prompt')]]
        rows.append(dict(id='manual', prompt='/yb-merge-pr Plan only', expect='yb-merge-pr',
                         must_not=['yb-code-reviewer'], manual=True))
        catalog.write_text('\n'.join(json.dumps(row) for row in rows))
        host = self.root / 'fake-claude'
        host.write_text(f'#!{sys.executable}\n' + '''import json, pathlib, sys
args = sys.argv[1:]
if args == ['--version']:
    print('test-host 1')
    raise SystemExit(0)
assert pathlib.Path('.claude/skills/yb-code-reviewer/SKILL.md').is_file()
assert args[args.index('--tools') + 1] == 'Skill'
assert args[args.index('--model') + 1] == 'pinned-model'
if sys.stdin.read() == 'fail on this':
    print('saved host error', file=sys.stderr)
    raise SystemExit(3)
print(json.dumps({'type': 'result', 'is_error': False}))
''')
        host.chmod(0o755)
        if os.name == 'nt':  # Windows cannot launch a #! script, but it can launch a .cmd wrapper.
            script, host = host, self.root / 'fake-claude.cmd'
            host.write_text(f'@"{sys.executable}" "{script}" %*\n')
        target = self.root / 'runs'
        run = self.run_script('run_triggers.py', 'run', '--catalog', catalog, target,
                              '--claude', host, '--model', 'pinned-model', '--effort', 'high',
                              '--max-budget-usd', '0.01')
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertEqual((target / 'failed.stderr').read_text().strip(), 'saved host error')
        self.assertEqual(json.loads((target / 'run_metadata.json').read_text())['host'], 'test-host 1')
        self.assertEqual(json.loads((target / 'success.jsonl').read_text())['type'], 'result')
        self.assertFalse((target / '.claude').exists())
        self.assertFalse((target / 'manual.jsonl').exists())
        self.assertEqual(json.loads(run.stdout)[2]['status'], 'manual_pending')
        offline = self.run_script('run_triggers.py', 'score', '--case', 'manual', target)
        self.assertEqual(offline.returncode, 0, offline.stderr)
        self.assertEqual(json.loads(offline.stdout)[0]['status'], 'manual_pending')


if __name__ == '__main__':
    unittest.main()
