# Data card: VeriHire JD–CV benchmark (bản nháp v0.2, 23/12/2026 — sau khắc phục kiểm toán)

> Bản nháp theo mục I3 của `../data-preprocessing-pipeline.md`. Số liệu dưới đây sinh bằng mã hiện tại, có
> manifest lineage. Dữ liệu v0.1 (957 JD, chia 30/50, bộ bất nhất 318, điểm sanity) nằm ở
> `data/legacy-2026-12-23/` [EXCLUDED] và **không được trích dẫn**.
> Thẻ trạng thái: [IMPLEMENTED] [EXCLUDED] [PROVISIONAL] [REQUIRES HUMAN INPUT] [UNVERIFIED].

## 1. Mục đích và phạm vi sử dụng

Bộ dữ liệu dùng để đánh giá (**không huấn luyện**) các phương pháp xếp hạng CV theo JD ngành CNTT (M0–M3)
và mô-đun phát hiện bất nhất CV trong đồ án VeriHire.

- Chỉ dùng cho nghiên cứu phi thương mại.
- Không công bố lại văn bản JD thô.
- CV thật được xóa sau khi bảo vệ.

## 2. Nguồn JD và cách thu thập

| Hạng mục             | Giá trị                                                                                                                                                                                |
| -------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Nguồn                | VietnamWorks (507), CareerViet (382), CareerLink (63)                                                                                                                                  |
| Thời điểm thu thập   | 23/12/2026 (một lát cắt thời gian)                                                                                                                                                     |
| Phương pháp          | Tuân thủ robots.txt; ≥ 3 giây/yêu cầu theo từng máy chủ; dừng khi gặp chống bot, **không vượt rào**                                                                                    |
| Nguồn không lấy được | TopCV, ITviec, JobsGO, Glints, Vieclam24h: chặn truy cập tự động                                                                                                                       |
| Làm sạch             | 1.371 tin thô → loại 347 ngoài ngành, 67 trùng → **952 JD**; 5 tin borderline (QA/QC phi CNTT) để duyệt tay, chưa đưa vào                                                              |
| Nguồn gốc quyết định | Mỗi JD có `selection`: 840 theo luật có tài liệu; **112 theo quyết định reviewer cũ không có lý do** → `provenance=unavailable` [UNVERIFIED], không làm truy vấn. Không tái dựng lý do |
| Đóng băng            | `jd_clean.jsonl` SHA-256 `0f1ea5bc4787983f3993b7330e62d73254837ee8440249418478c0594551a543`                                                                                            |

## 3. Tiền xử lý JD (bước A, `extractor_version=rules_v2`)

| Chỉ số                                    | Giá trị                                                                                                                                                                                           |
| ----------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| JD tách được mục yêu cầu                  | 931 / 952                                                                                                                                                                                         |
| Cách tách mục                             | theo tiêu đề 655 · nguồn tách sẵn 105 · heuristic 192                                                                                                                                             |
| Boilerplate đã loại khỏi văn bản matching | 613 dòng ở 19 company_id (yêu cầu 372, trách nhiệm 174, ưu tiên 67)                                                                                                                               |
| Kỹ năng bắt buộc / JD (trung vị)          | 9; 888 JD ≥ 3 kỹ năng; 7 JD không có kỹ năng nào                                                                                                                                                  |
| Có số năm tối thiểu                       | 917 (văn bản 763, trường nguồn 154); 35 = `None` (không sentinel)                                                                                                                                 |
| Lệch ≥ 2 năm văn bản vs trường nguồn      | 75 JD (`years_conflict`), không làm truy vấn                                                                                                                                                      |
| Cấp bậc **tường minh**                    | 384 (tiêu đề 331, trường nguồn 53); 568 = `unknown`                                                                                                                                               |
| Cấp bậc suy từ số năm (trường riêng)      | junior 133, middle 280, fresher 32, senior 64, lead 4 — **không** ghi đè `seniority`                                                                                                              |
| Yêu cầu ngoại ngữ bắt buộc                | tiếng Anh 436, tiếng Trung 20, tiếng Nhật 18, tiếng Hàn 7                                                                                                                                         |
| Dẫn chứng không khớp nguyên văn           | 0                                                                                                                                                                                                 |
| PII đã thay                               | URL 12, tên người liên hệ 20, tên công ty 919 lượt                                                                                                                                                |
| Còn token công ty sau khi che             | **3 JD** — ẩn danh không hoàn hảo                                                                                                                                                                 |
| Định danh công ty                         | 501 tên → 480 `company_id` (gộp chắc chắn: 8 tên theo luật) → 449 `company_group`; 21 nhóm chứa nhiều định danh [REQUIRES HUMAN INPUT: duyệt]; agency 12 tên / 60 JD; không xác định 1 tên / 6 JD |

**Chất lượng trích xuất** (gold 50 JD): [REQUIRES HUMAN INPUT] — bộ phiếu sinh bằng `gold-kit`, chưa có người gán,
chưa có số nào.

## 4. Truy vấn và chia tập (bước B)

- **80 truy vấn:** Dev 32 / Test 48, chia theo `company_group` (bảo thủ hơn company_id).
- **Rò rỉ:** 0 company_id và 0 nhóm ở cả hai tập; Jaccard Dev–Test lớn nhất 0,0254. `validate_split` dừng lệnh nếu vi phạm.
- **Đã lộ:** 80 JD truy vấn cũ đăng ký `legacy_exposed` trong `exposure.jsonl`, không được chọn; 11 nhóm bị ép về Dev.
- **Không đủ điều kiện** (một JD có thể nhiều lý do): mục yêu cầu < 300 ký tự 106, provenance unavailable 112,
  đã lộ 80, years_conflict 75, < 3 kỹ năng 64, agency 60, không có cấp/số năm 55, công ty không xác định 6.
- **Phân bổ có chủ đích:** Security 12, Network 10, System 10, Data/AI 10, Software 10, BA/PM 8, IT support 6, DevOps 5, QA 5, khác 4.
- **Ngôn ngữ:** vi 52, en 22, mixed 6.
- **Cấp bậc:** intern 2, fresher 3, junior 17, middle 32, senior 16, lead 6, manager 4. **Cơ sở: tường minh 24 / suy từ
  số năm 56** [PROVISIONAL `DEC-010`] — phải báo cáo kết quả tách theo cơ sở.
- **Test** chưa bị chấm; chỉ chấm được một lần cho mỗi split manifest.

## 5. Kho CV

| Thành phần                              | Trạng thái                                                                                                                                                               |
| --------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| CV thật                                 | [REQUIRES HUMAN INPUT] 0; consent log rỗng. Không có consent đầy đủ → không xử lý                                                                                        |
| Hồ sơ CV giả lập có cấu trúc            | [IMPLEMENTED] 377/380 kế hoạch. S1 80, S2 80, P1 78, P2 79, N1 40, N2 10, N3 10. 3 thiết kế bất khả thi (P1 cần ≥ 4 kỹ năng bắt buộc…) ghi trong `failures`, không bị ép |
| Nhãn kỳ vọng (giả lập, theo guide)      | S1/S2 → 2; P1/P2 → 1; N1 → 0 (36) / 1 (4); N2/N3 → 0. **Không phải qrels**                                                                                               |
| Ngôn ngữ / cấp bậc CV giả lập           | vi 274 / en 103; intern 10, fresher 24, junior 86, middle 136, senior 84, lead 25, manager 12                                                                            |
| Biến thể P2                             | thiếu đúng 1 cấp bậc 61, thiếu chứng chỉ/ngoại ngữ bắt buộc 18                                                                                                           |
| Văn bản CV (LLM)                        | [REQUIRES HUMAN INPUT] chưa sinh (prompt `cv_verbalize_v2`, họ model khác M3)                                                                                            |
| Văn bản template                        | 377 — **chỉ smoke test** [EXCLUDED khỏi đánh giá chính thức]                                                                                                             |
| Postcheck (rò rỉ/ngôn ngữ/cấu trúc/PII) | Chỉ chạy trên template; không dùng extractor M0                                                                                                                          |
| Xác nhận độ trung thành bởi người       | [REQUIRES HUMAN INPUT] 0 phiếu                                                                                                                                           |

Tên công ty và trường trong CV giả lập là tên hư cấu. Họ tên ứng viên ghi là `[NAME]`. Persona chỉ giữ trong JSON.

## 6. Bộ CV bất nhất (bước F)

- **315 hồ sơ:** 150 sạch, 150 chèn 1–2 lỗi, 15 ca hợp lệ-dễ nhầm. Văn bản do renderer tất định `inconsistency_renderer_v1`.
- **Ground truth** = vị từ định nghĩa trên hồ sơ cuối, mọi dòng bằng chứng phải có trong văn bản. Nhật ký chèn
  (`injections`) tách khỏi GT (`errors`).
- **Lỗi GT theo mã:** TL_OVERLAP 39, TL_EDU_AFTER_JOB 40, YEARS_INFLATED 35, SKILL_YEARS_GT_CAREER 38,
  TECH_ANACHRONISM 8 (< 20 → không báo cáo riêng), CERT_DATE_FUTURE 28.
- **Đã loại:** TITLE_JUMP, CERT_DATE_INVALID (xem `03-research/cv-inconsistency.md`).
- **Kết quả detector:** chưa có. Con số cũ P 1,00 / R 0,995 đã rút lại.

## 7. Nhãn relevance

[REQUIRES HUMAN INPUT] Chưa có nhãn người, kappa, số cặp hội ý. qrels chỉ được sinh từ nhãn người.

## 8. Giới hạn đã biết

1. **JD:** một lát cắt thời gian; lệch về ngân hàng và Hà Nội/TP.HCM; thiếu TopCV/ITviec; Network chỉ 37 JD.
2. **Bộ lọc ngoài ngành:** luật + quyết định tay cũ; 446 quyết định cũ không có lý do được đánh dấu
   `provenance=unavailable` (112 giữ, 334 loại).
3. **Trích xuất:** bằng luật và danh mục kỹ năng → bỏ sót kỹ năng ngoài danh mục (`skill_candidates_unmapped.csv`);
   chưa đo độ chính xác.
4. **Định danh công ty:** heuristic; có thể còn thực thể trùng chưa phát hiện hoặc nhóm gộp quá rộng.
5. **CV chủ yếu là giả lập.** Hồ sơ dùng nhãn chuẩn của danh mục kỹ năng; mức thiên lệch có lợi cho M0 chưa đo được
   [UNVERIFIED]. Không còn alias ép bề mặt; S2 tự diễn đạt; văn bản chỉ chính thức khi người xác nhận.
6. **Nhãn:** do sinh viên gán + người thứ hai ~20%; pooling coi CV ngoài pool là nhãn 0.
7. **Năm phát hành công nghệ:** chưa kiểm chứng nguồn [UNVERIFIED].

## 9. Đạo đức và dữ liệu cá nhân

- **JD:** đã quét email/SĐT/tên người liên hệ; tên công ty thay bằng mã trong bản phát hành.
- **CV thật:**
  - Chỉ nhận khi có đồng ý; nhật ký đồng ý không ghi tên.
  - Phải có dòng consent đầy đủ (`consent_log.csv`; thiếu tệp hoặc cột → lỗi).
  - Ẩn danh họ tên, liên hệ, ngày sinh, giới tính, địa chỉ, số giấy tờ. Ẩn danh tự động **không hoàn hảo**: cờ
    nghi tên còn sót chỉ báo số dòng; chỉ CV có `review.checked=true` + `checked_by` mới được dùng.
  - Lưu trong `data/private/` (ngoài git); xóa sau bảo vệ. Tinh thần Nghị định 13/2023/NĐ-CP.
- **Đầu vào mô hình:** mọi mô hình đều không nhận thuộc tính nhạy cảm (tên, giới tính, năm sinh, ảnh, hôn nhân).
