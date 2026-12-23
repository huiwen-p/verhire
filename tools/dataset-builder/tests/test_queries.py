"""Bước B: điều kiện truy vấn, chia theo nhóm công ty, sổ phơi nhiễm, kiểm tra rò rỉ."""

from pathlib import Path

import pytest
from conftest import MUST, make_jd

from dataset_builder.exposure import append_event, evaluations_for, exposed_jd_ids, register_legacy_queries
from dataset_builder.select_queries import (
    SplitLeakageError,
    eligibility,
    query_level,
    split_by_group,
    validate_split,
)


def test_eligibility_reasons(tax):
    kinds = {s: k.kind for s, k in tax.skills.items()}
    ok = make_jd(1, "network", MUST["network"])
    assert eligibility(ok, kinds) == []
    assert "company_agency" in eligibility({**ok, "company_status": "agency"}, kinds)
    assert "company_unknown" in eligibility({**ok, "company_status": "unknown"}, kinds)
    assert "selection_provenance_unavailable" in eligibility(
        {**ok, "selection": {"method": "reviewer_decision", "provenance": "unavailable"}}, kinds)
    assert "years_conflict" in eligibility({**ok, "years_conflict": True}, kinds)
    assert "development_exposed" in eligibility(ok, kinds, frozenset({ok["jd_id"]}))
    assert "no_explicit_seniority_or_years" in eligibility({**ok, "seniority": "unknown"}, kinds)


def test_query_level_records_basis():
    assert query_level({"seniority": "senior"}) == ("senior", "explicit")
    assert query_level({"seniority": "unknown", "seniority_inferred": "junior"}) == ("junior", "years_inferred")
    assert query_level({"seniority": "unknown", "seniority_inferred": None}) == (None, None)


def test_group_split_keeps_groups_together_and_respects_dev_only():
    picked = [{"jd_id": f"j{i}", "company_group": f"g{i // 2}", "role_family": "security"} for i in range(12)]
    out = split_by_group(picked, seed=1, dev_only_groups={"g0", "g3"})
    for i in range(0, 12, 2):
        assert out[f"j{i}"] == out[f"j{i + 1}"]
    assert out["j0"] == out["j6"] == "dev"


def _rows(pairs):
    return [{"jd_id": j, "split": s, "company_id": c, "company_group": g} for j, s, c, g in pairs]


def test_validate_split_rejects_shared_group_and_exposed_test():
    texts = ["Quản trị mạng OSPF BGP cho chi nhánh ngân hàng", "Phân tích log SIEM trung tâm SOC",
             "Lập trình Java Spring cho cổng thanh toán"]
    docs = {j: make_jd(i, "network", MUST["network"], jd_id=j, matching_text={"requirements": texts[i]})
            for i, j in enumerate(["a", "b", "c"])}
    good = _rows([("a", "dev", "c1", "g1"), ("b", "test", "c2", "g2")])
    assert validate_split(good, docs, 0.5)["passed"]
    with pytest.raises(SplitLeakageError, match="company_groups_in_both_splits"):
        validate_split(_rows([("a", "dev", "c1", "g1"), ("b", "test", "c2", "g1")]), docs, 0.5)
    with pytest.raises(SplitLeakageError, match="exposed_jds_in_test"):
        validate_split(good, docs, 0.5, exposed=frozenset({"b"}))


def test_validate_split_rejects_near_duplicate_across_splits():
    text = {"requirements": "- Quản trị hệ thống mạng doanh nghiệp, OSPF BGP VLAN, tường lửa Fortinet " * 5}
    docs = {"a": make_jd(1, "network", [], jd_id="a", matching_text=text),
            "b": make_jd(2, "network", [], jd_id="b", matching_text=text)}
    with pytest.raises(SplitLeakageError, match="pairs_ge_threshold"):
        validate_split(_rows([("a", "dev", "c1", "g1"), ("b", "test", "c2", "g2")]), docs, 0.5)


def test_exposure_registry_roundtrip(tmp_path: Path):
    legacy = tmp_path / "old_queries.csv"
    legacy.write_text("query_id,jd_id,split\nq1,x:1,test\nq2,x:2,dev\n", encoding="utf-8")
    assert register_legacy_queries(tmp_path, legacy, "đã chấm") == 2
    assert register_legacy_queries(tmp_path, legacy, "đã chấm") == 0  # không ghi trùng
    assert exposed_jd_ids(tmp_path) == {"x:1", "x:2"}
    assert evaluations_for(tmp_path, "sha") == []
    append_event(tmp_path, {"kind": "test_evaluated", "split_manifest_sha256": "sha"})
    assert len(evaluations_for(tmp_path, "sha")) == 1
