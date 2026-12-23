"""CV giả lập: độc lập với M0, nhãn kỳ vọng theo hướng dẫn, xác nhận của người."""

import ast
import json
from pathlib import Path

import pytest

from dataset_builder.cv_synth import postcheck as postcheck_mod
from dataset_builder.cv_synth.rules import check_profile
from dataset_builder.cv_synth.sampler import Context, build_design_plan, generate_profiles
from dataset_builder.extract import level_rank
from dataset_builder.relevance import expected_label
from dataset_builder.validation import load_validations, official_cv_ids

SRC = Path(postcheck_mod.__file__).resolve().parents[1]


def _queries(jds):
    return [{"jd_id": d["jd_id"], "role_family": d["role_family"], "seniority": d["seniority"],
             "seniority_basis": "explicit"} for d in jds[:3]]


@pytest.fixture
def generated(tax, mini_jds):
    ctx = Context.build(tax, mini_jds, blocked_companies=set(), global_seed=1)
    plan = build_design_plan(_queries(mini_jds), ctx, n_n1=3, n_n2=1, n_n3=1)
    profiles, rep = generate_profiles(plan, ctx)
    return ctx, plan, profiles, rep


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names |= {f"{node.module}.{a.name}" for a in node.names}
    return names


def test_postcheck_and_validation_do_not_use_m0_or_extractor():
    for mod in ("cv_synth/postcheck.py", "validation.py"):
        imported = _imports(SRC / mod)
        assert not any("extract" in n or "baselines" in n for n in imported), (mod, imported)


def test_surface_forms_are_canonical_labels_not_taxonomy_aliases(generated, tax):
    _, _, profiles, _ = generated
    for p in profiles:
        for sid, form in p["render"]["surface_forms"].items():
            assert form == tax.skills[sid].label


def test_every_accepted_profile_has_expected_label_matching_design(generated):
    _, plan, profiles, rep = generated
    assert len(profiles) + len(rep["failures"]) == len(plan)  # không CV nào biến mất không lý do
    for p in profiles:
        d = p["design"]
        assert not check_profile(p)
        exp = d["expected_label"]["label"]
        assert exp is not None
        if d["intended_label"] is not None:
            assert exp == d["intended_label"], (d["code"], d["expected_label"])
        if d["code"] == "N1":
            assert exp in (0, 1)


def test_p1_misses_at_least_two_but_keeps_half_by_guide_equivalence(generated):
    """Đếm theo hướng dẫn (kỹ năng cha/con tính là có), không theo danh sách đã bỏ."""
    _, _, profiles, _ = generated
    p1 = [x for x in profiles if x["design"]["code"] == "P1"]
    assert p1
    for p in p1:
        covered, total = map(int, next(t for t in p["design"]["expected_label"]["trace"]
                                       if t.startswith("must:"))[5:].split("/"))
        assert total - covered >= 2 and covered / total >= 0.5


def test_p2_level_variant_drops_exactly_one_level(generated):
    ctx, _, profiles, _ = generated
    for p in (x for x in profiles if x["design"].get("p2_variant") == "level"):
        jd = ctx.jds[p["design"]["target_jd"]]
        assert level_rank(jd["seniority"]) - level_rank(p["seniority"]) == 1


def test_generation_is_reproducible(generated):
    ctx, plan, profiles, _ = generated
    again, _ = generate_profiles(plan, ctx)
    assert json.dumps(again, sort_keys=True) == json.dumps(profiles, sort_keys=True)


def test_expected_label_follows_guide_decision_order(tax, mini_jds):
    jd = mini_jds[2]  # security, middle, 2 năm, 4 kỹ năng bắt buộc không có quan hệ cha/con
    base = {"role_family": "security", "seniority": "middle", "total_years": 3, "certifications": [], "languages": [],
            "skills": [{"skill": s["skill"]} for s in jd["must_skills"]]}
    assert expected_label(base, jd, "middle", tax)["label"] == 2
    net = mini_jds[0]  # JD cần routing_switching; CV có VLAN (con) → tính là có (mục 3.2)
    child_only = {**base, "role_family": "network", "skills": [{"skill": "vlan"}, {"skill": "ospf_bgp"},
                                                               {"skill": "firewall"}]}
    assert expected_label(child_only, net, "middle", tax)["label"] == 2
    assert expected_label({**base, "seniority": "junior", "total_years": 1}, jd, "middle", tax)["label"] == 1
    assert expected_label({**base, "seniority": "fresher"}, jd, "middle", tax)["label"] == 0  # thiếu 2 bậc
    two_missing = {**base, "skills": base["skills"][:2]}
    assert expected_label(two_missing, jd, "middle", tax)["label"] == 1
    one_missing = {**base, "skills": base["skills"][:3]}
    assert expected_label(one_missing, jd, "middle", tax)["label"] is None  # lõi hay phụ: cần người
    assert expected_label({**base, "role_family": "non_it_keyword_trap"}, jd, "middle", tax)["label"] == 0
    assert expected_label({**base, "seniority": "lead"}, jd, "middle", tax)["label"] == 1  # thừa ≥ 2 bậc


def test_validation_loader_is_strict(tmp_path: Path):
    f = tmp_path / "v.csv"
    f.write_text("cv_id,validator,faithful,issues,checked_at\nsyn_1,,yes,,2026-12-23\n", encoding="utf-8")
    with pytest.raises(ValueError, match="validator"):
        load_validations(f)
    f.write_text("cv_id,validator,faithful,issues,checked_at\nsyn_1,v1,no,,2026-12-23\n", encoding="utf-8")
    with pytest.raises(ValueError, match="issues"):
        load_validations(f)
    f.write_text("cv_id,validator,faithful,issues,checked_at\nsyn_1,v1,yes,,2026-12-23\nsyn_2,,,,\n",
                 encoding="utf-8")
    assert set(load_validations(f)) == {"syn_1"}  # dòng chưa điền = chưa xác nhận


def test_official_cvs_require_llm_text_postcheck_and_human_yes():
    texts = [{"cv_id": "a", "verbalizer": "llm"}, {"cv_id": "b", "verbalizer": "template"},
             {"cv_id": "c", "verbalizer": "llm"}, {"cv_id": "d", "verbalizer": "llm"}]
    pcs = {k: {"passed": True} for k in "abcd"} | {"d": {"passed": False}}
    vals = {k: {"faithful": "yes"} for k in "abd"}
    assert official_cv_ids(texts, pcs, vals) == ["a"]
