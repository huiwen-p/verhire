import pytest

from jd_crawler.clean import (
    Decision,
    classify_it,
    clean_title,
    find_duplicates,
    load_decisions,
    run_clean,
    subdomain,
)

LOREM = (
    "Công ty chúng tôi là doanh nghiệp công nghệ hàng đầu với hơn mười năm kinh nghiệm cung cấp "
    "giải pháp chuyển đổi số cho khách hàng trong lĩnh vực tài chính ngân hàng bán lẻ và sản xuất "
    "chúng tôi đang mở rộng đội ngũ và tìm kiếm những ứng viên tài năng gia nhập môi trường năng "
    "động chuyên nghiệp có lộ trình thăng tiến rõ ràng và chế độ đãi ngộ cạnh tranh hấp dẫn "
)


def rec(title, body, sid, source="vietnamworks", skills=None, jf=None):
    return {
        "source": source, "source_id": sid, "title": title, "company": "ACME",
        "description": body, "requirements": "", "skills": skills or [],
        "job_function": jf, "completeness": "full", "crawled_at": "2026-12-23",
    }


def test_classify_obvious_cases():
    it = rec("Senior Backend Developer (Java)", "Java Spring Boot, Docker, Kubernetes, SQL", "1")
    assert classify_it(it).label == "it"
    cs = rec("Nhân viên chăm sóc khách hàng qua tổng đài", "Trực tổng đài, ca xoay", "2")
    assert classify_it(cs).label == "non_it"
    presale = rec("KỸ SƯ GIẢI PHÁP (PRE-SALES)", "network firewall cisco vpn linux", "3")
    assert classify_it(presale).label != "non_it"
    generic = rec("System Operator", "linux docker kubernetes sql python git jenkins grafana", "4")
    assert classify_it(generic).label == "it"


def test_clean_title_and_subdomain():
    assert clean_title("FOX0016 | Trưởng phòng Kiểm thử") == "Trưởng phòng Kiểm thử"
    assert clean_title("134651 - Senior Application Engineer") == "Senior Application Engineer"
    assert clean_title("[Hà Nội] Nhân viên IT Support") == "Nhân viên IT Support"
    assert subdomain("Full-Stack Developer (AI Integration)") == "software_dev"
    assert subdomain("Chuyên viên Pentest (Penetration Tester)") == "security"
    assert subdomain("Data Engineer") == "data_ai"


def test_duplicate_rules_are_conservative():
    body = LOREM * 3
    a = rec("Backend Developer", body + " yêu cầu python django", "a")
    b = rec("Backend Developer", body + " yêu cầu python fastapi", "b", source="careerviet")
    c = rec("Kế toán tổng hợp", body + " yêu cầu chứng chỉ kế toán", "c")  # cùng mẫu, khác vị trí
    # cùng công ty + cùng vị trí + khác nguồn, nội dung viết lại khác hẳn -> vẫn là trùng (luật B)
    d = rec("Data Engineer", "Xây dựng pipeline Spark Airflow", "d")
    e = rec("DATA ENGINEER", "Thiết kế kho dữ liệu, ETL, dbt, BigQuery", "e", source="careerviet")
    # cùng công ty + cùng vị trí nhưng CÙNG nguồn, nội dung khác -> giữ cả hai
    f = rec("QA Engineer", "Kiểm thử hệ thống thanh toán", "f")
    g = rec("QA Engineer", "Kiểm thử ứng dụng di động", "g")
    groups, pairs = find_duplicates([a, b, c, d, e, f, g], threshold=0.8)
    assert sorted(map(sorted, groups)) == [[0, 1], [3, 4]]
    assert pairs[(3, 4)]["rule"] == "same_company+same_title+cross_source"


def test_run_clean_with_manual_decisions():
    tech = " python java sql docker git linux api"
    records = [
        rec("Backend Developer", LOREM + tech, "1"),
        rec("Chuyên viên vận hành nền tảng", "Giám sát và xử lý sự cố nền tảng 24/7, "
            "phối hợp đội phát triển khi triển khai bản mới, viết báo cáo vận hành hằng tuần,"
            " linux sql api", "2"),
        rec("Nhân viên kinh doanh", LOREM, "3"),
    ]
    kept, review, removed, report = run_clean(
        records, min_chars=50,
        decisions={"vietnamworks:2": Decision("keep", "vận hành nền tảng phần mềm", "reviewer_a")})
    assert {r["source_id"] for r in kept} == {"1", "2"}
    assert report["removed"] == {"non_it": 1}
    by_id = {r["source_id"]: r["selection"] for r in kept}
    assert by_id["1"]["method"] == "rule"
    assert by_id["2"] == {"method": "reviewer_decision", "rule_label": by_id["2"]["rule_label"],
                          "decision": "keep", "reason": "vận hành nền tảng phần mềm",
                          "decided_by": "reviewer_a", "provenance": "documented"}


def test_decision_loader_requires_reasons_unless_legacy(tmp_path):
    legacy = tmp_path / "old.csv"
    legacy.write_text("decision,source,source_id\nkeep,vietnamworks,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="reason"):
        load_decisions(legacy)
    d = load_decisions(legacy, legacy=True)["vietnamworks:2"]
    assert d.decision == "keep" and d.provenance == "unavailable" and d.reason is None
    partial = tmp_path / "new.csv"
    partial.write_text("decision,reason,decided_by,source,source_id\n"
                       "drop,,reviewer_a,careerviet,9\n", encoding="utf-8")
    with pytest.raises(ValueError, match=":2"):
        load_decisions(partial)


def test_legacy_decision_is_marked_unavailable_in_output():
    records = [rec("Chuyên viên vận hành nền tảng", "Giám sát nền tảng 24/7, linux sql api " * 3,
                   "2")]
    kept, _, _, report = run_clean(records, min_chars=50,
                                   decisions={"vietnamworks:2": Decision("keep")})
    assert kept[0]["selection"]["provenance"] == "unavailable"
    assert report["kept_by_selection"] == {"reviewer_decision/unavailable": 1}


def test_qa_qc_title_without_tech_is_not_auto_it():
    factory = rec("QA/QC Supervisor (Household Plastic Product)",
                  "Kiểm soát chất lượng dây chuyền ép nhựa", "q1", jf="Information Technology")
    assert classify_it(factory).label == "borderline"
    software = rec("QA Engineer", "Kiểm thử API bằng Postman, viết test case, SQL, Jira", "q2")
    assert classify_it(software).label == "it"


def test_dba_is_infrastructure_not_data():
    assert subdomain("Quản Trị Cơ Sở Dữ Liệu (Database Administrator – DBA)") == "system_infra"
    assert subdomain("Kỹ Sư Dữ Liệu") == "data_ai"
