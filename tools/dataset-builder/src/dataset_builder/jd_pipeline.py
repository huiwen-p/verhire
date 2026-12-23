"""Bước A (A0 → A7) chạy trọn trên kho JD đã làm sạch, và A6 (tập gold + chấm điểm trích xuất)."""

from __future__ import annotations

import random
import re
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

from .anonymize import anonymize_jd, company_mask_pattern, pii_findings
from .companies import brand_tokens, distinctive_tokens, identity_report, normalize_company, resolve_companies
from .extract import EXTRACTOR_VERSION, extract_jd
from .io import (
    append_log,
    read_jsonl,
    sha256_file,
    write_csv,
    write_json,
    write_jsonl,
)
from .lineage import Lineage
from .normalize import fold
from .sections import mark_boilerplate, split_jd
from .skills import DEFAULT_TAXONOMY, Taxonomy, candidate_terms


def run_step_a(input_path: Path, data_dir: Path, tax: Taxonomy,
               overrides_path: Path | None = None) -> dict[str, Any]:
    interim = data_dir / "interim"
    reports = data_dir / "reports"
    private = data_dir / "private"
    interim.mkdir(parents=True, exist_ok=True)
    lin = Lineage(data_dir, "A")

    # A0 — đóng băng đầu vào
    frozen = interim / "jd_v1_input.jsonl"
    shutil.copyfile(input_path, frozen)
    lin.consume_source("jd_clean", frozen)
    lin.consume_source("taxonomy", tax.source or DEFAULT_TAXONOMY)
    overrides_path = overrides_path if overrides_path is not None else private / "company_overrides.csv"
    if overrides_path.exists():
        lin.consume_source("company_overrides", overrides_path)
    input_sha = sha256_file(frozen)
    recs = read_jsonl(frozen)

    # Định danh công ty (gộp chắc chắn → company_id; "có thể cùng" → company_group, chỉ để chia tập)
    idents = resolve_companies([r.get("company") for r in recs], overrides_path=overrides_path)
    ident_of = [idents[normalize_company(r.get("company"))] for r in recs]

    # A1 + A2
    sectioned = [split_jd(r) for r in recs]

    # A3 — boilerplate theo công ty (đã gộp bí danh chắc chắn)
    bp_stats = mark_boilerplate(
        [(i.company_id if i.status == "resolved" else "", sj) for i, sj in zip(ident_of, sectioned, strict=True)],
        lambda line: tax.has_skill(line),
    )

    # A4 + A7
    docs, pii_total = [], Counter()
    residual_company = 0
    company_rows: dict[str, dict[str, Any]] = {}
    for r, sj, ident in zip(recs, sectioned, ident_of, strict=True):
        doc = extract_jd(r, tax, sj)
        tokens = [t for t in brand_tokens(ident.normalized) if not tax.has_skill(t)]
        mask = company_mask_pattern(r.get("company"), tokens)
        doc, pii = anonymize_jd(doc, {"company_id": ident.company_id, "company_group": ident.group_id,
                                      "company_status": ident.status}, mask)
        pii_total.update(pii)
        # còn sót: token thương hiệu, hoặc cụm từ phân biệt ≥ 2 âm tiết (vd. "thinh vuong") — chỉ đếm, không che
        phrase = " ".join(distinctive_tokens(ident.normalized))
        hay = fold("\n".join(doc["matching_text"].values()))
        if (tokens and re.search(r"\b(" + "|".join(map(re.escape, tokens)) + r")\b", hay)) or (
                len(phrase.split()) >= 2 and re.search(r"\b" + re.escape(phrase) + r"\b", hay)):
            residual_company += 1
        docs.append(doc)
        row = company_rows.setdefault(ident.normalized, {
            "company_id": ident.company_id, "company_group": ident.group_id, "status": ident.status,
            "merge_rule": ident.merge_rule, "canonical": ident.canonical, "company": r.get("company"),
            "normalized": ident.normalized, "n_jds": 0})
        row["n_jds"] += 1

    out = interim / "jd_structured.jsonl"
    write_jsonl(out, docs)
    private.mkdir(parents=True, exist_ok=True)
    write_csv(private / "company_map.csv", sorted(company_rows.values(), key=lambda x: -x["n_jds"]),
              ["company_id", "company_group", "status", "merge_rule", "canonical", "company", "normalized",
               "n_jds"])

    report = step_a_report(docs, tax)
    report.update({
        "input": str(input_path),
        "input_sha256": input_sha,
        "n_input": len(recs),
        "boilerplate": bp_stats,
        "pii_replaced": dict(pii_total),
        "companies": identity_report(idents, Counter(i.normalized for i in ident_of)),
        "jds_with_residual_company_token_after_masking": residual_company,
    })
    write_json(reports / "step_a_report.json", report)

    # Gợi ý thuật ngữ chưa có trong danh mục (A5 bước 2 — người duyệt bổ sung)
    texts = ["\n".join(d["matching_text"].values()) for d in docs]
    cands = candidate_terms(texts, tax, top=300)
    write_csv(reports / "skill_candidates_unmapped.csv",
              [{"term": t, "count": c} for t, c in cands], ["term", "count"])
    write_json(reports / "skill_coverage.json", tax.coverage_report(texts))
    config = {"extractor": EXTRACTOR_VERSION}
    for f in (out, reports / "step_a_report.json", reports / "skill_candidates_unmapped.csv",
              reports / "skill_coverage.json", private / "company_map.csv"):
        lin.record(f, config)
    append_log(data_dir / "run_log.jsonl", "A", {"input_sha256": input_sha, "n": len(docs),
                                                  "output_sha256": sha256_file(out),
                                                  "summary": report["summary"]})
    return report


def step_a_report(docs: list[dict[str, Any]], tax: Taxonomy) -> dict[str, Any]:
    n = len(docs)
    c_section = Counter(d["section_source"] for d in docs)
    has_req = sum(1 for d in docs if d["matching_text"].get("requirements"))
    n_must = [len(d["must_skills"]) for d in docs]
    seniority = Counter(d["seniority"] for d in docs)
    sen_src = Counter(d["seniority_source"] or "none" for d in docs)
    years_src = Counter(d["years_source"] or "none" for d in docs)
    conflicts = sum(1 for d in docs if d["years_conflict"])
    inferred = Counter(d["seniority_inferred"] or "none" for d in docs)
    # Kiểm tra dẫn chứng nguyên văn (A4-2)
    bad_evidence = 0
    for d in docs:
        hay = "\n".join(d["matching_text"].values())
        for lst in ("must_skills", "nice_skills", "certifications"):
            for s in d[lst]:
                if s["section"] == "title":
                    continue
                if s["evidence"] not in hay:
                    bad_evidence += 1
    leftover_pii = Counter()
    for d in docs:
        leftover_pii.update(pii_findings("\n".join(d["matching_text"].values())))
    by_role = Counter(d["role_family"] for d in docs)
    must_by_group = Counter(tax.skills[s["skill"]].group for d in docs for s in d["must_skills"])
    edu = Counter((d["education"] or {}).get("level") or "none" for d in docs)
    lang_req = Counter(lg["lang"] for d in docs for lg in d["languages"] if lg["required"])
    certs = Counter(c["skill"] for d in docs for c in d["certifications"])
    n_must_sorted = sorted(n_must)
    return {
        "summary": {
            "n_jds": n,
            "with_requirements_section": has_req,
            "must_skills_median": n_must_sorted[n // 2] if n else 0,
            "jds_with_ge3_must_skills": sum(1 for x in n_must if x >= 3),
            "jds_with_0_must_skills": sum(1 for x in n_must if x == 0),
            "seniority_explicit": n - seniority.get("unknown", 0),
            "years_min_known": n - years_src.get("none", 0),
            "evidence_not_verbatim": bad_evidence,
        },
        "section_source": dict(c_section),
        "seniority": dict(seniority),
        "seniority_source": dict(sen_src),
        "seniority_inferred_from_years_only": dict(inferred),
        "years_source": dict(years_src),
        "years_text_vs_field_conflicts_ge2": conflicts,
        "education_level": dict(edu),
        "required_languages": dict(lang_req),
        "certifications": dict(certs.most_common(40)),
        "role_family": dict(by_role.most_common()),
        "must_skills_by_group": dict(must_by_group.most_common()),
        "leftover_pii_in_matching_text": dict(leftover_pii),
    }


# ------------------------------------------------------------------------------------------
# A6 — tập gold 50 JD
# ------------------------------------------------------------------------------------------
GOLD_FIELDS = ["must_skills", "nice_skills", "years_min", "years_max", "seniority",
               "education_level", "certifications", "requirements_split_ok"]


def sample_gold(docs: list[dict[str, Any]], n: int = 50, seed: int = 13) -> list[dict[str, Any]]:
    """Lấy mẫu phân tầng theo (role_family, language, section_source) — round-robin trên các ô."""
    rng = random.Random(seed)
    cells: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for d in docs:
        key = (d["role_family"], d.get("language") or "?", d["section_source"])
        cells.setdefault(key, []).append(d)
    for v in cells.values():
        rng.shuffle(v)
    keys = sorted(cells)
    rng.shuffle(keys)
    picked: list[dict[str, Any]] = []
    used_companies: Counter[str] = Counter()
    while len(picked) < n and any(cells.values()):
        for k in keys:
            if len(picked) >= n:
                break
            while cells[k]:
                d = cells[k].pop()
                if used_companies[d["company_id"]] >= 2:
                    continue
                used_companies[d["company_id"]] += 1
                picked.append(d)
                break
    return picked


def write_gold_kit(docs: list[dict[str, Any]], gold_dir: Path, n: int = 50, seed: int = 13) -> int:
    """Ghi bộ gán tay A6: văn bản cần đọc + mẫu phiếu RỖNG (không điền sẵn để tránh neo theo máy)."""
    picked = sample_gold(docs, n, seed)
    gold_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(gold_dir / "jd_gold_sample.jsonl", [
        {"jd_id": d["jd_id"], "title": d["title_norm"], "language": d.get("language"),
         "role_family": d["role_family"], "section_source": d["section_source"],
         "sections_full": d["sections_full"]}
        for d in picked
    ])
    write_jsonl(gold_dir / "jd_gold_annotations_TEMPLATE.jsonl", [
        {"jd_id": d["jd_id"], "annotator": "", "must_skills": [], "nice_skills": [],
         "years_min": None, "years_max": None, "seniority": "", "education_level": "",
         "certifications": [], "requirements_split_ok": None, "notes": ""}
        for d in picked
    ])
    return len(picked)


def _prf(pred: set[str], gold: set[str]) -> tuple[int, int, int]:
    return len(pred & gold), len(pred - gold), len(gold - pred)


def evaluate_extraction(system: list[dict[str, Any]], gold: list[dict[str, Any]],
                        split_ok_field: str = "requirements_split_ok") -> dict[str, Any]:
    """So kết quả trích xuất với phiếu gán tay. Kỹ năng ghi bằng ID trong danh mục."""
    sys_by_id = {d["jd_id"]: d for d in system}
    tp = fp = fn = 0
    tp_n = fp_n = fn_n = 0
    cert_tp = cert_fp = cert_fn = 0
    yrs_ok = yrs_n = sen_ok = sen_n = edu_ok = edu_n = split_ok = split_n = 0
    must_nice_agree = must_nice_n = 0
    for g in gold:
        s = sys_by_id.get(g["jd_id"])
        if s is None:
            continue
        sm = {x["skill"] for x in s["must_skills"]}
        sn = {x["skill"] for x in s["nice_skills"]}
        gm, gn = set(g.get("must_skills") or []), set(g.get("nice_skills") or [])
        a, b, c = _prf(sm, gm)
        tp, fp, fn = tp + a, fp + b, fn + c
        a, b, c = _prf(sn, gn)
        tp_n, fp_n, fn_n = tp_n + a, fp_n + b, fn_n + c
        # đúng nhãn bắt buộc/ưu tiên trên các kỹ năng hai bên cùng tìm thấy
        for sk in (sm | sn) & (gm | gn):
            must_nice_n += 1
            must_nice_agree += int((sk in sm) == (sk in gm))
        a, b, c = _prf({x["skill"] for x in s["certifications"]}, set(g.get("certifications") or []))
        cert_tp, cert_fp, cert_fn = cert_tp + a, cert_fp + b, cert_fn + c
        if g.get("years_min") is not None or s["years_min"] is not None:
            yrs_n += 1
            yrs_ok += int(g.get("years_min") == s["years_min"])
        if g.get("seniority"):
            sen_n += 1
            sen_ok += int(g["seniority"] == s["seniority"])
        if g.get("education_level"):
            edu_n += 1
            edu_ok += int(g["education_level"] == (s["education"] or {}).get("level"))
        if g.get(split_ok_field) is not None:
            split_n += 1
            split_ok += int(bool(g[split_ok_field]))

    def f1(t: int, p: int, n_: int) -> dict[str, float]:
        prec = t / (t + p) if t + p else 0.0
        rec = t / (t + n_) if t + n_ else 0.0
        return {"precision": round(prec, 4), "recall": round(rec, 4),
                "f1": round(2 * prec * rec / (prec + rec), 4) if prec + rec else 0.0,
                "tp": t, "fp": p, "fn": n_}

    def acc(ok: int, n_: int) -> dict[str, float]:
        return {"accuracy": round(ok / n_, 4) if n_ else None, "n": n_}

    return {
        "n_gold": len(gold),
        "must_skills": f1(tp, fp, fn),
        "nice_skills": f1(tp_n, fp_n, fn_n),
        "must_vs_nice_on_common": acc(must_nice_agree, must_nice_n),
        "certifications": f1(cert_tp, cert_fp, cert_fn),
        "years_min_exact": acc(yrs_ok, yrs_n),
        "seniority": acc(sen_ok, sen_n),
        "education_level": acc(edu_ok, edu_n),
        "requirements_split_ok": acc(split_ok, split_n),
    }

