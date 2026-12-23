"""CV thật: ẩn danh họ tên (thứ tự, không dấu, tên trước họ, dòng có nhãn), cờ còn sót, sổ đồng ý."""

from pathlib import Path

import pytest

from dataset_builder.cv_real import anonymize_cv, eligible_real_cvs, load_consent, residual_name_flags


def test_sensitive_fields_and_header_name_removed():
    raw = ("NGUYỄN VĂN AN\nBackend Developer\nNgày sinh: 01/01/1999\nGiới tính: Nam\n"
           "Email: an.nguyen@gmail.com | 0987654321 | github.com/annguyen\nĐịa chỉ: 12 Lê Lợi, Hà Nội\n"
           "Kinh nghiệm\n01/2021 - nay: Công ty ABC — Java Developer")
    t, _ = anonymize_cv(raw)
    assert "NGUYỄN" not in t and "1999" not in t and "gmail" not in t
    assert "[EMAIL]" in t and "[PHONE]" in t and "[ADDRESS]" in t
    assert "Backend Developer" in t and "Công ty ABC" in t


def test_name_repeated_in_body_in_original_order_and_without_diacritics():
    t, c = anonymize_cv("Nguyễn Văn An\nDev\nTôi là Nguyễn Văn An. Ký tên: Nguyen Van An")
    assert "Nguy" not in t and c["name"] == 3


def test_given_name_first_and_labelled_name_lines():
    t, _ = anonymize_cv("Minh Tran\nSoftware Engineer\nMinh Tran led a team of 5")
    assert "Minh Tran" not in t
    t, _ = anonymize_cv("Kinh nghiệm\nHọ và tên: Quách Tuấn Kiệt\nLiên hệ Quách Tuấn Kiệt")
    assert "Quách" not in t


def test_residual_flags_report_line_numbers_only():
    t, _ = anonymize_cv("Backend Developer\nLàm việc ở Hà Nội\nCùng anh Lò Văn Pao triển khai")
    flags = residual_name_flags(t)
    assert flags == [3] and all(isinstance(x, int) for x in flags)


def test_consent_requires_file_and_complete_rows(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        load_consent(tmp_path / "missing.csv")
    f = tmp_path / "consent.csv"
    f.write_text("cv_code,consent_date,channel,scope\nA1,2026-12-01,form,benchmark\nA2,,form,benchmark\n",
                 encoding="utf-8")
    ok, bad = load_consent(f)
    assert set(ok) == {"A1"} and bad == [{"line": "3", "reason": "missing:consent_date"}]
    f.write_text("cv_code,consent_date\nA1,2026-12-01\n", encoding="utf-8")
    with pytest.raises(ValueError, match="thiếu cột"):
        load_consent(f)


def test_only_reviewed_real_cvs_are_used_downstream():
    rows = [{"cv_id": "real_1", "review": {"checked": True, "checked_by": "r1"}},
            {"cv_id": "real_2", "review": {"checked": True, "checked_by": ""}},
            {"cv_id": "real_3", "review": {"checked": False, "checked_by": "r1"}}]
    assert [r["cv_id"] for r in eligible_real_cvs(rows)] == ["real_1"]
