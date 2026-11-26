"""Prepare a bounded review study and score separately supplied annotations.

No labels are inferred from algorithm scores, target words, or missing answers.
The prepared package is self-contained; algorithm references are kept separate
from the method-masked review page. Existing studies are never overwritten.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
YES_NO = ('yes', 'no', 'uncertain')
CONTEXT = ('promotional', 'ordinary', 'uncertain')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def readl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8-sig').splitlines() if line.strip()]


def writel(path, rows):
    Path(path).write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8')


def writej(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def key_for(input_hash, review_id):
    return 'task-' + hashlib.sha256((input_hash + ':' + review_id).encode()).hexdigest()[:24]


def blank(task):
    return dict(task_id=task['task_id'], reviewer_id='', reviewer_type='human', status='pending',
                source_relation=None, promotion_context=None, common_target=None, target_text='',
                context_sufficient=None, same_activity_as=None, gold_added_spans=None, rationale='')


def render_page(tasks, path, dataset_role):
    page = (ROOT / 'scripts' / 'review_form.html').read_text(encoding='utf-8')
    payload = json.dumps({'tasks': tasks, 'labels': list(map(blank, tasks))}, ensure_ascii=False)
    page = page.replace('__STUDY_PAYLOAD__', payload.replace('<', '\\u003c').replace('&', '\\u0026'))
    notice = ('本批与声明的开发样本按视频隔离，首次分析采用预先固定参数。'
              if dataset_role == 'independent' else '这批材料已用于方法开发，属于开发集评价。')
    Path(path).write_text(page.replace('__DATASET_NOTICE__', notice), encoding='utf-8')


def prepare(runs, output, top_k=10, seed=20261126, dataset_role='development'):
    if top_k < 1:
        raise ValueError('top_k must be positive')
    out = Path(output)
    if out.exists():
        raise ValueError('Study output already exists; use a new version directory.')
    tasks, references, batches = [], {}, []
    seen_inputs = set()
    for run in map(Path, runs):
        manifest = json.loads((run / 'run_manifest.json').read_text(encoding='utf-8'))
        for name, expected in manifest['output_sha256'].items():
            if Path(name).name != name or digest(run / name) != expected:
                raise ValueError(f'Run hash mismatch: {run.name}/{name}')
        input_hash = manifest['input_sha256']
        if input_hash in seen_inputs:
            raise ValueError('Duplicate input snapshot in one study.')
        seen_inputs.add(input_hash)
        batch = run.name
        if batch in {b['batch'] for b in batches}:
            raise ValueError('Run directory names must be distinct.')
        pairs = {p['pair_id']: p for p in readl(run / 'pairs.jsonl')}
        fragments = {p['pair_id']: p for p in readl(run / 'fragments.jsonl')}
        groups = {g['activity_id']: g for g in readl(run / 'activities.jsonl')}
        mapping = {r['review_id']: r['candidates'] for r in readl(run / 'review_map.jsonl')}
        selected = set()
        counts = {}
        for evidence in ('full_text', 'added_fragment'):
            eligible = sorted((g for g in groups.values() if g['evidence_type'] == evidence
                               and g['variant_of'] is None), key=lambda g: (g['rank'], g['activity_id']))
            chosen = eligible[:top_k]
            selected.update(g['activity_id'] for g in chosen)
            counts[evidence] = dict(available=len(eligible), selected=len(chosen))
        batch_tasks = []
        for row in readl(run / 'review_blind.jsonl'):
            links = mapping[row['review_id']]
            if row['kind'] == 'candidate_group':
                links = [x for x in links if x['activity_id'] in selected]
                if not links:
                    continue
            identifier = key_for(input_hash, row['review_id'])
            task = {**row, 'task_id': identifier, 'batch': batch, 'input_sha256': input_hash}
            tasks.append(task)
            batch_tasks.append(task)
            if row['kind'] == 'source_pair':
                references[identifier] = {'pairs': [pairs[x['pair_id']] for x in links],
                                         'fragments': [fragments[x['pair_id']] for x in links
                                                       if x['pair_id'] in fragments]}
            else:
                references[identifier] = {'groups': [groups[x['activity_id']] for x in links]}
        batches.append(dict(batch=batch, input_sha256=input_hash, dataset_role=dataset_role,
                            algorithm_git_head=manifest['git_head'],
                            algorithm_source_sha256=manifest['analysis_source_sha256'],
                            run_manifest_sha256=digest(run / 'run_manifest.json'),
                            parameters=manifest['parameters'], records=manifest['unique_records'],
                            source_pair_tasks=sum(t['kind'] == 'source_pair' for t in batch_tasks),
                            candidate_group_tasks=sum(t['kind'] == 'candidate_group' for t in batch_tasks),
                            groups=counts))
    tasks.sort(key=lambda t: t['task_id'])
    random.Random(seed).shuffle(tasks)
    out.mkdir(parents=True)
    writel(out / 'tasks.jsonl', tasks)
    writel(out / 'labels_template.jsonl', map(blank, tasks))
    writej(out / 'references.json', references)
    render_page(tasks, out / 'review.html', dataset_role)
    files = ['tasks.jsonl', 'references.json', 'labels_template.jsonl', 'review.html']
    spec = dict(schema_version=1, study_date_local='2026-11-26', timezone='Australia/Perth',
                top_k=top_k, shuffle_seed=seed, batches=batches, task_count=len(tasks),
                sampling='All unique source pairs; filter variants, then select first K per group method and batch.',
                source_script_sha256=digest(__file__),
                label_status='Unannotated; no human or AI judgments supplied by preparation.',
                file_sha256={name: digest(out / name) for name in files})
    writej(out / 'study_manifest.json', spec)
    return spec


def load_study(study):
    study = Path(study)
    manifest = json.loads((study / 'study_manifest.json').read_text(encoding='utf-8'))
    for name, expected in manifest['file_sha256'].items():
        if Path(name).name != name or digest(study / name) != expected:
            raise ValueError(f'Study file changed: {name}')
    tasks = {t['task_id']: t for t in readl(study / 'tasks.jsonl')}
    refs = json.loads((study / 'references.json').read_text(encoding='utf-8'))
    return manifest, tasks, refs


def validate_label(label, tasks):
    identifier = label.get('task_id')
    if identifier not in tasks:
        raise ValueError(f'Unknown task: {identifier}')
    if label.get('reviewer_type') not in ('human', 'ai_assisted'):
        raise ValueError(f'{identifier}: invalid reviewer_type')
    if label.get('status') not in ('pending', 'complete'):
        raise ValueError(f'{identifier}: invalid status')
    if label['status'] == 'pending':
        return
    if not isinstance(label.get('reviewer_id'), str) or not label['reviewer_id'].strip():
        raise ValueError(f'{identifier}: completed label needs reviewer_id')
    if not isinstance(label.get('rationale'), str) or not label['rationale'].strip():
        raise ValueError(f'{identifier}: completed label needs rationale')
    task = tasks[identifier]
    field = 'source_relation' if task['kind'] == 'source_pair' else 'common_target'
    if label.get(field) not in YES_NO or label.get('context_sufficient') not in YES_NO:
        raise ValueError(f'{identifier}: {field} and context_sufficient must be answered')
    if label.get('promotion_context') not in CONTEXT:
        raise ValueError(f'{identifier}: promotion_context must be answered')
    other = label.get('same_activity_as')
    if other:
        if task['kind'] != 'candidate_group' or other == identifier or other not in tasks or tasks[other]['kind'] != 'candidate_group':
            raise ValueError(f'{identifier}: invalid same_activity_as')
    spans = label.get('gold_added_spans')
    if spans is not None:
        if task['kind'] != 'source_pair' or not isinstance(spans, list):
            raise ValueError(f'{identifier}: gold spans only apply to source pairs')
        text = task['later']['text']
        previous_end = 0
        for span in spans:
            if (not isinstance(span, dict) or type(span.get('start')) is not int
                    or type(span.get('end')) is not int
                    or not previous_end <= span['start'] < span['end'] <= len(text)):
                raise ValueError(f'{identifier}: invalid/overlapping gold spans')
            if 'text' in span and span['text'] != text[span['start']:span['end']]:
                raise ValueError(f'{identifier}: gold span text mismatch')
            previous_end = span['end']


def verdict(label, kind, promotional=False):
    if label.get('context_sufficient') != 'yes':
        return 'uncertain'
    value = label['source_relation' if kind == 'source_pair' else 'common_target']
    if not promotional:
        return value
    if value == 'no' or label['promotion_context'] == 'ordinary':
        return 'no'
    if value == 'yes' and label['promotion_context'] == 'promotional':
        return 'yes'
    return 'uncertain'


def rate(task_ids, annotations, tasks, promotional=False):
    counts = collections.Counter()
    disagreements = 0
    for identifier in task_ids:
        labels = annotations.get(identifier, [])
        if not labels:
            counts['pending'] += 1
            continue
        answers = {verdict(label, tasks[identifier]['kind'], promotional) for label in labels}
        answer = next(iter(answers)) if len(answers) == 1 else 'uncertain'
        disagreements += len(answers) > 1
        counts[answer] += 1
    n = len(task_ids)
    return dict(selected=n, reviewed=n-counts['pending'], pending=counts['pending'],
                yes=counts['yes'], no=counts['no'], uncertain=counts['uncertain'],
                disputed=disagreements, complete=counts['pending'] == 0,
                conservative_rate=counts['yes']/n if n and not counts['pending'] else None,
                rate_status='no_candidates' if not n else ('pending_review' if counts['pending'] else 'complete'))


def token_indices(text, spans):
    words = list(re.finditer(r'\w+', text, flags=re.UNICODE))
    return {i for i, word in enumerate(words)
            if any(word.start() < span['end'] and word.end() > span['start'] for span in spans)}


def score(study, label_paths, output=None, reviewer_type='human'):
    manifest, tasks, refs = load_study(study)
    annotations = collections.defaultdict(list)
    seen = set()
    excluded = 0
    for path in label_paths:
        for label in readl(path):
            validate_label(label, tasks)
            if label['status'] != 'complete':
                continue
            if label['reviewer_type'] != reviewer_type:
                excluded += 1
                continue
            key = (label['task_id'], label['reviewer_id'])
            if key in seen:
                raise ValueError('Duplicate completed task/reviewer; provide one current export per reviewer.')
            seen.add(key)
            annotations[label['task_id']].append(label)
    reports = []
    for batch in manifest['batches']:
        ids = [k for k, t in tasks.items() if t['batch'] == batch['batch']]
        source, groups = {}, {}
        for method in ('B1', 'M'):
            selected = [k for k in ids if any(p['method'] == method for p in refs[k].get('pairs', []))]
            source[method] = {'source_relation': rate(selected, annotations, tasks),
                              'promotional_reuse': rate(selected, annotations, tasks, True),
                              'independent_later_comments': len({tasks[k]['later']['id'] for k in selected})}
            if method == 'M':
                preferred = [k for k in selected if any(p['method'] == 'M' and p.get('source_status') == 'preferred'
                                                       for p in refs[k]['pairs'])]
                source[method]['preferred_source_relation'] = rate(preferred, annotations, tasks)
                source[method]['preferred_promotional_reuse'] = rate(preferred, annotations, tasks, True)
        for evidence, method in [('full_text', 'B2'), ('added_fragment', 'M')]:
            selected = [k for k in ids if any(g['evidence_type'] == evidence for g in refs[k].get('groups', []))]
            groups[method] = rate(selected, annotations, tasks, True)
            groups[method]['available_groups'] = batch['groups'][evidence]['available']
            groups[method]['k'] = manifest['top_k']
        reports.append({'batch': batch['batch'], 'dataset_role': batch['dataset_role'],
                        'source_pairs': source, 'candidate_precision_at_k': groups})
    # Gold is compared only for preferred M sources; alternatives remain auditable.
    span_results = []
    for identifier, labels in annotations.items():
        task = tasks[identifier]
        if task['kind'] != 'source_pair':
            continue
        preferred = {p['pair_id'] for p in refs[identifier]['pairs']
                     if p['method'] == 'M' and p.get('source_status') == 'preferred'}
        for fragment in refs[identifier]['fragments']:
            if fragment['pair_id'] not in preferred:
                continue
            for label in labels:
                gold = label.get('gold_added_spans')
                if gold is None or label['source_relation'] != 'yes' or label['context_sufficient'] != 'yes':
                    continue
                predicted = fragment['later_added']
                if predicted['status'] != 'mapped':
                    span_results.append(dict(task_id=identifier, reviewer_id=label['reviewer_id'], status='mapping_unavailable'))
                    continue
                a = token_indices(task['later']['text'], predicted['spans'])
                b = token_indices(task['later']['text'], gold)
                tp = len(a & b)
                span_results.append(dict(task_id=identifier, reviewer_id=label['reviewer_id'], status='scored',
                                         predicted_tokens=len(a), gold_tokens=len(b), common_tokens=tp,
                                         token_f1=2*tp/(len(a)+len(b)) if a or b else 1.0,
                                         exact_token_set=a == b))
    # Do not automatically merge groups by shared comments. Human duplicate links are evidence.
    duplicate_links = []
    agreement = []
    for identifier, labels in annotations.items():
        for label in labels:
            if label.get('same_activity_as'):
                duplicate_links.append(dict(task_id=identifier, same_activity_as=label['same_activity_as'],
                                            reviewer_id=label['reviewer_id']))
        if len(labels) > 1:
            field = 'source_relation' if tasks[identifier]['kind'] == 'source_pair' else 'common_target'
            agreement.append(dict(task_id=identifier, reviewers=len(labels),
                                  primary_agrees=len({l[field] for l in labels}) == 1,
                                  context_agrees=len({l['promotion_context'] for l in labels}) == 1))
    result = dict(schema_version=1, reviewer_type=reviewer_type,
                  interpretation='Human-entered judgments' if reviewer_type == 'human' else 'AI-assisted development review; not human validation',
                  study_manifest_sha256=digest(Path(study) / 'study_manifest.json'),
                  label_files=[dict(file=Path(p).name, sha256=digest(p)) for p in label_paths],
                  selected_tasks=len(tasks), reviewed_tasks=len(annotations),
                  pending_tasks=len(tasks)-len(annotations), excluded_other_reviewer_type=excluded,
                  batches=reports, span_definition='Raw-text Unicode word tokens intersecting half-open code-point spans; separate result per reviewer.',
                  fragment_scores=span_results, duplicate_evidence_links=duplicate_links,
                  agreement=agreement, no_population_recall=True,
                  caveats=['Method-masked review is not a new unseen test.',
                           'Uncertain/disputed labels remain in the denominator; pending labels prevent final rates.',
                           'Candidate groups are not independent activities; duplicate links are reported separately.'])
    if output:
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        writej(output, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    prep = sub.add_parser('prepare')
    prep.add_argument('--run', type=Path, action='append', required=True)
    prep.add_argument('--output', type=Path, required=True)
    prep.add_argument('--top-k', type=int, default=10)
    prep.add_argument('--seed', type=int, default=20261126)
    prep.add_argument('--dataset-role', choices=['development', 'independent'], default='development')
    scoring = sub.add_parser('score')
    scoring.add_argument('--study', type=Path, required=True)
    scoring.add_argument('--labels', type=Path, action='append', required=True)
    scoring.add_argument('--output', type=Path, required=True)
    scoring.add_argument('--reviewer-type', choices=['human', 'ai_assisted'], default='human')
    args = parser.parse_args()
    try:
        if args.command == 'prepare':
            result = prepare(args.run, args.output, args.top_k, args.seed, args.dataset_role)
            print(json.dumps({'tasks': result['task_count'], 'output': str(args.output)}))
        else:
            result = score(args.study, args.labels, args.output, args.reviewer_type)
            print(json.dumps({k: result[k] for k in ('reviewer_type', 'selected_tasks', 'reviewed_tasks', 'pending_tasks')}))
    except (ValueError, KeyError, OSError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
