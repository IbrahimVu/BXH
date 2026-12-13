"""Ensure PAT diagnostics cannot redirect credentials or dump raw responses."""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.request import Request

spec = importlib.util.spec_from_file_location("supabase_audit", Path(__file__).resolve().parents[1] / "supabase" / "audit.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class SupabaseAuditTests(unittest.TestCase):
    def response(self, data):
        result = MagicMock()
        result.__enter__.return_value = result
        result.url = audit.API_URL
        result.read.return_value = json.dumps(data).encode()
        return result

    def test_secret_only_goes_to_fixed_read_only_endpoint(self):
        with patch.object(audit, "build_opener") as opener:
            opener.return_value.open.return_value = self.response([{"read_only_role": True}])
            self.assertEqual(audit.query("fake-private-token", "connection"), [{"read_only_role": True}])
            req = opener.return_value.open.call_args.args[0]
        self.assertEqual(req.full_url, audit.API_URL)
        self.assertTrue(req.full_url.endswith("/database/query/read-only"))
        payload = json.loads(req.data)
        self.assertNotIn("fake-private-token", req.full_url)
        self.assertNotIn("fake-private-token", req.data.decode())
        self.assertFalse(payload["disable_statement_timeout"])
        self.assertEqual(req.headers["Authorization"], "Bearer fake-private-token")

    def test_redirect_blocked_before_authorization_can_be_forwarded(self):
        with self.assertRaises(audit.AuditError):
            audit.NoRedirects().redirect_request(Request(audit.API_URL), None, 302, "", {}, "https://example.com/")

    def test_response_fields_are_projected_and_typed(self):
        data = [{"total_buckets": 1, "public_buckets": 0, "private_key": "fake-private-token"}]
        self.assertEqual(audit.clean_rows("storage", data), [{"total_buckets": 1, "public_buckets": 0}])
        with self.assertRaises(ValueError):
            audit.clean_rows("storage", [{"total_buckets": "private", "public_buckets": 0}])
        with self.assertRaises(ValueError):
            audit.clean_rows("connection", [])

    def test_log_injection_in_schema_and_schedule_is_rejected(self):
        with self.assertRaises(ValueError):
            audit.clean_rows("cron", [{"jobname": audit.JOB_NAMES[0], "schedule": "::warning::private", "active": True}])
        with self.assertRaises(ValueError):
            audit.clean_rows("tables", [{"api_role": "private-token"}])

    def test_http_error_body_is_never_reported(self):
        with patch.object(audit, "build_opener") as opener:
            opener.return_value.open.side_effect = HTTPError(audit.API_URL, 403, "fake-private-token", {}, io.BytesIO(b"private body"))
            with self.assertRaisesRegex(audit.AuditError, "^http_403$"):
                audit.query("fake-private-token", "connection")

    def test_oversized_and_unexpected_responses_are_not_dumped(self):
        with patch.object(audit, "build_opener") as opener:
            response = self.response([{"read_only_role": True}])
            opener.return_value.open.return_value = response
            response.read.return_value = b"fake-private-token" * 100
            with patch.object(audit, "MAX_RESPONSE", 100):
                with self.assertRaisesRegex(audit.AuditError, "^response_too_large$"):
                    audit.query("fake-private-token", "connection")
            response.read.return_value = b'{"unexpected": "fake-private-token"}'
            with self.assertRaisesRegex(audit.AuditError, "^invalid_response$"):
                audit.query("fake-private-token", "connection")

    def test_server_role_must_be_verified_before_following_queries(self):
        with patch.object(audit, "query", return_value=[{"read_only_role": False}]) as query:
            result = audit.audit("fake-private-token")
        self.assertEqual(query.call_count, 1)
        self.assertFalse(result["complete"])
        self.assertEqual(result["sections"]["connection"]["error"], "unexpected_database_role")

    def test_missing_secret_fails_without_network(self):
        with patch.dict(os.environ, {"SUPABASE_ACCESS_TOKEN": ""}), patch.object(audit, "query") as query:
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(audit.main(), 2)
            query.assert_not_called()

    def test_unavailable_sections_remain_unverified(self):
        def query(token, section):
            if section == "connection":
                return [{"read_only_role": True}]
            raise audit.AuditError("http_403")
        with patch.object(audit, "query", side_effect=query):
            result = audit.audit("fake-private-token")
        self.assertFalse(result["complete"])
        self.assertNotIn("fake-private-token", json.dumps(result))
        self.assertEqual(result["sections"]["storage"]["status"], "unverified")

    def test_cron_reports_scheduler_timezone_without_raw_setting(self):
        data = [{"jobname": audit.JOB_NAMES[0], "schedule": "59 16 * * *", "active": True,
                 "uses_utc": True, "command": "private"}]
        clean = audit.clean_rows("cron", data)
        self.assertTrue(clean[0]["uses_utc"])
        self.assertNotIn("command", clean[0])

    def test_missing_cron_jobs_do_not_claim_complete_audit(self):
        def query(token, section):
            return [{"read_only_role": True}] if section == "connection" else []
        with patch.object(audit, "query", side_effect=query):
            result = audit.audit("fake-private-token")
        self.assertFalse(result["complete"])
        self.assertEqual(result["sections"]["cron"]["error"], "expected_cron_jobs_not_visible")


if __name__ == "__main__":
    unittest.main()
