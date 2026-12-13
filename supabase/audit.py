"""Run fixed, aggregate diagnostics through Supabase's read-only Management API."""

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

PROJECT_REF = "wysqwrfpkdxrmdfypdzb"
API_URL = f"https://api.supabase.com/v1/projects/{PROJECT_REF}/database/query/read-only"
MAX_RESPONSE = 1024 * 1024
JOB_NAMES = ("bxh-github-pages-crawl", "bxh-github-pages-crawl-noon")

# Only these queries can execute. No workflow inputs, SQL files or arbitrary URLs.
QUERIES = {
    "connection": "select current_user = 'supabase_read_only_user' as read_only_role",
    "tables": """
select r.rolname as api_role,
       pg_catalog.count(*) filter (where c.relkind in ('r', 'p')
         and pg_catalog.has_table_privilege(r.oid, c.oid, 'SELECT')) as selectable_tables,
       pg_catalog.count(*) filter (where c.relkind in ('r', 'p') and not c.relrowsecurity
         and pg_catalog.has_table_privilege(r.oid, c.oid, 'SELECT')) as select_without_rls,
       pg_catalog.count(*) filter (where c.relkind in ('r', 'p') and not c.relrowsecurity
         and (pg_catalog.has_table_privilege(r.oid, c.oid, 'INSERT')
           or pg_catalog.has_table_privilege(r.oid, c.oid, 'UPDATE')
           or pg_catalog.has_table_privilege(r.oid, c.oid, 'DELETE'))) as write_without_rls,
       pg_catalog.count(*) filter (where c.relkind = 'v'
         and not coalesce(c.reloptions @> array['security_invoker=true'], false)
         and pg_catalog.has_table_privilege(r.oid, c.oid, 'SELECT')) as views_without_security_invoker
from pg_catalog.pg_class c
join pg_catalog.pg_namespace n on n.oid = c.relnamespace
cross join pg_catalog.pg_roles r
where n.nspname = 'public' and c.relkind in ('r', 'p', 'v')
  and r.rolname in ('anon', 'authenticated')
  and pg_catalog.has_schema_privilege(r.oid, n.oid, 'USAGE')
group by r.rolname order by r.rolname
""",
    "policies": """
select schemaname as schema_name, pg_catalog.count(*) as policy_count,
       pg_catalog.count(*) filter (where roles && array['public', 'anon', 'authenticated']::name[]
         and (qual is null or pg_catalog.btrim(qual) in ('true', '(true)'))) as policies_with_unrestricted_using,
       pg_catalog.count(*) filter (where roles && array['public', 'anon', 'authenticated']::name[]
         and pg_catalog.btrim(with_check) in ('true', '(true)')) as policies_with_unrestricted_check
from pg_catalog.pg_policies where schemaname in ('public', 'storage', 'vault')
group by schemaname order by schemaname
""",
    "functions": """
select n.nspname as schema_name, r.rolname as api_role,
       pg_catalog.count(*) as executable_definer_functions,
       pg_catalog.count(*) filter (where not exists (
         select 1 from pg_catalog.unnest(p.proconfig) v where v like 'search_path=%'
       )) as without_fixed_search_path
from pg_catalog.pg_proc p
join pg_catalog.pg_namespace n on n.oid = p.pronamespace
cross join pg_catalog.pg_roles r
where p.prosecdef and n.nspname in ('public', 'vault', 'cron', 'net')
  and r.rolname in ('anon', 'authenticated')
  and pg_catalog.has_schema_privilege(r.oid, n.oid, 'USAGE')
  and pg_catalog.has_function_privilege(r.oid, p.oid, 'EXECUTE')
group by n.nspname, r.rolname order by n.nspname, r.rolname
""",
    "vault_access": """
select r.rolname as api_role,
       pg_catalog.count(*) as readable_vault_relations
from pg_catalog.pg_class c
join pg_catalog.pg_namespace n on n.oid = c.relnamespace
cross join pg_catalog.pg_roles r
where n.nspname = 'vault' and c.relkind in ('r', 'p', 'v', 'm')
  and r.rolname in ('anon', 'authenticated')
  and pg_catalog.has_schema_privilege(r.oid, n.oid, 'USAGE')
  and pg_catalog.has_table_privilege(r.oid, c.oid, 'SELECT')
group by r.rolname order by r.rolname
""",
    "storage": """
select pg_catalog.count(*) as total_buckets,
       pg_catalog.count(*) filter (where public) as public_buckets
from storage.buckets
""",
    "cron": """
select jobname, schedule, active,
       coalesce(pg_catalog.current_setting('cron.timezone', true)
         in ('GMT', 'UTC', 'Etc/UTC', 'Etc/GMT'), false) as uses_utc
from cron.job
where jobname in ('bxh-github-pages-crawl', 'bxh-github-pages-crawl-noon')
order by jobname
""",
}

# All output is projected and typed. Never publish database/schema object names,
# API error bodies, function code, bucket names, cron commands or request headers.
SCHEMAS = {
    "connection": {"read_only_role": bool},
    "tables": {"api_role": ("anon", "authenticated"), "selectable_tables": int,
               "select_without_rls": int, "write_without_rls": int, "views_without_security_invoker": int},
    "policies": {"schema_name": ("public", "storage", "vault"), "policy_count": int,
                 "policies_with_unrestricted_using": int, "policies_with_unrestricted_check": int},
    "functions": {"schema_name": ("public", "vault", "cron", "net"),
                  "api_role": ("anon", "authenticated"), "executable_definer_functions": int,
                  "without_fixed_search_path": int},
    "vault_access": {"api_role": ("anon", "authenticated"), "readable_vault_relations": int},
    "storage": {"total_buckets": int, "public_buckets": int},
    "cron": {"jobname": JOB_NAMES, "schedule": "schedule", "active": bool, "uses_utc": bool},
}


class AuditError(Exception):
    """Only fixed, non-sensitive error codes may be displayed."""


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise AuditError("redirect_blocked")


def query(token, section):
    request = Request(API_URL, method="POST", data=json.dumps({
        "query": QUERIES[section], "disable_statement_timeout": False,
    }).encode(), headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with build_opener(NoRedirects()).open(request, timeout=30) as response:
            if response.url != API_URL:
                raise AuditError("unexpected_api_url")
            body = response.read(MAX_RESPONSE + 1)
            if len(body) > MAX_RESPONSE:
                raise AuditError("response_too_large")
        return clean_rows(section, json.loads(body))
    except HTTPError as exc:
        raise AuditError(f"http_{exc.code}") from None
    except (URLError, TimeoutError):
        raise AuditError("connection_failed") from None
    except (ValueError, TypeError, KeyError):
        raise AuditError("invalid_response") from None


def clean_rows(section, rows):
    if not isinstance(rows, list) or len(rows) > 30:
        raise ValueError("invalid result rows")
    clean = []
    for row in rows:
        result = {}
        for field, expected in SCHEMAS[section].items():
            value = row[field]
            if expected is int:
                valid = type(value) is int and 0 <= value <= 1_000_000_000
            elif expected is bool:
                valid = type(value) is bool
            elif expected == "schedule":
                valid = isinstance(value, str) and re.fullmatch(r"[0-9*/ ,\-]{1,100}", value) is not None
            else:
                valid = isinstance(value, str) and value in expected
            if not valid:
                raise ValueError("invalid result field")
            result[field] = value
        clean.append(result)
    if section in ("connection", "storage") and len(clean) != 1:
        raise ValueError("missing result")
    return clean


def audit(token):
    report = {"version": 1, "project_ref": PROJECT_REF,
              "checked_at": datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).isoformat(timespec="seconds"),
              "complete": False, "sections": {}}
    for section in QUERIES:
        try:
            rows = query(token, section)
            if section == "connection" and rows != [{"read_only_role": True}]:
                raise AuditError("unexpected_database_role")
            report["sections"][section] = {"status": "ok", "rows": rows}
            if section == "cron" and {row["jobname"] for row in rows} != set(JOB_NAMES):
                report["sections"][section].update(
                    status="unverified", error="expected_cron_jobs_not_visible")
        except AuditError as exc:
            report["sections"][section] = {"status": "unverified", "error": str(exc)}
            # No other query is allowed without verifying the server-side role.
            if section == "connection":
                break
    report["complete"] = len(report["sections"]) == len(QUERIES) and all(
        item["status"] == "ok" for item in report["sections"].values())
    return report


def main():
    token = os.environ.get("SUPABASE_ACCESS_TOKEN", "").strip()
    if not token or re.search(r"\s", token):
        print("Missing or invalid GitHub Actions Secret: SUPABASE_ACCESS_TOKEN", file=sys.stderr)
        return 2
    # Token stays in this process and the HTTPS Authorization header only.
    report = audit(token)
    output = json.dumps(report, ensure_ascii=False, indent=2)
    print(output)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
            summary.write("## Kiểm tra Supabase chỉ đọc\n\n```json\n" + output + "\n```\n\n"
                          "Các số đếm là tín hiệu cần đối chiếu, không tự kết luận lỗ hổng. "
                          "Mục unverified chưa được kiểm tra; không dùng endpoint có quyền ghi thay thế.\n")
    return 0 if report["complete"] else 1


if __name__ == "__main__":
    sys.exit(main())
