# Rà soát bảo mật BXH — 13/12/2026

Phạm vi: mã và lịch sử Git của `IbrahimVu/BXH`, crawler, bản xuất GitHub Pages, JavaScript trình duyệt, phụ thuộc Python, workflow triển khai và cấu hình lịch Supabase trong repo. Kiểm tra nguồn công khai chỉ đọc. Không quét xâm nhập hoặc sửa bảng nguồn.

## Các điểm đã gia cố

- URL nguồn được giới hạn HTTPS, hostname đã duyệt và cổng 443; từ chối tài khoản trong URL, ký tự điều khiển và scheme thực thi mã. Kiểm tra **trước khi** theo mỗi chuyển hướng, chỉ cho phép Google chuyển sang máy chủ xuất `googleusercontent.com`. Trang yêu cầu đăng nhập được ghi là không đọc được.
- Giới hạn tải xuống 24 MiB, tổng XLSX sau giải nén 128 MiB, mỗi thành phần 64 MiB, 2.048 thành phần, 50.000 hàng, 256 cột và 2 triệu ô/khung ô trên mỗi trang tính. XML dùng `defusedxml`, từ chối DTD/entity; Excel chỉ đọc giá trị, không giữ liên kết ngoài. HTML nén trong trình đọc tin lưu trữ cũng bị giới hạn sau giải nén. Nguồn vượt giới hạn làm dừng xuất bản thay vì bỏ bảo vệ.
- Chỉ đọc trạng thái lần trước từ URL Pages cố định và có giới hạn dung lượng. Lược đồ công khai chỉ giữ trường cần thiết, kiểm tra số hữu hạn không âm, kiểu dữ liệu, URL và múi giờ; loại trường thô/liên hệ ngoài lược đồ. Lọc email, số điện thoại Việt Nam thông dụng và mã số thuế gắn trong tên. Đây là lớp bổ sung; dữ liệu đã được công khai ở website nguồn vẫn thuộc quyền kiểm soát của nguồn đó.
- Thư mục xuất bản từ chối tập tin ngoài danh sách cho phép và symlink để tránh mang theo `.env`, nguồn thô hay cấu hình nội bộ. Trang tiếp tục escape HTML; JavaScript dùng `textContent`. CSP chặn script/style nội tuyến, kết nối mạng của JavaScript, plugin, đổi base URL và gửi form; chính sách `no-referrer` áp dụng cho trang và liên kết nguồn. JS/CSS/font đều phục vụ tại site.
- Ghim GitHub Actions vào SHA đã đối chiếu và Python vào phiên bản/hash phân phối. Workflow giữ `contents: read`; quyền Pages/OIDC chỉ nằm ở job deploy, không lưu credential Git trong checkout, chỉ triển khai từ nhánh mặc định. Kiểm thử bảo mật bắt buộc chạy trước build/deploy.

## Kiểm chứng

Kiểm thử hồi quy trong `tests/test_security.py` bao gồm URL/chuyển hướng độc hại, tải và giải nén quá cỡ, XML DTD, tọa độ ô thưa gây phình bộ nhớ, chèn HTML, số NaN/Infinity, trường liên hệ ngoài lược đồ, mốc lịch sử và tập tin ngoài ý muốn trong bản xuất.

Kết quả cục bộ: 16 kiểm thử đạt; cả 24 workbook nguồn lưu trong lượt rà soát 13/12 được bộ đọc mới chấp nhận; một lượt crawl thật dựng thành công 2.214 dòng Nguyên đán và 2.451 dòng Dương lịch. Dựng lại từ dữ liệu đang công bố cho kết quả JSON bằng toàn bộ bản đối chiếu trước sửa, gồm 4.665 dòng và 4.666 mục lịch sử. Chromium kiểm tra bộ lọc, đổi năm/dịp, phân trang và mở/đóng chi tiết trên điện thoại; không có lỗi JavaScript hoặc vi phạm CSP khi sử dụng bình thường, không tải tài nguyên ngoài site. Chèn thử script nội tuyến bị CSP chặn. Mã JavaScript và Python qua kiểm tra cú pháp; các tệp JSON được theo dõi trong repo không khớp mẫu email/số điện thoại thông dụng ngoài trường URL.

Bản mã `2635fa3` đã được [build và triển khai thành công](https://github.com/IbrahimVu/BXH/actions/runs/49074819488) lúc **13:05:17 ngày 13/12/2026, giờ Việt Nam**. Kiểm tra lại website công khai xác nhận CSP và `no-referrer` đã có hiệu lực, đủ 4.665 dòng kể cả hàng trong template phân trang, toàn bộ dữ liệu và 4.666 mục lịch sử bằng bản trước sửa. Giao diện công khai qua Chromium mở/đóng chi tiết và đổi năm/dịp bình thường, không có lỗi JavaScript hoặc vi phạm CSP. Mốc dữ liệu vẫn là 12:00:19 ngày 13/12/2026; lần triển khai giao diện này giữ nguyên mốc dữ liệu.

Kiểm tra mẫu khóa GitHub/Supabase/JWT/AWS và private key trong các Git object đọc được không phát hiện chuỗi khớp. Kiểm tra dữ liệu công khai tại thời điểm rà soát không phát hiện email/số điện thoại thông dụng trong tên, địa bàn và ngành. Kết quả dò mẫu không thay thế cơ chế quản lý/luân chuyển khóa. Tra cứu OSV không trả về advisory cho ba phiên bản Python đã ghim tại thời điểm kiểm tra.

## Supabase qua GitHub Secret — 18:55:10 ngày 13/12/2026

[Lượt kiểm tra 49106390245](https://github.com/IbrahimVu/BXH/actions/runs/49106390245) thành công trên bản mã `b523f8c`. GitHub Actions sử dụng `SUPABASE_ACCESS_TOKEN` trong bước API; agent chỉ đọc kết quả đã lọc. Không lấy giá trị token ra khỏi Actions, không ghi dữ liệu hay thay đổi quyền/lịch Supabase.

- Endpoint Management API chỉ đọc xác nhận role `supabase_read_only_user`; cả 7 nhóm truy vấn chạy được. 11 kiểm thử lớp bảo vệ API/log đạt trên Actions.
- Không có dòng khớp phép kiểm tra quyền bảng/view trong `public`, hàm SECURITY DEFINER trong `public`/`vault`/`cron`/`net`, hoặc quyền đọc quan hệ `vault` dành cho `anon`/`authenticated` có USAGE trên schema. Truy vấn policy trong `public`/`storage`/`vault` trả tập rỗng. Đây là kết quả theo bộ lọc đã nêu, không phải kiểm tra mọi schema hoặc mọi hình thức truy cập.
- Truy vấn Storage trả 0 bucket và 0 bucket công khai trong phạm vi nhìn thấy của role chỉ đọc. Không đọc object hoặc nội dung dữ liệu; không suy từ kết quả này rằng đã kiểm tra quyền quản trị toàn bộ Storage.
- Cả hai lịch BXH đều đang bật. Scheduler được xác nhận dùng UTC: `0 5 * * *` tương ứng **12:00**, `59 16 * * *` tương ứng **23:59** giờ Việt Nam. Không đọc `cron.command`, giá trị Vault hoặc header pg_net. Kiểm tra này xác nhận cấu hình lịch, không xác nhận kết quả crawl/deploy của từng lượt.

## Phần chưa xác minh được

- **Phạm vi Supabase còn lại:** kết nối PAT và các truy vấn tổng hợp phía trên đã được xác minh, không còn phụ thuộc phiên đăng nhập trình duyệt. Chưa kiểm tra mọi schema, mọi loại RPC, cấu hình Auth/PostgREST, quyền pg_net đầy đủ, object Storage, hạn/phạm vi PAT trong tài khoản hoặc phạm vi token GitHub thực tế trong Vault. Role mà workflow dùng là chỉ đọc; điều này không tự chứng minh PAT không có quyền khác. Không đọc token/Vault để đối chiếu bí mật. Có thể dùng [quy trình chỉ đọc](supabase/README.md) cho lần kiểm tra sau; không nâng quyền hoặc chuyển endpoint có quyền ghi để bỏ qua giới hạn.
- **GitHub quản trị:** API bảo vệ nhánh, cấu hình quyền Actions và cảnh báo secret/dependency trả 403 do quyền integration. API rulesets trả danh sách rỗng. Cần đối chiếu quyền chủ sở hữu: bảo vệ `master`, review bắt buộc, hạn chế bypass, 2FA và cảnh báo lộ khóa. Chưa thay cấu hình tài khoản hoặc thu hồi/luân chuyển token.
- **Giới hạn hosting:** HTTPS Pages đã bật. GitHub Pages thông thường không cho đặt các HTTP header tùy chỉnh như `frame-ancestors`, `X-Content-Type-Options` hay chính sách HSTS riêng. CSP meta không cung cấp chống nhúng iframe. Muốn áp dụng các header này cần lớp hosting/proxy do chủ site kiểm soát; chưa chuyển hosting.
- Dữ liệu mức thưởng/tên doanh nghiệp và bản trạng thái lịch sử là nội dung công khai. Tính đúng của kê khai vẫn cần đối chiếu nguồn và quyền sửa bảng Google; hardening crawler không xác nhận tính xác thực từng con số. Không thể kết luận hệ thống an toàn tuyệt đối từ đợt rà soát này.

## Duy trì

Chạy `python -m pip install --require-hashes -r requirements.txt` rồi `python -m unittest discover -s tests` trước khi thay crawler/xuất bản. Khi thêm hostname hay nới giới hạn phải đối chiếu nguồn, giữ kiểm thử và kiểm tra bản xuất. Cập nhật phiên bản/hash/SHA sau khi duyệt bản phát hành. Giữ bản Pages gần nhất khi build/crawl lỗi; không đẩy dữ liệu thô hoặc khóa vào repo/artifact.
