"""Bounded public YouTube API pilot. The key is never written or printed.

Sampling is fixed before comments are observed: four channels, two recent
non-live videos per channel, with no comment keyword filtering.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import requests

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_ROOT = REPO_ROOT / "data" / "raw"
PLAN = {
    "handles": ["@mkbhd", "@Mrwhosetheboss", "@GrahamStephan", "@AndreiJikh"],
    "reason": "Two technology and two finance creators provide public owner identity anchors and recommendation/help discussions. Channel inclusion does not imply misconduct.",
    "video_selection": "Latest two non-live uploads lasting at least five minutes among the latest twenty uploads for each channel.",
    "top_level_selection": "First 100 threads in relevance order and first 100 in time order for each video; retain duplicates by comment ID only once.",
    "reply_selection": "For each video, fetch replies for the first four threads with at least two replies in each ordering, deduplicating parents; up to two pages of 100 replies per selected parent.",
    "max_requests": 160,
    "request_spacing_seconds": 0.25,
    "no_comment_keyword_filter": True,
    "limitations": ["Non-probability pilot sample", "Not all threads or replies are fetched", "Deleted/hidden comments are unavailable", "Inclusion does not provide a fraud label"],
}


class ApiStop(Exception):
    pass


def redact(value, secret: str) -> str:
    """Retain actionable Google errors without echoing any submitted key."""
    text = str(value or "")
    if secret:
        for variant in {secret, urllib.parse.quote(secret, safe=""), urllib.parse.quote_plus(secret)}:
            text = text.replace(variant, "[REDACTED]")
    text = re.sub(r"AIza[A-Za-z0-9_-]{10,}", "[REDACTED]", text)
    text = re.sub(r"(?i)([?&]key=|x-goog-api-key[=:]\s*)[^\s&\"']+", r"\1[REDACTED]", text)
    return text[:1800]


def validate_key(value: str) -> str:
    key = value.strip().strip("\ufeff\u200b")
    if not key:
        raise ValueError("No key supplied; no requests made")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", key):
        raise ValueError("Key input contains a hidden control character, whitespace, quotation mark or unsupported character. Use scripts/start_collection.ps1, copy the key when prompted, then press Enter without pasting. No requests made.")
    return key


def response_diagnostic(response, secret: str) -> dict:
    """Record limited response metadata; never save arbitrary error-page bodies."""
    content_type = redact(response.headers.get("Content-Type", ""), secret)[:200]
    body = response.text
    title_match = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    title = ""
    if title_match:
        title = redact(html.unescape(title_match.group(1)), secret)
        title = " ".join(title.split())[:240]
    return {
        "content_type": content_type,
        "server": redact(response.headers.get("Server", ""), secret)[:200],
        "via": redact(response.headers.get("Via", ""), secret)[:200],
        "response_bytes": len(response.content),
        "body_kind": "html" if title_match or "text/html" in content_type.lower() else ("empty" if not body else "other"),
        "html_title": title,
        "redacted_body_sha256": hashlib.sha256(redact(html.unescape(body), secret).encode("utf-8")).hexdigest(),
    }


def safe_error(payload, secret: str) -> dict:
    error = payload.get("error", {}) if isinstance(payload, dict) else {}
    if not isinstance(error, dict):
        return {"status": "unparsed_error", "reasons": [], "message": "Non-JSON or unexpected API error response"}
    reasons = [e.get("reason") for e in error.get("errors", []) if isinstance(e, dict) and e.get("reason")]
    fields = []
    for detail in error.get("details", []):
        if not isinstance(detail, dict):
            continue
        if detail.get("reason"):
            reasons.append(detail["reason"])
        for f in detail.get("fieldViolations", []):
            if isinstance(f, dict):
                fields.append({"field": redact(f.get("field"), secret), "description": redact(f.get("description"), secret)})
    return {"status": redact(error.get("status", ""), secret),
            "reasons": list(dict.fromkeys(redact(x, secret) for x in reasons)),
            "message": redact(error.get("message", "No error message returned"), secret),
            "field_violations": fields}


def dump(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def duration_seconds(value: str) -> int:
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", value)
    return sum(int(n or 0) * unit for n, unit in zip(m.groups(), [3600, 60, 1])) if m else 0


class Collector:
    def __init__(self, key: str, out: Path, plan=None):
        self.key = key
        self.plan = PLAN if plan is None else plan
        self.out = out
        self.raw = out / "raw"
        self.raw.mkdir(parents=True)
        self.requests = 0
        self.log = []
        self.posts = {}
        self.channels = []
        self.videos = []
        self.threads = []
        self.started = datetime.now(timezone.utc).isoformat()
        self.session = requests.Session()
        self.session.proxies.update(urllib.request.getproxies())
        self.session.headers["X-Goog-Api-Key"] = key

    def request(self, endpoint: str, **params):
        if self.requests >= self.plan["max_requests"]:
            raise ApiStop("Local request budget reached")
        self.requests += 1
        name = f"{self.requests:03d}_{endpoint}.json"
        entry = {"request": self.requests, "endpoint": endpoint, "parameters": params}
        # Match the transport used successfully by the original pilot collector.
        # Credentials are in a request header, never the URL or stored parameters.
        url = "https://www.googleapis.com/youtube/v3/" + endpoint
        time.sleep(self.plan["request_spacing_seconds"])
        try:
            response = self.session.get(url, params=params, timeout=30, allow_redirects=False)
        except requests.RequestException:
            entry.update(status="connection_error")
            self.log.append(entry)
            raise ApiStop("Connection failed; partial sample preserved") from None
        if response.status_code != 200:
            try:
                detail = safe_error(response.json(), self.key)
            except (ValueError, TypeError):
                detail = {"status": "non_json_response", "reasons": [], "message": "Server returned a non-JSON error body; body omitted"}
            reasons = detail["reasons"]
            diagnostic = response_diagnostic(response, self.key)
            entry.update(status=response.status_code, reasons=reasons, error=detail, response_diagnostic=diagnostic)
            self.log.append(entry)
            print(f"Request {self.requests}: HTTP {response.status_code}; {','.join(reasons) or detail.get('status')}")
            print("API detail (key redacted):", detail["message"])
            if detail.get("status") == "non_json_response":
                print("Response type:", diagnostic["content_type"], "| page title:", diagnostic["html_title"] or "not provided")
            if detail.get("field_violations"):
                print("Parameter details:", json.dumps(detail["field_violations"], ensure_ascii=False))
            skippable = {"commentsDisabled", "videoNotFound", "commentNotFound", "channelNotFound"}
            if reasons and set(reasons).issubset(skippable) and response.status_code in {403, 404}:
                print("Unavailable resource skipped; request parameters are recorded.")
                return None, "raw/" + name
            raise ApiStop(f"API stopped: HTTP {response.status_code}, {','.join(reasons) or detail.get('status')}; {detail['message']}")
        try:
            payload = response.json()
        except ValueError:
            entry.update(status="invalid_json_response")
            self.log.append(entry)
            raise ApiStop("API returned invalid JSON; stopped") from None
        dump(self.raw / name, payload)
        entry.update(status=200, raw_file="raw/" + name)
        self.log.append(entry)
        return payload, "raw/" + name

    def keep_comment(self, item, video_id, source):
        s = item["snippet"]
        stamp = s.get("publishedAt", "")
        self.posts[item["id"]] = {
            "id": item["id"], "user_id": s.get("authorChannelId", {}).get("value"),
            "author_name": s.get("authorDisplayName", ""),
            "author_avatar_url": s.get("authorProfileImageUrl", ""),
            "text": s.get("textDisplay", ""), "created_at": stamp,
            "created_unix": datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp() if stamp else None,
            "updated_at": s.get("updatedAt"), "video_id": video_id,
            "url": f"https://www.youtube.com/watch?v={video_id}&lc={item['id']}",
            "parent_id": s.get("parentId"), "source_file": source,
            "record_type": "reply" if s.get("parentId") else "top_level_comment",
            "source_kind": "reply" if s.get("parentId") else "top_level",
        }

    def collect(self):
        for handle in self.plan["handles"]:
            data, _ = self.request("channels", part="snippet,contentDetails", forHandle=handle)
            if not data or not data.get("items"):
                continue
            channel = data["items"][0]
            self.channels.append(channel)
            playlist = channel["contentDetails"]["relatedPlaylists"]["uploads"]
            data, _ = self.request("playlistItems", part="contentDetails", playlistId=playlist, maxResults=20)
            if not data or not data.get("items"):
                continue
            ids = [item["contentDetails"]["videoId"] for item in data["items"]]
            data, _ = self.request("videos", part="snippet,contentDetails", id=",".join(ids))
            if not data:
                continue
            videos = select_videos(data.get("items", []), self.plan)
            videos.sort(key=lambda v: v["snippet"].get("publishedAt", ""), reverse=True)
            for video in videos[:2]:
                self.videos.append(video)
                vid = video["id"]
                selected_parents = {}
                for order in ["relevance", "time"]:
                    data, source = self.request("commentThreads", part="snippet,replies", videoId=vid, maxResults=100, order=order, textFormat="plainText")
                    if not data:
                        continue
                    selected_count = 0
                    for thread in data.get("items", []):
                        s = thread["snippet"]
                        parent = s["topLevelComment"]
                        self.keep_comment(parent, vid, source)
                        for reply in thread.get("replies", {}).get("comments", []):
                            self.keep_comment(reply, vid, source)
                        if s.get("totalReplyCount", 0) >= 2 and selected_count < 4:
                            selected_parents[parent["id"]] = s["totalReplyCount"]
                            selected_count += 1
                for parent_id, expected in selected_parents.items():
                    cursor = None
                    seen = set()
                    error = False
                    for _ in range(2):
                        params = dict(part="snippet", parentId=parent_id, maxResults=100, textFormat="plainText")
                        if cursor:
                            params["pageToken"] = cursor
                        data, source = self.request("comments", **params)
                        if not data:
                            error = True
                            break
                        for reply in data.get("items", []):
                            self.keep_comment(reply, vid, source)
                            seen.add(reply["id"])
                        cursor = data.get("nextPageToken")
                        if not cursor:
                            break
                    self.threads.append({"parent_id": parent_id, "video_id": vid, "totalReplyCount_at_thread_fetch": expected, "reply_ids_fetched": len(seen), "reached_last_page": not cursor and not error, "reply_count_matches_snapshot": len(seen) == expected})
                self.save("in_progress")
                print(f"Collected video {vid}: {len(self.posts)} unique comments so far; {self.requests}/{self.plan['max_requests']} requests")

    def save(self, status, reason=None):
        ordered = sorted(self.posts.values(), key=lambda p: (p.get("created_at", ""), p["id"]))
        with (self.out / "posts.jsonl").open("w", encoding="utf-8") as f:
            for post in ordered:
                f.write(json.dumps(post, ensure_ascii=False) + "\n")
        dump(self.out / "manifest.json", {"collector_version": 5, "plan": self.plan, "status": status, "reason": reason, "started_at": self.started, "last_saved_at": datetime.now(timezone.utc).isoformat(), "channels": self.channels, "videos": self.videos, "requests": self.requests, "posts": len(ordered), "reply_threads": self.threads})
        dump(self.out / "requests.json", self.log)


def independent_plan(snapshot_dir=None):
    """Exclude previously inspected videos, without inspecting new comments."""
    directory = Path(snapshot_dir) if snapshot_dir is not None else REPO_ROOT / 'data' / 'snapshots'
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    excluded = set()
    versions = []
    for entry in manifest['snapshots']:
        if entry.get('dataset_role', 'development') != 'development':
            continue
        payload = (directory / entry['file']).read_bytes()
        digest = hashlib.sha256(payload).hexdigest()
        if digest != entry['sha256']:
            raise ValueError('Development snapshot hash mismatch: ' + entry['file'])
        excluded.update(json.loads(line)['video_id'] for line in payload.splitlines() if line.strip())
        versions.append({'file': entry['file'], 'sha256': digest})
    return {**PLAN, 'protocol_id': 'independent_v1_20261126',
            'video_selection': 'Latest two eligible unseen videos among latest twenty uploads per fixed channel. Exclude every video in the three development snapshots before reading comments.',
            'excluded_video_ids': sorted(excluded), 'development_snapshots': versions,
            'dataset_role': 'Independent by video relative to the three declared development snapshots; same-channel non-probability sample.',
            'frozen_analysis_git_head': '4a2f36eaaa234d4dfd7adbabc795bb7c2a1c0e65',
            'frozen_analysis_source_sha256': 'a46e87cae3f1c9027f512a29e6d74965e3353f61ad86c59eadb8be1085992be4'}


def select_videos(items, plan):
    excluded = set(plan.get('excluded_video_ids', []))
    return [v for v in items if v['id'] not in excluded
            and duration_seconds(v.get('contentDetails', {}).get('duration', '')) >= 300
            and v['snippet'].get('liveBroadcastContent', 'none') == 'none']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--use-env-key", action="store_true", help="Explicitly use YOUTUBE_API_KEY instead of the local hidden-input prompt")
    parser.add_argument('--independent', action='store_true', help='Exclude all videos in the declared development snapshots before sampling.')
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT,
                        help="Parent for youtube_<UTC timestamp> run directories (default: repository data/raw)")
    args = parser.parse_args()
    plan = independent_plan() if args.independent else PLAN
    if args.dry_run:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return
    print("Creator sample collector v5 | paste validation | safe error details")
    entered = os.environ.get("YOUTUBE_API_KEY", "") if args.use_env_key else getpass.getpass("YouTube API key (hidden input, not saved): ")
    try:
        key = validate_key(entered)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    out = args.output_root.expanduser().resolve() / ("youtube_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f"))
    out.mkdir(parents=True, exist_ok=False)
    dump(out / "sampling_protocol.json", plan)
    collector = Collector(key, out, plan)
    try:
        collector.collect()
    except (ApiStop, KeyboardInterrupt) as exc:
        collector.save("stopped", str(exc) if isinstance(exc, ApiStop) else "Interrupted by user")
        print("Stopped; partial results saved:", out)
        raise SystemExit(2) from None
    except Exception as exc:
        collector.save("error", type(exc).__name__)
        print("Unexpected error:", type(exc).__name__, "; partial results saved:", out)
        raise SystemExit(1) from None
    if not collector.posts:
        collector.save("no_data", "No comments collected; this is not a successful data sample")
        print("No comments collected. See requests.json in:", out)
        raise SystemExit(2)
    collector.save("complete_with_skips" if any(r["status"] != 200 for r in collector.log) else "complete")
    print("Complete:", out)


if __name__ == "__main__":
    main()
