"""Verify the frozen release, then reproduce analysis and human scoring offline."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / 'releases' / 'v1.0.0'
STUDIES = ('development_v1', 'independent_v1')
BATCHES = ('midterms', 'focus_control', 'creator_pilot', 'independent_v1')


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8-sig').splitlines()
            if line.strip()]


def build_presentation_metrics(root=ROOT):
    # Import the existing scoring rule; the original scorer and labels stay unchanged.
    if __package__:
        from .evaluate import verdict
    else:
        from evaluate import verdict
    release = root / 'releases/v1.0.0'
    first_summary = read_json(root / 'evaluation/member2_summary.json')
    agreement = read_json(root / 'evaluation/second_review_v1/human_agreement_summary.json')
    ledger = read_json(root / 'evaluation/final_adjudication_v1/decisions.json')
    for name, checksum in ledger['source_sha256'].items():
        if digest(root / name) != checksum:
            raise ValueError(f'Adjudication source changed: {name}')
    original = ledger['pre_adjudication_agreement']
    if digest(root / original['path']) != original['sha256']:
        raise ValueError('The pre-adjudication agreement archive changed.')
    decisions = {item['task_id']: item for item in ledger['decisions']}
    if (len(decisions) != len(ledger['decisions']) or
            set(decisions) != {item['task_id'] for item in agreement['disagreements']}):
        raise ValueError('Final decisions must cover exactly the original disputed tasks.')
    classes = ('promotional', 'ordinary', 'nonpromotional_copy',
               'suspected_organized_denigration', 'uncertain')
    final_rows, method_rows, combined = [], [], {}
    for study in STUDIES:
        parent = root / 'evaluation' / study
        tasks = {item['task_id']: item for item in read_rows(parent / 'tasks.jsonl')}
        refs = read_json(parent / 'references.json')
        first = {item['task_id']: item for item in read_rows(parent / 'human_review_member2.jsonl')}
        second_dir = root / 'evaluation/second_review_v1' / study
        second = {item['task_id']: item for item in read_rows(
            second_dir / f'labels-{study}-second-review-member1.jsonl')}
        cross = read_json(second_dir / 'human_agreement.json')
        combined[study] = {key: cross[key] for key in ('batches', 'fragment_scores')}
        categories = {}
        for identifier, task in tasks.items():
            labels = [first[identifier]] + ([second[identifier]] if identifier in second else [])
            values = {verdict(label, task['kind'], True) for label in labels}
            category = ('promotional' if values == {'yes'} else
                        'ordinary' if values == {'no'} else 'uncertain')
            resolution = decisions.get(identifier)
            if resolution:
                if (resolution['study'], resolution['batch'], resolution['kind']) != (
                        study, task['batch'], task['kind']):
                    raise ValueError(f'{identifier}: adjudication task metadata differs.')
                category = resolution['final_category']
                if category not in classes:
                    raise ValueError(f'{identifier}: unsupported final category.')
            categories[identifier] = category
            final_rows.append({'task_id': identifier, 'study': study, 'batch': task['batch'],
                               'kind': task['kind'], 'category': category,
                               'decision_basis': 'user_adjudication' if resolution else
                               ('cross_review' if identifier in second else 'first_review'),
                               'promotion_positive': category == 'promotional'})
        for batch in dict.fromkeys(task['batch'] for task in tasks.values()):
            for kind, methods in (('source_pair', ('B1', 'M')), ('candidate_group', ('B2', 'M'))):
                for method in methods:
                    selected = []
                    for identifier, task in tasks.items():
                        if task['batch'] != batch or task['kind'] != kind:
                            continue
                        if kind == 'source_pair':
                            include = any(p['method'] == method for p in refs[identifier].get('pairs', []))
                        else:
                            evidence = 'full_text' if method == 'B2' else 'added_fragment'
                            include = any(g['evidence_type'] == evidence for g in refs[identifier].get('groups', []))
                        if include:
                            selected.append(identifier)
                    counts = Counter(categories[k] for k in selected)
                    row = {'study': study, 'batch': batch, 'kind': kind, 'method': method,
                           'selected': len(selected), 'counts': {name: counts[name] for name in classes},
                           'promotion_positive_rate': counts['promotional'] / len(selected) if selected else None,
                           'task_ids': selected}
                    if kind == 'source_pair':
                        row['distinct_later_comments'] = len({tasks[k]['later']['id'] for k in selected})
                    method_rows.append(row)
    result = {
        'schema_version': 2, 'release_version': 'v1.0.0', 'release_status': 'frozen',
        'date_local': '2026-11-27',
        'scope': {'independent_tasks': len(final_rows), 'cross_reviewed_subset': 26,
                  'random_core': 21, 'targeted_supplements': 5,
                  'original_disagreements': len(decisions), 'adjudicated_tasks': len(decisions),
                  'all_96_double_reviewed': False, 'supplements_fully_blind': False,
                  'adjudication_reviewer': 'member2', 'member1_readjudication_claimed': False},
        'first_review': {key: first_summary[key] for key in
                         ('total_tasks', 'completed_tasks', 'source_pair_metrics',
                          'candidate_group_metrics', 'fragment_localization')},
        'evaluation_with_cross_review': combined,
        'cross_review_agreement': agreement['metrics_by_sampling_role'],
        'original_disagreements': agreement['disagreements'],
        'final_adjudicated': {
            'decisions_path': 'evaluation/final_adjudication_v1/decisions.json',
            'classification_scope': 'Post-review display categories; suspected organized denigration is not verified organization or scale and is not a promotion-positive label.',
            'agreement_recomputed_after_adjudication': False,
            'by_method': method_rows, 'tasks': final_rows},
        'algorithm_counts': {},
        'diagnostics_source': 'evaluation/diagnostics_v1/source_scope_results.json',
        'caveats': first_summary['caveats']}
    for batch in BATCHES:
        summary = read_json(release / 'runs' / batch / 'summary.json')
        result['algorithm_counts'][batch] = {key: summary[key] for key in (
            'records', 'users', 'videos', 'whole_text_baseline_pairs', 'whole_text_baseline_later_posts',
            'local_reuse_with_additions_pairs', 'local_reuse_later_posts',
            'additional_later_posts_over_baseline', 'added_fragment_top_level_groups')}
    return result


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def digest(path, mode='bytes'):
    payload = path.read_bytes()
    if mode == 'text_lf':
        payload = payload.replace(b'\r\n', b'\n')
    elif mode != 'bytes':
        raise ValueError(f'Unknown hash mode: {mode}')
    return hashlib.sha256(payload).hexdigest()


def verify(manifest):
    failures = []
    for name, record in manifest['files'].items():
        path = (ROOT / name).resolve()
        if not path.is_relative_to(ROOT):
            raise ValueError(f'File is outside the repository: {name}')
        if not path.is_file():
            failures.append(f'Missing: {name}')
        elif digest(path, record['hash_mode']) != record['sha256']:
            failures.append(f'Changed: {name}')
    if failures:
        raise ValueError('\n'.join(failures))
    print(f"Verified {len(manifest['files'])} frozen files.", flush=True)


def run(*args):
    result = subprocess.run([sys.executable, *map(str, args)], cwd=ROOT,
                            capture_output=True, text=True, encoding='utf-8')
    if result.returncode:
        raise ValueError(f'Command failed: {args[0]}\n{result.stdout}\n{result.stderr}')
    return result


def reproduce(manifest, output):
    output = output.resolve()
    if output.exists():
        raise ValueError('Choose a new output directory; existing results are not overwritten.')
    if output == ROOT or ROOT.is_relative_to(output) or output.is_relative_to(RELEASE):
        raise ValueError('Output must be a separate experiment directory.')
    output.mkdir(parents=True)
    check = run('-m', 'unittest', 'discover', '-s', 'tests')
    (output / 'tests.txt').write_text(check.stdout + check.stderr, encoding='utf-8')
    print('Existing test suite passed.', flush=True)
    report = {'version': manifest['version'], 'runs': {}, 'human_scores': {}}
    for batch, expected in manifest['runs'].items():
        directory = output / batch
        run('scripts/analyze_reuse.py', '--input', expected['input'],
            '--config', manifest['analysis_config'], '--output', directory)
        actual = read_json(directory / 'summary.json')
        actual = {k: v for k, v in actual.items()
                  if k not in manifest['non_comparable_summary_fields']}
        if actual != expected['stable_summary']:
            raise ValueError(f'{batch}: reproducible summary fields changed.')
        for name, record in expected['deterministic_outputs'].items():
            if digest(directory / name, record['hash_mode']) != record['sha256']:
                raise ValueError(f'{batch}/{name}: output differs from the frozen result.')
        report['runs'][batch] = {'stable_summary_matches': True,
                                'matched_output_files': len(expected['deterministic_outputs'])}
        print(f'{batch}: summary and deterministic output hashes match.', flush=True)
    for study in ('development_v1', 'independent_v1'):
        parent = Path('evaluation') / study
        first = parent / 'human_review_member2.jsonl'
        target = output / 'evaluation' / f'{study}_first.json'
        run('scripts/evaluate.py', 'score', '--study', parent,
            '--labels', first, '--output', target)
        if read_json(target) != read_json(ROOT / parent / 'human_progress.json'):
            raise ValueError(f'{study}: first-review scores changed.')
        second = Path('evaluation/second_review_v1') / study
        target = output / 'evaluation' / f'{study}_cross.json'
        run('scripts/evaluate.py', 'score-second-review',
            '--packet', 'evaluation/second_review_v1/packet_manifest.json',
            '--study', parent, '--first-labels', first,
            '--second-labels', second / f'labels-{study}-second-review-member1.jsonl',
            '--output', target)
        if read_json(target) != read_json(ROOT / second / 'human_agreement.json'):
            raise ValueError(f'{study}: cross-review scores changed.')
        report['human_scores'][study] = {'first_review_matches': True,
                                        'cross_review_matches': True}
        print(f'{study}: both archived human scores reproduced.', flush=True)
    presentation = build_presentation_metrics()
    if presentation != read_json(RELEASE / 'presentation_metrics.json'):
        raise ValueError('Final adjudicated presentation metrics changed.')
    (output / 'presentation_metrics.json').write_text(
        json.dumps(presentation, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    report['final_adjudicated_metrics_match'] = True
    print('Final human adjudication and presentation metrics reproduced.', flush=True)
    arguments = ['scripts/render_review.py']
    for batch in manifest['runs']:
        arguments.extend(['--run', output / batch])
    run(*arguments, '--limit', '10', '--output', output / 'evidence.html')
    if digest(output / 'evidence.html', 'text_lf') != digest(RELEASE / 'evidence.html', 'text_lf'):
        raise ValueError('The rendered evidence page differs from the frozen page.')
    report['evidence_page_matches'] = True
    (output / 'verification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Reproduction complete: {output}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-only', action='store_true', help='Check files without rerunning analysis.')
    parser.add_argument('--output', type=Path, default=ROOT / 'results' / 'reproduced-v1.0.0')
    args = parser.parse_args()
    try:
        manifest = read_json(RELEASE / 'manifest.json')
        verify(manifest)
        if not args.verify_only:
            reproduce(manifest, args.output)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
