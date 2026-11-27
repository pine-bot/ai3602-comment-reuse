"""Release invariants: original review provenance, final decisions and integrity."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import reproduce_release as release


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.metrics = release.build_presentation_metrics()

    def test_adjudication_does_not_rewrite_independent_agreement_or_sample_size(self):
        self.assertEqual(self.metrics['scope']['independent_tasks'], 96)
        self.assertEqual(self.metrics['scope']['cross_reviewed_subset'], 26)
        self.assertEqual(self.metrics['scope']['adjudicated_tasks'], 5)
        rate = self.metrics['cross_review_agreement']['random']['agreement']['promotional_verdict_agrees']
        self.assertEqual((rate['matched'], rate['reviewed']), (16, 21))
        rows = self.metrics['final_adjudicated']['tasks']
        self.assertEqual(len({x['task_id'] for x in rows}), 96)
        self.assertEqual(sum(x['decision_basis'] == 'user_adjudication' for x in rows), 5)

    def test_suspected_denigration_and_copying_are_not_promotional_positives(self):
        rows = {x['task_id']: x for x in self.metrics['final_adjudicated']['tasks']}
        suspect = rows['task-f5aa292279ae51964d7bd74d']
        copied = rows['task-2800f74bdb9290fc8bc32fc8']
        self.assertEqual(suspect['category'], 'suspected_organized_denigration')
        self.assertFalse(suspect['promotion_positive'])
        self.assertEqual(copied['category'], 'nonpromotional_copy')
        self.assertFalse(copied['promotion_positive'])
        group = next(x for x in self.metrics['final_adjudicated']['by_method']
                     if x['batch'] == 'creator_pilot' and x['method'] == 'B2')
        self.assertEqual(group['selected'], 10)
        self.assertEqual(group['counts']['promotional'], 2)
        self.assertEqual(group['counts']['ordinary'], 7)
        self.assertEqual(group['counts']['suspected_organized_denigration'], 1)
        for row in self.metrics['final_adjudicated']['by_method']:
            self.assertEqual(sum(row['counts'].values()), row['selected'])

    def test_integrity_check_accepts_declared_line_endings_but_rejects_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / 'sample.py'
            source.write_bytes(b'original\n')
            manifest = {'files': {'sample.py': {'hash_mode': 'text_lf',
                                               'sha256': release.digest(source, 'text_lf')}}}
            with patch.object(release, 'ROOT', root):
                source.write_bytes(b'original\r\n')
                release.verify(manifest)
                source.write_bytes(b'changed\n')
                with self.assertRaisesRegex(ValueError, 'Changed'):
                    release.verify(manifest)
                source.unlink()
                with self.assertRaisesRegex(ValueError, 'Missing'):
                    release.verify(manifest)


if __name__ == '__main__':
    unittest.main()
