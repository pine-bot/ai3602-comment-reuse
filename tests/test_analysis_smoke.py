"""Small semantic regression checks; fixtures are synthetic, not collected data."""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
from itertools import combinations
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

    def read_jsonl(self, path):
        return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]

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

    def test_relaxed_jaccard_matches_exhaustive_search_and_input_order(self):
        rows = [comment('abc', 'a', 1, 'red green blue orange banana'),
                comment('def', 'b', 2, 'red green blue purple cherry'),
                comment('ghi', 'c', 3, 'lemons limes and orange peel')]
        config = {'minimum_normalized_chars': 5, 'minimum_unique_char5': 1, 'baseline_jaccard': .10}
        out, reordered = self.root / 'regular', self.root / 'reordered'
        self.run_quiet(self.write_input(rows), out, config=config)
        self.run_quiet(self.write_input(reversed(rows), 'reversed.jsonl'), reordered, config=config)
        sets = [analysis.shingle(analysis.norm(row['text'])[0]) for row in rows]
        expected = {(rows[i]['id'], rows[j]['id']) for i, j in combinations(range(len(rows)), 2)
                    if len(sets[i] & sets[j]) / len(sets[i] | sets[j]) >= .10}
        self.assertIn(('abc', 'def'), expected)
        self.assertLess(len(sets[0] & sets[1]), 20)
        pairs = self.read_jsonl(out / 'pairs.jsonl')
        self.assertEqual({(pair['earlier_id'], pair['later_id']) for pair in pairs if pair['method'] == 'B1'}, expected)
        for name in ('pairs.jsonl', 'fragments.jsonl', 'activities.jsonl', 'review_blind.jsonl'):
            self.assertEqual((out / name).read_bytes(), (reordered / name).read_bytes())

    def test_validation_rejects_conflicting_id_and_inconsistent_time(self):
        first = comment('source', 'a', 1, BODY)
        peer = comment('other-id', 'b', 2, BODY)
        summary = self.run_quiet(self.write_input([first, first, peer]), self.root / 'valid')
        self.assertEqual(summary['duplicate_records'], 1)
        self.assertEqual(summary['whole_text_baseline_pairs'], 1)
        with self.assertRaisesRegex(ValueError, "line 2, ID 'source'.*conflicting duplicate.*text"):
            self.run_quiet(self.write_input([first, {**first, 'text': ADDITION}]), self.root / 'invalid')
        with self.assertRaisesRegex(ValueError, "line 1, ID 'source'.*agree with created_unix"):
            self.run_quiet(self.write_input([{**first, 'created_unix': 0}]), self.root / 'invalid')

    def test_preferred_source_and_unicode_spans_are_exported_with_blind_review(self):
        extra = 'ＯＲＢＩＴＧＡＲＤＥＮ cafe\u0301 👋 hello https://example.invalid/path'
        shorter = 'students plan their research projects and discuss practical experiments'
        posts = [comment('short', 'a', 1, shorter), comment('long', 'b', 2, BODY),
                 comment('later', 'c', 3, BODY + ' ' + extra)]
        out = self.root / 'result'
        path = self.write_input(posts)
        self.run_quiet(path, out)
        local = [row for row in self.read_jsonl(out / 'pairs.jsonl') if row['later_id'] == 'later' and row['method'] == 'M']
        preferred, = [row for row in local if row['source_status'] == 'preferred']
        self.assertEqual(preferred['earlier_id'], 'long')
        self.assertEqual(len(preferred['alternative_pair_ids']), 1)
        fragments = {item['pair_id']: item for item in self.read_jsonl(out / 'fragments.jsonl')}
        added = fragments[preferred['pair_id']]['later_added']
        self.assertEqual(added['status'], 'mapped')
        span, = added['spans']
        self.assertEqual(span['text'], 'ＯＲＢＩＴＧＡＲＤＥＮ cafe\u0301 👋 hello')
        self.assertEqual(posts[2]['text'][span['start']:span['end']], span['text'])
        self.assertEqual(added['urls'][0]['text'], 'https://example.invalid/path')
        blind = self.read_jsonl(out / 'review_blind.jsonl')
        self.assertTrue(blind)
        self.assertTrue(all('method' not in item and 'rank' not in item for item in blind))
        manifest = json.loads((out / 'run_manifest.json').read_text(encoding='utf-8'))
        for name, digest in manifest['output_sha256'].items():
            self.assertEqual(hashlib.sha256((out / name).read_bytes()).hexdigest(), digest)
        lock = out / '.publish.lock'
        lock.touch()
        with self.assertRaisesRegex(ValueError, 'Output directory is being published'):
            self.run_quiet(path, out, config={'baseline_jaccard': .5})
        for name, digest in manifest['output_sha256'].items():
            self.assertEqual(hashlib.sha256((out / name).read_bytes()).hexdigest(), digest)
        lock.unlink()

    def test_mapping_multiple_insertions_and_normalization_fallback(self):
        earlier = 'alpha beta gamma delta epsilon zeta eta theta iota kappa lambda'
        later = '🙌 RepEAT alpha beta gamma delta epsilon RepEAT zeta eta theta iota kappa lambda RepEAT'
        out = self.root / 'insertions'
        self.run_quiet(self.write_input([comment('source', 'a', 1, earlier), comment('target', 'b', 2, later)]), out)
        fragment, = self.read_jsonl(out / 'fragments.jsonl')
        additions = fragment['later_added']['spans']
        self.assertEqual([item['text'] for item in additions], ['RepEAT'] * 3)
        expected = [later.index('RepEAT'), later.index('RepEAT', 8), later.rindex('RepEAT')]
        self.assertEqual([item['start'] for item in additions], expected)
        text = '\u1100\u1161 words'
        self.assertEqual(analysis.raw_token_spans(text, analysis.norm(text)[1])[2],
                         'normalization_crosses_character_clusters')

    def test_candidate_aliases_subsets_partial_overlap_and_even_median(self):
        rows = [comment(str(i), 'a' if i < 2 else str(i), i, BODY) for i in range(6)]
        by_id = {row['id']: row for row in rows}
        postings = {'orbit': {0, 2, 3, 4}, 'orbit guide': {0, 2, 3, 4},
                    'new orbit guide': {0, 2, 3}, 'different phrase': {1, 3, 5}}
        ranking = analysis.rank_fragments(postings, rows, {}, 900, 3)
        shingles = {row['id']: {'x', 'y'} for row in rows}
        groups = analysis.build_activities(ranking, 'full_text', by_id, {}, shingles, .70)
        self.assertEqual(len(groups), 3)
        parent, = [group for group in groups if group['aliases']]
        variant, = [group for group in groups if group['variant_of'] == parent['activity_id']]
        other, = [group for group in groups if group['fragment'] == 'different phrase']
        self.assertEqual(len(parent['burst_ids']), parent['burst_posts'])
        self.assertIn(other['activity_id'], parent['partially_overlaps'])
        self.assertIn(other['activity_id'], variant['partially_overlaps'])
        self.assertIsNone(other['variant_of'])
        stats = analysis.group_jaccard(['0', '1', '2'], by_id,
                                       {'0': {'x'}, '1': {'y'}, '2': {'x'}}, .70)
        self.assertEqual(stats['all'], {'pairs': 3, 'median': 0.0, 'above_threshold_pairs': 1})
        self.assertEqual(stats['cross_author'], {'pairs': 2, 'median': .5, 'above_threshold_pairs': 1})


if __name__ == '__main__':
    unittest.main()
