# Truy cập Supabase qua GitHub Actions Secret

GitHub giữ token và chèn vào một bước workflow. GitHub API **không trả lại giá trị secret**; agent đọc báo cáo chẩn đoán đã lọc từ lượt Actions. Không lưu token vào file Git, README, issue, chat, Actions Variable hoặc GitHub Pages.

## Cấu hình một lần

1. Tạo Supabase **Personal Access Token** tại [Account → Access Tokens](https://supabase.com/dashboard/account/tokens). Dùng thời hạn phù hợp và phạm vi nhỏ nhất được tài khoản hỗ trợ; PAT không phải `anon`, `service_role` hay token GitHub. Không giả định PAT chỉ truy cập một dự án nếu Supabase chưa thực sự giới hạn như vậy.
2. Mở [BXH → Settings → Secrets and variables → Actions](https://github.com/IbrahimVu/BXH/settings/secrets/actions), chọn **New repository secret**, đặt tên **SUPABASE_ACCESS_TOKEN** và nhập token trong ô Secret của GitHub.
3. Mở [Actions → Kiểm tra Supabase chỉ đọc](https://github.com/IbrahimVu/BXH/actions/workflows/supabase-audit.yml), chọn **Run workflow** trên nhánh `master`. Hoặc báo cho agent sau khi thêm secret để agent chạy workflow và đọc kết quả.

Workflow không chạy từ pull request, push, lịch hoặc nhánh khác. Chỉ dự án BXH `wysqwrfpkdxrmdfypdzb` được cấu hình trong mã. Token chỉ được truyền cho bước gọi Supabase; các bước checkout, cài Python và kiểm thử không nhận token. Quyền GitHub của job là `contents: read`, không có quyền triển khai hay sửa repo.

## Kết quả và giới hạn

- `audit.py` gọi duy nhất `POST https://api.supabase.com/v1/projects/wysqwrfpkdxrmdfypdzb/database/query/read-only`, xác minh role `supabase_read_only_user`, giữ statement timeout và chặn chuyển hướng HTTP. Endpoint do Supabase công bố ở trạng thái Beta. Không tự chuyển sang endpoint SQL có quyền ghi khi bị từ chối.
- Các truy vấn cố định đếm quyền bảng/RLS, policy mở rộng, hàm SECURITY DEFINER, quyền đọc quan hệ Vault và bucket công khai. Chỉ đọc tên hai lịch BXH đã biết, biểu thức cron, trạng thái bật/tắt và cờ scheduler dùng UTC. Nếu không nhìn thấy đủ hai lịch thì mục cron được ghi chưa xác minh. Không đọc giá trị Vault, API key, nội dung bảng nghiệp vụ, object Storage, mã hàm, `cron.command` hoặc header pg_net.
- Log và Step Summary chỉ có trường cho phép với kiểu/giá trị đã kiểm tra. Không xuất tên bảng/hàm/bucket riêng tư, lỗi SQL hoặc phản hồi API thô; không tạo artifact hay đưa kết quả lên website. Log/summary của repo công khai vẫn có thể được người khác xem, nên chỉ số đếm và lịch BXH được hiển thị.
- `complete: false` hoặc `unverified` nghĩa là chưa kiểm tra được mục đó. Role chỉ đọc có thể không được phép đọc `storage.buckets` hoặc `cron.job`; không nới quyền cơ sở dữ liệu chỉ để làm lượt kiểm tra đạt. HTTP 401/403 có thể do token, phạm vi hoặc quyền của tài khoản. Chỉ số policy/hàm là tín hiệu để đối chiếu, không đủ để kết luận lỗ hổng hay xác nhận an toàn toàn bộ.
- PAT có thể có quyền quản trị rộng hơn những gì workflow sử dụng. Người có quyền sửa mã workflow trên nhánh tin cậy có thể dùng secret, vì vậy vẫn cần bảo vệ nhánh và quản lý cộng tác viên. Khi cần thao tác quản trị khác, thêm quy trình cụ thể sau khi duyệt thay vì mở ô nhập SQL/URL tùy ý.

Secret này phục vụ hướng **GitHub → Supabase**. Token GitHub `bxh_github_actions_token` trong Supabase Vault tiếp tục phục vụ hướng **Supabase Cron → GitHub**; hai token và hai chức năng tách biệt. Lịch 12:00/23:59 giờ Việt Nam không thay đổi.

## Kiểm thử không cần token

```sh
python -m unittest discover -s tests -p test_supabase.py
```

Sau khi nhập secret, cần chạy workflow thật để xác nhận kết nối; kiểm thử mô phỏng không chứng minh token hoặc quyền trên Supabase đang hoạt động.
