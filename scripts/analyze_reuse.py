"""Offline comment-reuse analysis with explicit input paths.

Input is JSONL with id, user_id, text, created_at, created_unix, and video_id.
Optional provenance fields (url, source_file, parent_id, record_type) are kept in
review exports. Comments are sorted by (created_unix, id); conflicting duplicate
IDs are rejected. Input files are never modified.

Detection uses only the Python standard library. Optional psutil records memory.
The earlier-source matcher uses a trailing record window, while fragment ranking
uses whole-corpus frequencies; this is an offline analysis, not an online alert.

No promotion words or seed IDs affect matching/ranking. --seed enables a post-hoc
audit only. Accepted JSON formats: a list of comment IDs; {"ids": [...]};
{"members": [{"id": "..."}], "common_promotion_term": "..."}; or the same object
wrapped in {"promotional_burst": ...}. The term is optional.
"""
from __future__ import annotations
import argparse
import collections
import difflib
import hashlib
import json
import math
import platform
import re
import statistics
import subprocess
import tempfile
import time
import unicodedata
from datetime import datetime
from itertools import combinations
from pathlib import Path

WORD = re.compile(r"\w+", re.UNICODE)
URL = re.compile(r'https?://\S+|www\.\S+', re.I)
DEFAULTS = {
    'window_records': 500,
    'max_age_hours': 24,
    'minimum_normalized_chars': 40,
    'minimum_unique_char5': 30,
    'baseline_jaccard': .70,
    'local_earlier_char5_containment': .80,
    'local_earlier_token_coverage': .80,
    'min_source_tokens': 8,
    'min_contiguous_matching_tokens': 5,
    'min_added_fragment_chars': 5,
    'fragment_burst_seconds': 900,
    'fragment_min_burst_users': 3,
    'ambiguity_min_matched_fraction': .90,
    'ambiguity_max_coverage_difference': .05,
}


def resolve_config(config, window):
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise ValueError('Configuration must be a JSON object.')
    unknown = config.keys() - DEFAULTS.keys()
    if unknown:
        raise ValueError(f'Unknown configuration keys: {", ".join(sorted(unknown))}')
    values = {**DEFAULTS, **config}
    if window is not None:
        values['window_records'] = window
    for key, default in DEFAULTS.items():
        value = values[key]
        if isinstance(default, int):
            minimum = 2 if key == 'window_records' else 1
            if type(value) is not int or value < minimum:
                raise ValueError(f'{key} must be an integer >= {minimum}.')
        elif type(value) not in (int, float) or not 0 < value <= 1:
            raise ValueError(f'{key} must be in (0, 1].')
    return values


def read_rows(raw):
    by_id = {}
    duplicates = 0
    for line_number, line in enumerate(raw.splitlines(), 1):
        if not line.strip():
            continue
        identifier = None
        try:
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError('expected a JSON object')
            identifier = row.get('id')
            for field in ('id', 'user_id', 'video_id', 'created_at'):
                if not isinstance(row.get(field), str) or not row[field].strip():
                    raise ValueError(f'{field} must be nonempty text')
            if not isinstance(row.get('text'), str):
                raise ValueError('text must be a string')
            unix = row.get('created_unix')
            if type(unix) not in (int, float) or not math.isfinite(unix):
                raise ValueError('created_unix must be a finite number')
            stamp = datetime.fromisoformat(row['created_at'].replace('Z', '+00:00'))
            if stamp.tzinfo is None or not math.isclose(stamp.timestamp(), unix, rel_tol=0, abs_tol=1e-6):
                raise ValueError('created_at must include a timezone and agree with created_unix')
            if identifier in by_id:
                previous = by_id[identifier]
                fields = ('text', 'user_id', 'video_id', 'created_unix')
                conflicts = [field for field in fields if row[field] != previous[field]]
                if conflicts:
                    raise ValueError(f'conflicting duplicate ID in {", ".join(conflicts)}')
                duplicates += 1
                # Prefer the record with the most available provenance, with a fixed tie-break.
                row = min((previous, row), key=lambda p: (
                    -sum(bool(p.get(k)) for k in ('url', 'source_file', 'record_type', 'parent_id')),
                    json.dumps(p, sort_keys=True, ensure_ascii=True),
                ))
            by_id[identifier] = row
        except (ValueError, OverflowError, OSError) as error:
            raise ValueError(f'Input line {line_number}, ID {identifier!r}: {error}') from error
    return sorted(by_id.values(), key=lambda p: (p['created_unix'], p['id'])), by_id, duplicates

def norm(text):
    text = URL.sub(' ', unicodedata.normalize('NFKC', text).casefold())
    return ''.join(c for c in text if c.isalnum()), WORD.findall(text)


def raw_token_spans(text, tokens):
    """Map normalization back to Python character offsets, or decline unsafe mapping."""
    chunks = []
    start = 0
    for end in range(1, len(text) + 1):
        if end < len(text) and unicodedata.category(text[end]).startswith('M'):
            continue
        chunks.append((unicodedata.normalize('NFKC', text[start:end]).casefold(), start, end))
        start = end
    normalized = ''.join(chunk for chunk, _, _ in chunks)
    if normalized != unicodedata.normalize('NFKC', text).casefold():
        return None, [], 'normalization_crosses_character_clusters'
    offsets = [(start, end) for chunk, start, end in chunks for _ in chunk]
    urls = list(URL.finditer(normalized))
    # Keep normalized offsets valid while excluding URLs from the word sequence.
    masked = URL.sub(lambda match: ' ' * len(match.group()), normalized)
    words = list(WORD.finditer(masked))
    if [match.group() for match in words] != tokens:
        return None, [], 'normalized_tokens_disagree'
    spans = [(offsets[m.start()][0], offsets[m.end() - 1][1]) for m in words]
    if any(previous[1] > current[0] for previous, current in zip(spans, spans[1:])):
        return None, [], 'normalization_splits_a_character_across_tokens'
    return spans, [(offsets[m.start()][0], offsets[m.end() - 1][1]) for m in urls], 'mapped'

def shingle(text):
    return {text[i:i+5] for i in range(max(0,len(text)-4))}

def record(p):
    return {k:p.get(k) for k in ['id','user_id','text','created_at','created_unix','video_id','url','source_file','record_type','parent_id']}

def best_burst(indices, rows, seconds=900):
    indices = sorted(indices)
    left = 0; counts = collections.Counter(); best=[]; most=0
    for right, idx in enumerate(indices):
        counts[rows[idx]['user_id']] += 1
        while rows[idx]['created_unix']-rows[indices[left]]['created_unix']>seconds:
            u=rows[indices[left]]['user_id'];counts[u]-=1
            if counts[u]==0:del counts[u]
            left+=1
        if len(counts)>most:
            most=len(counts);best=indices[left:right+1]
    return best,most

def phrase_grams(tokens):
    grams = {word for word in tokens if len(word) >= 5}
    for size in (2, 3, 4):
        grams.update(' '.join(tokens[index:index + size]) for index in range(len(tokens) - size + 1)
                     if sum(map(len, tokens[index:index + size])) >= 10)
    return grams


def rank_fragments(postings, rows, total_df, seconds, min_users):
    result=[]; n=len(rows)
    for phrase, inds in postings.items():
        if len(inds)<min_users:continue
        inds=sorted(inds); burst,users=best_burst(inds,rows,seconds)
        if users<min_users:continue
        global_df=total_df.get(phrase,len(inds))
        score=users*math.log1p(n/global_df)*(len(burst)/len(inds))
        result.append({'fragment':phrase,'posts':len(inds),'users':len({rows[i]['user_id'] for i in inds}),
                       'burst_posts':len(burst),'burst_users':users,'burst_seconds':rows[burst[-1]]['created_unix']-rows[burst[0]]['created_unix'],
                       'score':round(score,5),'global_document_frequency':global_df,
                       'started_at':rows[inds[0]]['created_at'],'ended_at':rows[inds[-1]]['created_at'],
                       'burst_started_at':rows[burst[0]]['created_at'],'burst_ended_at':rows[burst[-1]]['created_at'],
                       'ids':[rows[i]['id'] for i in inds],'burst_ids':[rows[i]['id'] for i in burst]})
    return sorted(result,key=lambda x:(-x['score'],-x['burst_users'],x['fragment']))

def load_seed(path):
    """Read caller-supplied audit IDs without loading any default data."""
    value = json.loads(path.read_text(encoding='utf-8'))
    if isinstance(value, dict):
        value = value.get('promotional_burst', value)
    if isinstance(value, list):
        members, term = value, None
    elif isinstance(value, dict):
        members = value.get('members', value.get('ids'))
        term = value.get('common_promotion_term')
        if not isinstance(members, list):
            raise ValueError('Seed JSON must contain a members or ids list.')
        if term is not None and (not isinstance(term, str) or not term.strip()):
            raise ValueError('Optional common_promotion_term must be nonempty text.')
    else:
        raise ValueError('Seed JSON must be an ID list or an object.')
    ids = set()
    for member in members:
        identifier = member.get('id') if isinstance(member, dict) else member
        if not isinstance(identifier, str) or not identifier:
            raise ValueError('Every seed member must provide a nonempty comment ID.')
        ids.add(identifier)
    return ids, term


def stable_id(kind, *values):
    key = json.dumps(values, ensure_ascii=True, separators=(',', ':')).encode('ascii')
    return f'{kind}-{hashlib.sha256(key).hexdigest()[:24]}'


def choose_sources(local, config):
    by_later = collections.defaultdict(list)
    for pair in local:
        by_later[pair['later_id']].append(pair)
    chosen = {}
    for later_id, candidates in by_later.items():
        ordered = sorted(candidates, key=lambda pair: (
            -pair['matched_tokens'], -pair['matched_tokens'] / pair['earlier_tokens'],
            -pair['longest_token_block'], pair['time_gap_seconds'], pair['record_gap'], pair['earlier_id'],
        ))
        primary = ordered[0]
        coverage = primary['matched_tokens'] / primary['earlier_tokens']
        close_alternates = [pair['pair_id'] for pair in ordered[1:]
                            if pair['matched_tokens'] >= primary['matched_tokens'] * config['ambiguity_min_matched_fraction']
                            and abs(pair['matched_tokens'] / pair['earlier_tokens'] - coverage)
                            <= config['ambiguity_max_coverage_difference']]
        for rank, pair in enumerate(ordered, 1):
            pair.update(source_rank=rank, source_status='preferred' if rank == 1 else 'alternative',
                        preferred_pair_id=primary['pair_id'], source_ambiguous=bool(close_alternates))
        primary.update(alternative_pair_ids=[pair['pair_id'] for pair in ordered[1:]],
                       close_alternative_pair_ids=close_alternates,
                       selection_order=['matched_tokens_desc', 'token_coverage_desc', 'longest_block_desc',
                                        'time_gap_asc', 'record_gap_asc', 'earlier_id_asc'])
        chosen[later_id] = primary
    return chosen


def mapped_regions(text, mapping, regions):
    spans, urls, status = mapping
    def excerpt(start, end):
        return {'start': start, 'end': end, 'text': text[start:end]}

    matches = []
    if spans is not None:
        for token_start, token_end in regions:
            start, end = spans[token_start][0], spans[token_end - 1][1]
            # URL evidence is separate. A removed URL must not receive a match highlight.
            for url_start, url_end in urls:
                if start < url_start < end:
                    matches.append(excerpt(start, url_start))
                    start = url_end
            matches.append(excerpt(start, end))
    return {'status': status, 'spans': matches, 'urls': [excerpt(start, end) for start, end in urls]}


def fragment_record(pair, match, by_id, mappings):
    earlier = by_id[pair['earlier_id']]
    later = by_id[pair['later_id']]
    blocks, additions = match
    earlier_regions = [(block.a, block.a + block.size) for block in blocks if block.size]
    later_regions = [(block.b, block.b + block.size) for block in blocks if block.size]
    return {
        'pair_id': pair['pair_id'], 'earlier_id': earlier['id'], 'later_id': later['id'],
        'source_status': pair['source_status'], 'offset_unit': 'python_unicode_code_points_half_open',
        'earlier_shared': mapped_regions(earlier['text'], mappings[earlier['id']], earlier_regions),
        'later_shared': mapped_regions(later['text'], mappings[later['id']], later_regions),
        'later_added': mapped_regions(later['text'], mappings[later['id']], additions),
    }


def residual_postings(pairs, ids_to_index):
    postings = collections.defaultdict(set)
    for pair in pairs:
        for added in pair['added_fragments']:
            for gram in phrase_grams(added.split()):
                postings[gram].add(ids_to_index[pair['later_id']])
    return postings


def group_jaccard(ids, by_id, shingle_sets, threshold):
    all_scores, cross_author = [], []
    for a, b in combinations(ids, 2):
        first, second = shingle_sets[a], shingle_sets[b]
        union_size = len(first | second)
        if not union_size:
            continue
        score = len(first & second) / union_size
        all_scores.append(score)
        if by_id[a]['user_id'] != by_id[b]['user_id']:
            cross_author.append(score)

    def describe(scores):
        return {'pairs': len(scores), 'median': round(statistics.median(scores), 6) if scores else None,
                'above_threshold_pairs': sum(score >= threshold for score in scores)}

    return {'threshold': threshold, 'all': describe(all_scores), 'cross_author': describe(cross_author)}


def build_activities(ranking, evidence_type, by_id, sources, shingle_sets, threshold):
    by_members = collections.defaultdict(list)
    for fragment in ranking:
        by_members[tuple(sorted(fragment['burst_ids']))].append(fragment)

    source_grams = {identifier: set().union(*(phrase_grams(added.split()) for added in pair['added_fragments']))
                    for identifier, pair in sources.items()}
    groups = []
    member_sets = []
    for members, fragments in by_members.items():
        primary = fragments[0]
        burst_ids = primary['burst_ids']
        group_phrases = {fragment['fragment'] for fragment in fragments}
        linked_ids = [identifier for identifier in burst_ids if identifier in sources]
        supporting_ids = [identifier for identifier in linked_ids if group_phrases & source_grams[identifier]]
        groups.append({
            'activity_id': stable_id(evidence_type, *members), 'evidence_type': evidence_type,
            'fragment': primary['fragment'], 'score': primary['score'], 'rank': len(groups) + 1,
            'aliases': fragments[1:], 'ids': primary['ids'], 'burst_ids': list(members),
            'posts': primary['posts'], 'users': primary['users'],
            'burst_posts': primary['burst_posts'], 'burst_users': primary['burst_users'],
            'started_at': primary['started_at'], 'ended_at': primary['ended_at'],
            'burst_started_at': primary['burst_started_at'], 'burst_ended_at': primary['burst_ended_at'],
            'burst_seconds': primary['burst_seconds'],
            'video_ids': sorted({by_id[identifier]['video_id'] for identifier in burst_ids}),
            'source_pair_ids': [sources[identifier]['pair_id'] for identifier in linked_ids],
            'source_linked_posts': len(linked_ids),
            'supporting_pair_ids': [sources[identifier]['pair_id'] for identifier in supporting_ids],
            'source_coverage': len(supporting_ids) / len(burst_ids),
            'source_status': 'fragment_in_added_text' if supporting_ids else 'no_supporting_source_found',
            'dedup_basis': 'identical_burst_member_ids',
            'jaccard': group_jaccard(burst_ids, by_id, shingle_sets, threshold),
            'variant_of': None, 'partially_overlaps': [],
        })
        member_sets.append(set(members))

    # Compare only groups with an actual overlap, without merging via shared members.
    groups_by_member = collections.defaultdict(list)
    def nested(first, second):
        return any(f' {a} ' in f' {b} ' or f' {b} ' in f' {a} '
                   for a in first for b in second)

    phrases = [[group['fragment'], *(alias['fragment'] for alias in group['aliases'])] for group in groups]
    parents = collections.defaultdict(list)
    for index, members in enumerate(member_sets):
        neighbors = {other for member in members for other in groups_by_member[member]}
        for other in sorted(neighbors):
            if members < member_sets[other] and nested(phrases[index], phrases[other]):
                parents[index].append(other)
            elif member_sets[other] < members and nested(phrases[index], phrases[other]):
                parents[other].append(index)
            elif not (members <= member_sets[other] or member_sets[other] <= members):
                groups[index]['partially_overlaps'].append(groups[other]['activity_id'])
                groups[other]['partially_overlaps'].append(groups[index]['activity_id'])
        for member in members:
            groups_by_member[member].append(index)
    for child, candidates in parents.items():
        parent = min(candidates, key=lambda index: (len(member_sets[index]), groups[index]['rank']))
        groups[child]['variant_of'] = groups[parent]['activity_id']
    return groups


def write_jsonl(path, rows):
    with path.open('w', encoding='utf-8', newline='\n') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')


def export_review(out, by_id, pairs, activities):
    blind, links = {}, collections.defaultdict(list)
    for pair in pairs:
        earlier_id, later_id = pair['earlier_id'], pair['later_id']
        identifier = stable_id('review', earlier_id, later_id)
        if identifier not in blind:
            blind[identifier] = {'review_id': identifier, 'kind': 'source_pair',
                                 'earlier': record(by_id[earlier_id]), 'later': record(by_id[later_id])}
        links[identifier].append({'pair_id': pair['pair_id'], 'method': pair['method']})
    for group in activities:
        member_ids = group['burst_ids']
        identifier = stable_id('review', member_ids)
        if identifier not in blind:
            members = sorted(member_ids, key=lambda mid: (by_id[mid]['created_unix'], mid))
            blind[identifier] = {'review_id': identifier, 'kind': 'candidate_group',
                                 'members': [record(by_id[mid]) for mid in members]}
        links[identifier].append({'activity_id': group['activity_id'], 'rank': group['rank'],
                                  'evidence_type': group['evidence_type'], 'variant_of': group['variant_of']})
    write_jsonl(out / 'review_blind.jsonl', (blind[identifier] for identifier in sorted(blind)))
    write_jsonl(out / 'review_map.jsonl', ({'review_id': identifier, 'candidates': links[identifier]}
                                         for identifier in sorted(links)))


def write_manifest(out, input_path, digest, summary, started):
    script = Path(__file__).resolve()
    revision = None
    try:
        revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=script.parent,
                                           text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        pass
    snapshot = None
    metadata_path = input_path.parent / 'manifest.json'
    if metadata_path.is_file():
        try:
            metadata = json.loads(metadata_path.read_text(encoding='utf-8'))
            snapshot = next((item for item in metadata.get('snapshots', [])
                             if item['file'] == input_path.name and item['sha256'] == digest), None)
        except (OSError, ValueError, AttributeError, KeyError, TypeError):
            pass  # Local inputs may use a different manifest format.
    files = ('summary.json', 'baseline_pairs.json', 'local_reuse_pairs.json', 'fragment_ranking.json',
             'residual_fragment_ranking.json', 'review_samples.json', 'pairs.jsonl', 'fragments.jsonl',
             'activities.jsonl', 'review_blind.jsonl', 'review_map.jsonl', 'residual_ranking_all_sources.json')
    manifest = {
        'schema_version': 1, 'input': str(input_path), 'input_sha256': digest, 'snapshot': snapshot,
        'git_head': revision, 'analysis_source_sha256': hashlib.sha256(script.read_bytes()).hexdigest(),
        'parameters': summary['parameters'], 'python': platform.python_version(), 'platform': platform.platform(),
        'unique_records': summary['records'], 'duplicate_records': summary['duplicate_records'],
        'excluded_short_posts': summary['excluded_short_posts'],
        'candidate_comparisons': summary['candidate_comparisons'], 'postings_visited': summary['postings_visited'],
        'analysis_seconds': summary['runtime_seconds'], 'analysis_and_export_seconds': round(time.perf_counter() - started, 3),
        'current_rss_mb': summary['current_rss_mb'], 'peak_process_memory_mb': summary['peak_process_memory_mb'],
        'memory_measurement': summary['memory_measurement'],
        'output_sha256': {name: hashlib.sha256((out / name).read_bytes()).hexdigest() for name in files},
    }
    (out / 'run_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n',
                                          encoding='utf-8')


def publish_results(staged, out):
    lock_path = out / '.publish.lock'
    try:
        lock = lock_path.open('x', encoding='utf-8')
    except FileExistsError as error:
        raise ValueError(f'Output directory is being published: {out}. Use another output directory.') from error
    try:
        with lock:
            names = sorted(path.name for path in staged.iterdir() if path.name != 'run_manifest.json')
            for name in [*names, 'run_manifest.json']:
                (staged / name).replace(out / name)
    finally:
        lock_path.unlink()

def run(input_path, out, seed_path=None, window=None, config=None):
    input_path, out = Path(input_path), Path(out)
    config = resolve_config(config, window)
    window = config['window_records']
    audit = load_seed(Path(seed_path)) if seed_path is not None else None
    started = time.perf_counter()
    raw = input_path.read_bytes()
    rows, byid, duplicates = read_rows(raw)
    digest = hashlib.sha256(raw).hexdigest()
    tokens, sets, qualified = [], [], []
    index = collections.defaultdict(set)
    global_grams = collections.defaultdict(set)
    for i, post in enumerate(rows):
        chars, words = norm(post['text'])
        tokens.append(words)
        sets.append(shingle(chars))
        qualified.append(len(chars) >= config['minimum_normalized_chars']
                         and len(sets[i]) >= config['minimum_unique_char5'])
        for gram in phrase_grams(words):
            global_grams[gram].add(i)
    df={g:len(ids) for g,ids in global_grams.items()}
    burst_args = (config['fragment_burst_seconds'], config['fragment_min_burst_users'])
    discovery = rank_fragments(global_grams, rows, df, *burst_args)
    baseline, local, matches = [], [], {}
    comparisons = lookups = 0
    jaccard_threshold = config['baseline_jaccard']
    containment_threshold = config['local_earlier_char5_containment']
    for j,p in enumerate(rows):
        expired=j-window
        if expired >= 0 and qualified[expired]:
            for g in sets[expired]:
                index[g].remove(expired)
                if not index[g]:
                    del index[g]
        if not qualified[j]:
            continue
        overlaps = collections.Counter()
        for gram in sets[j]:
            prior = index.get(gram, ())
            lookups += len(prior)
            overlaps.update(prior)
        for i, shared in sorted(overlaps.items()):
            gap = p['created_unix'] - rows[i]['created_unix']
            if not 0 < gap <= config['max_age_hours'] * 3600 or rows[i]['user_id'] == p['user_id']:
                continue
            # Jaccard's union is at least max(|A|, |B|); containment uses |A|.
            # A candidate can be pruned only if both necessary bounds fail.
            if (shared / max(len(sets[i]), len(sets[j])) < jaccard_threshold
                    and shared / len(sets[i]) < containment_threshold):
                continue
            comparisons += 1
            jac = shared / (len(sets[i]) + len(sets[j]) - shared)
            common = {'earlier_id': rows[i]['id'], 'later_id': p['id'], 'jaccard': round(jac, 6),
                      'record_gap': j - i, 'time_gap_seconds': gap}
            if jac >= jaccard_threshold:
                baseline.append({**common, 'pair_id': stable_id('baseline', rows[i]['id'], p['id'])})
            containment = shared / len(sets[i])
            if containment < containment_threshold or len(tokens[i]) < config['min_source_tokens']:
                continue
            blocks = difflib.SequenceMatcher(None, tokens[i], tokens[j], autojunk=False).get_matching_blocks()
            matched = sum(block.size for block in blocks)
            longest = max(block.size for block in blocks)
            coverage = matched / len(tokens[i])
            if coverage < config['local_earlier_token_coverage'] or longest < config['min_contiguous_matching_tokens']:
                continue
            additions, regions = [], []
            cursor = 0
            for block in blocks:
                added = ' '.join(tokens[j][cursor:block.b])
                if len(added) >= config['min_added_fragment_chars']:
                    additions.append(added)
                    regions.append((cursor, block.b))
                cursor = block.b + block.size
            if not additions:
                continue
            pair_id = stable_id('local', rows[i]['id'], p['id'])
            local.append({**common, 'pair_id': pair_id, 'earlier_char5_containment': round(containment, 6),
                          'earlier_token_coverage': round(coverage, 6), 'matched_tokens': matched,
                          'earlier_tokens': len(tokens[i]), 'longest_token_block': longest,
                          'added_fragments': additions, 'baseline_accepts_pair': jac >= jaccard_threshold})
            matches[pair_id] = (blocks, regions)
        for gram in sets[j]:
            index[gram].add(j)
    ids_to_index={p['id']:i for i,p in enumerate(rows)}
    sources = choose_sources(local, config)
    residual_ranking = rank_fragments(residual_postings(sources.values(), ids_to_index), rows, df, *burst_args)
    all_sources_ranking = rank_fragments(residual_postings(local, ids_to_index), rows, df, *burst_args)
    shingle_sets = {identifier: sets[index] for identifier, index in ids_to_index.items()}
    for group in residual_ranking:
        stats = group_jaccard(group['ids'], byid, shingle_sets, .70)
        group['within_group_jaccard_median'] = stats['all']['median']
        group['within_group_jaccard_ge070_pairs'] = stats['all']['above_threshold_pairs']
        group['within_group_pairs'] = stats['all']['pairs']
        group['examples'] = [record(byid[identifier]) for identifier in group['ids'][:3]]
    full_groups = build_activities(discovery, 'full_text', byid, sources, shingle_sets, jaccard_threshold)
    added_groups = build_activities(residual_ranking, 'added_fragment', byid, sources, shingle_sets, jaccard_threshold)
    mappings = {identifier: raw_token_spans(byid[identifier]['text'], tokens[ids_to_index[identifier]])
                for pair in local for identifier in (pair['earlier_id'], pair['later_id'])}
    fragments = [fragment_record(pair, matches[pair['pair_id']], byid, mappings) for pair in local]
    baseline_later={p['later_id'] for p in baseline}; local_later={p['later_id'] for p in local}
    summary={'input':str(input_path),'input_sha256':digest,'records':len(rows),
             'users':len({p['user_id'] for p in rows}),'videos':len({p['video_id'] for p in rows}),
             'parameters':config,'duplicate_records':duplicates,'eligible_posts':sum(qualified),
             'excluded_short_posts':len(rows)-sum(qualified),'candidate_comparisons':comparisons,'postings_visited':lookups,
             'first_comment_at':rows[0]['created_at'] if rows else None,
             'last_comment_at':rows[-1]['created_at'] if rows else None,
             'comment_record_types':dict(collections.Counter(p.get('record_type') or 'unknown' for p in rows)),
             'whole_text_baseline_pairs':len(baseline),'whole_text_baseline_later_posts':len({p['later_id'] for p in baseline}),
             'local_reuse_with_additions_pairs':len(local),'local_reuse_later_posts':len({p['later_id'] for p in local}),
             'local_only_pairs':sum(not p['baseline_accepts_pair'] for p in local),
             'local_only_later_posts':len({p['later_id'] for p in local if not p['baseline_accepts_pair']}),
             'additional_later_posts_over_baseline':len(local_later-baseline_later),
             'additional_later_post_ids':sorted(local_later-baseline_later),
             'baseline_only_later_post_ids':sorted(baseline_later-local_later),
             'later_posts_with_alternatives':sum(bool(p['alternative_pair_ids']) for p in sources.values()),
             'ambiguous_later_posts':sum(p['source_ambiguous'] for p in sources.values()),
             'source_mapping_fallbacks':sum(status != 'mapped' for _, _, status in mappings.values()),
             'ranked_full_text_fragments':len(discovery),'ranked_residual_fragments':len(residual_ranking),
             'ranked_all_source_residual_fragments':len(all_sources_ranking),
             'full_text_groups':len(full_groups),'added_fragment_groups':len(added_groups),
             'full_text_top_level_groups':sum(g['variant_of'] is None for g in full_groups),
             'added_fragment_top_level_groups':sum(g['variant_of'] is None for g in added_groups),
             'runtime_seconds':round(time.perf_counter()-started,3),'interpretation':'Offline exploratory text-reuse candidates, not bot labels or an accuracy estimate. An optional seed is used only for post-hoc auditing.'}
    try:
        import psutil
        mem=psutil.Process().memory_info()
        summary['current_rss_mb'] = round(mem.rss / 1024**2, 2)
        peak = getattr(mem, 'peak_wset', None)
        summary['peak_process_memory_mb'] = round(peak / 1024**2, 2) if peak is not None else None
        summary['memory_measurement'] = 'RSS sample after analysis; peak working set where supported. Before export.'
    except ImportError:
        summary.update(current_rss_mb=None, peak_process_memory_mb=None, memory_measurement='psutil unavailable')
    if audit is not None:
        seed_ids, seed_term = audit
        baselater={p['later_id'] for p in baseline};locallater={p['later_id'] for p in local}
        summary['historical_seed_posthoc']={'posts':len(seed_ids),'present':len(seed_ids&set(byid)),
            'baseline_earlier_match_posts':len(seed_ids&baselater),'local_reuse_with_additions_posts':len(seed_ids&locallater),
            'local_only_earlier_match_posts':len((seed_ids&locallater)-baselater),'historical_term':seed_term,
            'term_present_in_raw_seed_posts':sum(seed_term.casefold() in byid[i]['text'].casefold() for i in seed_ids if i in byid) if seed_term is not None else None,
            'historical_seed_ids':sorted(seed_ids)}
        for target,key in [(discovery,'full_fragment_rank'),(residual_ranking,'residual_fragment_rank')]:
            matching=[(rank+1,g) for rank,g in enumerate(target) if seed_ids&set(g['ids'])]
            matching.sort(key=lambda x:(-len(seed_ids&set(x[1]['ids'])),x[0]))
            summary['historical_seed_posthoc'][key]=[{'rank':rank,'fragment':g['fragment'],'matched_seed_posts':len(seed_ids&set(g['ids']))} for rank,g in matching[:5]]
    # Deterministic review queue: all local-only pairs plus first baseline-compatible pairs;
    # full matched seed records remain accessible through pair JSON + raw input.
    queue = sorted(local, key=lambda p: (p['baseline_accepts_pair'], -len(' '.join(p['added_fragments'])),
                                         p['later_id']))[:35]
    samples = [{**p, 'earlier': record(byid[p['earlier_id']]), 'later': record(byid[p['later_id']])} for p in queue]
    pairs = [{**pair, 'method': method} for method, items in (('B1', baseline), ('M', local)) for pair in items]
    activities = full_groups + added_groups
    json_results = {'summary.json': summary, 'baseline_pairs.json': baseline, 'local_reuse_pairs.json': local,
                    'fragment_ranking.json': discovery, 'residual_fragment_ranking.json': residual_ranking,
                    'residual_ranking_all_sources.json': all_sources_ranking, 'review_samples.json': samples}
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.analysis-', dir=out) as temp_directory:
        staged = Path(temp_directory)
        for name, value in json_results.items():
            (staged / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
        export_review(staged, byid, pairs, activities)
        write_jsonl(staged / 'pairs.jsonl', pairs)
        write_jsonl(staged / 'fragments.jsonl', fragments)
        write_jsonl(staged / 'activities.jsonl', activities)
        write_manifest(staged, input_path, digest, summary, started)
        publish_results(staged, out)
    print(json.dumps(summary,ensure_ascii=False))
    return summary

def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--input', type=Path, required=True,
                        help='Input JSONL file; no default dataset is loaded.')
    parser.add_argument('--output', type=Path, default=Path('results/run'),
                        help='Output directory, relative to the current directory (default: results/run).')
    parser.add_argument('--seed', type=Path,
                        help='Optional caller-supplied seed JSON for post-hoc auditing only.')
    parser.add_argument('--window', type=int,
                        help='Override the trailing record window, including the current record (default: 500).')
    parser.add_argument('--config', type=Path,
                        help='Optional JSON object overriding defaults; --window takes precedence.')
    args = parser.parse_args()
    if not args.input.is_file():
        parser.error(f'Input file does not exist: {args.input}')
    if args.seed is not None and not args.seed.is_file():
        parser.error(f'Seed file does not exist: {args.seed}')
    try:
        config = json.loads(args.config.read_text(encoding='utf-8-sig')) if args.config else None
        if args.config and not isinstance(config, dict):
            raise ValueError('Configuration must be a JSON object.')
        run(args.input, args.output, args.seed, args.window, config)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
