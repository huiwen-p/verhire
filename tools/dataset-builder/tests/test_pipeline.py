"""Kiểm thử các thành phần cơ bản (chuẩn hóa, tách mục, khớp kỹ năng, trích xuất, baseline, gán nhãn mù)."""

from pathlib import Path

import pytest

from dataset_builder.anonymize import scrub_text
from dataset_builder.baselines import cv_years, m0_score, syllable_tokens
from dataset_builder.cv_synth.postcheck import leakage
from dataset_builder.cv_synth.rules import career_years
from dataset_builder.extract import extract_jd, parse_years, seniority_from_title
from dataset_builder.labeling import agreement_report, ndcg_at_k, weighted_kappa
from dataset_builder.labeling_html import build_labeling_page, load_labels
from dataset_builder.normalize import detect_language, fold, normalize_text
from dataset_builder.sections import classify_heading, mark_boilerplate, split_jd


# ---------------------------------------------------------------- A1
def test_normalize_text():
    t = normalize_text("• Kỹ năng C ++ , C # và . NET\u00a0\r\n\r\n\r\n● hoà nhập, khoẻ, thuỷ\n03 năm 2+years")
    assert "C++" in t and "C#" in t and ".NET" in t
    assert "hòa" in t and "khỏe" in t and "thủy" in t
    assert t.startswith("- ")
    assert "3 năm" in t and "2+ years" in t
    assert "\n\n\n" not in t
    assert normalize_text(t) == t  # idempotent
    assert "hoàng" in normalize_text("hoàng") and "quý" in normalize_text("quý")


def test_fold_and_language():
    assert fold("Quản trị Mạng Đà Nẵng") == "quan tri mang da nang"
    assert detect_language("Quản trị hệ thống mạng doanh nghiệp, cấu hình tường lửa và định tuyến") == "vi"
    assert detect_language("Configure firewalls and routing for enterprise networks and data centers") == "en"


# ---------------------------------------------------------------- A2/A3
def test_headings():
    assert classify_heading("1.1 Trình độ chuyên môn") == ("requirements", "")
    assert classify_heading("II. QUYỀN LỢI:") == ("benefits", "")
    assert classify_heading("- Kinh nghiệm / Kỹ năng chi tiết:") == ("requirements", "")
    assert classify_heading("Ưu tiên ứng viên có kinh nghiệm Java Spring") == (None, "")
    name, rest = classify_heading("- Đào tạo: Tốt nghiệp ĐH CNTT")
    assert rest  # dòng khóa: nội dung — không phải tiêu đề thuần


def test_split_with_headings_and_inline_keys():
    rec = {"source": "x", "source_id": "1", "title": "Network Engineer",
           "description": "Mô tả công việc\n- Cấu hình router, switch\nYêu cầu\n- Đào tạo: Tốt nghiệp ĐH CNTT\n"
                          "- Có CCNA\n- Ưu tiên có CCNP\nQuyền lợi\n- Lương tháng 13",
           "requirements": None, "benefits": None}
    sj = split_jd(rec)
    assert sj.section_source == "rule"
    assert "Tốt nghiệp" in sj.text("requirements")
    assert "CCNP" in sj.text("nice_to_have")
    assert "Lương" in sj.text("benefits")


def test_heuristic_split_without_headings():
    rec = {"source": "careerviet", "source_id": "2", "title": "IT Support",
           "description": "- Hỗ trợ người dùng xử lý sự cố máy tính\n- Cài đặt phần mềm văn phòng\n"
                          "- Quản lý tài sản CNTT\n- Tốt nghiệp Cao đẳng CNTT trở lên\n"
                          "- Có 1 năm kinh nghiệm IT helpdesk\n- Có khả năng chịu áp lực\n"
                          "Cấp bậc: Nhân viên\nKinh nghiệm: 1 Năm",
           "requirements": None, "benefits": None}
    sj = split_jd(rec)
    assert sj.section_source == "heuristic"
    assert "Tốt nghiệp" in sj.text("requirements")
    assert "Hỗ trợ người dùng" in sj.text("responsibilities")
    assert sj.metadata["kinh nghiem"] == "1 Năm"


def test_boilerplate_marks_repeated_lines_without_skills(tax):
    docs = []
    for i in range(3):
        rec = {"source": "x", "source_id": str(i), "title": "Dev",
               "description": None, "benefits": None,
               "requirements": f"- Ai Yêu Miền Bắc hơn chúng tôi? Hãy ứng tuyển ngay hôm nay nhé\n"
                               f"- Thành thạo Python và Docker {i}"}
        docs.append(("cong ty a", split_jd(rec)))
    mark_boilerplate(docs, tax.has_skill)
    sj = docs[0][1]
    assert "Ai Yêu" not in sj.text("requirements")
    assert "Python" in sj.text("requirements")


# ---------------------------------------------------------------- A4/A5
@pytest.mark.parametrize("text,present,absent", [
    ("Sắp xếp lịch làm việc", [], ["sap"]),
    ("Kinh nghiệm SAP FICO", ["sap"], []),
    ("Tốt nghiệp Khoa học Máy tính", [], ["machine_learning"]),
    ("Có kiến thức học máy cơ bản", ["machine_learning"], []),
    ("Phát triển ứng dụng React Native", ["react_native"], ["react"]),
    ("Thành thạo ReactJS, Node.js", ["react", "nodejs"], []),
    ("Lập trình C/C++ cho vi điều khiển STM32", ["cpp", "c_lang", "microcontroller"], []),
    ("Ba năm kinh nghiệm", [], ["business_analysis"]),
    ("Vị trí BA cho dự án ngân hàng", ["business_analysis"], []),
    ("JavaScript và TypeScript", ["javascript", "typescript"], ["java"]),
    ("NoSQL như MongoDB", ["nosql", "mongodb"], ["sql"]),
    ("Cấu hình OSPF, BGP, VLAN trên Cisco", ["ospf_bgp", "vlan", "cisco"], []),
    ("Giám sát SIEM (QRadar), xử lý sự cố bảo mật", ["siem_soc", "incident_response"], []),
    ("Tỉnh Sóc Trăng", [], ["siem_soc"]),
    ("ESP32-S3", ["microcontroller"], ["aws"]),
])
def test_skill_matching(tax, text, present, absent):
    ids = tax.skill_ids(text)
    for s in present:
        assert s in ids, (text, s, ids)
    for s in absent:
        assert s not in ids, (text, s, ids)


def test_parse_years_and_seniority():
    assert parse_years("Từ 1,5 – 3 năm kinh nghiệm")[0] == {"min": 1.5, "max": 3,
                                                            "evidence": "Từ 1,5 – 3 năm kinh nghiệm"}
    assert parse_years("Công ty thành lập hơn 20 năm kinh nghiệm") == []
    assert parse_years("Từ 2 – 4 năm triển khai hạ tầng", require_cue=False)[0]["min"] == 2
    assert parse_years("Fresh graduates welcome")[0]["min"] == 0
    assert seniority_from_title("Senior Network Engineer") == "senior"
    assert seniority_from_title("Project Manager") is None  # vai trò, không phải cấp quản lý
    assert seniority_from_title("Trưởng phòng CNTT") == "manager"


def test_extract_jd_evidence_is_verbatim(tax):
    rec = {"source": "vietnamworks", "source_id": "9", "title": "Senior DevOps Engineer",
           "description": "- Vận hành Kubernetes và CI/CD", "benefits": "- Lương 13",
           "requirements": "- 3+ years of experience with AWS\n- Có chứng chỉ CKA là lợi thế\n- Tiếng Anh TOEIC 650",
           "years_of_experience": 3, "job_level": "Nhân viên", "it_subdomain": "devops_cloud", "language": "mixed"}
    d = extract_jd(rec, tax)
    hay = "\n".join(d["matching_text"].values())
    assert {"aws", "kubernetes", "ci_cd"} <= {s["skill"] for s in d["must_skills"]}
    assert all(s["evidence"] in hay for s in d["must_skills"] if s["section"] != "title")
    assert d["years_min"] == 3 and d["seniority"] == "senior" and d["seniority_source"] == "title"
    cert = next(c for c in d["certifications"] if c["skill"] == "cert_cka")
    assert cert["required"] is False
    assert d["languages"][0]["level"] == "toeic" and d["languages"][0]["score"] == "650"


def test_scrub_contact_details():
    t, c = scrub_text("Liên hệ Ms. Lan - HR: lan@abc.com, 0912 345 678, www.abc.vn")
    assert "[EMAIL]" in t and "[PHONE]" in t and "[URL]" in t and "[NAME]" in t


def test_career_years_merges_overlaps():
    p = {"experiences": [{"start": "2020-01", "end": "2021-01"}, {"start": "2020-07", "end": "2022-01"}]}
    assert career_years(p) == 2.0


def test_leakage_detects_copied_run():
    jd = "Chịu trách nhiệm thiết kế triển khai và vận hành hệ thống mạng LAN WAN cho toàn bộ chi nhánh ngân hàng"
    cv = "Tôi đã chịu trách nhiệm thiết kế triển khai và vận hành hệ thống mạng LAN WAN cho toàn bộ chi nhánh"
    assert leakage(cv, jd)["common_run_ge"] >= 8


# ---------------------------------------------------------------- G
def test_cv_years_from_dates():
    text = "## Kinh nghiệm làm việc\n### Dev — A (2019-01 – 2021-01)\n### Dev — B (01/2021 - 12/2022)\n"
    assert cv_years(text, as_of="2026-12") == pytest.approx(3.9, abs=0.1)


def test_m0_prefers_matching_cv(tax, mini_jds):
    jd = mini_jds[0]
    good = "## Kinh nghiệm\n- Cấu hình OSPF, BGP, VLAN, firewall Fortinet; routing switching (2020-01 – nay)"
    bad = "## Kinh nghiệm\n- Kế toán tổng hợp (2020-01 – nay)"
    assert m0_score(jd, good, tax)["score"] > m0_score(jd, bad, tax)["score"]


def test_tokens_keep_tech_symbols():
    toks = syllable_tokens("Lập trình C++, C# và .NET, Node.js")
    assert "c++" in toks and "c#" in toks and ".net" in toks


# ---------------------------------------------------------------- H
def test_weighted_kappa_values():
    assert weighted_kappa([0, 1, 2, 2], [0, 1, 2, 2]) == pytest.approx(1.0)
    # suy biến: cả hai người cùng một nhãn cho mọi cặp → không xác định, KHÔNG phải 1.0
    assert weighted_kappa([2, 2, 2], [2, 2, 2]) is None
    assert weighted_kappa([], []) is None
    # bất đồng 0-2 bị phạt nặng hơn 0-1
    k1 = weighted_kappa([0, 0, 1, 2, 2, 1], [1, 0, 1, 2, 2, 1])
    k2 = weighted_kappa([0, 0, 1, 2, 2, 1], [2, 0, 1, 2, 2, 1])
    assert k1 > k2
    rep = agreement_report([(0, 0), (1, 1), (2, 2), (2, 1), (1, 1), (0, 0), (2, 2), (1, 2)], n_boot=200)
    assert rep["ci95"][0] <= rep["weighted_kappa_quadratic"] <= rep["ci95"][1]


def test_ndcg():
    assert ndcg_at_k(["a", "b", "c"], {"a": 2, "b": 1}) == pytest.approx(1.0)
    assert ndcg_at_k(["c", "b", "a"], {"a": 2, "b": 1}) < 1.0


def test_labeling_page_is_blind(tmp_path: Path):
    pairs = [{"query_id": "q1", "cv_id": "syn_0001"}, {"query_id": "q1", "cv_id": "real_007"}]
    out = tmp_path / "lab.html"
    build_labeling_page(pairs, {"q1": {"title": "Network Engineer", "text": "JD"}},
                        {"syn_0001": "CV A", "real_007": "CV B"}, out, batch_id="t")
    html = out.read_text(encoding="utf-8")
    assert "syn_" not in html and "real_" not in html
    key = out.with_suffix(".key.csv")
    blind = [ln.split(",")[1] for ln in key.read_text(encoding="utf-8").splitlines()[1:]]
    csv = tmp_path / "labels.csv"
    csv.write_text("query_id,cv_id,label\n" + "".join(f"q1,{b},2\n" for b in blind), encoding="utf-8")
    got = {r["cv_id"] for r in load_labels(csv, key)}
    assert got == {"syn_0001", "real_007"}
