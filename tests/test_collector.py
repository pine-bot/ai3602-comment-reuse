"""Offline regression checks for failure handling and credential redaction."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import collect_youtube as app


class CollectorTests(unittest.TestCase):
    def test_independent_plan_excludes_development_videos_before_selection(self):
        payload = b'{"video_id":"seen"}\n'
        (self.path / 'old.jsonl').write_bytes(payload)
        app.dump(self.path / 'manifest.json', {'snapshots': [
            {'file': 'old.jsonl', 'sha256': app.hashlib.sha256(payload).hexdigest()},
            {'file': 'independent-not-present.jsonl', 'dataset_role': 'independent', 'sha256': 'ignored'}]})
        plan = app.independent_plan(self.path)
        def video(identifier):
            return {'id': identifier, 'contentDetails': {'duration': 'PT10M'}, 'snippet': {'liveBroadcastContent': 'none'}}
        self.assertEqual([v['id'] for v in app.select_videos([video('seen'), video('unseen')], plan)], ['unseen'])
        self.assertEqual(plan['max_requests'], 160)
        (self.path / 'old.jsonl').write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError, 'hash mismatch'):
            app.independent_plan(self.path)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="collector_test_", dir=Path(__file__).parent)
        self.path = Path(self.temp.name).resolve()
        self.assertIn(Path(__file__).resolve().parent, self.path.parents)
        self.addCleanup(self.temp.cleanup)
        self.secret = "TEST_ONLY_NON_SECRET_VALUE"
        self.session = Mock()
        self.session.headers = {}
        self.session.proxies = {}
        p = patch.object(app.requests, "Session", return_value=self.session)
        p.start()
        self.addCleanup(p.stop)
        p = patch.object(app.time, "sleep")
        p.start()
        self.addCleanup(p.stop)
        self.collector = app.Collector(self.secret, self.path)

    def response(self, status, payload=None):
        response = Mock(status_code=status, ok=status < 400)
        response.headers = {"Content-Type": "application/json"}
        response.text = json.dumps(payload)
        response.content = response.text.encode("utf-8")
        response.json.return_value = payload
        self.session.get.return_value = response
        return response

    def test_credentials_only_in_header(self):
        self.response(200, {"items": []})
        self.collector.request("channels", part="snippet,contentDetails", forHandle="@mkbhd")
        args, kwargs = self.session.get.call_args
        self.assertNotIn(self.secret, args[0])
        self.assertNotIn("key", kwargs["params"])
        self.assertFalse(kwargs["allow_redirects"])
        self.assertEqual(self.session.headers["X-Goog-Api-Key"], self.secret)
        self.assertNotIn(self.secret, json.dumps(self.collector.log))

    def test_generic_400_preserves_safe_detail_and_stops(self):
        self.response(400, {"error": {"status": "INVALID_ARGUMENT", "message": "Rejected " + self.secret,
            "errors": [{"reason": "badRequest"}], "details": [{"reason": "API_KEY_INVALID"}]}})
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(app.ApiStop) as error:
            self.collector.request("channels", part="id", forHandle="@mkbhd")
        self.collector.save("stopped", str(error.exception))
        self.assertEqual(self.collector.requests, 1)
        self.assertIn("API_KEY_INVALID", self.collector.log[0]["reasons"])
        saved = "\n".join(p.read_text(encoding="utf-8") for p in self.path.glob("*.json"))
        self.assertNotIn(self.secret, saved + output.getvalue() + str(error.exception))
        self.assertIn("[REDACTED]", saved)
        self.assertEqual(json.loads((self.path / "manifest.json").read_text())["status"], "stopped")

    def test_unavailable_video_can_be_skipped(self):
        self.response(403, {"error": {"message": "Comments disabled", "errors": [{"reason": "commentsDisabled"}]}})
        with contextlib.redirect_stdout(io.StringIO()):
            data, _ = self.collector.request("commentThreads", part="snippet", videoId="example")
        self.assertIsNone(data)

    def test_unparsed_error_is_not_success(self):
        self.response(502).json.side_effect = ValueError("not JSON")
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(app.ApiStop):
            self.collector.request("channels", part="id", forHandle="@mkbhd")
        self.assertEqual(self.collector.log[0]["error"]["status"], "non_json_response")

    def test_no_data_is_not_marked_complete_and_prompt_takes_priority(self):
        # A stale inherited key must not silently override a freshly entered key.
        output_root = self.path / "main"
        with patch.object(app, "DEFAULT_OUTPUT_ROOT", output_root), \
             patch("sys.argv", ["collect_youtube.py"]), \
             patch.object(app.os, "environ", {"YOUTUBE_API_KEY": "STALE_TEST_VALUE"}), \
             patch.object(app.getpass, "getpass", return_value=self.secret) as prompt, \
             patch.object(app.Collector, "collect"), \
             contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as error:
            app.main()
        self.assertEqual(error.exception.code, 2)
        prompt.assert_called_once()
        self.assertEqual(self.session.headers["X-Goog-Api-Key"], self.secret)
        manifests = list(output_root.rglob("manifest.json"))
        self.assertEqual(len(manifests), 1)
        self.assertEqual(json.loads(manifests[0].read_text())["status"], "no_data")

    def test_dry_run_never_reads_credentials_or_creates_output(self):
        output_root = self.path / "dry_run_output"
        with patch("sys.argv", ["collect_youtube.py", "--dry-run", "--output-root", str(output_root)]), \
             patch.object(app.getpass, "getpass") as prompt, \
             patch.object(app.os, "environ", {}) as environment, \
             contextlib.redirect_stdout(io.StringIO()) as output:
            app.main()
        self.assertEqual(json.loads(output.getvalue()), app.PLAN)
        self.assertEqual(app.PLAN["max_requests"], 160)
        self.assertEqual(len(app.PLAN["handles"]), 4)
        prompt.assert_not_called()
        self.session.get.assert_not_called()
        self.assertFalse(output_root.exists())
        self.assertEqual(environment, {})

    def test_output_root_override_and_timestamped_directory(self):
        output_root = self.path / "selected_output"
        def offline_collect(collector):
            collector.posts["offline-test-comment"] = {
                "id": "offline-test-comment", "created_at": "2020-01-01T00:00:00Z"
            }
        with patch("sys.argv", ["collect_youtube.py", "--output-root", str(output_root)]), \
             patch.object(app.getpass, "getpass", return_value=self.secret), \
             patch.object(app.Collector, "collect", offline_collect), \
             contextlib.redirect_stdout(io.StringIO()):
            app.main()
        runs = list(output_root.glob("youtube_*"))
        self.assertEqual(len(runs), 1)
        manifest = json.loads((runs[0] / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "complete")
        self.assertEqual(manifest["plan"]["max_requests"], 160)
        self.session.get.assert_not_called()

    def test_request_budget_stops_before_an_extra_request(self):
        self.collector.requests = app.PLAN["max_requests"]
        with self.assertRaises(app.ApiStop):
            self.collector.request("channels", part="id", forHandle="@mkbhd")
        self.session.get.assert_not_called()

    def test_hidden_paste_control_rejected_before_network(self):
        for value in [chr(22), "ABC" + chr(22) + "DEF", "ABC" + chr(0) + "DEF", "ABC\x1bDEF", "ABC DEF", '"ABC"']:
            with self.subTest(value=repr(value)), self.assertRaises(ValueError):
                app.validate_key(value)
        self.assertEqual(app.validate_key("  TEST_ONLY-123  "), "TEST_ONLY-123")
        self.session.get.assert_not_called()

    def test_html_metadata_is_redacted_and_does_not_save_body(self):
        response = self.response(400)
        response.headers["Content-Type"] = "text/html"
        response.text = "<title>Error 400 " + self.secret + "</title><body>Private arbitrary page text</body>"
        response.content = response.text.encode()
        result = app.response_diagnostic(response, self.secret)
        self.assertEqual(result["body_kind"], "html")
        self.assertNotIn(self.secret, json.dumps(result))
        self.assertNotIn("Private arbitrary page text", json.dumps(result))


if __name__ == "__main__":
    unittest.main()
