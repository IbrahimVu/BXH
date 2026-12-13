# Bảng xếp hạng thưởng Tết tại Hà Nội

Website hiển thị dữ liệu Tết Nguyên đán và Tết Dương lịch của các năm 2025–2027. Năm 2027 mặc định dùng mức dự kiến doanh nghiệp kê khai và dẫn đến danh mục báo cáo theo Công văn 8513/SNV-LĐTLDN. Các mức tiền tính theo triệu đồng/người.

Chọn năm và tab theo dịp Tết. Bộ lọc dùng chung cho tên doanh nghiệp, địa bàn, ngành/lĩnh vực và mức thưởng tối thiểu. Tìm kiếm tên hỗ trợ cả chữ có dấu và không dấu. Kết quả giữ thứ hạng trong năm và dịp đã chọn, mỗi trang 30 doanh nghiệp. Đường dẫn chia sẻ lưu năm và dịp, ví dụ [Tết Dương lịch 2026](https://ibrahimvu.github.io/BXH/?year=2026#duong-lich).

Cột **Cập nhật gần nhất** dùng giờ Việt Nam. Mốc xác minh ban đầu được giữ đến khi crawler ghi nhận thay đổi mức thưởng cao nhất, bình quân hoặc thấp nhất. Dữ liệu chưa có mốc xác định hiển thị **Chưa rõ**.

## Xuất bản

1. Trong repo `IbrahimVu/BXH`, mở **Settings → Pages → Build and deployment** và chọn **GitHub Actions**.
2. Vào **Actions → Cập nhật bảng thưởng Tết Hà Nội → Run workflow** để chạy thử. Khi mã website hoặc cấu hình thay đổi trên nhánh `master`, workflow ưu tiên dùng dữ liệu đang công bố. Lịch Supabase chạy crawler và đối chiếu với lần xuất bản trước để lưu mốc thay đổi theo từng bản ghi.
3. Mở URL trong job **deploy** để kiểm tra cả hai bảng và mốc dữ liệu.

## Lịch crawl trên Supabase

Supabase Cron là nơi duy nhất đặt lịch crawl. Hai job Supabase gọi workflow `pages.yml` qua `workflow_dispatch`. Mỗi lần chạy thành công, workflow cập nhật dữ liệu 2027, đọc bản lưu trữ 2025–2026 đã đối chiếu và xuất bản lên GitHub Pages.

1. Tạo GitHub fine-grained token chỉ cho repo `IbrahimVu/BXH` với quyền **Actions: Read and write**. Lưu token trong **Supabase Vault** với tên `bxh_github_actions_token`.
2. Chạy [supabase/schedule.sql](supabase/schedule.sql) trong SQL Editor của dự án BXH. Tệp cập nhật job `bxh-github-pages-crawl` vào **23:59 giờ Hà Nội** (16:59 UTC) và tạo hoặc cập nhật job `bxh-github-pages-crawl-noon` vào **12:00 giờ Hà Nội** (05:00 UTC).
3. Chạy thử job từ Supabase và kiểm tra phản hồi HTTP cùng lượt chạy mới trong GitHub Actions. Mã HTTP 2xx xác nhận GitHub đã nhận lệnh. Job **deploy** thành công xác nhận site đã cập nhật.

Để agent kiểm tra Supabase mà không cần phiên đăng nhập trình duyệt, lưu PAT trong GitHub Actions Secret `SUPABASE_ACCESS_TOKEN` và dùng workflow **Kiểm tra Supabase chỉ đọc**. [Hướng dẫn cấu hình và phạm vi truy cập](supabase/README.md). GitHub không cho đọc ngược giá trị secret; agent chỉ đọc kết quả workflow đã lọc.

## Phạm vi

- Chương trình kiểm tra danh mục Thư Viện Pháp Luật theo tỉnh, thành và các trang Hà Nội được liên kết. Chương trình đọc Google Sheets và Google Docs công khai theo các biểu mẫu đã đối chiếu trong `data/sources.json`. Nguồn mới được báo trong log để đối chiếu cấu trúc. Biểu mẫu Google Forms là nơi nộp báo cáo.
- Hai danh mục về lương, thưởng Tết tại Hà Nội được đọc để tìm bảng kết quả. Hai bài về báo cáo sử dụng lao động cuối năm 2025 và 2026 chỉ được dùng để tìm bài liên quan đến thưởng Tết 2027 tại Hà Nội.
- Các liên kết trong danh sách Word được đối chiếu theo mã tài liệu Google để tránh đếm trùng. Bảng Đại Mỗ được tải để theo dõi và chờ xác minh đơn vị giữa tiêu đề và số khai.
- Mỗi dịp Tết có bảng xếp hạng riêng theo mức cao nhất. Hạng đồng điểm dùng kiểu 1, 2, 2, 4. Mức thiếu được để trống. Bản ghi trùng nhưng khác số liệu hoặc có đơn vị chưa rõ được loại khỏi bảng.
- Dữ liệu lịch sử trong `data/archive.json` phân biệt số liệu tổng hợp theo loại hình và số liệu có tên doanh nghiệp. Bản ghi chỉ có bình quân xuất hiện với ô hạng để trống. Các nhóm doanh nghiệp ẩn danh giữ nguyên phạm vi của báo cáo cấp thành phố. Địa bàn lịch sử dùng tên tại thời điểm được nguồn xác nhận.
- Nếu bảng nguồn thay cột hoặc xuất hiện lỗi truy cập mới, workflow dừng trước bước triển khai để giữ bản Pages đang hiển thị. Hai nguồn có vấn đề về quyền truy cập đã xác định là Gia Lâm và Hoàng Mai. Crawler kiểm tra lại cả hai mỗi lượt. Website ghi rõ nguồn nào chưa đọc được trong lần quét.
- Thư mục xuất bản chứa trang tổng hợp, mã bộ lọc và font tiếng Việt. Tệp nguồn thô, tên người liên hệ, số điện thoại và địa chỉ chi tiết không được ghi vào bản xuất bản.

## Chạy cục bộ

```sh
python -m pip install --require-hashes -r requirements.txt
python -m unittest discover -s tests
python scripts/build.py --snapshot
python -m http.server 8000 --directory _site
```

Mở [localhost:8000](http://localhost:8000) để xem dữ liệu. Chạy `python scripts/build.py` để tải lại nguồn 2027. Chạy `python scripts/crawl_archive.py` để đọc lại các bài tổng hợp đã đối chiếu và cập nhật số liệu lịch sử. Script giữ các số liệu tham khảo đã được đối chiếu thủ công trong bản lưu trữ và dừng nếu cấu trúc báo cáo thay đổi.

Kết quả rà soát, biện pháp bảo vệ và các quyền quản trị còn cần xác minh được ghi trong [SECURITY_REVIEW.md](SECURITY_REVIEW.md). Truy vấn Supabase chỉ đọc nằm ở [supabase/security-audit.sql](supabase/security-audit.sql); không xuất token hoặc nội dung Vault.
