"""Trích xuất: tường minh / suy ra / không biết; giá trị canh; mâu thuẫn số năm; tín hiệu cấp bậc sai."""

from dataset_builder.extract import extract_jd, parse_years, seniority_from_title


def _rec(**over):
    r = {"source": "x", "source_id": "1", "title": "Network Engineer", "description": "- Cấu hình router",
         "requirements": "- 3 năm kinh nghiệm quản trị mạng\n- Cisco, VLAN", "benefits": None,
         "it_subdomain": "network", "language": "vi"}
    r.update(over)
    return r


def test_negative_sentinel_years_becomes_unknown(tax):
    d = extract_jd(_rec(requirements="- Cisco, VLAN", years_of_experience=-1), tax)
    assert d["years_structured"] is None and d["years_min"] is None and d["years_source"] is None


def test_future_plan_years_not_read_as_requirement():
    assert parse_years("Lộ trình thăng tiến lên Senior trong 3 năm tới") == []
    assert parse_years("Become a team lead in the next 2 years") == []


def test_seniority_is_explicit_only_and_inference_is_separate(tax):
    d = extract_jd(_rec(), tax)  # tiêu đề không có cấp bậc, nguồn không ghi cấp bậc
    assert d["seniority"] == "unknown" and d["seniority_source"] is None
    assert d["seniority_inferred"] == "middle" and d["seniority_inferred_method"] == "years_min_table"


def test_years_conflict_flagged_and_blocks_inference(tax):
    d = extract_jd(_rec(years_of_experience=8), tax)  # văn bản 3 năm, trường nguồn 8 năm
    assert d["years_conflict"] is True and d["seniority_inferred"] is None


def test_monitoring_and_management_nouns_are_not_levels():
    assert seniority_from_title("Chuyên viên giám sát hệ thống") is None
    assert seniority_from_title("Nhân viên quản lý dữ liệu") is None
    assert seniority_from_title("Chuyên gia bảo mật") == "senior"
    assert seniority_from_title("Supervisor IT Helpdesk") == "lead"


def test_crawler_selection_provenance_propagates(tax):
    d = extract_jd(_rec(selection={"method": "reviewer_decision", "provenance": "unavailable"}), tax)
    assert d["selection"]["provenance"] == "unavailable"
    assert extract_jd(_rec(), tax)["selection"]["provenance"] == "unavailable"  # không rõ = không có bằng chứng
