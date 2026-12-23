# Quy trình tiền xử lý dữ liệu JD–CV cho bộ benchmark VeriHire

> **Phạm vi:** Từ kho JD đã làm sạch (`jd-crawler`) đến bộ benchmark JD–CV có nhãn, sẵn sàng cho thực nghiệm
> M0 (rule) / M1 (TF-IDF) / M2 (embedding) / M3 (LLM rerank) và mô-đun phát hiện bất nhất CV.
>
> **Trạng thái (23/12/2026):** Đã hiện thực trong `tools/dataset-builder/` (xem `README.md` và `DATA_CARD.md`
> ở thư mục đó). Toàn bộ bước chạy được bằng luật đã chạy trên dữ liệu thật. Ba nhóm việc còn chờ đầu vào bên
> ngoài: **API LLM** (E5, M2, M3), **người gán** (A6, H) và **CV thật** (D). Bước nào chạy xong thì ghi vào mục
> [Nhật ký thực hiện](#12-nhật-ký-thực-hiện) và `docs/verihire-docs/00-project/evidence-index.md`.
>
> **Các điểm đã điều chỉnh so với kế hoạch ban đầu khi hiện thực:**
>
> - **A2:** tầng 3 dùng heuristic chọn điểm cắt "nhiệm vụ → yêu cầu" (chạy được, tái lập 100%). Tầng LLM để tùy chọn.
> - **A4:** trích xuất hoàn toàn bằng luật cộng danh mục kỹ năng; dẫn chứng luôn là dòng nguyên văn (0 lỗi).
>   Lớp LLM để bổ sung sau, nếu gold cho thấy cần.
> - **E2/E5:** họ tên trong CV giả lập ghi là `[NAME]`, giống CV thật đã ẩn danh, để người gán không phân biệt
>   được thật/giả qua tên.
> - **E3:**
>   - Bỏ một kỹ năng thì bỏ luôn kỹ năng cha/con của nó (bỏ "SQL" mà giữ "SQL Server" thì vẫn coi là có SQL).
>   - Không bỏ kỹ năng nằm trong chức danh.
>   - Tên công ty, chuyên ngành, chứng chỉ không được "gợi" lại kỹ năng đã bỏ.
> - **H1:** mặc định top-15 thay cho top-20 (top-20 với 5 lần chạy cho trung bình 45 cặp/truy vấn, vượt ngân sách gán).
> - **H2:** trang gán nhãn dùng **mã mù** cho CV (mã `syn_`/`real_` sẽ lộ nguồn gốc). Tệp `.key.csv` giữ riêng.
> - **Rủi ro mới phát hiện:** hồ sơ CV giả lập và M0 dùng chung danh mục kỹ năng, nên M0 được lợi. Xem
>   mục 11.2 và data card mục 8.
>
> **KHẮC PHỤC SAU KIỂM TOÁN (23/12/2026) — ưu tiên hơn nội dung kế hoạch bên dưới khi mâu thuẫn:**
>
> - **Lineage** [IMPLEMENTED]: mọi artifact có `.manifest.json`; bước sau từ chối input thiếu/sai hash/sai bước/trộn lần chạy.
>   Dữ liệu cũ chuyển vào `dataset-builder/data/legacy-2026-12-23/` [EXCLUDED], không trích dẫn.
> - **A4** [IMPLEMENTED]: seniority chỉ tường minh; suy từ số năm ghi riêng (`seniority_inferred`); bỏ "quản lý"→manager,
>   "giám sát"→lead; không còn sentinel âm; cụm từ tương lai không còn là yêu cầu kinh nghiệm.
> - **A7/B3** [IMPLEMENTED]: định danh công ty hai mức (`company_id` gộp chắc chắn, `company_group` gộp "có thể trùng");
>   chia tập theo `company_group`; agency/không xác định và JD đã lộ không làm truy vấn; `validate_split` dừng khi rò rỉ.
>   Test cũ đã bị chấm → không còn là holdout; Test mới chỉ chấm một lần cho mỗi split manifest.
> - **E1/E3/E5/E6** [IMPLEMENTED]: bỏ ép alias cho S2 (S2 = `naming_style=own_words`, prompt `cv_verbalize_v2`); P2 chỉ
>   lệch đúng 1 cấp; postcheck không dùng extractor của M0; nhãn kỳ vọng tính theo labeling guide, không phải qrels;
>   văn bản template chỉ smoke; CV LLM chỉ chính thức khi người xác nhận (E7 `validation-kit`) [REQUIRES HUMAN INPUT].
> - **F** [IMPLEMENTED]: thay thế toàn bộ mục 7 bên dưới — xem `docs/verihire-docs/03-research/cv-inconsistency.md`.
>   Bỏ `TITLE_JUMP`, `CERT_DATE_INVALID`; GT = vị từ định nghĩa trên văn bản render, tách khỏi injector và detector.
> - **H4**: "nhãn thiết kế" → `expected_label` (`expected_vs_human`).
> - **D** [IMPLEMENTED]: thiếu `consent_log.csv` hoặc dòng consent thiếu trường → không xử lý.
> - Các mục 12 (nhật ký) và số liệu 957 JD / 30–50 / 318 hồ sơ trong tài liệu này là **lịch sử**; số hiện hành ở `DATA_CARD.md`.
>
> **Căn cứ:** Đề cương (mục 3, 4, Tiêu chí nghiệm thu trụ cột 1), `problem-statement.md` (Định hướng 3, 4),
> ý kiến GVHD: _"cứ tạo một ít CV mẫu cũng được"_ → cho phép CV bán tổng hợp có kiểm soát.

---

## Mục lục

0. [Bức tranh tổng thể](#0-bức-tranh-tổng-thể)
1. [Nguyên tắc bắt buộc](#1-nguyên-tắc-bắt-buộc)
2. [Bước A — Chuẩn hóa và cấu trúc hóa JD](#2-bước-a--chuẩn-hóa-và-cấu-trúc-hóa-jd)
3. [Bước B — Chọn JD truy vấn và chia Dev/Test](#3-bước-b--chọn-jd-truy-vấn-và-chia-devtest)
4. [Bước C — Viết guideline gán nhãn (trước khi sinh CV)](#4-bước-c--viết-guideline-gán-nhãn-trước-khi-sinh-cv)
5. [Bước D — Xử lý CV thật](#5-bước-d--xử-lý-cv-thật)
6. [Bước E — Sinh CV giả lập có kiểm soát](#6-bước-e--sinh-cv-giả-lập-có-kiểm-soát)
7. [Bước F — Bộ CV kiểm thử bất nhất](#7-bước-f--bộ-cv-kiểm-thử-bất-nhất)
8. [Bước G — Biểu diễn đầu vào cho từng mô hình](#8-bước-g--biểu-diễn-đầu-vào-cho-từng-mô-hình)
9. [Bước H — Pooling, gán nhãn, kiểm định đồng thuận](#9-bước-h--pooling-gán-nhãn-kiểm-định-đồng-thuận)
10. [Bước I — Kiểm soát chất lượng, đóng băng phiên bản](#10-bước-i--kiểm-soát-chất-lượng-đóng-băng-phiên-bản)
11. [Lịch thực hiện, rủi ro, câu hỏi hội đồng](#11-lịch-thực-hiện-rủi-ro-câu-hỏi-hội-đồng)
12. [Nhật ký thực hiện](#12-nhật-ký-thực-hiện)

---

## 0. Bức tranh tổng thể

```
                    ┌──────────────────────────── ĐÃ CÓ ────────────────────────────┐
 VietnamWorks ─┐    │ jd-crawler: cào → làm sạch → lọc ngoài ngành → gom trùng       │
 CareerViet ───┼──► │ data/processed/jd_clean.jsonl  (957 JD, 23/12/2026)            │
 CareerLink ───┘    └──────────────────────────────┬────────────────────────────────┘
                                                   ▼
 A. Chuẩn hóa & cấu trúc hóa JD  (chuẩn hóa văn bản → tách mục → bỏ boilerplate →
                                  trích xuất có cấu trúc → chuẩn hóa kỹ năng → đo chất lượng)
                                                   ▼
 B. Chọn ~80 JD truy vấn (phân tầng) → chia Dev 30 / Test 50 THEO CÔNG TY
                                                   ▼
 C. Guideline gán nhãn 0/1/2  ◄── viết TRƯỚC để thiết kế CV bám theo tiêu chí
                                                   ▼
 D. CV thật (≤20) ─ đồng ý → ẩn danh → parse qua doc-sandbox → cùng schema ─┐
 E. CV giả lập (~380) ─ ma trận phủ → hồ sơ JSON → kiểm luật → diễn đạt LLM ─┼─► Kho CV ~400
                         → hậu kiểm rò rỉ/độ thật → xuất PDF/DOCX            ─┘
 F. Bộ CV bất nhất riêng (~300, chèn lỗi có kiểm soát) ──► đánh giá mô-đun bất nhất
                                                   ▼
 G. Biểu diễn đầu vào theo mô hình (M0/M1/M2/M3)
                                                   ▼
 H. Chạy M0–M3 → pooling top-k → gán nhãn mù → người thứ 2 (20%) → weighted kappa → hội ý
                                                   ▼
 I. QC, chống rò rỉ, data card, đóng băng benchmark v1.0 (hash)
```

### Con số mục tiêu

| Thành phần                      | Số lượng                     | Ghi chú                                                     |
| ------------------------------- | ---------------------------- | ----------------------------------------------------------- |
| Kho JD đã làm sạch              | 957                          | Có sẵn. Dùng làm corpus IDF, danh mục kỹ năng, dữ liệu demo |
| JD truy vấn                     | 80 (Dev 30 / Test 50)        | Ưu tiên Network/System/Security, chia theo công ty          |
| CV thật (ẩn danh)               | ≤ 20                         | Báo cáo kết quả riêng trên tập con này                      |
| CV giả lập cho matching         | ~380                         | ~320 CV có đích + ~60 CV gây nhiễu                          |
| Cặp JD–CV gán nhãn              | ~2.400–2.800                 | Pooling, không gán toàn ma trận 80 × 400                    |
| Cặp gán nhãn chéo (người thứ 2) | ~20% (~500)                  | Tính weighted Cohen's kappa                                 |
| Bộ CV bất nhất                  | ~300 (150 sạch + 150 có lỗi) | Tách khỏi bộ matching                                       |
| Tập chuẩn trích xuất (gold)     | 50 JD + 20 CV                | Đo chất lượng bước trích xuất                               |

**Số CV không làm matching tốt hơn** (không huấn luyện mô hình). Số CV chỉ quyết định **bài đánh giá có phân biệt
được các phương pháp hay không**. Điều kiện cần là mỗi truy vấn có đủ CV nhãn 2, nhãn 1 và **CV gây nhiễu khó**.

### Cấu trúc thư mục đề xuất

```
verihire/tools/
├── jd-crawler/                       # ĐÃ CÓ — thu thập & làm sạch JD
│   └── data/processed/jd_clean.jsonl
├── dataset-builder/                  # ĐÃ HIỆN THỰC — các bước A → I (python -m dataset_builder <lệnh>)
│   ├── src/dataset_builder/
│   │   ├── normalize.py              # A1: chuẩn hóa văn bản tiếng Việt, fold, nhận diện ngôn ngữ
│   │   ├── sections.py               # A2–A3: tách mục (3 tầng), bỏ boilerplate theo công ty
│   │   ├── skills.py                 # A5: danh mục & bộ so khớp kỹ năng có dẫn chứng
│   │   ├── extract.py                # A4: trích xuất có cấu trúc bằng luật (JD + CV)
│   │   ├── anonymize.py              # A7: company_id, quét PII
│   │   ├── jd_pipeline.py            # A0–A7 chạy trọn + A6 (lấy mẫu gold, chấm điểm)
│   │   ├── select_queries.py         # B
│   │   ├── cv_real.py                # D
│   │   ├── cv_synth/                 # E: catalog, rules (E4 + F), sampler, verbalize, postcheck
│   │   ├── inconsistency.py          # F
│   │   ├── baselines.py              # G: đầu vào chung, M0, M1 (TF-IDF âm tiết / pyvi, ± alias)
│   │   ├── labeling.py               # H: pooling, kappa, hội ý, chỉ số xếp hạng, qrels TREC
│   │   ├── labeling_html.py          # H2: trang gán nhãn mù
│   │   ├── qc.py                     # I
│   │   └── cli.py
│   ├── resources/
│   │   ├── skill_taxonomy.yaml       # danh mục kỹ năng + alias song ngữ
│   │   ├── seniority_rules.yaml      # bảng cấp bậc ↔ số năm
│   │   ├── tech_release_years.yaml   # năm ra đời công nghệ (cho F)
│   │   └── prompts/                  # prompt có phiên bản
│   ├── gold/                         # tập chuẩn gán tay (A6, D4)
│   ├── tests/                        # 36 test
│   ├── README.md, DATA_CARD.md
│   └── data/                         # gitignored: interim/, reports/, benchmark/, runs/, labeling/, private/
└── data-preprocessing-pipeline.md    # tài liệu này
```

`data/private/` chứa CV thật gốc. Thư mục này **không bao giờ commit**, nên mã hóa hoặc để ngoài repo.

---

## 1. Nguyên tắc bắt buộc

1. **Mọi bước chạy lại được từ dữ liệu đầu vào.** Script có tham số, có `seed` cố định, ghi log. Không sửa file
   trung gian bằng tay. Nếu phải sửa tay (quyết định duyệt, nhãn), sửa ở file quyết định riêng như
   `review_decisions_claude.csv` của jd-crawler.
2. **Quyết định nào cũng có lý do lưu kèm.** Bản ghi nào bị loại, đổi hoặc gắn nhãn đều có cột `reason`/`evidence`.
   Phần phương pháp ở Chương 3 trích từ các cột này.
3. **Tách ba vai trò để tránh thiên vị vòng tròn:**
   - Mô hình **sinh CV** khác họ với mô hình **rerank** (M3). Ví dụ sinh bằng Gemini thì rerank bằng OpenAI hoặc
     ngược lại. Ghi lựa chọn cụ thể vào `decision-log.md`.
   - **Nhãn do người gán.** LLM chỉ được dùng để gợi ý trích xuất, không dùng làm ground truth.
   - Người gán nhãn **không biết** CV do phương pháp nào xếp hạng và không biết "nhãn thiết kế" của CV giả lập.
4. **Không để lộ đáp án qua câu chữ.** CV giả lập không được chép câu từ JD đích (kiểm ở E5). Nếu chép, TF-IDF
   thắng một cách giả tạo.
5. **Dữ liệu cá nhân:** CV thật chỉ dùng khi có đồng ý của chủ CV, ẩn danh trước khi đưa vào pipeline, phù hợp
   tinh thần Nghị định 13/2023/NĐ-CP về bảo vệ dữ liệu cá nhân. JD chỉ dùng cho nghiên cứu phi thương mại, không
   công bố lại dữ liệu thô (xem `jd-crawler/README.md`).
6. **Phân biệt "có kết quả" và "đã kiểm chứng"** theo `ai/knowledge-maintenance.md`. Chỉ ghi `Verified` khi có lệnh
   chạy và mục `EV-XXX`.

> **[GAP] cần chốt với GVHD:** `open-questions.md` (OQ1.1) ghi "ẩn danh toàn bộ tên công ty". Pipeline cần tên
> công ty **ở dạng nội bộ** để gom trùng và chia Dev/Test theo công ty. Đề xuất: giữ `company_id` (hash) trong
> mọi file benchmark, chỉ giữ tên thật trong `data/private/company_map.csv`. Ghi quyết định vào `decision-log.md`.

---

## 2. Bước A — Chuẩn hóa và cấu trúc hóa JD

**Đầu vào:** `jd-crawler/data/processed/jd_clean.jsonl` (957 bản ghi, schema trong `jd-crawler/README.md`).
**Đầu ra:** `data/interim/jd_structured.jsonl`, `resources/skill_taxonomy.yaml`, báo cáo chất lượng trích xuất.

### A0. Đóng băng đầu vào

- [ ] Copy `jd_clean.jsonl` thành `data/interim/jd_v1_input.jsonl` và ghi SHA-256 vào nhật ký.
- [ ] Ghi số lượng theo nguồn, ngôn ngữ, nhánh (`clean_report.json`). Đây là dòng đầu của data card.
- [ ] Từ đây về sau **không chạy lại crawler vào cùng file**. Nếu cào thêm thì tạo v2 và chạy lại toàn bộ.

### A1. Chuẩn hóa văn bản

Áp dụng cho JD **và** CV, dùng chung một hàm `normalize_text()`.

| #   | Thao tác                               | Ví dụ                                                  | Ghi chú                                                                          |
| --- | -------------------------------------- | ------------------------------------------------------ | -------------------------------------------------------------------------------- |
| 1   | Unicode NFC                            | `ê` tổ hợp → `ê` dựng sẵn                              | Đã làm ở crawler. Vẫn chạy lại cho CV                                            |
| 2   | Thống nhất vị trí dấu thanh (kiểu mới) | `hoà→hòa`, `thuỷ→thủy`, `khoẻ→khỏe`, `quý` giữ nguyên  | Bảng ánh xạ cho các vần `oa, oe, uy` + dấu. Chọn một chuẩn rồi ghi vào data card |
| 3   | Chuẩn hóa ký tự đặc biệt               | `•, ●, ▪, –, —, \xa0, \u200b` → `-` / khoảng trắng     | Giữ xuống dòng: cần cho tách mục                                                 |
| 4   | Gộp khoảng trắng, dòng trống liên tiếp |                                                        |                                                                                  |
| 5   | Chuẩn hóa ký hiệu kỹ thuật             | `C ++→C++`, `C #→C#`, `. NET→.NET`, `Node. js→Node.js` | Làm **trước** khi tokenize, vì tokenizer hay xé `C++`                            |
| 6   | Chuẩn hóa số và đơn vị                 | `03 năm→3 năm`, `3+ years`, `≥ 2 năm`, `từ 2-3 năm`    | Chưa đổi thành số ở đây, chỉ chuẩn hóa dạng viết. Số hóa ở A4                    |
| 7   | Giữ nguyên hoa/thường                  |                                                        | Chỉ hạ chữ thường ở biểu diễn M0/M1 (bước G)                                     |
| 8   | Token ẩn danh còn sót                  | `[EMAIL]`, `[PHONE]`, `[ZALO]`                         | Loại khỏi văn bản đưa vào mô hình ở bước G                                       |

**Kiểm thử:** viết unit test cho từng dòng của bảng, có ví dụ tiếng Việt và tiếng Anh.

### A2. Tách mục JD

Mục tiêu là chỉ đưa **trách nhiệm + yêu cầu** vào matching. Khi làm sạch đã thấy có công ty mà 80–90% văn bản JD là
giới thiệu công ty và phúc lợi dùng chung. Nếu giữ nguyên, embedding sẽ đo "độ giống công ty".

**Các mục chuẩn:** `company_intro`, `responsibilities`, `requirements`, `nice_to_have`, `benefits`,
`application_info`, `other`.

Thực hiện theo 3 tầng, dừng ở tầng đầu tiên cho kết quả tin cậy:

1. **Tầng cấu trúc nguồn.**
   - VietnamWorks đã tách sẵn `description` / `requirements` / `benefits`.
   - CareerViet và CareerLink có `split_sections()` (theo tiêu đề) từ crawler.
   - Ghi `section_source = "source"`.
2. **Tầng luật theo tiêu đề mục.** Dò dòng tiêu đề bằng từ điển song ngữ. Mỗi mục bắt đầu ở một tiêu đề và kéo
   tới tiêu đề kế tiếp.

   | Mục              | Mẫu tiêu đề (không phân biệt hoa thường, có/không dấu `:`)                                                                 |
   | ---------------- | -------------------------------------------------------------------------------------------------------------------------- |
   | responsibilities | mô tả công việc, nhiệm vụ, trách nhiệm, công việc chính, job description, responsibilities, what you will do, your role    |
   | requirements     | yêu cầu, yêu cầu ứng viên, yêu cầu công việc, tiêu chuẩn, requirements, qualifications, what we are looking for, must have |
   | nice_to_have     | ưu tiên, điểm cộng, là một lợi thế, nice to have, preferred, bonus, plus                                                   |
   | benefits         | quyền lợi, phúc lợi, chế độ, đãi ngộ, thu nhập, benefits, what we offer, perks                                             |
   | company_intro    | về chúng tôi, giới thiệu công ty, về công ty, about us, who we are, company overview                                       |
   | application_info | cách thức ứng tuyển, hồ sơ gồm, liên hệ, how to apply                                                                      |

   Ghi `section_source = "rule"`.

3. **Tầng LLM dự phòng.** Chỉ dùng cho JD mà tầng 1–2 không tách được (chỉ có một khối văn bản). LLM trả về
   **chỉ số dòng bắt đầu/kết thúc** của từng mục, không viết lại nội dung, để không làm thay đổi văn bản. Ghi
   `section_source = "llm"`.

**Đầu ra mỗi JD:** `sections: {name: text}` kèm `section_source`. Thống kê tỉ lệ từng tầng cho data card.

### A3. Bỏ boilerplate theo dữ liệu (data-driven)

Bổ sung cho A2, bắt những đoạn giới thiệu công ty không có tiêu đề:

1. Nhóm JD theo `company_id`.
2. Tách mỗi JD thành các dòng/câu đã chuẩn hóa (A1, chữ thường, bỏ dấu câu).
3. Dòng xuất hiện trong **≥ 3 JD của cùng công ty** **và** không chứa thuật ngữ kỹ năng trong danh mục (A5) thì
   gắn `boilerplate = true`.
4. Với công ty chỉ có 1–2 JD: chỉ dựa vào A2.
5. Kiểm tra tay 20 công ty có nhiều JD nhất (MB Bank, VPBank, Techcombank…) xem có bỏ nhầm yêu cầu kỹ thuật không.

Lưu cả bản gốc lẫn bản đã bỏ boilerplate. Ở bước G, mô hình nào dùng bản nào phải ghi rõ trong
`experiment-protocol.md`.

### A4. Trích xuất có cấu trúc

Dùng **chung một schema** cho JD và CV, để bước matching và phần giải thích ("đáp ứng / thiếu / chưa đủ thông tin")
so khớp được từng trường.

**Schema JD (`jd_structured`):**

```json
{
  "jd_id": "vietnamworks:2145119",
  "company_id": "c_7f3a91",
  "title_raw": "...",
  "title_norm": "Data Analyst",
  "role_family": "data_ai",
  "seniority": "middle",
  "years_min": 2,
  "years_max": 5,
  "must_skills": [
    {
      "skill": "power_bi",
      "raw": "Power BI",
      "evidence": "Strong hands-on proficiency in Power BI"
    }
  ],
  "nice_skills": [{ "skill": "python", "raw": "Python", "evidence": "..." }],
  "education": {
    "level": "bachelor",
    "fields": ["computer_science", "information_systems"],
    "required": true
  },
  "certifications": [{ "name": "CCNA", "required": false, "evidence": "..." }],
  "languages": [{ "lang": "en", "level": "good", "required": true }],
  "location": ["Hồ Chí Minh"],
  "employment_type": "full_time",
  "language": "en",
  "matching_text": { "responsibilities": "...", "requirements": "...", "nice_to_have": "..." },
  "extraction": { "method": "llm+rules", "model": "<tên-model>", "prompt_version": "jd_extract_v1" }
}
```

**Cách làm:**

1. **Luật trước, LLM sau.**
   - Luật (regex) cho các trường dễ: số năm kinh nghiệm (`(\d+)\s*\+?\s*(năm|years?)`, `tối thiểu`, `trên`, `từ x
đến y`), bằng cấp (`cử nhân|kỹ sư|bachelor|master|thạc sĩ`), ngoại ngữ (`TOEIC \d+`, `IELTS`, `N[1-5]`,
     `tiếng Anh`), chứng chỉ (`CCNA|CCNP|CCIE|CEH|OSCP|CISSP|CompTIA|AWS Certified|PMP|ISTQB|ITIL`).
   - LLM với Structured Output (JSON Schema) cho: phân loại kỹ năng bắt buộc/ưu tiên, cấp bậc, kỹ năng nằm ẩn trong
     câu mô tả.
2. **Mỗi kỹ năng bắt buộc phải có `evidence`** là một đoạn trích **nguyên văn** từ JD. Có kiểm tra tự động:
   `evidence in matching_text`. Mục nào không khớp nguyên văn thì loại và ghi log. Ràng buộc này chống LLM bịa và
   là nền cho phần giải thích có dẫn chứng.
3. **Phân loại bắt buộc/ưu tiên:**
   - Nằm trong mục `nice_to_have` hoặc câu có `ưu tiên / là lợi thế / preferred / nice to have / plus` → `nice`.
   - Còn lại trong `requirements` → `must`.
   - Kỹ năng chỉ xuất hiện ở `responsibilities` → `must` nhưng gắn cờ `implicit = true`.
4. **Cấp bậc:**
   - Ưu tiên tiêu đề (intern/fresher/junior/middle/senior/lead/manager, dùng lại `seniority()` trong
     `jd-crawler/clean.py`).
   - Thiếu thì suy từ `years_min` theo `seniority_rules.yaml`.
   - Thiếu cả hai thì để `unknown`, **không đoán**.
5. **Kiểm tra hậu trích xuất (luật):** `years_min ≤ years_max ≤ 30`; kỹ năng phải có trong danh mục (A5) hoặc vào
   danh sách `unmapped` để duyệt; `role_family` thuộc tập cho phép.
6. **Cache theo hash nội dung + phiên bản prompt.** Chạy lại không tốn tiền API và kết quả không đổi.
7. Ước lượng chi phí: 957 JD × ~1.500 token vào. Chạy thử 20 JD trước để ước lượng chi phí thực.

### A5. Danh mục kỹ năng song ngữ (skill taxonomy)

Đây là phần trả lời trực tiếp **RQ1.2** (từ đồng nghĩa, biến thể kỹ năng).

1. **Thu thập ứng viên kỹ năng:** trường `skills` của VietnamWorks và CareerViet, cộng `raw` từ A4, cộng danh sách
   chứng chỉ. Đếm tần suất.
2. **Gom biến thể:**
   - Chuẩn hóa chuỗi (chữ thường, bỏ dấu câu, bỏ khoảng trắng): `ReactJS`, `React.js`, `react` → `reactjs`.
   - Gom các biến thể đã chuẩn hóa giống nhau hoặc khoảng cách chỉnh sửa ≤ 1 với chuỗi dài ≥ 6 ký tự.
   - **Duyệt tay** danh sách gom. Tránh gom nhầm như `Java`/`JavaScript`, `C`/`C#`, `SQL`/`NoSQL`.
3. **Ánh xạ song ngữ:** `mạng máy tính ↔ computer networking`, `an toàn thông tin ↔ information security`,
   `kiểm thử tự động ↔ test automation`, `điện toán đám mây ↔ cloud computing`, `quản trị hệ thống ↔ system
administration`.
4. **Định dạng `skill_taxonomy.yaml`:**

   ```yaml
   kubernetes:
     label: Kubernetes
     group: devops_cloud # trùng tên nhánh it_subdomain
     aliases: [k8s, kubernetes, 'kubernetes (k8s)']
     parents: [container_orchestration]
     related: [docker, helm, openshift]
   network_administration:
     label: Network Administration
     group: network
     aliases: ['quản trị mạng', 'network admin', 'network administration', 'quản trị hệ thống mạng']
     related: [cisco_ios, routing_switching, firewall, ccna]
   ```

5. **Ưu tiên phủ đầy 3 nhóm GVHD nhấn mạnh:**
   - Network: routing/switching, OSPF/BGP, VLAN, firewall (Fortinet, Palo Alto, Check Point), Cisco/Juniper, SD-WAN,
     load balancer.
   - System: Windows Server, AD, Linux, VMware/Hyper-V, backup, storage SAN/NAS, monitoring (Zabbix, Prometheus).
   - Security: SIEM (Splunk, QRadar, Sentinel), SOC, pentest, OWASP, ISO 27001, IAM, EDR/XDR, incident response.
6. **Quan hệ `parents`/`related`** dùng ở M0 để chấm "khớp gần đúng" (ví dụ JD cần `ccnp` mà CV có `ccna` thì khớp
   một phần) và trong phần giải thích.
7. **Mục tiêu đo được:** ≥ 95% số lần xuất hiện kỹ năng (tính theo tần suất) trong 957 JD ánh xạ được vào danh mục.
   Báo cáo tỉ lệ `unmapped`.

### A6. Đo chất lượng trích xuất (tập gold)

1. Lấy mẫu phân tầng **50 JD**: theo nhánh, ngôn ngữ, nguồn và `section_source`.
2. Gán tay theo đúng schema A4. Nên có một người thứ hai gán lại 15 JD để đo đồng thuận trích xuất.
3. Đo:
   - Kỹ năng bắt buộc: Precision / Recall / F1 (sau chuẩn hóa A5, so theo tập).
   - Phân loại bắt buộc/ưu tiên: accuracy trên các kỹ năng khớp.
   - `years_min`: tỉ lệ đúng tuyệt đối; `seniority`: accuracy.
   - Tách mục: tỉ lệ JD tách đúng `requirements` (đánh giá có/không).
4. Ngưỡng chấp nhận gợi ý: F1 kỹ năng bắt buộc ≥ 0,80; `years_min` ≥ 0,90. Chưa đạt thì sửa prompt hoặc luật rồi đo
   lại **trên cùng tập gold**. Lưu lại cả số liệu các lần đo, không chỉ lần tốt nhất.
5. Kết quả là một bảng trong Chương 3 (mục 3.2.1) và một mục `EV-XXX`.

### A7. Ẩn danh và chuẩn bị phát hành

- `company` → `company_id = "c_" + sha256(normalized_company)[:6]`. Bảng ánh xạ để trong `data/private/`.
- Gỡ URL nguồn khỏi bản benchmark phát hành. Chỉ giữ `source` và `source_id` trong bản nội bộ.
- Kiểm tra lại PII còn sót trong văn bản (email, SĐT, tên người liên hệ dạng "Ms. Lan – HR"). Thêm regex cho mẫu
  `(Mr|Ms|Mrs|Anh|Chị)\.?\s+[A-ZĐ][a-zà-ỹ]+`.

---

## 3. Bước B — Chọn JD truy vấn và chia Dev/Test

### B1. Phân bổ 80 truy vấn

Dựa trên số JD sạch hiện có và ưu tiên của GVHD:

| Nhánh (`it_subdomain`)        | JD hiện có | Truy vấn | Dev / Test  |
| ----------------------------- | ---------: | -------: | ----------- |
| security                      |         75 |       12 | 4 / 8       |
| system_infra                  |         77 |       10 | 4 / 6       |
| network                       |         37 |       10 | 4 / 6       |
| it_support                    |        159 |        6 | 2 / 4       |
| software_dev                  |        131 |       10 | 4 / 6       |
| data_ai                       |        165 |       10 | 4 / 6       |
| ba_pm_product                 |        103 |        8 | 3 / 5       |
| qa_test                       |         51 |        5 | 2 / 3       |
| devops_cloud                  |         37 |        5 | 2 / 3       |
| hardware / telecom / other_it |        122 |        4 | 1 / 3       |
| **Tổng**                      |        957 |   **80** | **30 / 50** |

Network/System/Security chiếm 32/80 = 40% truy vấn, cao hơn tỉ lệ trong kho (~20%). Đây là **lấy mẫu có chủ đích**
và phải ghi rõ trong báo cáo. Khi so sánh mô hình, báo cáo cả kết quả tổng lẫn kết quả theo từng nhánh.

### B2. Tiêu chí chọn trong mỗi nhánh

1. **Chất lượng:** `must_skills` có ≥ 3 kỹ năng; `requirements` ≥ 300 ký tự sau khi bỏ boilerplate; `seniority` khác
   `unknown`.
2. **Đa dạng:** trong mỗi nhánh, phủ ≥ 3 cấp bậc (junior/middle/senior+) và cả hai ngôn ngữ. Mục tiêu toàn bộ:
   tiếng Anh khoảng 25–30%.
3. **Mỗi công ty tối đa 2 truy vấn** để không lệch về MB Bank và các ngân hàng.
4. Lấy mẫu ngẫu nhiên có `seed` trong tập thỏa điều kiện. Ghi danh sách vào `data/benchmark/queries.csv` cùng lý do
   loại các JD bị bỏ qua.

### B3. Chia Dev/Test theo công ty

- Gán **cả công ty** vào Dev hoặc Test. Không để hai JD cùng công ty nằm ở hai tập.
- Chia phân tầng theo nhánh như bảng B1 (thuật toán: xáo trộn công ty theo seed, rồi điền dần vào từng ô nhánh–tập).
- Kiểm tra sau khi chia: không có cặp JD nào giữa Dev và Test có Jaccard nội dung ≥ 0,5 (dùng `shingles()` của
  `jd-crawler/clean.py`).
- **Dev** dùng để chỉnh prompt, ngưỡng, trọng số. **Test** chỉ chạy **một lần** cho số liệu cuối cùng. Ghi ngày chạy
  Test vào nhật ký.

---

## 4. Bước C — Viết guideline gán nhãn (trước khi sinh CV)

Viết vào `docs/verihire-docs/04-data/labeling-guide.md`. Viết **trước** bước E để thiết kế CV bám đúng tiêu chí.

### C1. Thang 3 mức

| Nhãn                     | Định nghĩa                       | Điều kiện kiểm tra (gợi ý, không máy móc)                                                                                                                                                     |
| ------------------------ | -------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **2 – Phù hợp cao**      | Có thể mời phỏng vấn ngay        | Cùng `role_family`; đáp ứng **gần như toàn bộ** kỹ năng bắt buộc (thiếu tối đa 1 kỹ năng phụ); số năm/cấp bậc trong khoảng yêu cầu (lệch ≤ 1 bậc, theo hướng dư thì chấp nhận)                |
| **1 – Phù hợp một phần** | Đáng cân nhắc nếu thiếu ứng viên | Cùng hoặc lân cận `role_family`; đáp ứng khoảng **một nửa trở lên** kỹ năng bắt buộc; **hoặc** đủ kỹ năng nhưng thiếu kinh nghiệm/cấp bậc rõ rệt; **hoặc** thiếu chứng chỉ/ngoại ngữ bắt buộc |
| **0 – Không phù hợp**    | Không mời                        | Khác `role_family`; **hoặc** thiếu phần lớn kỹ năng bắt buộc; **hoặc** lệch ≥ 2 cấp bậc                                                                                                       |

### C2. Quy tắc biên (phải có ví dụ cụ thể trong guideline)

- **Thừa năng lực:** CV Senior cho JD Junior → **1**, trừ khi JD ghi rõ chấp nhận.
- **Kỹ năng tương đương:** JD cần Fortinet, CV có Palo Alto và Check Point sâu → tính đáp ứng một phần. Dựa vào
  `related` trong danh mục kỹ năng, nhưng người gán quyết định cuối.
- **Thông tin thiếu:** CV không ghi rõ kỹ năng nhưng mô tả dự án ngầm thể hiện ("cấu hình OSPF giữa 3 chi nhánh") →
  tính là có. CV hoàn toàn không đề cập → tính là **không có**, không đoán.
- **Ngôn ngữ:** CV tiếng Anh cho JD tiếng Việt và ngược lại → không trừ điểm, trừ khi JD yêu cầu ngoại ngữ.
- **Không dùng** tên, giới tính, tuổi, trường học danh tiếng làm căn cứ.

### C3. Thử guideline

1. Hai người gán thử 40 cặp (từ Dev). Tính kappa và thảo luận các cặp lệch.
2. Sửa guideline (thêm ví dụ biên), đánh phiên bản `labeling_guide_v1.1`.
3. Chỉ khi kappa thử ≥ 0,6 mới gán nhãn hàng loạt ở bước H.

---

## 5. Bước D — Xử lý CV thật

Hiện có **≤ 20 CV thật**, có thể lệch so với 3 nhóm ưu tiên. Vai trò của tập này không phải để tăng số lượng mà để
**neo độ thật**: kiểm tra CV giả lập có giống CV thật không (E5), và báo cáo kết quả mô hình trên dữ liệu thật như một
kiểm chứng phụ.

### D1. Đồng ý và lưu trữ

- [ ] Mỗi CV có xác nhận đồng ý (tin nhắn hoặc email lưu lại) cho mục đích: _"dùng ẩn danh trong nghiên cứu ĐATN,
      không công bố, xóa sau khi bảo vệ"_.
- [ ] Bản gốc để trong `data/private/cv_raw/`, ngoài git. Ghi `consent_log.csv` (mã CV, ngày, hình thức). **Không ghi
      tên** trong file log.

### D2. Trích văn bản qua `services/doc-sandbox`

- Dùng **đúng luồng sandbox của sản phẩm** để parse PDF/DOCX. Việc này đồng thời là ca kiểm thử thật cho trụ cột 3.
- Lưu văn bản trích được và cờ chất lượng (`ocr_used`, `text_chars`, `parse_warnings`).
- CV dạng ảnh/scan: OCR nếu sandbox hỗ trợ. Nếu không thì gõ lại tay và ghi `manual_transcribed = true`.

### D3. Ẩn danh

Thay thế bằng token giữ chỗ, **giữ cấu trúc** để không làm hỏng dòng thời gian:

| Loại                                                 | Thay bằng                                  | Cách phát hiện                                                              |
| ---------------------------------------------------- | ------------------------------------------ | --------------------------------------------------------------------------- |
| Họ tên                                               | `[NAME]`                                   | Dòng đầu CV, mẫu họ tên tiếng Việt (danh sách họ phổ biến), tên trong email |
| Email, SĐT, địa chỉ, link mạng xã hội/GitHub cá nhân | `[EMAIL]`, `[PHONE]`, `[ADDRESS]`, `[URL]` | Regex (dùng lại từ crawler) + từ khóa "Địa chỉ/Address"                     |
| Ngày sinh, tuổi, giới tính, tình trạng hôn nhân, ảnh | xóa hẳn                                    | Từ khóa "Ngày sinh/DOB/Giới tính/Gender"                                    |
| Tên công ty cũ, tên trường                           | **giữ**                                    | Cần cho đánh giá kinh nghiệm/học vấn; không đủ để định danh một mình        |
| Số CMND/CCCD, mã sinh viên                           | `[ID]`                                     | Regex chuỗi 9–12 chữ số                                                     |

**Bắt buộc rà tay 100%** (chỉ ~20 CV) sau khi chạy tự động. Ghi `anonymized_by`, `checked_by`.

### D4. Cấu trúc hóa theo schema chung

- Chạy cùng bộ trích xuất A4 (prompt CV riêng) → schema CV ở mục E2.
- Gán tay 20 CV này làm **gold trích xuất CV** (đo như A6).
- Gắn `origin = "real"`, `role_family`, `seniority` để biết CV thật phủ những nhánh nào. Phần thiếu sẽ bù ở E1.

### D5. Dùng CV thật trong benchmark

- Đưa cả 20 CV vào kho chung. Chúng tham gia pooling như CV giả lập.
- Báo cáo thêm một bảng: chỉ số M0–M3 **chỉ tính trên các cặp có CV thật**. Nếu xếp hạng các phương pháp trên tập
  thật giống trên tập tổng, đó là bằng chứng mạnh rằng kết luận không phải do dữ liệu giả lập tạo ra.

---

## 6. Bước E — Sinh CV giả lập có kiểm soát

Nguyên tắc: **sinh hồ sơ có cấu trúc trước, diễn đạt thành văn bản sau.** Mọi thuộc tính dùng để đánh giá (kỹ năng,
số năm, cấp bậc) được kiểm soát ở tầng cấu trúc. LLM chỉ lo phần diễn đạt.

### E1. Ma trận phủ (coverage matrix)

Với **mỗi JD truy vấn**, thiết kế 4 CV đích:

| Mã thiết kế | Mô tả                                                                          | Nhãn thiết kế |
| ----------- | ------------------------------------------------------------------------------ | ------------- |
| `S1`        | Đáp ứng toàn bộ kỹ năng bắt buộc + 1–2 kỹ năng ưu tiên, đúng cấp bậc           | 2             |
| `S2`        | Đáp ứng toàn bộ kỹ năng bắt buộc **diễn đạt bằng alias/ngầm**, đúng cấp bậc    | 2             |
| `P1`        | Thiếu 30–50% kỹ năng bắt buộc (bỏ các kỹ năng "lõi"), đúng nhánh               | 1             |
| `P2`        | Đủ kỹ năng nhưng **thiếu 1–2 cấp bậc** hoặc thiếu chứng chỉ/ngoại ngữ bắt buộc | 1             |

Sau đó thêm vào kho chung:

| Nhóm                                | Số lượng | Mục đích                                                                                                                           |
| ----------------------------------- | -------: | ---------------------------------------------------------------------------------------------------------------------------------- |
| `N1` – Vai trò lân cận              |      ~40 | Ví dụ Network Engineer ↔ System Admin, SOC Analyst ↔ Pentester, Data Analyst ↔ Data Engineer, BA ↔ PO. Nhiễu khó, nhãn kỳ vọng 0–1 |
| `N2` – Trùng từ khóa, khác bản chất |      ~10 | Ví dụ "Sales kỹ thuật thiết bị mạng" có đủ từ Cisco/firewall. Bẫy cho M0/M1                                                        |
| `N3` – Khác ngành CNTT hẳn          |      ~10 | Nhiễu dễ, kiểm tra sàn                                                                                                             |

Tổng ≈ 80 × 4 + 60 = **380 CV giả lập**, cộng ≤ 20 CV thật ≈ **400**.

**Bù phần CV thật thiếu:** đếm `role_family` của CV thật (D4). Nhánh nào có ít CV thật thì không cần sinh thêm; ma
trận trên đã phủ đều theo truy vấn.

**Phân bố thuộc tính phụ:**

- Ngôn ngữ CV: ~70% tiếng Việt / 30% tiếng Anh, độc lập với ngôn ngữ JD, để có cặp chéo ngôn ngữ.
- Giới tính tên giả 50/50; năm sinh hợp lý theo số năm kinh nghiệm.
- Độ dài: ngắn (1 trang) / trung bình / dài (≥ 3 dự án) theo tỉ lệ 30/50/20.

### E2. Schema hồ sơ CV (tầng cấu trúc)

```json
{
  "cv_id": "syn_000123",
  "origin": "synthetic",
  "design": {
    "target_jd": "careerviet:35C9072B",
    "code": "P1",
    "intended_label": 1,
    "removed_must_skills": ["exchange_server"],
    "seed": 4242
  },
  "persona": { "name": "Trần Minh Khoa", "gender": "male", "birth_year": 1997, "city": "Hà Nội" },
  "headline": "System Administrator",
  "role_family": "system_infra",
  "seniority": "middle",
  "total_years": 3.5,
  "experiences": [
    {
      "title": "IT System Administrator",
      "company": "Công ty CP Công nghệ ABC (giả lập)",
      "start": "2022-07",
      "end": "present",
      "type": "full_time",
      "responsibilities": ["Quản trị 120 máy chủ Windows Server 2019 và AD cho 3 chi nhánh", "..."],
      "skills_used": ["windows_server", "active_directory", "vmware_vsphere"]
    }
  ],
  "education": [
    {
      "degree": "bachelor",
      "major": "Mạng máy tính",
      "school": "Trường ĐH (giả lập)",
      "start": "2015-09",
      "end": "2019-06"
    }
  ],
  "certifications": [{ "name": "MCSA", "issuer": "Microsoft", "date": "2021-03" }],
  "skills": [{ "skill": "windows_server", "years": 3.5, "level": "advanced" }],
  "languages": [{ "lang": "en", "level": "intermediate", "evidence": "TOEIC 650" }],
  "render": { "language": "vi", "template": "t03_two_column", "length": "medium" }
}
```

**Tên công ty và trường trong CV giả lập** lấy từ danh sách tên hư cấu có hậu tố "(giả lập)" trong dữ liệu nội bộ
(bỏ hậu tố khi render). **Không dùng tên doanh nghiệp thật**, để tránh gán năng lực giả cho tổ chức thật.

### E3. Bộ lấy mẫu (sampler)

1. **Bắt đầu từ JD đích** (A4): lấy `must_skills`, `nice_skills`, `seniority`, `years_min/max`, chứng chỉ, ngoại ngữ.
2. **Áp dụng biến đổi theo mã thiết kế** (E1): bỏ kỹ năng (P1), giảm số năm/cấp bậc (P2), thay bằng alias (S2).
3. **Thêm kỹ năng "nền" thực tế** bằng phân bố đồng xuất hiện từ 957 JD. Ví dụ hồ sơ network thường kèm Linux cơ
   bản, Excel, tiếng Anh đọc hiểu. Lấy mẫu theo xác suất có điều kiện `P(skill | role_family, seniority)`.
4. **Sinh dòng thời gian:**
   - Tốt nghiệp ở tuổi 22–23, công việc đầu tiên trong vòng 0–6 tháng sau tốt nghiệp.
   - Số công việc theo cấp bậc: junior 1–2, middle 2–3, senior 3–4.
   - Thời gian mỗi công việc 1–4 năm, công việc hiện tại `end = present`.
   - Phân bổ `skills_used` vào từng công việc, sao cho `years` của mỗi kỹ năng = tổng thời gian các công việc có dùng
     kỹ năng đó.
5. **Seed** cho mỗi CV = hash(`target_jd`, `code`, `global_seed`). Chạy lại ra đúng hồ sơ cũ.

### E4. Kiểm tra luật trên hồ sơ (validator)

Hồ sơ phải qua **toàn bộ** các luật sau trước khi đưa sang LLM. Hồ sơ trượt thì sinh lại với seed+1, tối đa 5 lần,
và ghi log.

| Luật                 | Điều kiện                                                                                                   |
| -------------------- | ----------------------------------------------------------------------------------------------------------- |
| Thời gian tăng dần   | `start < end` cho mọi mục; công việc full-time không chồng nhau quá 1 tháng                                 |
| Tổng kinh nghiệm     | `total_years` = tổng thời gian full-time (sai số ≤ 0,25 năm)                                                |
| Năm kỹ năng          | `skills[].years ≤ total_years`                                                                              |
| Học vấn trước đi làm | `education.end ≤ first_fulltime.start + 1 tháng` (cho phép part-time/thực tập trùng)                        |
| Tuổi hợp lý          | `tuổi_tốt_nghiệp ∈ [21, 26]`                                                                                |
| Cấp bậc ↔ số năm     | Theo `seniority_rules.yaml`: intern 0, fresher 0–1, junior 1–2, middle 2–5, senior 4–8, lead 6+, manager 7+ |
| Chứng chỉ            | Ngày cấp nằm trong khoảng hoạt động nghề nghiệp, không ở tương lai                                          |
| Công nghệ đúng thời  | Năm bắt đầu dùng kỹ năng ≥ năm ra đời công nghệ (`tech_release_years.yaml`)                                 |
| Khớp thiết kế        | Với `P1`: đúng các kỹ năng trong `removed_must_skills` **vắng mặt**. Với `S*`: đủ `must_skills`             |

Validator này **tái sử dụng nguyên vẹn** làm bộ luật của mô-đun phát hiện bất nhất (F). Ta viết luật một lần, vừa
dùng sinh dữ liệu sạch vừa dùng làm phương pháp phát hiện.

### E5. Diễn đạt thành văn bản (LLM)

**Đầu vào:** hồ sơ JSON (E2) + mẫu trình bày + ngôn ngữ. **Không đưa văn bản JD đích vào prompt** để LLM không thể
chép câu chữ.

Khung prompt (lưu ở `resources/prompts/cv_verbalize_v1.md`):

```
Bạn là người viết CV xin việc ngành CNTT tại Việt Nam.
Viết CV bằng {language} cho hồ sơ JSON dưới đây, theo bố cục {template}, độ dài {length}.

Ràng buộc BẮT BUỘC:
1. Chỉ dùng thông tin có trong JSON. Không thêm kỹ năng, chứng chỉ, công ty, số năm.
2. Mỗi kỹ năng trong "skills_used" phải được thể hiện qua mô tả công việc cụ thể (việc làm, quy mô, kết quả),
   không chỉ liệt kê. Ít nhất 1/3 kỹ năng chỉ xuất hiện NGẦM trong mô tả, không có ở mục Kỹ năng.
3. Dùng tên kỹ năng theo dạng trong "surface_forms" đã cho (có thể là alias, viết tắt, tiếng Việt/Anh).
4. Văn phong tự nhiên, có thể có lỗi trình bày nhỏ như người thật; không dùng câu sáo rỗng lặp lại.
5. Không ghi email/SĐT thật; dùng [EMAIL], [PHONE].
Trả về Markdown với các mục: Thông tin, Mục tiêu nghề nghiệp, Kinh nghiệm, Dự án (nếu có), Học vấn,
Chứng chỉ, Kỹ năng, Ngoại ngữ.

HỒ SƠ:
{profile_json}
```

- `surface_forms`: với mỗi kỹ năng, chọn ngẫu nhiên một alias trong danh mục A5. Với mã `S2`, **bắt buộc** chọn alias
  khác tên trong JD đích.
- Xoay vòng ≥ 6 mẫu trình bày (`template`) và ≥ 2 mức `temperature`. Ghi `model`, `prompt_version`, `temperature`
  vào bản ghi.
- Sinh bằng **họ mô hình khác** với mô hình dùng ở M3 (Nguyên tắc 3).

### E6. Hậu kiểm CV giả lập

Mỗi CV phải qua cả 5 kiểm tra. CV trượt thì sinh lại bước E5 (tối đa 3 lần), rồi mới đánh dấu loại.

| #   | Kiểm tra                  | Cách làm                                                            | Ngưỡng                                                                                                |
| --- | ------------------------- | ------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| 1   | **Trung thành với hồ sơ** | Chạy lại trích xuất A4 trên văn bản CV → so với `skills` của hồ sơ  | Recall kỹ năng ≥ 0,9; không có kỹ năng "bịa" thuộc `must_skills` của JD đích (quan trọng nhất với P1) |
| 2   | **Rò rỉ câu chữ từ JD**   | Jaccard 3-gram từ giữa CV và JD đích; tìm đoạn trùng nguyên văn dài | Jaccard < 0,10 và không có đoạn trùng ≥ 8 từ liên tiếp                                                |
| 3   | **Ngôn ngữ đúng**         | `detect_language()` của crawler                                     | Khớp `render.language`                                                                                |
| 4   | **Độ dài, cấu trúc**      | Số ký tự, đủ các mục bắt buộc                                       | Trong khoảng của nhóm độ dài                                                                          |
| 5   | **Không PII thật**        | Regex email/SĐT/URL                                                 | 0 vi phạm                                                                                             |

**Kiểm tra độ thật (một lần cho cả bộ, dùng 20 CV thật):**

- So phân bố độ dài, số kỹ năng, số công việc, tỉ lệ tiếng Anh giữa CV thật và CV giả lập (bảng + biểu đồ).
- **Thử "đoán thật/giả":** trộn 20 CV thật (đã ẩn danh) với 20 CV giả lập cùng nhánh, đưa 2 người đoán. Độ chính xác
  càng gần 50% thì CV giả lập càng khó phân biệt. Báo cáo con số này trung thực, kể cả khi cao.

### E7. Xuất PDF/DOCX

- Render Markdown thành PDF (vài mẫu một cột, hai cột, có bảng) và DOCX cho khoảng 1/3 số CV.
- Mục đích: CV đi qua **đúng luồng tải lên → doc-sandbox → trích xuất** của sản phẩm, đúng như dữ liệu thật.
- So văn bản trích lại từ PDF với văn bản gốc (độ giống ký tự ≥ 0,95). Lệch thì tìm lỗi ở parser.

### E8. Ghi nhận

Mỗi CV giả lập lưu: hồ sơ JSON, văn bản Markdown, PDF/DOCX (nếu có), kết quả 5 kiểm tra, `model`,
`prompt_version`, `seed`. Đếm số lần sinh lại và tỉ lệ loại để đưa vào data card.

---

## 7. Bước F — Bộ CV kiểm thử bất nhất

> [EXCLUDED — kế hoạch gốc, đã thay thế] Thiết kế hiện hành: `docs/verihire-docs/03-research/cv-inconsistency.md`.

Bộ này **tách riêng** khỏi kho matching, để nhãn matching không bị ảnh hưởng bởi lỗi cố ý.

1. Lấy ~150 hồ sơ sạch (sinh mới theo E3–E4, không cần JD đích).
2. Sao chép thành 150 bản rồi **chèn 1–2 lỗi** có kiểm soát vào tầng JSON, sau đó diễn đạt (E5) như bình thường.

| Mã lỗi                  | Mô tả                                                      | Cách chèn                                                   | Mức        |
| ----------------------- | ---------------------------------------------------------- | ----------------------------------------------------------- | ---------- |
| `TL_OVERLAP`            | Hai công việc full-time chồng nhau ≥ 3 tháng               | Kéo `end` của việc trước qua `start` việc sau               | Cao        |
| `TL_EDU_AFTER_JOB`      | Full-time trước khi tốt nghiệp (không phải thực tập)       | Dời `education.end` ra sau `first_fulltime.start` + 6 tháng | Trung bình |
| `YEARS_INFLATED`        | Khai "X năm kinh nghiệm" lớn hơn tổng thời gian thực       | Sửa câu tóm tắt thành `total_years + 2..5`                  | Cao        |
| `SKILL_YEARS_GT_CAREER` | Số năm dùng một kỹ năng > tổng sự nghiệp                   | `skills[k].years = total_years + 1..3`                      | Cao        |
| `TECH_ANACHRONISM`      | Dùng công nghệ trước khi nó ra đời                         | Đặt kỹ năng vào công việc có `start` < năm ra đời           | Trung bình |
| `TITLE_JUMP`            | Nhảy cấp bậc bất thường (Junior → Lead < 12 tháng)         | Sửa `title` công việc kế tiếp                               | Thấp       |
| `CERT_DATE_INVALID`     | Chứng chỉ có ngày cấp ở tương lai hoặc trước khi học ngành | Sửa `certifications.date`                                   | Trung bình |

3. **Nhãn đúng tuyệt đối theo cách sinh:** mỗi CV có danh sách `(mã lỗi, trường, vị trí)`.
4. Thêm **20 ca "trông như lỗi nhưng hợp lệ"** để đo FPR thật: làm 2 việc part-time song song, học thạc sĩ khi đang
   đi làm, freelance chồng với full-time có ghi rõ.
5. Thêm 20 CV thật (đã ẩn danh) vào phần "sạch". Nếu phát hiện lỗi thật trong CV thật thì ghi nhận riêng, không sửa
   CV.
6. **Chỉ số:** Precision / Recall / F1 theo từng mã lỗi và tổng, FPR trên phần sạch. Cảnh báo được tính là đúng nếu
   chỉ đúng mã lỗi và đúng trường.

---

## 8. Bước G — Biểu diễn đầu vào cho từng mô hình

Mỗi mô hình nhận **cùng một nội dung gốc** (`matching_text` của JD, văn bản CV đã chuẩn hóa) nhưng biến đổi theo nhu
cầu riêng. Ghi cấu hình biểu diễn của từng mô hình vào `experiment-protocol.md`.

| Mô hình               | Đầu vào JD                                                           | Đầu vào CV                                         | Tiền xử lý riêng                                                                                                                                                                                                                                         |
| --------------------- | -------------------------------------------------------------------- | -------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **M0 – Rule/Keyword** | `must_skills`, `nice_skills`, `years_min`, `seniority` (A4)          | Kỹ năng, số năm, cấp bậc trích từ CV               | So khớp trên ID kỹ năng chuẩn hóa (A5); `related` cho điểm một phần                                                                                                                                                                                      |
| **M1 – TF-IDF**       | `responsibilities + requirements + nice_to_have` (đã bỏ boilerplate) | Toàn văn CV                                        | Chữ thường; **tách từ tiếng Việt** (pyvi hoặc underthesea, chọn một và ghi lại); giữ token `C++`, `C#`, `.NET`; bỏ stopword song ngữ; mở rộng alias → ID kỹ năng (bật/tắt để làm ablation); IDF học trên **957 JD + kho CV**                             |
| **M2 – Embedding**    | Embed **từng mục** (trách nhiệm, yêu cầu)                            | Embed từng mục (tóm tắt, mỗi kinh nghiệm, kỹ năng) | Không tách từ, không hạ chữ thường. Cắt theo giới hạn token của mô hình (ví dụ dòng e5 khoảng 512 token; bge-m3 dài hơn). Điểm = gộp ma trận tương đồng mục–mục (max theo mục yêu cầu rồi trung bình có trọng số). Thử cả biến thể "toàn văn" để so sánh |
| **M3 – LLM rerank**   | JSON cấu trúc (A4) + `requirements` gốc                              | JSON cấu trúc CV + các đoạn kinh nghiệm liên quan  | Chỉ rerank top-k của M2 (ví dụ k = 20–30). Cố định ngân sách token mỗi cặp. Đầu ra theo schema: điểm 0–100, danh sách kỹ năng **đáp ứng / thiếu / chưa đủ thông tin** kèm trích dẫn. `temperature = 0`                                                   |

**Áp dụng cho mọi mô hình:**

- **Loại thuộc tính nhạy cảm** khỏi đầu vào: tên, giới tính, năm sinh, ảnh, tình trạng hôn nhân, địa chỉ chi tiết.
- **Loại token ẩn danh** `[EMAIL]`, `[PHONE]`, `[NAME]`…
- **Ablation nên có** (mỗi cái là một dòng trong bảng kết quả):
  - có/không bỏ boilerplate (A3),
  - có/không chuẩn hóa alias (A5) ở M1,
  - embed toàn văn vs theo mục ở M2.

  Các ablation này cho thấy **tiền xử lý đóng góp bao nhiêu**, đúng với nhận định "tiền xử lý là phần quan trọng".

---

## 9. Bước H — Pooling, gán nhãn, kiểm định đồng thuận

### H1. Tạo tập ứng viên cần gán nhãn (pooling kiểu TREC)

Với mỗi JD truy vấn:

```
pool(q) = top-20(M0) ∪ top-20(M1) ∪ top-20(M2) ∪ top-20(M3)
        ∪ {CV thiết kế cho q: S1, S2, P1, P2}
        ∪ 5 CV ngẫu nhiên cùng role_family   # ước lượng phần bị bỏ sót
```

- Kích thước pool kỳ vọng 30–45 → tổng ~2.400–2.800 cặp.
- **CV không nằm trong pool được coi là nhãn 0** khi tính chỉ số. Đây là giả định chuẩn của pooling. Phải ghi rõ giả
  định này, và dùng 5 CV ngẫu nhiên để ước lượng tỉ lệ bỏ sót CV phù hợp.
- Chạy pooling trên cấu hình Dev đã chốt. Không thêm mô hình mới sau khi gán nhãn, nếu không pool sẽ thiên vị cho các
  mô hình cũ.

### H2. Giao diện và quy trình gán nhãn

- Mỗi màn hình hiển thị JD (trách nhiệm + yêu cầu) và CV (văn bản, **không** kèm hồ sơ JSON). Chọn 0/1/2, thêm ghi
  chú tùy chọn, và có ô "không chắc".
- **Gán mù:** không hiển thị mô hình nào đề xuất, không hiển thị `intended_label`, không hiển thị `origin`.
- Xáo trộn thứ tự cặp. Gom theo JD để người gán nắm yêu cầu (một JD gán liền 30–45 CV).
- Gán ≤ 150 cặp mỗi phiên để tránh mệt. Ghi thời gian gán mỗi cặp.
- Công cụ: một trang HTML nhỏ lưu kết quả ra CSV, hoặc Label Studio. Kết quả lưu `labels_annotatorA.csv`.

### H3. Người gán thứ hai và đồng thuận

1. Lấy mẫu phân tầng **20%** số cặp (~500): theo nhánh, theo nhãn của người A, theo `origin`.
2. Người B (bạn cùng lớp CNTT hoặc người có kinh nghiệm tuyển dụng IT) gán độc lập, chỉ dựa trên guideline.
3. Tính **weighted Cohen's kappa (quadratic)** cho thang thứ bậc 0/1/2, kèm khoảng tin cậy 95% bằng bootstrap. Báo
   cáo thêm ma trận nhầm lẫn A×B và tỉ lệ đồng ý tuyệt đối.
4. Diễn giải (Landis & Koch): 0,41–0,60 trung bình; 0,61–0,80 tốt; > 0,80 rất tốt. **Mục tiêu ≥ 0,6.**
5. Cặp lệch nhau 2 bậc (0 vs 2): hai người thảo luận, chốt nhãn cuối. Ghi `adjudicated = true` và lý do.
6. Chưa đạt 0,6 thì rà lại các cặp lệch, sửa guideline (C3), và gán lại phần bị ảnh hưởng. **Không** sửa nhãn cho
   khớp số liệu.

### H4. Kiểm tra chéo với nhãn thiết kế

> Hiện hành: so với `expected_label` (nhãn kỳ vọng theo guide, nhãn giả lập) bằng `expected_vs_human`.

- So nhãn người gán với `intended_label` của CV giả lập: ma trận nhầm lẫn và tỉ lệ khớp.
- Tỉ lệ khớp thấp ở mã nào thì CV loại đó sinh chưa đúng ý. Ví dụ P1 bị chấm 2 nhiều có thể do LLM vẫn "lén" thêm
  kỹ năng: xem lại kiểm tra E6-1.
- Con số này đưa vào báo cáo như một chỉ số chất lượng dữ liệu giả lập.

---

## 10. Bước I — Kiểm soát chất lượng, đóng băng phiên bản

### I1. Danh sách kiểm tra trước khi đóng băng

- [ ] Không có JD nào của cùng một công ty nằm ở cả Dev và Test.
- [ ] Không có cặp JD Dev–Test nào có Jaccard ≥ 0,5.
- [ ] Mọi CV giả lập qua đủ 5 kiểm tra E6; tỉ lệ bị loại đã ghi lại.
- [ ] Mỗi truy vấn có ≥ 2 CV nhãn 2 và ≥ 3 CV nhãn 1 (theo nhãn người). Truy vấn không đạt thì đánh dấu và báo
      cáo kết quả có/không có truy vấn đó.
- [ ] Phân bố nhãn tổng thể được báo cáo, ví dụ 2: x%, 1: y%, 0: z%.
- [ ] Không còn PII thật trong toàn bộ bộ phát hành (quét regex + rà mẫu 50 bản ghi).
- [ ] Kappa và khoảng tin cậy đã tính và ghi nhận.
- [ ] Tất cả prompt, model, seed, phiên bản danh mục kỹ năng đều ghi trong manifest.

### I2. Cấu trúc bộ benchmark phát hành

```
data/benchmark/v1.0/
├── manifest.json          # phiên bản, ngày, SHA-256 từng file, model/prompt/seed
├── data_card.md           # nguồn, thời điểm, quy trình, phân bố, giới hạn, điều kiện sử dụng
├── jds.jsonl              # 957 JD đã cấu trúc (company_id, không tên thật, không URL)
├── queries.csv            # 80 JD truy vấn + split (dev/test) + role_family + seniority
├── cvs.jsonl              # ~400 CV (văn bản + cấu trúc + origin + design ẩn ở file riêng)
├── cv_design.jsonl        # nhãn thiết kế — KHÔNG đưa cho người gán, chỉ dùng phân tích H4
├── qrels_dev.tsv          # query_id  cv_id  label
├── qrels_test.tsv
├── agreement.json         # kappa, CI, ma trận nhầm lẫn, số cặp hội ý
└── inconsistency/
    ├── cvs.jsonl
    └── labels.jsonl       # (cv_id, error_code, field, span)
```

`qrels` theo định dạng TREC để dùng trực tiếp với `pytrec_eval` hoặc `ranx` khi tính NDCG@10, P@10, R@10, MRR.

### I3. Data card (nội dung tối thiểu)

1. Mục đích và phạm vi sử dụng (nghiên cứu phi thương mại, không công bố dữ liệu thô).
2. Nguồn JD, thời điểm thu thập (23/12/2026), phương pháp (robots.txt, giới hạn tốc độ, không vượt chống bot), lý do
   không có TopCV.
3. Quy trình lọc và gom trùng (tham chiếu `jd-crawler/README.md`, `clean_report.json`).
4. Thành phần CV: thật vs giả lập, cách sinh, model, kết quả kiểm tra độ thật.
5. Phân bố: nguồn, ngôn ngữ, nhánh, cấp bậc, nhãn.
6. **Giới hạn đã biết:**
   - Một lát cắt thời gian.
   - Lệch về ngân hàng và HN/HCM.
   - Bộ lọc ngoài ngành dựa trên luật.
   - CV chủ yếu là giả lập.
   - Nhãn do sinh viên và một người thứ hai gán.
   - Pooling coi CV ngoài pool là 0.
7. Đạo đức và dữ liệu cá nhân (đồng ý, ẩn danh, xóa CV thật sau bảo vệ).

### I4. Đồng bộ tài liệu (theo `ai/knowledge-maintenance.md`)

| Khi xong                 | Cập nhật                                                                                         |
| ------------------------ | ------------------------------------------------------------------------------------------------ |
| A5, B, E (chốt cách làm) | `00-project/decision-log.md` (DEC mới: chia theo công ty, họ LLM sinh ≠ rerank, ẩn danh công ty) |
| A, B, I                  | `04-data/dataset-spec.md`, `04-data/data-quality.md`                                             |
| C, H                     | `04-data/labeling-guide.md`                                                                      |
| F                        | `03-research/cv-inconsistency.md`                                                                |
| G                        | `03-research/experiment-protocol.md`                                                             |
| A6, E6, H3 có số liệu    | `00-project/evidence-index.md` (EV-XXX), `03-research/experiment-results.md`                     |

---

## 11. Lịch thực hiện, rủi ro, câu hỏi hội đồng

### 11.1. Lịch (khớp Giai đoạn 1 của đề cương: 02/01 – 20/02/2027)

| Tuần | Thời gian     | Việc chính                                                             | Kết quả kiểm tra được                      |
| ---- | ------------- | ---------------------------------------------------------------------- | ------------------------------------------ |
| 1    | 02/01 – 08/01 | A0–A3: chuẩn hóa, tách mục, bỏ boilerplate                             | Tỉ lệ tách mục theo tầng; rà 20 công ty    |
| 2    | 09/01 – 15/01 | A4–A5: trích xuất + danh mục kỹ năng                                   | Tỉ lệ ánh xạ kỹ năng ≥ 95%                 |
| 3    | 16/01 – 22/01 | A6 gold 50 JD + B chọn truy vấn + C guideline nháp                     | F1 trích xuất; `queries.csv`; guideline v1 |
| 4    | 23/01 – 29/01 | D (CV thật) + E1–E4 (sampler, validator)                               | 20 CV ẩn danh; 380 hồ sơ JSON hợp lệ       |
| 5    | 30/01 – 05/02 | E5–E7: diễn đạt, hậu kiểm, xuất PDF; F bộ bất nhất                     | Tỉ lệ qua hậu kiểm; kết quả đoán thật/giả  |
| 6    | 06/02 – 12/02 | C3 thử guideline + baseline M0/M1 + pooling + bắt đầu gán nhãn         | Kappa thử ≥ 0,6                            |
| 7    | 13/02 – 20/02 | Gán nhãn Dev xong, data card, đóng băng **Dev**. Báo cáo tiến độ lần 1 | `qrels_dev.tsv`, data card v0.9            |

Gán nhãn Test (~1.500 cặp) và tính kappa trên Test chuyển sang **đầu Giai đoạn 2**, sau khi M2/M3 chạy ổn định trên
Dev (cần cho pooling).

> Lưu ý Tết Nguyên đán 2027 (khoảng 06/02) rơi vào tuần 6. Nên dời phần gán nhãn sang tuần 7 hoặc làm trước Tết.

### 11.2. Rủi ro và cách giảm

| Rủi ro                                                             | Dấu hiệu                                                                                                                            | Cách giảm                                                                                                                                      |
| ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| LLM bịa kỹ năng khi trích xuất                                     | `evidence` không khớp nguyên văn                                                                                                    | Bắt buộc `evidence` nguyên văn (A4-2); đo trên gold                                                                                            |
| CV giả lập "quá sạch", dễ đoán                                     | Thử đoán thật/giả > 80% đúng                                                                                                        | Thêm lỗi trình bày nhỏ, đa dạng mẫu, so với CV thật; báo cáo trung thực                                                                        |
| CV P1 bị LLM thêm lại kỹ năng đã bỏ                                | H4: P1 bị chấm 2 nhiều                                                                                                              | Kiểm tra E6-1 chặt hơn với `removed_must_skills`                                                                                               |
| Thiên vị LLM tự chấm văn bản của chính nó                          | M3 vượt trội bất thường trên CV giả lập so với CV thật                                                                              | Họ model khác nhau; so kết quả trên tập CV thật (D5)                                                                                           |
| M0 được lợi vì CV giả lập sinh từ cùng danh mục kỹ năng mà M0 dùng | M0 vượt M1/M2 trên CV giả lập nhưng không vượt trên CV thật. Bản template cho M0 NDCG 0,93 so với M1 0,67–0,72 (theo nhãn thiết kế) | S2 bắt buộc dùng alias khác JD; 1/3 kỹ năng chỉ thể hiện ngầm; diễn đạt bằng LLM; báo cáo riêng kết quả trên CV thật; nêu rõ trong mục hạn chế |
| Kappa thấp                                                         | < 0,6 sau lần thử                                                                                                                   | Thêm ví dụ biên; gộp ý kiến; báo cáo thêm kappa nhị phân (2 vs 0–1)                                                                            |
| Thiếu thời gian gán nhãn                                           | Tiến độ < 300 cặp/tuần                                                                                                              | Giảm pool xuống top-15; giảm số truy vấn Test xuống ≥ 40 (không thấp hơn)                                                                      |
| Chi phí API                                                        | Vượt ngân sách                                                                                                                      | Cache theo hash; chạy thử 20 mẫu ước lượng trước; dùng model rẻ cho diễn đạt CV                                                                |

### 11.3. Câu hỏi hội đồng có thể hỏi (chuẩn bị sẵn)

1. _"CV phần lớn là giả, kết quả có tin được không?"_ → Thiết kế có kiểm soát, nhãn do người gán mù, kiểm tra độ thật,
   kết quả trên tập CV thật (D5) cho cùng thứ hạng phương pháp.
2. _"Sao không lấy TopCV như định hướng?"_ → Cloudflare chặn truy cập tự động; không vượt rào vì lý do pháp lý và đạo
   đức; thay bằng 3 nguồn công khai tương đương (ghi trong data card).
3. _"LLM vừa sinh dữ liệu vừa được đánh giá?"_ → Hai họ model khác nhau; nhãn không do LLM; ablation trên CV thật.
4. _"80 truy vấn có đủ ý nghĩa thống kê?"_ → 50 truy vấn Test; kiểm định cặp (paired bootstrap / Wilcoxon) giữa các
   phương pháp; báo cáo khoảng tin cậy, không chỉ trung bình.
5. _"Tiền xử lý đóng góp gì?"_ → Bảng ablation (bỏ boilerplate, chuẩn hóa alias, embed theo mục).
6. _"Có thiên vị giới tính/tuổi không?"_ → Thuộc tính nhạy cảm bị loại khỏi đầu vào mọi mô hình (G); có thể thử hoán
   đổi tên nam/nữ trên cùng CV, chênh lệch điểm ≈ 0.

---

## 12. Nhật ký thực hiện

| Ngày       | Bước                   | Lệnh / script                                                                | Kết quả chính                                                                                                                                                                                                                                                               | Người kiểm tra | EV  |
| ---------- | ---------------------- | ---------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------- | --- |
| 23/12/2026 | Thu thập & làm sạch JD | `jd_crawler vnw / careerviet / careerlink`, `jd_crawler clean --decisions …` | 1.371 tin thô → 957 JD CNTT (VNW 509, CareerViet 385, CareerLink 63); 347 ngoài ngành, 67 trùng                                                                                                                                                                             |                |     |
| 23/12/2026 | A0–A5, A7              | `python -m dataset_builder jd`                                               | SHA-256 đầu vào `65d3e22b…a7b`. 936/957 JD có mục yêu cầu (rule 657 / source 105 / heuristic 195). Đã loại 536 dòng boilerplate ở 18 công ty. Trung vị 9 kỹ năng bắt buộc/JD; 888 JD ≥ 3. Số năm có ở 929 JD, cấp bậc ở 941 JD. Dẫn chứng sai nguyên văn: 0. PII còn sót: 0 |                |     |
| 23/12/2026 | A6 (chuẩn bị)          | `gold-kit`                                                                   | 50 JD phân tầng + phiếu rỗng ở `gold/`. **Chờ gán tay**                                                                                                                                                                                                                     |                |     |
| 23/12/2026 | B                      | `queries`                                                                    | 80 truy vấn (Dev 30 / Test 50) đúng bảng B1; 0 công ty ở cả hai tập; Jaccard Dev–Test lớn nhất 0,025; vi 52 / en 23 / mixed 5                                                                                                                                               |                |     |
| 23/12/2026 | C (nháp)               | —                                                                            | `04-data/labeling-guide.md` v1. **Chưa gán thử**                                                                                                                                                                                                                            |                |     |
| 23/12/2026 | E1–E4                  | `profiles`                                                                   | 380/380 hồ sơ qua kiểm luật ngay lần đầu (S1/S2/P1/P2 mỗi loại 80, N1 40, N2 10, N3 10)                                                                                                                                                                                     |                |     |
| 23/12/2026 | E5–E6 (thử)            | `verbalize --mode template`, `postcheck`                                     | Bản template (chỉ để thử pipeline): 297/380 qua. Lỗi trung thành 1, rò rỉ 1, còn lại 81 là CV quá ngắn (do template). **E5 thật chờ API key**                                                                                                                               |                |     |
| 23/12/2026 | F                      | `inconsistency`                                                              | 318 hồ sơ (150 sạch / 149 lỗi / 19 hợp lệ-dễ nhầm), 22–29 lỗi mỗi mã. Luật tham chiếu trên JSON: P 1,00 / R 0,995 / FPR 0 (giới hạn trên, chưa qua đọc văn bản)                                                                                                             |                |     |
| 23/12/2026 | G (thử)                | `baselines`                                                                  | M0 + 4 biến thể M1 × 80 truy vấn × 380 CV template. Kiểm tra với nhãn thiết kế (không phải kết quả): M0 NDCG@10 0,93; M1 có chuẩn hóa alias 0,67–0,72; M1 không alias 0,27, cho thấy chuẩn hóa alias có tác dụng lớn                                                        |                |     |
| 23/12/2026 | H1–H2 (thử)            | `pool --split dev --out-dir data/dryrun`                                     | 30 truy vấn Dev, 1.095 cặp (trung bình 36,5/truy vấn); trang gán nhãn mù đã kiểm tra không lộ `syn_`/`real_`                                                                                                                                                                |                |     |
| 23/12/2026 | I (một phần)           | `qc`                                                                         | Chia theo công ty: đạt. Jaccard < 0,5: đạt. PII trong CV: đạt. Hậu kiểm: chưa đạt (do template)                                                                                                                                                                             |                |     |
