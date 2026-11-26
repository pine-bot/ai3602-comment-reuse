"""Evaluation semantics: missingness, provenance, sampling, and reviewer separation."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location('evaluation', Path(__file__).parents[1] / 'scripts/evaluate.py')
ev = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ev)


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.run = self.root / 'batch'
        self.run.mkdir()
        post = dict(id='later', user_id='b', video_id='v', text='alpha beta extra',
                    created_at='2026-01-01T00:00:01Z', created_unix=1767225601, url='https://example.invalid')
        earlier = {**post, 'id': 'earlier', 'user_id': 'a', 'text': 'alpha beta'}
        self.pair = {'review_id': 'r-pair', 'kind': 'source_pair', 'earlier': earlier, 'later': post}
        groups = [dict(activity_id=f'g{i}', evidence_type='full_text', rank=i,
                       variant_of='g1' if i == 2 else None) for i in (1, 2, 3)]
        files = {
            'pairs.jsonl': [dict(pair_id='b1', method='B1'), dict(pair_id='m', method='M', source_status='preferred')],
            'fragments.jsonl': [dict(pair_id='m', later_added={'status':'mapped','spans':[{'start':11,'end':16}]})],
            'activities.jsonl': groups,
            'review_blind.jsonl': [self.pair] + [dict(review_id=f'r{i}',kind='candidate_group',members=[post]) for i in (1,2,3)],
            'review_map.jsonl': [dict(review_id='r-pair', candidates=[dict(pair_id='b1'),dict(pair_id='m')])]
                              + [dict(review_id=f'r{i}',candidates=[dict(activity_id=f'g{i}')]) for i in (1,2,3)]}
        for name, rows in files.items():
            ev.writel(self.run/name,rows)
        ev.writej(self.run/'run_manifest.json',dict(input_sha256='a'*64,git_head='f'*40,
                  analysis_source_sha256='b'*64,parameters={},unique_records=2,
                  output_sha256={name:ev.digest(self.run/name) for name in files}))
        self.study=self.root/'study'
        ev.prepare([self.run],self.study,top_k=2)
        self.tasks={t['task_id']:t for t in ev.readl(self.study/'tasks.jsonl')}

    def tearDown(self):
        self.temp.cleanup()

    def label(self,t,kind='human'):
        l=ev.blank(t)
        l.update(reviewer_id='reviewer',reviewer_type=kind,status='complete',
                 source_relation='yes',common_target='yes',promotion_context='promotional',
                 context_sufficient='yes',rationale='Read the original evidence.')
        return l

    def test_top_k_filters_variants_before_ranking(self):
        selected={t['review_id'] for t in self.tasks.values()}
        self.assertEqual(selected,{'r-pair','r1','r3'})

    def test_pending_is_not_negative_and_zero_groups_are_na(self):
        r=ev.score(self.study,[self.study/'labels_template.jsonl'])
        self.assertEqual(r['reviewed_tasks'],0)
        self.assertIsNone(r['batches'][0]['source_pairs']['M']['source_relation']['conservative_rate'])
        self.assertEqual(r['batches'][0]['candidate_precision_at_k']['M']['rate_status'],'no_candidates')
        self.assertEqual(r['batches'][0]['source_pairs']['M']['independent_later_comments'],1)
        self.assertEqual(r['batches'][0]['source_pairs']['M']['preferred_source_relation']['selected'],1)

    def test_ai_judgments_excluded_from_human_scores(self):
        labels=self.root/'ai.jsonl';ev.writel(labels,[self.label(t,'ai_assisted') for t in self.tasks.values()])
        self.assertEqual(ev.score(self.study,[labels])['reviewed_tasks'],0)
        self.assertEqual(ev.score(self.study,[labels],reviewer_type='ai_assisted')['reviewed_tasks'],3)

    def test_uncertainty_and_disagreement_stay_in_denominator(self):
        task=next(t for t in self.tasks.values() if t['kind']=='source_pair')
        a=self.label(task);b={**a,'reviewer_id':'second','source_relation':'no'}
        path=self.root/'labels.jsonl';ev.writel(path,[a,b])
        result=ev.score(self.study,[path])['batches'][0]['source_pairs']['M']['source_relation']
        self.assertEqual(result['uncertain'],1)
        self.assertEqual(result['disputed'],1)
        self.assertEqual(result['conservative_rate'],0)

    def test_invalid_ids_spans_and_repeated_exports_rejected(self):
        task=next(t for t in self.tasks.values() if t['kind']=='source_pair')
        label=self.label(task)
        with self.assertRaisesRegex(ValueError,'Unknown task'):
            ev.validate_label({**label,'task_id':'absent'},self.tasks)
        with self.assertRaisesRegex(ValueError,'invalid/overlapping'):
            ev.validate_label({**label,'gold_added_spans':[{'start':11,'end':99}]},self.tasks)
        path=self.root/'labels.jsonl';ev.writel(path,[label,label])
        with self.assertRaisesRegex(ValueError,'Duplicate completed'):
            ev.score(self.study,[path])

    def test_gold_offsets_score_preferred_source_and_validate_text(self):
        task=next(t for t in self.tasks.values() if t['kind']=='source_pair')
        label={**self.label(task),'gold_added_spans':[{'start':11,'end':16,'text':'extra'}]}
        path=self.root/'labels.jsonl';ev.writel(path,[label])
        result=ev.score(self.study,[path])
        self.assertEqual(result['fragment_scores'][0]['token_f1'],1)
        with self.assertRaisesRegex(ValueError,'text mismatch'):
            ev.validate_label({**label,'gold_added_spans':[{'start':11,'end':16,'text':'wrong'}]},self.tasks)

    def test_study_hash_and_non_overwrite(self):
        with self.assertRaisesRegex(ValueError,'already exists'):
            ev.prepare([self.run],self.study)
        (self.study/'tasks.jsonl').write_text('{}\n',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'Study file changed'):
            ev.score(self.study,[])


if __name__=='__main__':
    unittest.main()
