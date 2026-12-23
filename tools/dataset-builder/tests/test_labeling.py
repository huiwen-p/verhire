"""Gán nhãn: qrels chỉ từ nhãn người, hội ý bắt buộc, mẫu người gán B, nhãn kỳ vọng tách riêng."""

import pytest

from dataset_builder.labeling import agreement_report, compile_qrels, expected_vs_human, second_annotator_sample


def test_agreement_reports_non_overlap_and_undefined_kappa():
    rep = agreement_report([(2, 2), (2, 2)], n_boot=50, n_only_a=3, n_only_b=1)
    assert rep["weighted_kappa_quadratic"] is None and "không xác định" in rep["interpretation"]
    assert rep["pairs_only_in_a"] == 3 and rep["pairs_only_in_b"] == 1


def test_compile_qrels_requires_adjudication_with_reason():
    a = {("q1", "c1"): 0, ("q1", "c2"): 2}
    b = {("q1", "c1"): 2, ("q1", "c2"): 1}
    with pytest.raises(ValueError, match="chưa hội ý"):
        compile_qrels(a, b, [])
    with pytest.raises(ValueError, match="chưa hội ý"):
        compile_qrels(a, b, [{"query_id": "q1", "cv_id": "c1", "final": "1", "reason": ""}])
    out = compile_qrels(a, b, [{"query_id": "q1", "cv_id": "c1", "final": "1", "reason": "thiếu kỹ năng lõi"}])
    assert {(r["cv_id"], r["label"], r["source"]) for r in out} == {("c1", 1, "adjudicated"), ("c2", 2, "annotator_a")}


def test_second_annotator_sample_stratifies_by_group_label_origin():
    labels = [{"query_id": f"q{i % 4}", "cv_id": ("real_" if i % 5 == 0 else "syn_") + str(i), "label": i % 3}
              for i in range(100)]
    groups = {"q0": "network", "q1": "network", "q2": "security", "q3": "data_ai"}
    s = second_annotator_sample(labels, groups, frac=0.2, seed=1)
    assert 15 <= len(s) <= 40
    assert {r["cv_id"].split("_")[0] for r in s} == {"real", "syn"}
    with pytest.raises(ValueError, match="nguồn gốc"):
        second_annotator_sample([{"query_id": "q0", "cv_id": "cvab12", "label": 1}], groups)


def test_expected_vs_human_uses_expected_label_only_for_target_pairs():
    design = {"syn_1": {"target_jd": "j1", "code": "S1", "intended_label": 2, "expected_label": {"label": 2}},
              "syn_2": {"target_jd": "j1", "code": "N1", "intended_label": None, "expected_label": {"label": 0}}}
    rows = [{"cv_id": "syn_1", "jd_id": "j1", "label": 1}, {"cv_id": "syn_2", "jd_id": "j1", "label": 0},
            {"cv_id": "syn_1", "jd_id": "j9", "label": 0}]
    rep = expected_vs_human(rows, design)
    assert rep["n"] == 2 and rep["exact_agreement"] == 0.5
