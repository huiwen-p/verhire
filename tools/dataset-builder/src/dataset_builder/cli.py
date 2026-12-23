"""CLI: ``python -m dataset_builder [--data-dir D] <lệnh>`` — mỗi lệnh ứng với một bước trong tài liệu quy trình.

Mọi lệnh đọc artifact qua hợp đồng lineage (``lineage.py``): artifact thiếu manifest, bị sửa sau khi tạo, sai bước
hoặc trộn từ các lần chạy khác nhau đều bị từ chối. Mọi output đều có ``<tệp>.manifest.json``.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .io import append_log, read_csv, read_json, read_jsonl, sha256_file, write_csv, write_json, write_jsonl
from .lineage import SUFFIX, Lineage, LineageError
from .select_queries import SplitLeakageError
from .skills import DEFAULT_TAXONOMY, Taxonomy

DATA = Path("data")  # đặt lại trong main() theo --data-dir
DEFAULT_JD = Path("../jd-crawler/data/processed/jd_clean.jsonl")
QUERY_FIELDS = ["query_id", "jd_id", "split", "alloc_group", "role_family", "seniority", "seniority_basis",
                "language", "company_id", "company_group", "n_must_skills", "years_min", "title"]
LEGACY_QUERIES = Path("legacy-2026-12-23") / "benchmark" / "queries.csv"
TEMPLATE_VERBALIZER = "template"


class UsageError(RuntimeError):
    """Lệnh bị từ chối vì điều kiện tiên quyết (dữ liệu người, xác nhận, cờ bắt buộc) chưa có."""


def P(*parts: str) -> Path:
    return DATA.joinpath(*parts)


JD_STRUCTURED = ("interim", "jd_structured.jsonl")
QUERIES = ("benchmark", "queries.csv")
SPLIT_MANIFEST = ("benchmark", "split_manifest.json")
PROFILES = ("interim", "cv_profiles.jsonl")
INC_DIR = ("benchmark", "inconsistency")


def _tax(args: argparse.Namespace, lin: Lineage | None = None) -> Taxonomy:
    tax = Taxonomy.load(args.taxonomy)
    errs = tax.validate()
    if errs:
        raise UsageError("Danh mục kỹ năng lỗi:\n" + "\n".join(errs))
    if lin is not None:
        lin.consume_source("taxonomy", Path(args.taxonomy))
    return tax


def _docs(lin: Lineage) -> list[dict[str, Any]]:
    p = P(*JD_STRUCTURED)
    lin.consume("jd_structured", p, stage="A")
    return read_jsonl(p)


def _queries(lin: Lineage) -> list[dict[str, Any]]:
    p = P(*QUERIES)
    lin.consume("queries", p, stage="B")
    return read_csv(p)


def _texts(lin: Lineage, path: Path, *, smoke: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    m = lin.consume("cv_texts", path, stage="E5")
    if m["config"].get("verbalizer") == TEMPLATE_VERBALIZER and not smoke:
        raise UsageError(f"{path}: văn bản template chỉ dùng cho smoke test (thêm --smoke; kết quả không chính thức)")
    return read_jsonl(path), m


def _run_files(d: Path) -> list[Path]:
    """Tệp kết quả xếp hạng (không lấy tệp manifest đi kèm)."""
    return sorted(f for f in d.glob("M*.json") if not f.name.endswith(SUFFIX))


def _log(step: str, **details: Any) -> None:
    append_log(P("run_log.jsonl"), step, details)


# ------------------------------------------------------------------------------------------
# A — JD
# ------------------------------------------------------------------------------------------
def cmd_jd(args: argparse.Namespace) -> None:
    from .jd_pipeline import run_step_a

    rep = run_step_a(Path(args.input), DATA, _tax(args))
    print(json.dumps(rep["summary"], ensure_ascii=False, indent=1))
    print("companies:", json.dumps(rep["companies"], ensure_ascii=False))
    print(f"-> {P(*JD_STRUCTURED)} (+ .manifest.json), {P('reports', 'step_a_report.json')}")


def cmd_gold_kit(args: argparse.Namespace) -> None:
    from .jd_pipeline import write_gold_kit

    lin = Lineage(DATA, "A6-kit")
    gold_dir = Path(args.gold_dir) if args.gold_dir else P("gold")
    n = write_gold_kit(_docs(lin), gold_dir, n=args.n, seed=args.seed)
    for f in ("jd_gold_sample.jsonl", "jd_gold_annotations_TEMPLATE.jsonl"):
        lin.record(gold_dir / f, {"n": args.n, "seed": args.seed})
    _log("A6-kit", n=n, seed=args.seed)
    print(f"Đã ghi {n} JD vào {gold_dir}/jd_gold_sample.jsonl và phiếu rỗng jd_gold_annotations_TEMPLATE.jsonl.")
    print("Phiếu phải do NGƯỜI điền (annotator + các trường). Chưa có phiếu điền thì chưa có số đo độ chính xác.")


def cmd_gold_eval(args: argparse.Namespace) -> None:
    from .jd_pipeline import evaluate_extraction

    lin = Lineage(DATA, "A6-eval")
    docs = _docs(lin)
    lin.consume_source("gold_annotations", Path(args.annotations))
    gold = read_jsonl(args.annotations)
    unfilled = [g["jd_id"] for g in gold if not str(g.get("annotator") or "").strip()]
    if unfilled:
        raise UsageError(f"{len(unfilled)} phiếu chưa có annotator (vd. {unfilled[:3]}) — phiếu chưa điền không "
                         "được chấm")
    rep = evaluate_extraction(docs, gold)
    out = P("reports", "gold_extraction_eval.json")
    write_json(out, rep)
    lin.record(out)
    _log("A6-eval", n_gold=rep["n_gold"])
    print(json.dumps(rep, ensure_ascii=False, indent=1))


# ------------------------------------------------------------------------------------------
# B — truy vấn + chia tập
# ------------------------------------------------------------------------------------------
def cmd_queries(args: argparse.Namespace) -> None:
    from .exposure import exposed_jd_ids, register_legacy_queries, registry_path
    from .select_queries import select_queries

    lin = Lineage(DATA, "B")
    tax = _tax(args, lin)
    docs = _docs(lin)
    legacy = DATA / LEGACY_QUERIES
    if legacy.exists():
        register_legacy_queries(DATA, legacy, "Tập truy vấn trước kiểm toán: Dev và Test đều đã bị tính chỉ số "
                                              "sanity (sanity_vs_design_labels.json, qc.json) — không còn là holdout.")
    elif not registry_path(DATA).exists():
        raise UsageError(f"Không thấy {legacy} hay {registry_path(DATA)}: không thể biết JD nào đã lộ. "
                         "Khôi phục sổ phơi nhiễm trước khi chọn tập Test mới.")
    lin.consume_source("exposure_registry", registry_path(DATA))
    exposed = exposed_jd_ids(DATA)
    rows, rep = select_queries(docs, {s: k.kind for s, k in tax.skills.items()}, seed=args.seed, exposed=exposed)
    out = P(*QUERIES)
    write_csv(out, rows, QUERY_FIELDS)
    write_json(P("reports", "query_selection.json"), rep)
    write_json(P(*SPLIT_MANIFEST), {
        "queries_sha256": sha256_file(out),
        "split_unit": "company_group",
        "splits": {sp: {"jd_ids": sorted(r["jd_id"] for r in rows if r["split"] == sp),
                        "company_groups": sorted({r["company_group"] for r in rows if r["split"] == sp}),
                        "company_ids": sorted({r["company_id"] for r in rows if r["split"] == sp})}
                   for sp in ("dev", "test")},
        "excluded_from_test": {"development_exposed_jds": len(exposed),
                               "company_groups_of_exposed_jds": "dev-only"},
        "validation": rep["leakage_check"],
    })
    for f in (out, P(*SPLIT_MANIFEST), P("reports", "query_selection.json")):
        lin.record(f, {"seed": args.seed})
    _log("B", seed=args.seed, selected=len(rows), by_split=rep["by_split"], queries_sha256=sha256_file(out))
    print(json.dumps({k: rep[k] for k in ("selected", "by_split", "by_seniority_basis", "shortfalls",
                                          "leakage_check")}, ensure_ascii=False, indent=1))


# ------------------------------------------------------------------------------------------
# E — CV giả lập
# ------------------------------------------------------------------------------------------
def _ctx(tax: Taxonomy, docs: list[dict[str, Any]], seed: int, lin: Lineage):  # noqa: ANN202
    from .cv_synth.sampler import Context

    cmap = P("private", "company_map.csv")
    if not cmap.exists():
        raise UsageError(f"Thiếu {cmap} (do bước A tạo) — cần để tên công ty hư cấu không trùng công ty thật")
    lin.consume("company_map", cmap, stage="A")
    blocked = {r["normalized"] for r in read_csv(cmap)}
    return Context.build(tax, docs, blocked_companies=blocked, global_seed=seed)


def cmd_profiles(args: argparse.Namespace) -> None:
    from .cv_synth.sampler import build_design_plan, generate_profiles

    lin = Lineage(DATA, "E")
    tax = _tax(args, lin)
    docs = _docs(lin)
    ctx = _ctx(tax, docs, args.seed, lin)
    plan = build_design_plan(_queries(lin), ctx, n_n1=args.n1, n_n2=args.n2, n_n3=args.n3)
    profiles, rep = generate_profiles(plan, ctx)
    write_jsonl(P("interim", "cv_design_plan.jsonl"), plan)
    write_jsonl(P(*PROFILES), profiles)
    write_json(P("reports", "cv_profiles_report.json"), rep)
    for f in (P("interim", "cv_design_plan.jsonl"), P(*PROFILES), P("reports", "cv_profiles_report.json")):
        lin.record(f, {"seed": args.seed, "n1": args.n1, "n2": args.n2, "n3": args.n3})
    _log("E1-E4", seed=args.seed, plan=len(plan), profiles=len(profiles), failed=rep["counts"].get("failed", 0))
    print(f"Kế hoạch {len(plan)} CV -> hợp lệ {len(profiles)}; theo mã: {rep['by_code']}")
    print("Nhãn kỳ vọng (suy từ hướng dẫn, KHÔNG phải nhãn người):", rep["expected_label_by_code"])
    if rep["failures"]:
        print("Bị loại (có lý do trong báo cáo):", len(rep["failures"]))


def cmd_verbalize(args: argparse.Namespace) -> None:
    from .cv_synth.verbalize import PROMPT_VERSION, LLMVerbalizer, TemplateVerbalizer

    lin = Lineage(DATA, "E5")
    tax = _tax(args, lin)
    src = P(*PROFILES)
    lin.consume("cv_profiles", src, stage="E")
    profiles = read_jsonl(src)
    verb = TemplateVerbalizer() if args.mode == "template" else LLMVerbalizer(
        temperature=args.temperature, cache_dir=P("cache", "verbalize"))
    out = []
    for i, p in enumerate(profiles):
        text = verb(p, tax)
        out.append({"cv_id": p["cv_id"], "origin": "synthetic", "verbalizer": verb.name,
                    "llm": p.get("render", {}).get("llm"), "text": text})
        if args.mode == "llm" and (i + 1) % 20 == 0:
            print(f"  {i + 1}/{len(profiles)}")
    dst = P("interim", f"cv_texts_{verb.name}.jsonl")
    write_jsonl(dst, out)
    cfg: dict[str, Any] = {"verbalizer": verb.name, "smoke_only": verb.name == TEMPLATE_VERBALIZER}
    if verb.name != TEMPLATE_VERBALIZER:
        cfg.update({"prompt_version": PROMPT_VERSION, "model": getattr(verb, "model", None),
                    "temperature": args.temperature})
    lin.record(dst, cfg)
    _log("E5", **cfg, n=len(out))
    print(f"{len(out)} CV -> {dst}" + ("  (CHỈ để smoke test — các lệnh chính thức từ chối tệp này)"
                                       if verb.name == TEMPLATE_VERBALIZER else ""))


def cmd_postcheck(args: argparse.Namespace) -> None:
    from collections import Counter

    from .cv_synth.postcheck import postcheck

    lin = Lineage(DATA, "E6")
    jds = {d["jd_id"]: d for d in _docs(lin)}
    lin.consume("cv_profiles", P(*PROFILES), stage="E")
    profiles = {p["cv_id"]: p for p in read_jsonl(P(*PROFILES))}
    texts, _ = _texts(lin, Path(args.texts), smoke=True)  # chạy được trên smoke; tính smoke đi theo manifest văn bản
    res = {}
    fails: Counter[str] = Counter()
    for t in texts:
        p = profiles[t["cv_id"]]
        r = postcheck(p, t["text"], jds.get(p["design"].get("target_jd")))
        res[t["cv_id"]] = r
        fails.update(r["failed_checks"])
    dst = Path(args.texts).with_suffix(".postcheck.json")
    write_json(dst, res)
    lin.record(dst)
    passed = sum(1 for r in res.values() if r["passed"])
    _log("E6", texts=str(args.texts), passed=passed, n=len(res))
    print(f"Qua hậu kiểm tự động: {passed}/{len(res)}; lỗi theo kiểm tra: {dict(fails)}")
    print("Độ trung thành với hồ sơ KHÔNG được kiểm tự động — cần `validation-kit` + người xác nhận.")


def cmd_validation_kit(args: argparse.Namespace) -> None:
    from .validation import write_validation_kit

    lin = Lineage(DATA, "E7-kit")
    tax = _tax(args, lin)
    texts_path = Path(args.texts)
    texts, _ = _texts(lin, texts_path, smoke=False)
    pc_path = texts_path.with_suffix(".postcheck.json")
    lin.consume("postcheck", pc_path, stage="E6")
    lin.consume("cv_profiles", P(*PROFILES), stage="E")
    profiles = {p["cv_id"]: p for p in read_jsonl(P(*PROFILES))}
    out_dir = P("validation")
    n = write_validation_kit(profiles, texts, read_json(pc_path), tax, out_dir)
    for f in ("validation_kit.jsonl", "validation_TEMPLATE.csv"):
        lin.record(out_dir / f)
    _log("E7-kit", n=n)
    print(f"{n} CV cần người xác nhận -> {out_dir}/validation_kit.jsonl; điền validation_TEMPLATE.csv rồi lưu thành "
          "tệp khác (vd. validation_filled.csv).")


# ------------------------------------------------------------------------------------------
# F — bất nhất
# ------------------------------------------------------------------------------------------
def cmd_inconsistency(args: argparse.Namespace) -> None:
    from .inconsistency import build_inconsistency_set

    lin = Lineage(DATA, "F")
    tax = _tax(args, lin)
    docs = _docs(lin)
    queries = _queries(lin)
    ctx = _ctx(tax, docs, args.seed, lin)
    profiles, texts, labels, rep = build_inconsistency_set(
        ctx, n_clean=args.n_clean, n_hard_neg=args.n_hard_neg, seed=args.seed,
        exclude_jds={q["jd_id"] for q in queries})
    d = P(*INC_DIR)
    write_jsonl(d / "profiles.jsonl", profiles)
    write_jsonl(d / "texts.jsonl", texts)
    write_jsonl(d / "labels.jsonl", labels)
    write_json(P("reports", "inconsistency_set.json"), rep)
    cfg = {"seed": args.seed, "n_clean": args.n_clean, "n_hard_neg": args.n_hard_neg}
    for f in (d / "profiles.jsonl", d / "texts.jsonl", d / "labels.jsonl", P("reports", "inconsistency_set.json")):
        lin.record(f, cfg)
    _log("F", **cfg, n_profiles=rep["n_profiles"], errors=rep["ground_truth_errors_by_code"])
    print(json.dumps({k: rep[k] for k in ("n_profiles", "by_variant", "cvs_with_errors",
                                          "ground_truth_errors_by_code")}, ensure_ascii=False))
    print("Chưa có bộ phát hiện chạy trên văn bản: dùng `evaluate-inconsistency --predictions <tệp>` khi có.")


def cmd_evaluate_inconsistency(args: argparse.Namespace) -> None:
    from .inconsistency import evaluate_detector

    lin = Lineage(DATA, "F-eval")
    lin.consume("labels", P(*INC_DIR, "labels.jsonl"), stage="F")
    lin.consume("texts", P(*INC_DIR, "texts.jsonl"), stage="F")
    labels = read_jsonl(P(*INC_DIR, "labels.jsonl"))
    lin.consume_source("predictions", Path(args.predictions))
    preds = {r["cv_id"]: r.get("errors", []) for r in read_jsonl(args.predictions)}
    rep = evaluate_detector(preds, labels)
    rep["detector"] = args.detector_name
    out = P("reports", f"inconsistency_eval_{args.detector_name}.json")
    write_json(out, rep)
    lin.record(out, {"detector": args.detector_name})
    _log("F-eval", detector=args.detector_name, micro=rep["micro"])
    print(json.dumps({"micro": rep["micro"], "fpr_on_clean_cvs": rep["fpr_on_clean_cvs"]}, ensure_ascii=False))


# ------------------------------------------------------------------------------------------
# D — CV thật
# ------------------------------------------------------------------------------------------
def cmd_real_cvs(args: argparse.Namespace) -> None:
    from .cv_real import process_real_cvs

    lin = Lineage(DATA, "D")
    tax = _tax(args, lin)
    consent = Path(args.consent)
    out, rep = process_real_cvs(Path(args.raw_dir), consent, tax)  # sổ đồng ý thiếu → FileNotFoundError
    lin.consume_source("consent_log", consent)
    dst = P("private", "cv_real_anonymized.jsonl")
    write_jsonl(dst, out)
    lin.record(dst, {"private": True})
    _log("D", n_processed=rep["n_processed"], skipped=len(rep["skipped"]),
         invalid_consent_rows=len(rep["invalid_consent_rows"]))
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    print(f"-> {dst} (PRIVATE — không commit/không công bố). Rà tay 100%: review.checked=true + checked_by.")


# ------------------------------------------------------------------------------------------
# G — baseline
# ------------------------------------------------------------------------------------------
def _cv_pool(args: argparse.Namespace, lin: Lineage) -> tuple[list[dict[str, Any]], bool]:
    """Kho CV để xếp hạng. Trả (cvs, smoke). Chính thức: chỉ CV giả lập NGƯỜI đã xác nhận + CV thật đã rà."""
    from .cv_real import eligible_real_cvs
    from .validation import load_validations, official_cv_ids

    texts_path = Path(args.texts)
    texts, m = _texts(lin, texts_path, smoke=args.smoke)
    smoke = bool(m["config"].get("smoke_only")) or args.smoke
    if smoke:
        cvs = [{"cv_id": t["cv_id"], "text": t["text"]} for t in texts]
    else:
        pc_path = texts_path.with_suffix(".postcheck.json")
        lin.consume("postcheck", pc_path, stage="E6")
        if not args.validations:
            raise UsageError("Đánh giá chính thức cần --validations <phiếu xác nhận do người điền>. "
                             "Chưa có → chưa có kho CV chính thức.")
        lin.consume_source("validations", Path(args.validations))
        ok = set(official_cv_ids(texts, read_json(pc_path), load_validations(Path(args.validations))))
        cvs = [{"cv_id": t["cv_id"], "text": t["text"]} for t in texts if t["cv_id"] in ok]
    real = P("private", "cv_real_anonymized.jsonl")
    if real.exists() and not args.no_real:
        lin.consume("real_cvs", real, stage="D")
        cvs += [{"cv_id": r["cv_id"], "text": r["text"]} for r in eligible_real_cvs(read_jsonl(real))]
    if not cvs:
        raise UsageError("Kho CV rỗng (không CV nào đủ điều kiện) — không chạy để tránh số đo vô nghĩa")
    return cvs, smoke


def cmd_baselines(args: argparse.Namespace) -> None:
    from .baselines import rank_m0, run_m1

    lin = Lineage(DATA, "G")
    tax = _tax(args, lin)
    jds = {d["jd_id"]: d for d in _docs(lin)}
    queries = _queries(lin)
    cvs, smoke = _cv_pool(args, lin)
    runs = {
        "M0_rules": rank_m0(queries, jds, cvs, tax),
        "M1_tfidf_syllable_alias": run_m1(queries, jds, cvs, tax, tokenizer="syllable", expand_skills=True),
        "M1_tfidf_syllable_noalias": run_m1(queries, jds, cvs, tax, tokenizer="syllable", expand_skills=False),
        "M1_tfidf_pyvi_alias": run_m1(queries, jds, cvs, tax, tokenizer="pyvi", expand_skills=True),
        "M1_tfidf_syllable_alias_keepboiler": run_m1(queries, jds, cvs, tax, expand_skills=True,
                                                     drop_boilerplate=False),
    }
    out = P("runs_smoke" if smoke else "runs")
    for name, run in runs.items():
        f = out / f"{name}.json"
        write_json(f, {q: r[: args.keep] for q, r in run.items()})
        lin.record(f, {"model": name, "smoke": smoke, "keep": args.keep, "n_cvs": len(cvs)})
    _log("G", smoke=smoke, runs=sorted(runs), n_queries=len(queries), n_cvs=len(cvs))
    print(f"{len(runs)} lần chạy x {len(queries)} truy vấn x {len(cvs)} CV -> {out}/"
          + ("  [SMOKE — không phải kết quả]" if smoke else ""))
    print("Không tính chỉ số nào ở bước này: chỉ số chỉ được tính bằng `evaluate` trên nhãn NGƯỜI (qrels).")


# ------------------------------------------------------------------------------------------
# H — pooling, gán nhãn, đồng thuận, qrels; I — đánh giá, QC
# ------------------------------------------------------------------------------------------
def _labeling_inputs(args: argparse.Namespace, lin: Lineage
                     ) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, str], bool]:
    from .baselines import cv_input

    jds = {d["jd_id"]: d for d in _docs(lin)}
    queries = [q for q in _queries(lin) if args.split == "all" or q["split"] == args.split]
    cvs, smoke = _cv_pool(args, lin)
    return jds, queries, {c["cv_id"]: cv_input(c["text"]) for c in cvs}, smoke


def _jd_text(jds: dict[str, Any], queries: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
    from .baselines import jd_input

    return {q["query_id"]: {"title": jds[q["jd_id"]]["title_norm"], "text": jd_input(jds[q["jd_id"]])}
            for q in queries}


def cmd_pool(args: argparse.Namespace) -> None:
    from .labeling import build_pool
    from .labeling_html import build_labeling_page

    lin = Lineage(DATA, "H1")
    jds, queries, cv_text, smoke = _labeling_inputs(args, lin)
    runs_dir = P("runs_smoke" if smoke else "runs")
    runs = {}
    for f in _run_files(runs_dir):
        if args.models and f.stem not in args.models:
            continue
        m = lin.consume(f"run:{f.stem}", f, stage="G")
        if bool(m["config"].get("smoke")) != smoke:
            raise UsageError(f"{f}: lần chạy smoke/chính thức không khớp kho CV hiện tại")
        runs[f.stem] = read_json(f)
    if not runs:
        raise UsageError(f"Không có lần chạy nào trong {runs_dir}")
    lin.consume("cv_profiles", P(*PROFILES), stage="E")
    profiles = read_jsonl(P(*PROFILES))
    design_cvs: dict[str, list[str]] = {}
    for p in profiles:
        d = p["design"]
        if d["code"] in ("S1", "S2", "P1", "P2") and d.get("target_jd") and p["cv_id"] in cv_text:
            design_cvs.setdefault(d["target_jd"], []).append(p["cv_id"])
    cv_role = {p["cv_id"]: p["role_family"] for p in profiles if p["cv_id"] in cv_text}
    rows, rep = build_pool(runs, queries, design_cvs=design_cvs, cv_role=cv_role, k=args.k, n_random=args.n_random)
    out = P("labeling_smoke" if smoke else "labeling")
    tag = f"{args.split}-{args.batch}"
    write_csv(out / f"pool_{tag}.csv", rows, ["query_id", "jd_id", "cv_id", "pool_sources"])
    page = out / f"labeling_{tag}.html"
    n = build_labeling_page(rows, _jd_text(jds, queries), cv_text, page, batch_id=tag)
    write_json(out / f"pool_{tag}_report.json", rep)
    for f in (out / f"pool_{tag}.csv", page, page.with_suffix(".key.csv"), out / f"pool_{tag}_report.json"):
        lin.record(f, {"split": args.split, "batch": args.batch, "smoke": smoke, "k": args.k})
    _log("H1", split=args.split, batch=args.batch, smoke=smoke, pairs=n)
    print(json.dumps(rep, ensure_ascii=False), f"\n-> {page} ({n} cặp); khóa mã mù {page.with_suffix('.key.csv')} "
          "(KHÔNG gửi cho người gán)")


def _load_human(lin: Lineage, role: str, path: str, key: str) -> list[dict[str, Any]]:
    from .labeling_html import load_labels

    lin.consume_source(role, Path(path))
    lin.consume(f"{role}_key", Path(key), stage=("H1", "H2-B"))
    rows = load_labels(Path(path), Path(key))
    anns = {str(r.get("annotator") or "").strip() for r in rows}
    if "" in anns or len(anns) != 1:
        raise UsageError(f"{path}: mỗi tệp nhãn phải của đúng một người gán có mã (thấy {sorted(anns)})")
    return rows


def cmd_sample_b(args: argparse.Namespace) -> None:
    from .labeling import second_annotator_sample
    from .labeling_html import build_labeling_page

    lin = Lineage(DATA, "H2-B")
    labels_a = _load_human(lin, "labels_a", args.a, args.key)
    jds, queries, cv_text, smoke = _labeling_inputs(args, lin)
    sample = second_annotator_sample(labels_a, {q["query_id"]: q["alloc_group"] for q in queries},
                                     frac=args.frac, seed=args.seed)
    out = P("labeling_smoke" if smoke else "labeling")
    tag = f"{args.split}-{args.batch}-B"
    page = out / f"labeling_{tag}.html"
    n = build_labeling_page([{"query_id": r["query_id"], "cv_id": r["cv_id"]} for r in sample],
                            _jd_text(jds, queries), cv_text, page, batch_id=tag)
    for f in (page, page.with_suffix(".key.csv")):
        lin.record(f, {"frac": args.frac, "seed": args.seed, "smoke": smoke})
    _log("H2-B", n=n, frac=args.frac)
    print(f"-> {page} ({n} cặp cho người gán B; không kèm nhãn của A)")


def cmd_agreement(args: argparse.Namespace) -> None:
    from .labeling import adjudication_list, agreement_report

    lin = Lineage(DATA, "H3")
    a = {(r["query_id"], r["cv_id"]): int(r["label"]) for r in _load_human(lin, "labels_a", args.a, args.key_a)}
    b = {(r["query_id"], r["cv_id"]): int(r["label"]) for r in _load_human(lin, "labels_b", args.b, args.key_b)}
    common = sorted(set(a) & set(b))
    rep = agreement_report([(a[k], b[k]) for k in common], n_only_a=len(set(a) - set(b)),
                           n_only_b=len(set(b) - set(a)))
    out = P("reports", "agreement.json")
    write_json(out, rep)
    adj = P("labeling", "adjudication.csv")
    write_csv(adj, adjudication_list(a, b), ["query_id", "cv_id", "label_a", "label_b", "final", "reason"])
    for f in (out, adj):
        lin.record(f)
    _log("H3", n=rep["n"], kappa=rep["weighted_kappa_quadratic"])
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    print(f"Cặp lệch 2 bậc cần hội ý -> {adj} (điền final + reason, lưu thành tệp khác rồi dùng cho `qrels`).")


def cmd_qrels(args: argparse.Namespace) -> None:
    from .labeling import compile_qrels, expected_vs_human, write_qrels

    lin = Lineage(DATA, "H4")
    a = {(r["query_id"], r["cv_id"]): int(r["label"]) for r in _load_human(lin, "labels_a", args.a, args.key_a)}
    b: dict[tuple[str, str], int] = {}
    if args.b:
        if not args.key_b:
            raise UsageError("--b cần --key-b")
        b = {(r["query_id"], r["cv_id"]): int(r["label"]) for r in _load_human(lin, "labels_b", args.b, args.key_b)}
    adjudication: list[dict[str, str]] = []
    if args.adjudication:
        lin.consume_source("adjudication", Path(args.adjudication))
        adjudication = read_csv(args.adjudication)
    qrels = compile_qrels(a, b, adjudication)
    queries = {q["query_id"]: q for q in _queries(lin)}
    splits = {queries[r["query_id"]]["split"] for r in qrels}
    if len(splits) != 1:
        raise UsageError(f"Nhãn trộn nhiều tập {sorted(splits)} — tạo qrels riêng cho từng tập")
    split = splits.pop()
    out = P("benchmark", f"qrels_{split}.tsv")
    write_qrels(out, qrels)
    lin.record(out, {"split": split, "label_source": "human"})
    lin.consume("cv_profiles", P(*PROFILES), stage="E")
    design = {p["cv_id"]: p["design"] for p in read_jsonl(P(*PROFILES))}
    chk = expected_vs_human([{**r, "jd_id": queries[r["query_id"]]["jd_id"]} for r in qrels], design)
    rep_path = P("reports", f"expected_vs_human_{split}.json")
    write_json(rep_path, chk)
    lin.record(rep_path)
    _log("H4", split=split, n=len(qrels))
    print(f"{len(qrels)} nhãn người -> {out}; đối chiếu nhãn kỳ vọng: {chk['exact_agreement']} (n={chk['n']})")


def _read_qrels(path: Path) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            q, _, d, rel = line.split("\t")
            out.setdefault(q, {})[d] = int(rel)
    return out


def cmd_evaluate(args: argparse.Namespace) -> None:
    from .exposure import append_event, evaluations_for
    from .labeling import evaluate_run

    lin = Lineage(DATA, "I-eval")
    qrels_path = P("benchmark", f"qrels_{args.split}.tsv")
    m = lin.consume("qrels", qrels_path, stage="H4")
    if m["config"].get("label_source") != "human":
        raise UsageError(f"{qrels_path}: không phải nhãn người")
    split_m = lin.consume("split_manifest", P(*SPLIT_MANIFEST), stage="B")
    if args.split == "test":
        if not args.confirm_single_test_evaluation:
            raise UsageError("Tập Test chỉ được chấm MỘT lần cho mỗi split manifest: thêm "
                             "--confirm-single-test-evaluation khi mọi lựa chọn mô hình đã cố định trên Dev.")
        prior = evaluations_for(DATA, split_m["sha256"])
        if prior:
            raise UsageError(f"Tập Test này đã được chấm lúc {prior[0]['at']} — nó giờ là development-exposed. "
                             "Cần tập Test mới (lệnh `queries` với sổ phơi nhiễm đã cập nhật).")
    qrels = _read_qrels(qrels_path)
    res = {}
    for f in _run_files(P("runs")):
        rm = lin.consume(f"run:{f.stem}", f, stage="G")
        if rm["config"].get("smoke"):
            raise UsageError(f"{f}: lần chạy smoke — không đánh giá")
        res[f.stem] = evaluate_run({q: [tuple(x) for x in r] for q, r in read_json(f).items()}, qrels)
    if not res:
        raise UsageError("Không có lần chạy chính thức nào trong runs/")
    out = P("reports", f"evaluation_{args.split}.json")
    write_json(out, {"split": args.split, "label_source": "human", "results": res})
    lin.record(out, {"split": args.split})
    if args.split == "test":
        append_event(DATA, {"kind": "test_evaluated", "split_manifest_sha256": split_m["sha256"],
                            "report": out.as_posix(), "runs": sorted(res)})
    _log("I-eval", split=args.split, runs=sorted(res))
    print(json.dumps(res, ensure_ascii=False, indent=1))


def cmd_qc(args: argparse.Namespace) -> None:
    from .qc import qc_checks

    lin = Lineage(DATA, "I-qc")
    jds = {d["jd_id"]: d for d in _docs(lin)}
    cvs = pc = None
    if args.texts:
        cvs, _ = _texts(lin, Path(args.texts), smoke=True)
        pc_path = Path(args.texts).with_suffix(".postcheck.json")
        if pc_path.exists():
            lin.consume("postcheck", pc_path, stage="E6")
            pc = read_json(pc_path)
    rep = qc_checks(queries=_queries(lin), jds=jds, cvs=cvs, postchecks=pc)
    out = P("reports", "qc.json")
    write_json(out, rep)
    lin.record(out)
    _log("I-qc", all_passed=rep["all_passed"])
    print(json.dumps(rep, ensure_ascii=False, indent=1)[:3000])


# ------------------------------------------------------------------------------------------
def _guard(fn: Callable[[argparse.Namespace], None]) -> Callable[[argparse.Namespace], None]:
    """Lỗi lineage/rò rỉ/điều kiện tiên quyết -> thoát mã khác 0 với thông báo rõ, không kết quả dở dang."""
    def run(args: argparse.Namespace) -> None:
        try:
            fn(args)
        except (LineageError, SplitLeakageError, UsageError, FileNotFoundError, ValueError) as e:
            sys.exit(f"[{type(e).__name__}] {e}")
    return run


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="dataset-builder", description=__doc__)
    ap.add_argument("--taxonomy", default=str(DEFAULT_TAXONOMY))
    ap.add_argument("--data-dir", default="data", help="thư mục dữ liệu (mặc định ./data)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("jd", help="Bước A: chuẩn hóa, tách mục, boilerplate, trích xuất, định danh công ty, ẩn danh")
    p.add_argument("--input", default=str(DEFAULT_JD))
    p.set_defaults(fn=cmd_jd)
    p = sub.add_parser("gold-kit", help="A6: lấy mẫu 50 JD + phiếu gán tay rỗng")
    p.add_argument("--gold-dir", default=None, help="mặc định <data-dir>/gold")
    p.add_argument("--n", type=int, default=50)
    p.add_argument("--seed", type=int, default=13)
    p.set_defaults(fn=cmd_gold_kit)
    p = sub.add_parser("gold-eval", help="A6: chấm trích xuất bằng phiếu NGƯỜI đã điền")
    p.add_argument("annotations")
    p.set_defaults(fn=cmd_gold_eval)
    p = sub.add_parser("queries", help="Bước B: chọn truy vấn, chia Dev/Test theo nhóm công ty, kiểm tra rò rỉ")
    p.add_argument("--seed", type=int, default=2027)
    p.set_defaults(fn=cmd_queries)
    p = sub.add_parser("profiles", help="E1–E4: hồ sơ CV giả lập + nhãn kỳ vọng theo hướng dẫn")
    p.add_argument("--seed", type=int, default=2027)
    p.add_argument("--n1", type=int, default=40)
    p.add_argument("--n2", type=int, default=10)
    p.add_argument("--n3", type=int, default=10)
    p.set_defaults(fn=cmd_profiles)
    p = sub.add_parser("verbalize", help="E5: diễn đạt hồ sơ thành văn bản (template = chỉ smoke)")
    p.add_argument("--mode", choices=["template", "llm"], default="template")
    p.add_argument("--temperature", type=float, default=0.8)
    p.set_defaults(fn=cmd_verbalize)
    p = sub.add_parser("postcheck", help="E6: hậu kiểm tự động (rò rỉ, ngôn ngữ, cấu trúc, PII)")
    p.add_argument("--texts", default=str(DATA / "interim" / "cv_texts_template.jsonl"))
    p.set_defaults(fn=cmd_postcheck)
    p = sub.add_parser("validation-kit", help="E7: phiếu để NGƯỜI xác nhận độ trung thành của văn bản CV")
    p.add_argument("--texts", default=str(DATA / "interim" / "cv_texts_llm.jsonl"))
    p.set_defaults(fn=cmd_validation_kit)
    p = sub.add_parser("inconsistency", help="F: bộ CV bất nhất (nhãn = vị từ định nghĩa trên văn bản)")
    p.add_argument("--seed", type=int, default=4242)
    p.add_argument("--n-clean", type=int, default=150)
    p.add_argument("--n-hard-neg", type=int, default=20)
    p.set_defaults(fn=cmd_inconsistency)
    p = sub.add_parser("evaluate-inconsistency", help="F: chấm dự đoán của một bộ phát hiện chạy trên texts.jsonl")
    p.add_argument("--predictions", required=True, help="JSONL {cv_id, errors: [{code}]}")
    p.add_argument("--detector-name", required=True)
    p.set_defaults(fn=cmd_evaluate_inconsistency)
    p = sub.add_parser("real-cvs", help="D: ẩn danh CV thật (chỉ CV có bản ghi đồng ý đầy đủ)")
    p.add_argument("--raw-dir", default=str(DATA / "private" / "cv_raw"))
    p.add_argument("--consent", default=str(DATA / "private" / "consent_log.csv"))
    p.set_defaults(fn=cmd_real_cvs)

    def cv_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("--texts", default=str(DATA / "interim" / "cv_texts_llm.jsonl"))
        p.add_argument("--validations", help="phiếu xác nhận độ trung thành do NGƯỜI điền (bắt buộc khi chính thức)")
        p.add_argument("--smoke", action="store_true",
                       help="cho phép văn bản template/chưa xác nhận; output tách riêng")
        p.add_argument("--no-real", action="store_true")

    p = sub.add_parser("baselines", help="G: chạy M0/M1 (không tính chỉ số)")
    cv_args(p)
    p.add_argument("--keep", type=int, default=100)
    p.set_defaults(fn=cmd_baselines)
    p = sub.add_parser("pool", help="H1: pooling + trang gán nhãn mù")
    cv_args(p)
    p.add_argument("--models", nargs="*", default=[])
    p.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    p.add_argument("--k", type=int, default=15)
    p.add_argument("--n-random", type=int, default=5)
    p.add_argument("--batch", default="b1")
    p.set_defaults(fn=cmd_pool)
    p = sub.add_parser("sample-b", help="H2: mẫu phân tầng ~20% cho người gán thứ hai")
    cv_args(p)
    p.add_argument("--a", required=True, help="CSV nhãn của người A (xuất từ trang gán nhãn)")
    p.add_argument("--key", required=True, help="tệp .key.csv của trang A")
    p.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    p.add_argument("--batch", default="b1")
    p.add_argument("--frac", type=float, default=0.2)
    p.add_argument("--seed", type=int, default=11)
    p.set_defaults(fn=cmd_sample_b)
    p = sub.add_parser("agreement", help="H3: weighted kappa giữa hai người gán")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--key-a", required=True)
    p.add_argument("--key-b", required=True)
    p.set_defaults(fn=cmd_agreement)
    p = sub.add_parser("qrels", help="H4: gộp nhãn NGƯỜI (A + hội ý) thành qrels")
    p.add_argument("--a", required=True)
    p.add_argument("--key-a", required=True)
    p.add_argument("--b")
    p.add_argument("--key-b")
    p.add_argument("--adjudication", help="adjudication.csv đã điền final + reason")
    p.set_defaults(fn=cmd_qrels)
    p = sub.add_parser("evaluate", help="I: chỉ số xếp hạng trên qrels NGƯỜI (Test: một lần duy nhất)")
    p.add_argument("--split", choices=["dev", "test"], default="dev")
    p.add_argument("--confirm-single-test-evaluation", action="store_true")
    p.set_defaults(fn=cmd_evaluate)
    p = sub.add_parser("qc", help="I: danh sách kiểm tra trước khi đóng băng")
    p.add_argument("--texts")
    p.set_defaults(fn=cmd_qc)
    return ap


def main(argv: list[str] | None = None) -> None:
    global DATA
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--data-dir", default="data")
    DATA = Path(pre.parse_known_args(argv)[0].data_dir)  # để giá trị mặc định của parser theo --data-dir
    args = build_parser().parse_args(argv)
    _guard(args.fn)(args)


if __name__ == "__main__":
    main()
