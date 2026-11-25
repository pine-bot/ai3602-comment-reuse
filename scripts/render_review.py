"""Render a self-contained evidence page from one or more local analysis runs."""
from __future__ import annotations

import argparse
import hashlib
import json
from html import escape
from pathlib import Path


def highlighted(text, sections):
    spans = []
    for css, section in sections:
        if section['status'] != 'mapped':
            return escape(text) + '<small>位置映射未通过校验，显示完整原文。</small>'
        spans.extend((span, css) for span in section['spans'])
    parts, cursor = [], 0
    for span, css in sorted(spans, key=lambda entry: entry[0]['start']):
        start, end = span['start'], span['end']
        if not cursor <= start < end <= len(text) or text[start:end] != span['text']:
            return escape(text) + '<small>区间与原文不一致，显示完整原文。</small>'
        parts.append(escape(text[cursor:start]))
        parts.append(f'<mark class="{css}">{escape(text[start:end])}</mark>')
        cursor = end
    parts.append(escape(text[cursor:]))
    return ''.join(parts)


def comment_block(label, post, sections=()):
    return (f'<h4>{label} · <time>{escape(post["created_at"])}</time></h4>'
            f'<p class="comment">{highlighted(post["text"], sections)}</p>')


def pair_block(pair, fragment, posts):
    shared = fragment['later_shared']
    added = fragment['later_added']
    earlier = comment_block('较早相似正文', posts[pair['earlier_id']],
                            [('shared', fragment['earlier_shared'])])
    later = comment_block('后发评论', posts[pair['later_id']], [('shared', shared), ('added', added)])
    return (f'<details><summary>来源配对 · {pair["matched_tokens"]} 个共享词 · '
            f'间隔 {pair["time_gap_seconds"]:g} 秒</summary>{earlier}{later}</details>')


def group_block(group, posts, pairs, fragments):
    supporting = group['supporting_pair_ids']
    source_links = ''.join(pair_block(pairs[pair_id], fragments[pair_id], posts) for pair_id in supporting)
    members = sorted((posts[identifier] for identifier in group['burst_ids']),
                     key=lambda post: (post['created_unix'], post['id']))
    evidence = '新增片段' if group['evidence_type'] == 'added_fragment' else '全帖共同片段'
    coverage = f'{len(supporting)} 条具有来源配对支持' if supporting else '未找到支持该片段的较早正文'
    examples = ''.join(comment_block('候选成员', post) for post in members)
    return (f'<article><h3>{escape(group["fragment"])}</h3>'
            f'<p>{evidence} · {group["burst_posts"]} 条评论 · {group["burst_users"]} 个账号 · '
            f'{group["burst_seconds"]:g} 秒</p>'
            f'<p>{escape(group["burst_started_at"])} 至 {escape(group["burst_ended_at"])} · {coverage}</p>'
            f'{source_links}<details><summary>时间段内的成员原文</summary>{examples}</details></article>')


def render_batch(directory, limit):
    manifest = json.loads((directory / 'run_manifest.json').read_text(encoding='utf-8'))

    def verified_text(name):
        payload = (directory / name).read_bytes()
        if hashlib.sha256(payload).hexdigest() != manifest['output_sha256'][name]:
            raise ValueError(f'{directory / name} differs from the run manifest. Wait for publication or rerun the analysis.')
        return payload.decode('utf-8')

    def verified_jsonl(name):
        return [json.loads(line) for line in verified_text(name).split('\n') if line.strip()]

    summary = json.loads(verified_text('summary.json'))
    pairs = {pair['pair_id']: pair for pair in verified_jsonl('pairs.jsonl')}
    fragments = {item['pair_id']: item for item in verified_jsonl('fragments.jsonl')}
    activities = [group for group in verified_jsonl('activities.jsonl') if group['variant_of'] is None]
    posts = {}
    for item in verified_jsonl('review_blind.jsonl'):
        members = item['members'] if item['kind'] == 'candidate_group' else [item['earlier'], item['later']]
        posts.update((post['id'], post) for post in members)
    added = [group for group in activities if group['evidence_type'] == 'added_fragment']
    whole = [group for group in activities if group['evidence_type'] == 'full_text']
    selected = added[:limit] + whole[:limit]
    sections = [f'<section><h2>{escape(directory.name)}</h2>'
                f'<p>{summary["records"]:,} 条评论 · 全文基线 {summary["whole_text_baseline_pairs"]} 对 · '
                f'局部复用 {summary["local_reuse_with_additions_pairs"]} 对 · '
                f'展示 {len(selected)} / {len(activities)} 个非变体候选组</p>']
    sections.extend(group_block(group, posts, pairs, fragments) for group in selected)
    if not added:
        local_pairs = [pair for pair in pairs.values() if pair.get('source_status') == 'preferred']
        sections.extend(pair_block(pair, fragments[pair['pair_id']], posts) for pair in local_pairs[:limit])
    sections.append('</section>')
    return '\n'.join(sections)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, action='append', required=True,
                        help='Analysis output directory; repeat to compare multiple batches.')
    parser.add_argument('--output', type=Path, required=True, help='Path to the offline HTML file.')
    parser.add_argument('--limit', type=int, default=1, help='Top-level examples per group type and run.')
    args = parser.parse_args()
    if args.limit < 1:
        parser.error('--limit must be positive.')
    try:
        sections = '\n'.join(render_batch(directory, args.limit) for directory in args.run)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text('''<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>评论复用证据</title>
<style>
  body {max-width: 70rem; margin: auto; padding: 1.5rem; color: #19272b; background: #f1f5f4;
        font: 1rem/1.6 system-ui, sans-serif;}
  section {border-top: 1px solid #adc6c1; margin-top: 2rem;}
  article, details {background: white; border: 1px solid #c8d9d5; border-radius: .6rem; padding: .75rem 1rem;
                    margin-block: .7rem;}
  summary {cursor: pointer; font-weight: 650;}
  h3, h4 {margin-bottom: .35rem;}
  .comment {white-space: pre-wrap; overflow-wrap: anywhere; margin-block: .3rem 1rem;}
  mark {color: inherit;} .shared {background: #e2eee9;} .added {background: #ffe5a0;}
  small {display: block; color: #475b60;}
</style>
<main><h1>评论复用证据</h1>
<p>离线快照的算法候选，供人工复核。<mark class="shared">共享正文</mark> · <mark class="added">新增词段</mark></p>
''' + sections + '\n</main></html>\n', encoding='utf-8')


if __name__ == '__main__':
    main()
