# dataset-builder: tiền xử lý JD/CV thành benchmark VeriHire

Đây là phần hiện thực của `../data-preprocessing-pipeline.md`, **sau đợt khắc phục kiểm toán 23/12/2026**.
Dữ liệu trước đó nằm trong `data/legacy-2026-12-23/` [EXCLUDED]: không có lineage, Test cũ đã bị chấm, không
được trích dẫn (xem `LINEAGE_UNKNOWN.md` trong thư mục đó).

Việc còn chờ đầu vào bên ngoài [REQUIRES HUMAN INPUT]:

- **Cần API LLM:** diễn đạt CV bằng LLM (E5), M2, M3.
- **Cần người:** gán gold 50 JD (A6), xác nhận độ trung thành CV LLM (E7), gán relevance (H), consent + rà CV thật (D),
  duyệt các nhóm công ty nhiều định danh (`data/private/company_overrides.csv`).

```bash
cd tools/dataset-builder
uv venv --python 3.12 && uv pip install -e ".[dev,docs,viseg]"
python -m dataset_builder --help          # --data-dir <thư mục> để chạy trên thư mục dữ liệu khác
```

## Lineage (bắt buộc)

Mỗi artifact có tệp đi kèm `<file>.manifest.json` (schema `verihire.artifact/1`): SHA-256, bước tạo ra, input
(đường dẫn + hash + bước), tập tổ tiên, cấu hình, phiên bản mã. Mọi lệnh kiểm tra input trước khi chạy và **dừng
với mã lỗi khác 0** khi: input thiếu manifest ("lineage unknown"), hash không khớp (tệp bị sửa tay hoặc bước trước
đã chạy lại → phải chạy lại bước sau), sai bước, hoặc trộn artifact của các lần chạy khác nhau.

## Lệnh theo bước

| Bước      | Lệnh                                                                     | Đầu ra chính                                                                                                                                                  | Trạng thái                                                                                                     |
| --------- | ------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| A0–A5, A7 | `jd`                                                                     | `interim/jd_structured.jsonl`, `reports/step_a_report.json`, `skill_coverage.json`, `skill_candidates_unmapped.csv`, `private/company_map.csv`                | [IMPLEMENTED] 952 JD                                                                                           |
| A6        | `gold-kit` → người gán điền (ghi `annotator`) → `gold-eval <phiếu>`      | `gold/jd_gold_sample.jsonl`, phiếu TEMPLATE                                                                                                                   | [REQUIRES HUMAN INPUT] chưa có F1                                                                              |
| B         | `queries`                                                                | `benchmark/queries.csv`, `split_manifest.json`, `exposure.jsonl`, `reports/query_selection.json`                                                              | [IMPLEMENTED] 80 truy vấn Dev 32 / Test 48 theo `company_group`; từ chối nếu rò rỉ                             |
| C         | —                                                                        | `docs/verihire-docs/04-data/labeling-guide.md`                                                                                                                | [PROVISIONAL] v1, chưa gán thử                                                                                 |
| D         | `real-cvs`                                                               | `private/cv_real_anonymized.jsonl`                                                                                                                            | [IMPLEMENTED] code; thiếu `consent_log.csv` → lỗi; chỉ CV có consent đầy đủ. [REQUIRES HUMAN INPUT] chưa có CV |
| E1–E4     | `profiles`                                                               | `interim/cv_profiles.jsonl`, `cv_design_plan.jsonl`, `reports/cv_profiles_report.json`                                                                        | [IMPLEMENTED] 377/380 (3 thiết kế bất khả thi có ghi lý do); nhãn kỳ vọng theo guide                           |
| E5        | `verbalize --mode llm`                                                   | `interim/cv_texts_llm.jsonl`                                                                                                                                  | [REQUIRES HUMAN INPUT] cần API key. `--mode template` = **chỉ smoke**                                          |
| E6        | `postcheck --texts <file>`                                               | `<file>.postcheck.json`                                                                                                                                       | [IMPLEMENTED] rò rỉ/ngôn ngữ/cấu trúc/PII; **không** dùng extractor M0                                         |
| E7        | `validation-kit --texts <llm>` → người điền                              | `validation_kit.jsonl`, `validation_TEMPLATE.csv`                                                                                                             | [IMPLEMENTED] code; từ chối văn bản template                                                                   |
| F         | `inconsistency`                                                          | `benchmark/inconsistency/{profiles,texts,labels}.jsonl` (labels: `errors` = GT, `injections` = nhật ký chèn, không phải GT), `reports/inconsistency_set.json` | [IMPLEMENTED] 315 hồ sơ, 6 loại lỗi khả kiến                                                                   |
| F-eval    | `evaluate-inconsistency --predictions <p> --detector-name <n>`           | `reports/inconsistency_eval_<n>.json`                                                                                                                         | [IMPLEMENTED] code; chưa có detector                                                                           |
| G         | `baselines --texts <llm> --validations <phiếu>`                          | `runs/M0_*.json`, `M1_*.json` (không tính chỉ số)                                                                                                             | Chính thức cần phiếu người; `--smoke` → `runs_smoke/`                                                          |
| H1        | `pool --split dev` (cùng cờ CV)                                          | `labeling/` (hoặc `labeling_smoke/`)                                                                                                                          | [IMPLEMENTED]                                                                                                  |
| H2        | `sample-b --a <A.csv> --key <A.key.csv>`                                 | trang gán cho người B                                                                                                                                         | [IMPLEMENTED]                                                                                                  |
| H3        | `agreement A.csv B.csv --key-a .. --key-b ..`                            | `reports/agreement.json`, `labeling/adjudication.csv`                                                                                                         | [IMPLEMENTED]; kappa suy biến → `None`                                                                         |
| H4        | `qrels --a .. --key-a .. [--b .. --key-b .. --adjudication ..]`          | `benchmark/qrels_*.txt`, `reports/expected_vs_human.json`                                                                                                     | Chỉ nhãn người; dừng nếu còn cặp chưa hội ý                                                                    |
| I         | `evaluate --split dev` / `--split test --confirm-single-test-evaluation` | `reports/eval_*.json`                                                                                                                                         | Test chạy **một lần** cho mỗi split manifest; từ chối run smoke                                                |
| I         | `qc [--texts <file>]`                                                    | `reports/qc.json`                                                                                                                                             | [IMPLEMENTED]                                                                                                  |

`data/` bị gitignore. `data/private/` chứa tên công ty thật, consent và CV thật, không được chia sẻ ra ngoài.
Ẩn danh **không hoàn hảo**: 3 JD còn token công ty sau khi che; CV thật có cờ nghi tên còn sót (chỉ báo số dòng).

## Chạy diễn đạt CV bằng LLM (E5) và xác nhận (E7)

Dùng API dạng OpenAI-compatible:

```bash
export VERIHIRE_LLM_BASE_URL=...
export VERIHIRE_LLM_API_KEY=...
export VERIHIRE_LLM_MODEL=...      # PHẢI khác họ mô hình dùng cho M3 (rerank)
python -m dataset_builder verbalize --mode llm
python -m dataset_builder postcheck --texts data/interim/cv_texts_llm.jsonl
python -m dataset_builder validation-kit --texts data/interim/cv_texts_llm.jsonl
# người kiểm chứng điền validation_TEMPLATE.csv (validator, faithful, checked_at, issues khi faithful=no)
python -m dataset_builder baselines --texts data/interim/cv_texts_llm.jsonl --validations <phiếu đã điền>
python -m dataset_builder pool --split dev --texts data/interim/cv_texts_llm.jsonl --validations <phiếu đã điền>
```

- Cache theo hash (model + nhiệt độ + phiên bản prompt + hồ sơ).
- Prompt `resources/prompts/cv_verbalize_v2.md`: **không chứa văn bản JD đích**; tên kỹ năng là nhãn chuẩn,
  với S2 người viết tự diễn đạt (`naming_style=own_words`) thay vì ép alias.

## Tài nguyên

| Tệp                                    | Nội dung                                                             |
| -------------------------------------- | -------------------------------------------------------------------- |
| `resources/skill_taxonomy.yaml`        | 234 kỹ năng/chứng chỉ/ngoại ngữ, alias song ngữ, `related`/`parents` |
| `resources/seniority_rules.yaml`       | Cấp bậc ↔ số năm                                                     |
| `resources/tech_release_years.yaml`    | Năm phát hành công nghệ (định nghĩa `TECH_ANACHRONISM`) [UNVERIFIED] |
| `resources/prompts/cv_verbalize_v2.md` | Prompt diễn đạt CV (v1 giữ lại để đối chiếu, không dùng)             |

Quy ước viết alias trong danh mục kỹ năng:

- **Viết thường:** khớp không phân biệt hoa/thường và không phân biệt dấu.
- **Có chữ HOA:** khớp đúng hoa/thường trên văn bản gốc. Dùng cho từ viết tắt dễ trùng tiếng Việt như SAP/sắp,
  BA/ba, SOC/Sóc Trăng.
- **`re:`:** biểu thức chính quy.

`tests/test_pipeline.py` có các ca khớp nhầm đã gặp và đã sửa.

## Kiểm thử

```bash
python -m pytest -q      # 92 test (unit + tích hợp CLI đầu-cuối)
ruff check src tests
```
