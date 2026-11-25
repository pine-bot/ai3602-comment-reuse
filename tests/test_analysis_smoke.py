"""Small semantic regression checks; fixtures are synthetic, not collected data."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'analyze_reuse.py'
SPEC = importlib.util.spec_from_file_location('analyze_reuse', SCRIPT)
analysis = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(analysis)

BODY = (
    'A careful review of the workshop schedule helped students plan '
    'their research projects and discuss practical experiments.'
)
ADDITION = ' Join the orbitgarden community for weekly updates and useful workshop announcements.'


def comment(identifier, author, second, text):
    return {
        'id': identifier,
        'user_id': author,
        'text': text,
        'created_at': f'2026-01-01T00:00:{second:02d}Z',
        'created_unix': 1767225600 + second,
        'video_id': 'synthetic-video',
        'url': f'https://example.invalid/comments/{identifier}',
        'source_file': 'synthetic-fixture',
    }


class AnalysisSmokeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def write_input(self, rows, name='input.jsonl'):
        path = self.root / name
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows), encoding='utf-8')
        return path

    def run_quiet(self, path, output, **kwargs):
        with contextlib.redirect_stdout(io.StringIO()):
            return analysis.run(path, output, **kwargs)

    def test_cli_requires_input_and_uses_portable_default_output(self):
        missing = subprocess.run([sys.executable, str(SCRIPT)], cwd=self.root,
                                 capture_output=True, text=True)
        self.assertEqual(missing.returncode, 2)
        self.assertIn('--input', missing.stderr)
        path = self.write_input([
            comment('earlier', 'author-a', 1, BODY),
            comment('later', 'author-b', 2, BODY + ADDITION),
        ])
        before = path.read_bytes()
        run = subprocess.run([sys.executable, str(SCRIPT), '--input', path.name],
                             cwd=self.root, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        output = self.root / 'results' / 'run'
        summary = json.loads((output / 'summary.json').read_text(encoding='utf-8'))
        self.assertEqual(summary['local_reuse_later_posts'], 1)
        self.assertNotIn('historical_seed_posthoc', summary)
        self.assertEqual(path.read_bytes(), before)
        review = json.loads((output / 'review_samples.json').read_text(encoding='utf-8'))
        self.assertEqual(review[0]['earlier']['id'], 'earlier')
        self.assertIn('orbitgarden', ' '.join(review[0]['added_fragments']))

    def test_short_comments_still_consume_window_positions(self):
        path = self.write_input([
            comment('source', 'author-a', 1, BODY),
            comment('short-1', 'author-c', 2, 'yes'),
            comment('short-2', 'author-d', 3, 'ok'),
            comment('target', 'author-b', 4, BODY + ADDITION),
        ])
        small = self.run_quiet(path, self.root / 'small', window=3)
        large = self.run_quiet(path, self.root / 'large', window=4)
        self.assertEqual(small['local_reuse_with_additions_pairs'], 0)
        self.assertEqual(large['local_reuse_with_additions_pairs'], 1)

    def test_same_author_and_equal_time_do_not_establish_earlier_source(self):
        for author, second in [('author-a', 2), ('author-b', 1)]:
            with self.subTest(author=author, second=second):
                path = self.write_input([
                    comment('source', 'author-a', 1, BODY),
                    comment('target', author, second, BODY + ADDITION),
                ])
                summary = self.run_quiet(path, self.root / 'excluded')
                self.assertEqual(summary['whole_text_baseline_pairs'], 0)
                self.assertEqual(summary['local_reuse_with_additions_pairs'], 0)

    def test_optional_seed_only_adds_audit_and_accepts_generic_id_list(self):
        path = self.write_input([
            comment('source', 'author-a', 1, BODY),
            comment('target', 'author-b', 2, BODY + ADDITION),
        ])
        seed = self.root / 'seed.json'
        seed.write_text(json.dumps(['target']), encoding='utf-8')
        unseeded = self.run_quiet(path, self.root / 'unseeded')
        seeded = self.run_quiet(path, self.root / 'seeded', seed_path=seed)
        self.assertEqual(seeded['historical_seed_posthoc']['present'], 1)
        self.assertIsNone(seeded['historical_seed_posthoc']['historical_term'])
        for metric in ('whole_text_baseline_pairs', 'local_reuse_with_additions_pairs',
                       'local_reuse_later_posts', 'additional_later_posts_over_baseline'):
            self.assertEqual(unseeded[metric], seeded[metric])
        for filename in ('baseline_pairs.json', 'local_reuse_pairs.json',
                         'fragment_ranking.json', 'residual_fragment_ranking.json'):
            a = json.loads((self.root / 'unseeded' / filename).read_text(encoding='utf-8'))
            b = json.loads((self.root / 'seeded' / filename).read_text(encoding='utf-8'))
            self.assertEqual(a, b)


if __name__ == '__main__':
    unittest.main()
