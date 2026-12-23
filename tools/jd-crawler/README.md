# jd-crawler — Thu thập JD công khai cho bộ benchmark JD–CV

Công cụ thu thập tin tuyển dụng (JD) công khai từ **VietnamWorks** và **TopCV**. Dữ liệu chỉ dùng cho
**nghiên cứu phi thương mại** trong ĐATN VeriHire: xây dựng bộ benchmark JD–CV, gán nhãn 3 mức và
thực nghiệm xếp hạng (TF-IDF, Sentence Embeddings, LLM reranking).

## Nguyên tắc thu thập

- Tôn trọng `robots.txt`; chỉ truy cập trang tin tuyển dụng công khai, không đăng nhập, không truy
  cập vùng hồ sơ hay CV ứng viên.
- Mỗi lần gửi một request, mặc định cách nhau 3–4.5 giây (`--delay` tối thiểu 1 giây), tự lùi lại
  khi gặp HTTP 429/5xx và tuân theo `Retry-After`.
- **Không vượt cơ chế chống bot** (Cloudflare challenge, CAPTCHA, giả mạo dấu vân tay TLS/trình
  duyệt). Khi bị chặn, tool dừng hoặc bỏ qua bản ghi đó.
- Ẩn thông tin liên hệ cá nhân trong nội dung JD (email, số điện thoại, link Zalo → `[EMAIL]`,
  `[PHONE]`, `[ZALO]`). Không lưu tên người liên hệ.
- Không công bố lại dữ liệu thô. Trong báo cáo chỉ trích dẫn số liệu thống kê hoặc đoạn ngắn và ghi
  rõ nguồn. Bản quyền nội dung JD thuộc nhà tuyển dụng và nền tảng đăng tin.

## Cài đặt

```bash
cd tools/jd-crawler
uv venv .venv --python 3.12
uv pip install --python .venv/Scripts/python.exe -e ".[dev]"   # Linux/macOS: .venv/bin/python
```

## Sử dụng

```bash
PY=.venv/Scripts/python.exe

# VietnamWorks — mặc định lọc nhóm ngành IT/Viễn thông (jobFunction=5), lấy cả trang chi tiết
$PY -m jd_crawler vnw --max-jobs 600
$PY -m jd_crawler vnw --query "backend" --max-pages 3
$PY -m jd_crawler vnw --no-detail            # chỉ dữ liệu từ API tìm kiếm (mô tả bị cắt ngắn)

# TopCV — thử tải trực tiếp (thường bị Cloudflare chặn, xem bên dưới)
$PY -m jd_crawler topcv --category tim-viec-lam-cong-nghe-thong-tin-cr257 --max-pages 5

# TopCV — đọc các trang bạn tự mở và lưu từ trình duyệt (Ctrl+S -> "Webpage, HTML only")
$PY -m jd_crawler topcv-import path/to/saved_pages/

# Gộp, khử trùng, lọc và xuất
$PY -m jd_crawler export data/raw/*.jsonl --only-full --min-chars 300 --out data/processed/jd_corpus.jsonl
$PY -m jd_crawler export data/raw/*.jsonl --out data/processed/jd_corpus.csv   # CSV UTF-8 mở bằng Excel
$PY -m jd_crawler stats data/raw/*.jsonl
```

- Chạy lại cùng lệnh thì tool chạy tiếp: tin đã có bản `full` sẽ được bỏ qua.
- `export` gộp nhiều lần chạy. Mỗi tin giữ bản tốt nhất (ưu tiên `full`, sau đó bản mới nhất) và loại
  các tin đăng lại có nội dung trùng (`content_hash`).
- Dữ liệu nằm trong `data/` (đã được gitignore).

## Tình trạng theo nguồn (kiểm tra ngày 23/12/2026)

| Nguồn                              | Danh sách                                                           | Chi tiết JD                                                                        |
| ---------------------------------- | ------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| VietnamWorks                       | API `ms.vietnamworks.com/job-search/v1.0/search`, khoảng 560 tin IT | Đầy đủ (mô tả, yêu cầu, quyền lợi, kỹ năng), bóc từ payload RSC của trang chi tiết |
| TopCV                              | Cloudflare chặn client tự động (HTTP 403)                           | Cloudflare chặn; dùng `topcv-import`                                               |
| CareerViet (`careerviet`)          | Trang danh mục CNTT-Phần mềm, Phần cứng/Mạng, Viễn thông            | JSON-LD `JobPosting`; robots.txt cho phép `/vi/tim-viec-lam/`                      |
| CareerLink (`careerlink`)          | Trang danh mục CNTT-Phần mềm, Phần cứng/Mạng, Viễn thông            | JSON-LD `JobPosting`; robots.txt cho phép `/tim-viec-lam/`                         |
| ITviec, JobsGO, Glints, Vieclam24h | Bị chặn (Cloudflare/WAF)                                            | Không hỗ trợ                                                                       |

Lưu ý: tin trong danh mục "CNTT" của các trang tổng hợp vẫn có tin ngoài ngành (do nhà tuyển dụng
tự chọn ngành), nên cần lọc ở bước tiền xử lý hoặc gán nhãn.

Với TopCV, trình phân tích đọc các khối `.job-description__item` (Mô tả công việc / Yêu cầu ứng viên
/ Quyền lợi), các mục thông tin chung và JSON-LD `JobPosting` nếu trang có. Vì chưa thử được trên
trang chi tiết thật, hãy kiểm tra vài file đầu bằng `stats`. Nếu kết quả là `unrecognized`, cần
cập nhật selector trong `src/jd_crawler/sources/topcv.py`.

Nếu cần nhiều dữ liệu TopCV hơn, nên liên hệ TopCV xin dữ liệu cho mục đích nghiên cứu, hoặc bổ
sung bằng bộ dữ liệu mở đã ẩn danh như đề cương đã nêu.

## Làm sạch dữ liệu cho ML (`clean`)

```bash
$PY -m jd_crawler clean data/raw/*.jsonl                 # -> data/processed/
# Sau khi điền decision (keep/drop) + reason + decided_by vào bản sao của jd_review_borderline.csv:
$PY -m jd_crawler clean data/raw/*.jsonl --decisions data/processed/review_done.csv
# Tệp quyết định cũ không ghi lý do (chỉ để tái lập lát cắt 23/12/2026):
$PY -m jd_crawler clean data/raw/*.jsonl --legacy-decisions data/processed/review_decisions_claude.csv
```

**Quyết định duyệt tay** [IMPLEMENTED]: `--decisions` bắt buộc cột `reason` và `decided_by` cho mọi dòng có quyết
định, thiếu thì dừng với lỗi. `--legacy-decisions` nạp tệp cũ nhưng **không suy diễn lý do**: bản ghi nhận
`selection = {method: "reviewer_decision", provenance: "unavailable"}`. Mọi bản ghi giữ/loại đều có `selection`
(luật có tài liệu → `method: "rule", provenance: "documented"`). Lát cắt hiện tại: 446 quyết định cũ không có lý
do (112 giữ, 334 loại). Tin QA/QC có ít hơn 2 thuật ngữ công nghệ được đưa về `borderline` thay vì tự giữ.
Đầu ra cũ trước khắc phục ở `data/processed/legacy-v1/` [EXCLUDED].

Các bước:

1. **Chuẩn hóa:** bỏ mã tin và tag địa điểm ở đầu tiêu đề (`FOX0016 | …`, `[Hà Nội] …`; tiêu đề
   gốc giữ trong `title_raw`), loại tin có mô tả cộng yêu cầu dưới 300 ký tự.
2. **Lọc ngoài ngành:** chấm điểm theo luật, gồm từ chỉ vai trò IT trong tiêu đề, thuật ngữ công
   nghệ trong nội dung và kỹ năng, nhóm ngành do nền tảng gán (VietnamWorks), trừ điểm khi tiêu đề có
   từ ngoài ngành (kinh doanh, CSKH, kế toán, xây dựng…). Mỗi tin được gán một trong ba nhãn: `it`
   (giữ), `borderline` (đưa ra file để người duyệt) hoặc `non_it` (loại). Lý do nằm ở cột
   `it_reason`.
3. **Gom trùng và gần trùng:** tính Jaccard trên shingle 5 từ của tiêu đề và nội dung, so sánh đầy
   đủ mọi cặp. Hai tin bị coi là trùng nếu Jaccard ≥ 0,8, hoặc Jaccard ≥ 0,5 và tiêu đề giống nhau
   (tin đăng lại có sửa đổi, hoặc cùng tin đăng trên nhiều trang). Các tin trùng được gom thành cụm
   bằng union-find. Mỗi cụm giữ một bản đại diện, ưu tiên bản có tách mục yêu cầu và nội dung dài
   nhất; bản đại diện có thêm `duplicates` và `also_on`. Bước này cũng giúp tránh rò rỉ giữa tập
   Dev và tập Test.
4. **Gắn nhãn nhánh IT** (`it_subdomain`): software_dev, data_ai, devops_cloud, qa_test, security,
   ba_pm_product, infra_support, telecom, other_it. Dùng để chọn JD truy vấn phân tầng, hoặc loại
   nhánh `telecom` nếu chỉ làm phần mềm.

Đầu ra trong `data/processed/`: `jd_clean.jsonl` (tập sạch), `jd_review_borderline.csv` (cần
duyệt), `jd_removed.csv` (tin bị loại kèm lý do và tin đại diện của cụm trùng), `clean_report.json`.

## Schema bản ghi (JSONL)

`source`, `source_id`, `url`, `title`, `company`, `locations[]`, `salary_text`, `salary_min`,
`salary_max`, `salary_currency`, `job_level`, `experience_text`, `years_of_experience`,
`employment_type`, `job_function`, `industries[]`, `skills[]`, `description`, `requirements`,
`benefits`, `posted_at`, `expires_at`, `language` (`vi`/`en`/`mixed`), `completeness`
(`full`/`summary`), `crawled_at`, `content_hash`.

## Kiểm thử

```bash
$PY -m pytest -q && $PY -m ruff check src tests
```

Test chỉ dùng HTML/RSC tự tạo, không gọi mạng. Nếu website đổi cấu trúc, chạy thử
`vnw --max-jobs 3` để kiểm tra.
