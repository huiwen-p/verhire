"""Bộ bất nhất: lỗi quan sát được trong văn bản; nhãn = định nghĩa, tách khỏi chèn lỗi và bộ phát hiện."""

import copy
import random

import pytest

from dataset_builder.cv_synth.rules import release_years
from dataset_builder.cv_synth.sampler import Context, build_design_plan, generate_profiles
from dataset_builder.inconsistency import (
    DEFINITIONS,
    ERROR_CODES,
    NotObservableError,
    build_inconsistency_set,
    check_observable,
    evaluate_detector,
    ground_truth,
    hard_negative,
    inject,
    render_cv,
)


@pytest.fixture
def ctx(tax, mini_jds):
    return Context.build(tax, mini_jds, blocked_companies=set(), global_seed=3)


@pytest.fixture
def base_profiles(ctx, mini_jds):
    plan = build_design_plan([{"jd_id": d["jd_id"], "role_family": d["role_family"]} for d in mini_jds], ctx,
                             n_n1=0, n_n2=0, n_n3=0)
    for sp in plan:
        sp["purpose"] = "inconsistency"
    return generate_profiles(plan, ctx)[0]


def test_removed_types_and_every_type_fully_defined():
    assert "TITLE_JUMP" not in ERROR_CODES and "CERT_DATE_INVALID" not in ERROR_CODES
    for d in DEFINITIONS.values():
        assert all(getattr(d, f) for f in ("what", "injected_by", "appears_in", "ground_truth", "detector_evidence"))


def test_clean_profiles_have_no_ground_truth_errors(tax, base_profiles):
    for p in base_profiles:
        r = render_cv(p, tax)
        assert ground_truth(p, r) == []


def test_every_injected_error_is_observable_in_text(tax, base_profiles):
    rng = random.Random(0)
    seen = set()
    for p in base_profiles:
        for code in ERROR_CODES:
            q = copy.deepcopy(p)
            if code == "CERT_DATE_FUTURE":
                q["certifications"].append({"skill": "cert_ccna", "date": "2023-05"})
            if inject(q, code, rng) is None:
                continue
            r = render_cv(q, tax)
            errs = ground_truth(q, r)
            check_observable(r.text, errs)  # mọi dòng bằng chứng nằm nguyên văn trong văn bản
            assert code in {e["code"] for e in errs}, code
            seen.add(code)
    assert {"TL_OVERLAP", "YEARS_INFLATED", "SKILL_YEARS_GT_CAREER", "CERT_DATE_FUTURE"} <= seen


def test_observability_check_fails_loudly():
    with pytest.raises(NotObservableError):
        check_observable("văn bản", [{"code": "X", "evidence": ["dòng không có"]}])


def test_hard_negatives_have_no_errors_and_show_their_type_in_text(tax, base_profiles):
    rng = random.Random(1)
    for p in base_profiles:
        for kind, marker in (("parallel_part_time", "Bán thời gian|Part-time"), ("freelance_overlap", "Freelance"),
                             ("master_while_working", "vừa học vừa làm|part-time")):
            q = copy.deepcopy(p)
            if hard_negative(q, kind, rng):
                r = render_cv(q, tax)
                assert ground_truth(q, r) == []
                assert any(m in r.text for m in marker.split("|"))


def test_dataset_labels_come_from_definitions_not_injection_log(ctx):
    profiles, texts, labels, rep = build_inconsistency_set(ctx, n_clean=6, n_hard_neg=3, seed=5)
    by_id = {t["cv_id"]: t["text"] for t in texts}
    for lb in labels:
        check_observable(by_id[lb["cv_id"]], lb["errors"])
        assert bool(lb["errors"]) == (lb["variant"] == "injected")
        if lb["variant"].startswith("hard_negative"):
            assert lb["errors"] == [] and lb["injections"] == []
    assert "rule_detector_on_structured_profiles" not in rep  # không báo cáo bộ phát hiện chạy trên cấu trúc


def test_release_table_has_only_specific_technologies():
    rel = release_years()
    for generic in ("ci_cd", "llm_genai", "mlops", "deep_learning", "sd_wan", "siem_soc", "cert_cka",
                    "terraform_iac", "angular"):
        assert generic not in rel


def test_rendered_anachronism_uses_label_not_raw_id(tax, base_profiles):
    q = copy.deepcopy(base_profiles[0])
    q["experiences"][-1]["start"] = "2010-01"
    q["experiences"][-1].setdefault("skills_used", []).append("kubernetes")
    q["skills"].append({"skill": "kubernetes", "years": 0, "level": "basic"})
    r = render_cv(q, tax)
    tech = r.lines[f"experiences[{len(q['experiences']) - 1}].skills_used"]
    assert "Kubernetes" in tech and "kubernetes" not in tech
    assert "TECH_ANACHRONISM" in {e["code"] for e in ground_truth(q, r)}


def test_evaluate_detector_counts_and_support():
    labels = [{"cv_id": "a", "variant": "injected", "errors": [{"code": "TL_OVERLAP"}]},
              {"cv_id": "b", "variant": "clean", "errors": []}]
    rep = evaluate_detector({"a": [{"code": "TL_OVERLAP"}], "b": [{"code": "YEARS_INFLATED"}]}, labels)
    assert rep["per_code"]["TL_OVERLAP"]["tp"] == 1 and rep["fpr_on_clean_cvs"] == 1.0
    assert rep["per_code"]["TL_OVERLAP"]["reportable"] is False  # 1 ca < ngưỡng
    assert rep["per_code"]["CERT_DATE_FUTURE"]["precision"] is None  # không có dữ liệu ≠ 0
    with pytest.raises(ValueError, match="không có trong bộ nhãn"):
        evaluate_detector({"zzz": []}, labels)
