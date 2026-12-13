"""Bound untrusted downloads and workbook expansion before parsing public reports."""

import gzip
import io
import re
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZipFile

import openpyxl
from defusedxml.ElementTree import iterparse
from openpyxl.utils.cell import column_index_from_string, coordinate_from_string, range_boundaries

MAX_DOWNLOAD = 24 * 1024 * 1024
MAX_WORKBOOK_BYTES = 128 * 1024 * 1024
MAX_XML_BYTES = 64 * 1024 * 1024
MAX_WORKBOOK_MEMBERS = 2048
MAX_SHEET_ROWS = 50_000
MAX_SHEET_COLUMNS = 256
MAX_SHEET_CELLS = 2_000_000
GOOGLE_HOST = "docs.google.com"


def validate_https_url(url, hosts):
    if not isinstance(url, str) or len(url) > 8192 or re.search(r"[\x00-\x20\x7f\\]", url):
        raise ValueError("invalid HTTPS URL")
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.hostname not in hosts
            or parsed.username is not None or parsed.password is not None
            or parsed.port not in (None, 443)):
        raise ValueError("URL outside the approved HTTPS hosts")
    return parsed


class ReportRedirects(HTTPRedirectHandler):
    def __init__(self, expected_host):
        self.expected_host = expected_host

    def check(self, url):
        host = urlsplit(url).hostname or ""
        if self.expected_host == GOOGLE_HOST and host == "accounts.google.com":
            raise HTTPError(url, 403, "sign-in required", None, None)
        hosts = {self.expected_host}
        if self.expected_host == GOOGLE_HOST and host.endswith(".googleusercontent.com"):
            hosts.add(host)
        validate_https_url(url, hosts)

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Check before urllib makes the redirected request.
        self.check(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download_bytes(url, expected_host, headers=None, timeout=24):
    validate_https_url(url, {expected_host})
    redirects = ReportRedirects(expected_host)
    opener = build_opener(redirects)
    with opener.open(Request(url, headers=headers or {}), timeout=timeout) as response:
        redirects.check(response.url)
        length = response.headers.get("Content-Length")
        if length and int(length) > MAX_DOWNLOAD:
            raise ValueError("download too large")
        body = response.read(MAX_DOWNLOAD + 1)
        if len(body) > MAX_DOWNLOAD:
            raise ValueError("download too large")
        return body


def decompress_article(body):
    if not body.startswith(b"\x1f\x8b"):
        return body
    with gzip.GzipFile(fileobj=io.BytesIO(body)) as stream:
        expanded = stream.read(MAX_DOWNLOAD + 1)
    if len(expanded) > MAX_DOWNLOAD:
        raise ValueError("expanded article too large")
    return expanded


def open_report_workbook(body):
    if len(body) > MAX_DOWNLOAD:
        raise ValueError("workbook download too large")
    with ZipFile(io.BytesIO(body)) as archive:
        members = archive.infolist()
        if len(members) > MAX_WORKBOOK_MEMBERS:
            raise ValueError("too many workbook members")
        if sum(member.file_size for member in members) > MAX_WORKBOOK_BYTES:
            raise ValueError("expanded workbook too large")
        if len({member.filename for member in members}) != len(members):
            raise ValueError("duplicate workbook members")
        for member in members:
            if member.flag_bits & 1 or member.file_size > MAX_XML_BYTES:
                raise ValueError("unsupported or oversized workbook member")
            if not member.filename.endswith((".xml", ".rels")):
                continue
            rows = cells = max_row = max_column = current_row = column_cursor = 0
            with archive.open(member) as stream:
                for event, element in iterparse(stream, events=("start", "end"), forbid_dtd=True):
                    tag = element.tag.rsplit("}", 1)[-1]
                    if event == "start":
                        if tag == "row":
                            rows += 1
                            current_row = int(element.get("r", rows))
                            column_cursor = 0
                            max_row = max(max_row, current_row)
                            if not 1 <= current_row <= MAX_SHEET_ROWS or rows > MAX_SHEET_ROWS:
                                raise ValueError("too many workbook rows")
                        continue
                    if tag == "dimension":
                        ref = element.get("ref", "")
                        if ref:
                            _, _, columns, last_row = range_boundaries(ref)
                            if (columns > MAX_SHEET_COLUMNS or last_row > MAX_SHEET_ROWS
                                    or columns * last_row > MAX_SHEET_CELLS):
                                raise ValueError("workbook dimensions too large")
                    elif tag == "c":
                        cells += 1
                        ref = element.get("r", "")
                        if ref:
                            column, row = coordinate_from_string(ref)
                            column_cursor = column_index_from_string(column)
                        else:
                            row = current_row
                            column_cursor += 1
                        max_column = max(max_column, column_cursor)
                        max_row = max(max_row, row)
                        if (not 1 <= row <= MAX_SHEET_ROWS or max_column > MAX_SHEET_COLUMNS
                                or max_column * max_row > MAX_SHEET_CELLS):
                            raise ValueError("workbook cell outside supported dimensions")
                        if cells > MAX_SHEET_CELLS:
                            raise ValueError("too many workbook cells")
                    element.clear()
    return openpyxl.load_workbook(io.BytesIO(body), read_only=True, data_only=True, keep_links=False)
