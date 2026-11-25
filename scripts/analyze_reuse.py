"""Offline comment-reuse analysis with explicit input paths.

Input is JSONL with id, user_id, text, created_at, created_unix, and video_id.
Optional provenance fields (url, source_file, parent_id, record_type) are kept in
review samples. Comments are sorted by (created_unix, id); duplicate IDs retain
their last input record. Input files are never modified.

Detection uses only the Python standard library. Optional psutil records memory.
The earlier-source matcher uses a trailing record window, while fragment ranking
uses whole-corpus frequencies; this is an offline analysis, not an online alert.

No promotion words or seed IDs affect matching/ranking. --seed enables a post-hoc
audit only. Accepted JSON formats: a list of comment IDs; {"ids": [...]};
{"members": [{"id": "..."}], "common_promotion_term": "..."}; or the same object
wrapped in {"promotional_burst": ...}. The term is optional.
"""
from __future__ import annotations
import argparse, collections, difflib, hashlib, json, math, re, time, unicodedata
from itertools import combinations
from pathlib import Path



WORD = re.compile(r"\w+", re.UNICODE)
URL = re.compile(r'https?://\S+|www\.\S+', re.I)

def norm(text):
    text = URL.sub(' ', unicodedata.normalize('NFKC', text).casefold())
    return ''.join(c for c in text if c.isalnum()), WORD.findall(text)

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

def rank_fragments(postings, rows, total_df, min_users=3):
    result=[]; n=len(rows)
    for phrase, inds in postings.items():
        if len(inds)<min_users:continue
        inds=sorted(set(inds)); burst,users=best_burst(inds,rows)
        if users<min_users:continue
        global_df=total_df.get(phrase,len(inds))
        score=users*math.log1p(n/global_df)*(len(burst)/len(inds))
        result.append({'fragment':phrase,'posts':len(inds),'users':len({rows[i]['user_id'] for i in inds}),
                       'burst_posts':len(burst),'burst_users':users,'burst_seconds':rows[burst[-1]]['created_unix']-rows[burst[0]]['created_unix'],
                       'score':round(score,5),'global_document_frequency':global_df,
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

def run(input_path, out, seed_path=None, window=500):
    input_path, out = Path(input_path), Path(out)
    if window < 2:
        raise ValueError('window must be at least 2 records, including the current one.')
    audit = load_seed(Path(seed_path)) if seed_path is not None else None
    started=time.perf_counter(); raw=input_path.read_bytes(); rows=[json.loads(s) for s in raw.splitlines() if s]
    byid={p['id']:p for p in rows}; rows=sorted(byid.values(),key=lambda p:(p['created_unix'],p['id']))
    clean=[]; tokens=[]; sets=[]; index=collections.defaultdict(set); global_grams=collections.defaultdict(set)
    for i,p in enumerate(rows):
        c,t=norm(p['text']);clean.append(c);tokens.append(t);sets.append(shingle(c))
        # Unigrams and short exact phrases are discovered across ALL comments.
        grams={w for w in t if len(w)>=5}
        for n in (2,3,4):
            grams.update(' '.join(t[k:k+n]) for k in range(len(t)-n+1) if sum(map(len,t[k:k+n]))>=10)
        for g in grams:global_grams[g].add(i)
    df={g:len(ids) for g,ids in global_grams.items()}
    discovery=rank_fragments(global_grams,rows,df)
    baseline=[]; local=[]; comparisons=0; lookups=0; eligible=0
    for j,p in enumerate(rows):
        expired=j-window
        if expired>=0:
            for g in sets[expired]:
                index[g].discard(expired)
                if not index[g]:del index[g]
        if len(clean[j])>=40 and len(sets[j])>=30:
            eligible+=1; overlaps=collections.Counter()
            for g in sets[j]:
                prior=index.get(g,());lookups+=len(prior);overlaps.update(prior)
            for i,shared in overlaps.items():
                # All eligible >= .70 Jaccard pairs necessarily share >=21 shingles.
                if shared<20 or rows[i]['user_id']==p['user_id'] or rows[i]['created_unix']>=p['created_unix']:continue
                if p['created_unix']-rows[i]['created_unix']>86400:continue
                comparisons+=1; jac=shared/(len(sets[i])+len(sets[j])-shared)
                if jac>=.70:
                    baseline.append({'earlier_id':rows[i]['id'],'later_id':p['id'],'jaccard':round(jac,6),'record_gap':j-i})
                containment=shared/len(sets[i])
                if containment<.80 or len(tokens[i])<8:continue
                sm=difflib.SequenceMatcher(None,tokens[i],tokens[j],autojunk=False)
                blocks=sm.get_matching_blocks(); matched=sum(b.size for b in blocks)
                if matched/len(tokens[i])<.80 or max(b.size for b in blocks)<5:continue
                additions=[]; cursor=0
                for b in blocks:
                    if b.b>cursor:additions.append(' '.join(tokens[j][cursor:b.b]))
                    cursor=b.b+b.size
                additions=[a for a in additions if len(a)>=5]
                if not additions:continue
                local.append({'earlier_id':rows[i]['id'],'later_id':p['id'],'jaccard':round(jac,6),
                              'earlier_char5_containment':round(containment,6),'earlier_token_coverage':round(matched/len(tokens[i]),6),
                              'longest_token_block':max(b.size for b in blocks),'record_gap':j-i,
                              'time_gap_seconds':p['created_unix']-rows[i]['created_unix'],
                              'added_fragments':additions,'baseline_accepts_pair':jac>=.70})
        if len(clean[j])>=40 and len(sets[j])>=30:
            for g in sets[j]:index[g].add(j)
    ids_to_index={p['id']:i for i,p in enumerate(rows)}
    residuals=collections.defaultdict(set)
    for pair in local:
        j=ids_to_index[pair['later_id']]
        for added in pair['added_fragments']:
            t=added.split();grams={w for w in t if len(w)>=5}
            for n in (2,3,4):
                grams.update(' '.join(t[k:k+n]) for k in range(len(t)-n+1) if sum(map(len,t[k:k+n]))>=10)
            for g in grams:residuals[g].add(j)
    residual_ranking=rank_fragments(residuals,rows,df)
    # Audit raw full-text baselines inside each automatically discovered residual group.
    for group in residual_ranking:
        indices=[ids_to_index[x] for x in group['ids']]; js=[]; baselines=0
        for a,b in combinations(indices,2):
            shared=len(sets[a]&sets[b]);jac=shared/len(sets[a]|sets[b]);js.append(jac)
            baselines+=jac>=.70
        group['within_group_jaccard_median']=round(sorted(js)[len(js)//2],6) if js else None
        group['within_group_jaccard_ge070_pairs']=baselines
        group['within_group_pairs']=len(js)
        group['examples']=[record(rows[i]) for i in indices[:3]]
    baseline_later={p['later_id'] for p in baseline}; local_later={p['later_id'] for p in local}
    summary={'input':str(input_path.resolve()),'input_sha256':hashlib.sha256(raw).hexdigest(),'records':len(rows),
             'users':len({p['user_id'] for p in rows}),'videos':len({p['video_id'] for p in rows}),
             'parameters':{'window_records':window,'max_age_hours':24,'minimum_normalized_chars':40,'minimum_unique_char5':30,
                           'baseline_jaccard':.70,'local_earlier_char5_containment':.80,'local_earlier_token_coverage':.80,
                           'min_source_tokens':8,'min_contiguous_matching_tokens':5,'min_added_fragment_chars':5,
                           'fragment_burst_seconds':900,'fragment_min_burst_users':3},
             'eligible_posts':eligible,'candidate_comparisons':comparisons,'postings_visited':lookups,
             'whole_text_baseline_pairs':len(baseline),'whole_text_baseline_later_posts':len({p['later_id'] for p in baseline}),
             'local_reuse_with_additions_pairs':len(local),'local_reuse_later_posts':len({p['later_id'] for p in local}),
             'local_only_pairs':sum(not p['baseline_accepts_pair'] for p in local),
             'local_only_later_posts':len({p['later_id'] for p in local if not p['baseline_accepts_pair']}),
             'additional_later_posts_over_baseline':len(local_later-baseline_later),
             'ranked_full_text_fragments':len(discovery),'ranked_residual_fragments':len(residual_ranking),
             'runtime_seconds':round(time.perf_counter()-started,3),'interpretation':'Offline exploratory text-reuse candidates, not bot labels or an accuracy estimate. An optional seed is used only for post-hoc auditing.'}
    try:
        import psutil
        mem=psutil.Process().memory_info()
        summary['peak_process_memory_mb']=round(getattr(mem,'peak_wset',mem.rss)/(1024**2),2)
        summary['memory_measurement']='Windows process peak working set if available; otherwise current RSS. Includes interpreter and full input.'
    except ImportError:
        summary['peak_process_memory_mb']=None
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
    out.mkdir(parents=True,exist_ok=True)
    for name,data in [('summary.json',summary),('baseline_pairs.json',baseline),('local_reuse_pairs.json',local),
                      ('fragment_ranking.json',discovery),('residual_fragment_ranking.json',residual_ranking)]:
        (out/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    samples=[]
    # Deterministic review queue: all local-only pairs plus first baseline-compatible pairs;
    # full matched seed records remain accessible through pair JSON + raw input.
    queue=sorted(local,key=lambda x:(x['baseline_accepts_pair'],-len(' '.join(x['added_fragments'])),x['later_id']))[:35]
    for p in queue:
        samples.append({**p,'earlier':record(byid[p['earlier_id']]),'later':record(byid[p['later_id']])})
    (out/'review_samples.json').write_text(json.dumps(samples,ensure_ascii=False,indent=2),encoding='utf-8')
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
    parser.add_argument('--window', type=int, default=500,
                        help='Trailing record window including the current record (default: 500).')
    args = parser.parse_args()
    if args.window < 2:
        parser.error('--window must be at least 2.')
    if not args.input.is_file():
        parser.error(f'Input file does not exist: {args.input}')
    if args.seed is not None and not args.seed.is_file():
        parser.error(f'Seed file does not exist: {args.seed}')
    run(args.input, args.output, args.seed, args.window)


if __name__ == '__main__':
    main()
