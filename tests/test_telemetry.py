import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import update_telemetry as t

ACCOUNT = "Example"
CAPTURE = "2026-12-09T05:00:00Z"


def repos(name="source", fork=False, owner=ACCOUNT, **extra):
    return {"name": name, "owner": {"login": owner}, "fork": fork, "private": False, **extra}


def push(identifier="1", repo="source", account=ACCOUNT, at="2026-12-08T10:20:00Z"):
    return {"id": identifier, "type": "PushEvent", "public": True, "actor": {"login": account},
            "repo": {"name": f"{ACCOUNT}/{repo}"}, "created_at": at}


def collect(repo_rows=None, events=None, at=CAPTURE):
    pages = Mock(side_effect=[repo_rows if repo_rows is not None else [repos()],
                              events if events is not None else [push()]])
    return t.collect(ACCOUNT, pages, lambda: at)


class CollectorTests(unittest.TestCase):
    def test_public_counts_and_latest_push(self):
        result = collect([repos(), repos("fork", fork=True), {**repos("private"), "private": True}],
                         [push(), push("2", "private", at="2026-12-09T00:00:00Z")])
        self.assertEqual(result["repositories"], {"public": 2, "nonFork": 1, "forks": 1})
        self.assertEqual(result["latestPush"], {"repository": "source", "day": "2026-12-08"})

    def test_multiple_pages(self):
        endpoint = t.sources(ACCOUNT)["repositories"]
        api = Mock(side_effect=[([repos()], f'<{endpoint}&page=2>; rel="next"'), ([repos("second")], "")])
        self.assertEqual(list(t.pages(endpoint, api, 3)), [repos(), repos("second")])
        self.assertTrue(api.call_args_list[1].args[0].endswith("&page=2"))

    def test_unexpected_or_incomplete_pagination(self):
        endpoint = t.sources(ACCOUNT)["repositories"]
        for link in ('<https://elsewhere.invalid/?page=2>; rel="next"',
                     f'<{endpoint}&page=3>; rel="next"', f'<{endpoint}&page=2>; rel="next"'):
            with self.subTest(link=link), self.assertRaises(t.RefreshError):
                list(t.pages(endpoint, Mock(return_value=([repos()], link)), 1))
        api = Mock(side_effect=[([repos()], f'<{endpoint}&page=2>; rel="next"'), ([], "")])
        with self.assertRaises(t.RefreshError):
            list(t.pages(endpoint, api, 3))

    def test_wrong_page_schema(self):
        with self.assertRaises(t.RefreshError):
            list(t.pages(t.sources(ACCOUNT)["events"], Mock(return_value=({"message": "error"}, "")), 3))

    def test_empty_valid_result(self):
        result = collect([], [])
        self.assertEqual(result["repositories"]["public"], 0)
        self.assertIsNone(result["latestPush"])
        self.assertIn(b"No matching push", t.bundle(result)[1])

    def test_missing_optional_fields_and_duplicate_events(self):
        result = collect([repos()], [push(), push()])
        self.assertEqual(result["latestPush"]["repository"], "source")
        with self.assertRaises(t.RefreshError):
            collect([repos()], [push(), push(at="2026-12-08T10:21:00Z")])

    def test_wrong_account_and_missing_required_fields(self):
        for repositories, events in [([repos(owner="Another")], []),
                                     ([repos()], [push(account="Another")]),
                                     ([repos()], [{"type": "PushEvent"}])]:
            with self.subTest(repositories=repositories, events=events), self.assertRaises(t.RefreshError):
                collect(repositories, events)

    def test_transport_failures_are_bounded_and_sanitized(self):
        tag = "test_credential_value"
        endpoint = t.sources(ACCOUNT)["events"]
        for failure, attempts, expected in [
            (HTTPError(endpoint, 403, tag, {"X-RateLimit-Remaining": "0"}, None), 1, "rate"),
            (HTTPError(endpoint, 429, tag, {"Retry-After": "90"}, None), 1, "rate"),
            (HTTPError(endpoint, 401, tag, {}, None), 1, "401"),
            (HTTPError(endpoint, 503, tag, {}, None), 3, "503"),
            (TimeoutError(tag), 3, "network"),
        ]:
            with self.subTest(failure=failure):
                with (
                    patch.object(t, "open_request", side_effect=failure) as opened,
                    patch.object(t.time, "sleep"),
                    self.assertRaises(t.RefreshError) as caught,
                ):
                    t.api_page(endpoint, tag)
                self.assertEqual(opened.call_count, attempts)
                self.assertIn(expected, str(caught.exception))
                self.assertNotIn(tag, str(caught.exception))

    def test_successful_http_response_and_invalid_json(self):
        response = Mock()
        response.geturl.return_value = t.sources(ACCOUNT)["events"]
        response.headers = {}
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        with patch.object(t, "open_request", return_value=response):
            response.read.return_value = b"[]"
            self.assertEqual(t.api_page(response.geturl(), "test_token"), ([], ""))
            response.read.return_value = b"{"
            with self.assertRaisesRegex(t.RefreshError, "JSON"):
                t.api_page(response.geturl(), "test_token")

    def test_token_rejected_for_noncanonical_endpoint(self):
        with patch.object(t, "open_request") as opened, self.assertRaises(t.RefreshError):
            t.api_page("https://api.github.com.example.invalid/data", "test-token")
        opened.assert_not_called()


class BundleTests(unittest.TestCase):
    def test_deterministic_render_and_no_change(self):
        current = collect()
        self.assertEqual(t.bundle(current), t.bundle(current))
        updated = collect(at="2026-12-10T00:00:00Z")
        with TemporaryDirectory() as work:
            folder = Path(work)
            t.write_bundle(folder, t.bundle(current))
            before = {p.name: p.read_bytes() for p in folder.iterdir()}
            self.assertFalse(t.refresh_bundle(ACCOUNT, folder, folder, lambda _: updated))
            self.assertEqual(before, {p.name: p.read_bytes() for p in folder.iterdir()})

    def test_preservation_on_api_and_install_failure(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            original = t.bundle(collect())
            t.write_bundle(root, original)
            with self.assertRaises(t.RefreshError):
                t.refresh_bundle(ACCOUNT, root, root, Mock(side_effect=t.RefreshError("timeout")))
            self.assertEqual(t.read_bundle(root), original)
            replace_file = t.replace
            fail_once = Mock(side_effect=[None, OSError("install failed")])

            def replace(source, target):
                fail_once(source, target)
                replace_file(source, target)

            with patch.object(t, "replace", side_effect=replace), self.assertRaises(OSError):
                t.write_bundle(root, t.bundle(collect([], [])))
            self.assertEqual(t.read_bundle(root), original)

    def test_svg_schema_and_publication_path_restrictions(self):
        data, svg = t.bundle(collect())
        with TemporaryDirectory() as work:
            root = Path(work)
            t.write_bundle(root, (data, svg))
            self.assertEqual(t.read_bundle(root), (data, svg))
            (root / "unexpected").write_text("unsafe", encoding="utf-8")
            with self.assertRaisesRegex(t.RefreshError, "paths"):
                t.read_bundle(root)
        for bad_data, bad_svg in [(b"{", svg), (data, b"<svg/>"), (data, svg.replace(b"</svg>", b"<script/></svg>"))]:
            with self.subTest(bad_svg=bad_svg[-30:]), self.assertRaises(t.RefreshError):
                t.validate_bundle(bad_data, bad_svg, ACCOUNT)
        impossible = json.loads(data)
        impossible["repositories"]["nonFork"] += 10
        with self.assertRaises(t.RefreshError):
            t.validate_bundle(json.dumps(impossible).encode(), svg, ACCOUNT)


if __name__ == "__main__":
    unittest.main()
