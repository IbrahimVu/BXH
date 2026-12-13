-- Rà soát CHỈ ĐỌC trong SQL Editor của dự án BXH; không trả về token,
-- vault.decrypted_secrets, nội dung cron.command hay header của pg_net.
-- Tệp này không tự thay đổi RLS/quyền vì cần đối chiếu nhu cầu thực tế.
begin read only;
set local statement_timeout = '15s';

-- Bảng có quyền API và trạng thái RLS (kiểm tra cả dữ liệu lưu trữ).
select n.nspname as schema_name, c.relname as table_name,
       c.relrowsecurity as rls_enabled, c.relforcerowsecurity as force_rls,
       r.rolname as api_role,
       has_table_privilege(r.oid, c.oid, 'SELECT') as can_select,
       has_table_privilege(r.oid, c.oid, 'INSERT') as can_insert,
       has_table_privilege(r.oid, c.oid, 'UPDATE') as can_update,
       has_table_privilege(r.oid, c.oid, 'DELETE') as can_delete
from pg_class c
join pg_namespace n on n.oid = c.relnamespace
cross join pg_roles r
where n.nspname in ('public', 'storage', 'vault', 'cron', 'net')
  and c.relkind in ('r', 'p', 'v', 'm')
  and r.rolname in ('anon', 'authenticated')
order by n.nspname, c.relname, r.rolname;

-- Không xuất biểu thức SQL đầy đủ; đánh dấu policy mở toàn bộ hàng.
select schemaname, tablename, policyname, roles, cmd, permissive,
       qual is null or qual = 'true' as using_all_rows,
       with_check = 'true' as check_all_rows
from pg_policies
where schemaname in ('public', 'storage', 'vault')
order by schemaname, tablename, policyname;

-- RPC SECURITY DEFINER có thể vượt RLS: đối chiếu quyền gọi và search_path.
select n.nspname as schema_name, p.proname as function_name,
       pg_get_function_identity_arguments(p.oid) as arguments,
       r.rolname as api_role,
       has_schema_privilege(r.oid, n.oid, 'USAGE') as schema_usage,
       has_function_privilege(r.oid, p.oid, 'EXECUTE') as can_execute,
       exists (select 1 from unnest(p.proconfig) v where v like 'search_path=%') as fixed_search_path
from pg_proc p
join pg_namespace n on n.oid = p.pronamespace
cross join pg_roles r
where p.prosecdef
  and n.nspname in ('public', 'vault', 'cron', 'net')
  and r.rolname in ('anon', 'authenticated')
order by n.nspname, p.proname, r.rolname;

-- Kiểm tra bucket công khai; không liệt kê object hay nội dung tập tin.
select id, name, public, file_size_limit, allowed_mime_types
from storage.buckets order by name;

-- Chỉ xuất thông tin lịch và trạng thái, tuyệt đối không xuất command.
select jobid, jobname, schedule, active, username
from cron.job where jobname like 'bxh-%' order by jobid;
select d.jobid, d.start_time, d.end_time, d.status
from cron.job_run_details d
join cron.job j using (jobid)
where j.jobname like 'bxh-%'
order by d.start_time desc limit 10;

rollback;
