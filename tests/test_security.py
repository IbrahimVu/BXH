"""Security boundaries exercised with adversarial inputs; no source network writes."""

import copy
import gzip
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.request import Request
from zipfile import ZipFile, ZIP_DEFLATED

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build
import security
import openpyxl
from defusedxml.common import DTDForbidden


def workbook_bytes():
    stream = io.BytesIO()
    workbook = openpyxl.Workbook()
    workbook.active.append(["Doanh nghiệp", 10, 0])
    workbook.save(stream)
    workbook.close()
    return stream.getvalue()


def replace_member(body, name, data):
    stream = io.BytesIO()
    with ZipFile(io.BytesIO(body)) as source, ZipFile(stream, "w", ZIP_DEFLATED) as target:
        for member in source.infolist():
            target.writestr(member.filename, data if member.filename == name else source.read(member))
    return stream.getvalue()


class DownloadSecurityTests(unittest.TestCase):
    def test_unapproved_urls_are_rejected(self):
        for url in ("http://docs.google.com/x", "javascript:alert(1)", "data:text/html,x",
                    "https://docs.google.com.evil.example/x", "https://127.0.0.1/x",
                    "https://user@docs.google.com/x", "https://docs.google.com:444/x",
                    "https://docs.google.com/\nx", "https://docs.google.com\\@localhost/x"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                security.validate_https_url(url, {security.GOOGLE_HOST})

    def test_redirect_is_blocked_before_next_request(self):
        handler = security.ReportRedirects(security.GOOGLE_HOST)
        with patch.object(security.HTTPRedirectHandler, "redirect_request") as follow:
            with self.assertRaises(ValueError):
                handler.redirect_request(Request("https://docs.google.com/x"), None, 302, "", {}, "http://127.0.0.1/")
            follow.assert_not_called()

    def test_only_google_export_redirects_and_login_handling(self):
        handler = security.ReportRedirects(security.GOOGLE_HOST)
        handler.check("https://doc-123-sheets.googleusercontent.com/export")
        with self.assertRaises(HTTPError) as raised:
            handler.check("https://accounts.google.com/ServiceLogin")
        self.assertEqual(raised.exception.code, 403)
        with self.assertRaises(ValueError):
            security.ReportRedirects("ibrahimvu.github.io").check("https://other.googleusercontent.com/x")

    def response(self, body, length=None):
        response = MagicMock()
        response.__enter__.return_value = response
        response.url = "https://docs.google.com/x"
        response.headers = {} if length is None else {"Content-Length": str(length)}
        response.read.return_value = body
        return response

    def test_declared_and_streamed_download_limits(self):
        for body, length in ((b"", 101), (b"x" * 101, None)):
            with self.subTest(length=length), patch.object(security, "MAX_DOWNLOAD", 100):
                with patch.object(security, "build_opener") as opener:
                    opener.return_value.open.return_value = self.response(body, length)
                    with self.assertRaisesRegex(ValueError, "too large"):
                        security.download_bytes("https://docs.google.com/x", security.GOOGLE_HOST)

    def test_gzip_expansion_is_bounded(self):
        with patch.object(security, "MAX_DOWNLOAD", 100):
            with self.assertRaisesRegex(ValueError, "too large"):
                security.decompress_article(gzip.compress(b"x" * 101))
            self.assertEqual(security.decompress_article(gzip.compress(b"safe")), b"safe")


class WorkbookSecurityTests(unittest.TestCase):
    def test_valid_workbook_retains_zero_and_text(self):
        workbook = security.open_report_workbook(workbook_bytes())
        try:
            self.assertEqual(list(workbook.active.values), [("Doanh nghiệp", 10, 0)])
        finally:
            workbook.close()

    def test_zip_expansion_and_member_counts_are_bounded(self):
        body = workbook_bytes()
        for name, limit in (("MAX_WORKBOOK_BYTES", 100), ("MAX_XML_BYTES", 100), ("MAX_WORKBOOK_MEMBERS", 1)):
            with self.subTest(limit=name), patch.object(security, name, limit), self.assertRaises(ValueError):
                security.open_report_workbook(body)

    def test_dtd_cannot_load_local_files_or_entities(self):
        xml = b'<!DOCTYPE worksheet [<!ENTITY leak SYSTEM "file:///etc/passwd">]><worksheet>&leak;</worksheet>'
        body = replace_member(workbook_bytes(), "xl/worksheets/sheet1.xml", xml)
        with self.assertRaises(DTDForbidden):
            security.open_report_workbook(body)

    def test_dimensions_actual_cells_and_sparse_rectangles_are_bounded(self):
        for xml in (b'<worksheet><dimension ref="A1:XFD1048576"/></worksheet>',
                    b'<worksheet><sheetData><row r="1"><c r="XFD1"/></row></sheetData></worksheet>',
                    b'<worksheet><sheetData><row>' + b'<c/>' * 257 + b'</row></sheetData></worksheet>',
                    b'<worksheet><sheetData><row r="1"><c r="IV1"/></row><row r="50000"><c r="A50000"/></row></sheetData></worksheet>'):
            with self.subTest(xml=xml), self.assertRaises(ValueError):
                security.open_report_workbook(replace_member(workbook_bytes(), "xl/worksheets/sheet1.xml", xml))


class PublicationSecurityTests(unittest.TestCase):
    def setUp(self):
        self.row = {"rank": 1, "name": "Công ty thử nghiệm", "place": "Hà Nội",
                    "industry": "Công nghiệp", "high": 10, "mean": 5, "low": 0,
                    "source": "https://docs.google.com/spreadsheets/d/example/edit",
                    "source_label": "Báo cáo", "published_on": "Chưa rõ", "history_key": "a" * 64}
        self.report = {"checked_at": "2026-12-13T12:00:00+07:00", "blocked": [], "new_sources": 0,
                       "directories_checked": 2, "directory": "https://thuvienphapluat.vn/report.html",
                       "rankings": {o: {"total": 1, "rows": [copy.deepcopy(self.row)]} for o in build.OCCASION_LABELS}}

    def test_only_public_fields_survive_and_contacts_are_removed(self):
        row = {**self.row, "email": "private@example.com", "phone": "0912345678", "raw_cells": ["secret"]}
        row["name"] += " MST 0101234567 (0912 345 678) private@example.com"
        clean = build.public_row(row)
        self.assertEqual(clean["name"], self.row["name"])
        self.assertEqual(set(clean), set(self.row))
        report = build.public_report({**self.report, "raw_exports": "secret"})
        self.assertNotIn("raw_exports", report)

    def test_numbers_cannot_inject_html_or_nonfinite_amounts(self):
        for amount in ('1" onmouseover="alert(1)', float("nan"), float("inf"), -1, True, {"private": "x"}):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                build.public_row({**self.row, "high": amount})
        self.assertEqual(build.public_row(self.row)["low"], 0)

    def test_link_schemes_and_naive_timestamps_are_rejected(self):
        with self.assertRaises(ValueError):
            build.public_row({**self.row, "source": "javascript:alert(1)"})
        with self.assertRaises(ValueError):
            build.public_row({**self.row, "last_updated_at": "2026-12-13T12:00:00"})
        with self.assertRaises(ValueError):
            build.read_published_state("https://localhost/private.json")

    def test_nested_metadata_cannot_bypass_field_projection(self):
        with self.assertRaises(ValueError):
            build.public_row({**self.row, "industry": {"private": "x"}})
        with self.assertRaises(ValueError):
            build.public_report({**self.report, "blocked": [{"token": "private"}]})

    def test_company_html_is_escaped_and_links_have_no_referrer(self):
        for ranking in self.report["rankings"].values():
            ranking["rows"][0]["name"] = '<img src=x onerror="alert(1)">'
        with tempfile.TemporaryDirectory() as output:
            build.render_site(self.report, Path(output))
            html = (Path(output) / "index.html").read_text()
        self.assertNotIn('<img src=x', html)
        self.assertIn('&lt;img src=x', html)
        self.assertIn('rel="noreferrer"', html)
        self.assertIn('Content-Security-Policy', html)

    def test_history_values_and_change_time_are_preserved(self):
        updated = "2026-12-12T23:59:00+07:00"
        history = {o: {"a" * 64: {"values": [10, 5, 0], "updated_at": updated,
                     "first_verified_at": None, "raw_contact": "private"}} for o in build.OCCASION_LABELS}
        clean = build.public_history(history)
        build.apply_update_history(self.report, clean, live=True)
        for occasion in build.OCCASION_LABELS:
            self.assertEqual(self.report["rankings"][occasion]["rows"][0]["last_updated_at"], updated)
            self.assertNotIn("raw_contact", clean[occasion]["a" * 64])
        self.report["rankings"]["lunar"]["rows"][0]["high"] = 12
        build.apply_update_history(self.report, clean, live=True)
        self.assertEqual(clean["lunar"]["a" * 64]["updated_at"], self.report["checked_at"])
        self.assertEqual(clean["solar"]["a" * 64]["updated_at"], updated)

    def test_stale_output_files_stop_publication(self):
        with tempfile.TemporaryDirectory() as output:
            (Path(output) / ".env").write_text("PRIVATE=fake")
            with patch.object(sys, "argv", ["build.py", "--snapshot", "--output", output]):
                with self.assertRaisesRegex(ValueError, "Unexpected file"):
                    build.main()


if __name__ == "__main__":
    unittest.main()
