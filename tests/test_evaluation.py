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

    def test_second_review_is_stratified_reproducible_and_blank(self):
        # Existing labels must not influence sampling or enter the masked packet.
        ev.writel(self.study/'human_review.jsonl',[self.label(t) for t in self.tasks.values()])
        a=ev.prepare_second_review([self.study],self.root/'packet_a',fraction=0.2,seed=7)
        b=ev.prepare_second_review([self.study],self.root/'packet_b',fraction=0.2,seed=7)
        self.assertEqual(a['random_tasks'],2)
        self.assertEqual(a['studies'][0]['task_ids'],b['studies'][0]['task_ids'])
        selected=ev.readl(self.root/'packet_a/study/tasks.jsonl')
        self.assertEqual({t['kind'] for t in selected},{'source_pair','candidate_group'})
        self.assertTrue(all(t==self.tasks[t['task_id']] for t in selected))
        labels=ev.readl(self.root/'packet_a/study/labels_template.jsonl')
        self.assertTrue(all(l['status']=='pending' and not l['reviewer_id'] for l in labels))
        page=(self.root/'packet_a/study/review.html').read_text(encoding='utf-8')
        self.assertNotIn('Read the original evidence.',page)
        self.assertIn('second-review:packet_a:study',page)
        self.assertFalse(a['first_reviewer_labels_loaded'])

    def test_second_review_tracks_supplements_and_rejects_invalid_plans(self):
        initial=ev.prepare_second_review([self.study],self.root/'initial',seed=7)
        missing=set(self.tasks)-set(initial['studies'][0]['task_ids'])
        task_id=missing.pop()
        result=ev.prepare_second_review([self.study],self.root/'supplemented',seed=7,include_tasks=[task_id])
        self.assertEqual(result['random_tasks'],2)
        self.assertEqual(result['supplemental_tasks'],1)
        self.assertEqual(result['studies'][0]['supplemental_task_ids'],[task_id])
        with self.assertRaisesRegex(ValueError,'already exists'):
            ev.prepare_second_review([self.study],self.root/'initial')
        with self.assertRaisesRegex(ValueError,'Unknown supplemental task'):
            ev.prepare_second_review([self.study],self.root/'bad',include_tasks=['missing'])
        self.assertFalse((self.root/'bad').exists())
        for fraction in (0,1.1,float('nan')):
            with self.assertRaisesRegex(ValueError,'fraction'):
                ev.prepare_second_review([self.study],self.root/'bad',fraction=fraction)
        with self.assertRaisesRegex(ValueError,'directory names'):
            ev.prepare_second_review([self.study,self.study],self.root/'bad')

    def test_supplements_do_not_resample_later_studies(self):
        manifest=json.loads((self.run/'run_manifest.json').read_text(encoding='utf-8'))
        manifest['input_sha256']='c'*64
        ev.writej(self.run/'run_manifest.json',manifest)
        second=self.root/'study_second';ev.prepare([self.run],second,top_k=2)
        a=ev.prepare_second_review([self.study,second],self.root/'core',seed=7)
        missing=set(self.tasks)-set(a['studies'][0]['random_task_ids'])
        b=ev.prepare_second_review([self.study,second],self.root/'with_extra',seed=7,
                                   include_tasks=[missing.pop()])
        self.assertEqual([x['random_task_ids'] for x in a['studies']],
                         [x['random_task_ids'] for x in b['studies']])

    def test_score_second_review_separates_random_and_supplemental_agreement(self):
        sampled = ev.prepare_second_review([self.study], self.root / 'sample', seed=7)
        extra, = self.tasks.keys() - set(sampled['studies'][0]['task_ids'])
        packet = self.root / 'packet'
        ev.prepare_second_review([self.study], packet, seed=7, include_tasks=[extra])
        manifest = packet / 'packet_manifest.json'
        first, second = self.root / 'first.jsonl', self.root / 'second.jsonl'
        ev.writel(first, [self.label(task) for task in self.tasks.values()])
        labels = [{**self.label(task), 'reviewer_id': 'member1'} for task in self.tasks.values()]
        supplementary = next(label for label in labels if label['task_id'] == extra)
        supplementary['promotion_context'] = 'ordinary'
        ev.writel(second, labels)
        summary = ev.score_second_review(manifest, self.study, first, second)['second_review']
        self.assertEqual(summary['random']['agreement']['promotional_verdict_agrees'], {'matched': 2, 'reviewed': 2})
        self.assertEqual(summary['supplemental']['agreement']['promotional_verdict_agrees'], {'matched': 0, 'reviewed': 1})
        self.assertEqual(summary['supplemental']['tasks_with_disagreement'], [extra])
        with self.assertRaisesRegex(ValueError, 'under one different human reviewer ID'):
            ev.score_second_review(manifest, self.study, first, second, reviewer_id='reviewer')
        ev.writel(second, labels[:-1])
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            ev.score_second_review(manifest, self.study, first, second)
        labels[-1]['reviewer_type'] = 'ai_assisted'
        ev.writel(second, labels)
        with self.assertRaisesRegex(ValueError, 'completed human label'):
            ev.score_second_review(manifest, self.study, first, second)


if __name__=='__main__':
    unittest.main()
