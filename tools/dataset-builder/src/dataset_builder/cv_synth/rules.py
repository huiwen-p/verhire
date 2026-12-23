"""Luật kiểm tra hồ sơ CV có cấu trúc — dùng chung cho E4 (validator khi sinh) và F (bộ phát hiện bất nhất).

Mỗi vi phạm: {"code", "field", "detail", "severity"}. Ngày tháng dạng "YYYY-MM"; "present" = AS_OF.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import yaml

from ..extract import level_rank, seniority_rules
from ..skills import RESOURCES

AS_OF = "2026-12"
SEVERITY = {
    "TL_ORDER": "high", "TL_OVERLAP": "high", "YEARS_INFLATED": "high", "SKILL_YEARS_GT_CAREER": "high",
    "TL_EDU_AFTER_JOB": "medium", "TECH_ANACHRONISM": "medium", "CERT_DATE_INVALID": "medium",
    "AGE_AT_GRAD": "low", "LEVEL_YEARS_MISMATCH": "low", "TITLE_JUMP": "low",
    "DESIGN_MISMATCH": "design",
}


def month(s: str | None, as_of: str = AS_OF) -> int:
    if s is None or s == "present":
        s = as_of
    y, m = s.split("-")[:2]
    return int(y) * 12 + int(m) - 1


def fmt(i: int) -> str:
    return f"{i // 12:04d}-{i % 12 + 1:02d}"


@lru_cache(maxsize=1)
def release_years() -> dict[str, int]:
    with open(RESOURCES / "tech_release_years.yaml", encoding="utf-8") as f:
        d = yaml.safe_load(f)
    return {k: int(v) for k, v in d.items() if isinstance(v, int)}


def fulltime_jobs(p: dict[str, Any]) -> list[dict[str, Any]]:
    return [e for e in p.get("experiences", []) if e.get("type", "full_time") == "full_time"]


def career_years(p: dict[str, Any], as_of: str = AS_OF) -> float:
    """Tổng thời gian full-time, gộp khoảng chồng lấn (tính theo tháng)."""
    spans = sorted((month(e["start"], as_of), month(e["end"], as_of)) for e in fulltime_jobs(p))
    total, cur_s, cur_e = 0, None, None
    for s, e in spans:
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                total += cur_e - cur_s
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_e is not None:
        total += cur_e - cur_s
    return round(total / 12, 2)


def _v(code: str, field: str, detail: str) -> dict[str, str]:
    return {"code": code, "field": field, "detail": detail, "severity": SEVERITY[code]}


def check_profile(p: dict[str, Any], *, as_of: str = AS_OF,
                  claimed_years: float | None = None) -> list[dict[str, str]]:
    """Kiểm tra một hồ sơ. ``claimed_years``: số năm kinh nghiệm CV tự khai (nếu khác total_years)."""
    out: list[dict[str, str]] = []
    exps = p.get("experiences", [])
    now = month(as_of)
    for i, e in enumerate(exps):
        s, t = month(e["start"], as_of), month(e["end"], as_of)
        if s >= t:
            out.append(_v("TL_ORDER", f"experiences[{i}]", f"start {e['start']} >= end {e['end']}"))
        if s > now:
            out.append(_v("TL_ORDER", f"experiences[{i}].start", f"bắt đầu sau thời điểm {as_of}"))

    ft = [(i, e) for i, e in enumerate(exps) if e.get("type", "full_time") == "full_time"]
    for a in range(len(ft)):
        for b in range(a + 1, len(ft)):
            (ia, ea), (ib, eb) = ft[a], ft[b]
            ov = min(month(ea["end"], as_of), month(eb["end"], as_of)) - max(
                month(ea["start"], as_of), month(eb["start"], as_of))
            if ov > 1:
                out.append(_v("TL_OVERLAP", f"experiences[{ia}]~[{ib}]",
                              f"hai công việc full-time chồng nhau {ov} tháng"))

    real_years = career_years(p, as_of)
    declared = claimed_years if claimed_years is not None else p.get("total_years")
    if declared is not None and declared - real_years > 0.75:
        out.append(_v("YEARS_INFLATED", "total_years",
                      f"khai {declared} năm, dòng thời gian chỉ có {real_years} năm"))

    for i, sk in enumerate(p.get("skills", [])):
        if sk.get("years") is not None and sk["years"] > real_years + 0.25 and real_years >= 0:
            out.append(_v("SKILL_YEARS_GT_CAREER", f"skills[{i}]",
                          f"{sk['skill']}: {sk['years']} năm > sự nghiệp {real_years} năm"))

    edus = [e for e in p.get("education", []) if e.get("end")]
    first_ft = min((month(e["start"], as_of) for _, e in ft), default=None)
    for i, ed in enumerate(edus):
        if ed.get("degree") not in ("bachelor", "college"):
            continue  # học thạc sĩ khi đang đi làm là hợp lệ
        if first_ft is not None and month(ed["end"], as_of) > first_ft + 1 and not ed.get("part_time"):
            out.append(_v("TL_EDU_AFTER_JOB", f"education[{i}].end",
                          f"tốt nghiệp {ed['end']} sau khi bắt đầu full-time {fmt(first_ft)}"))
        by = p.get("persona", {}).get("birth_year")
        if by:
            age = int(ed["end"][:4]) - by
            if not 20 <= age <= 27:
                out.append(_v("AGE_AT_GRAD", f"education[{i}].end", f"tốt nghiệp ở tuổi {age}"))

    rel = release_years()
    for i, e in enumerate(exps):
        y0 = int(str(e["start"])[:4])
        for sid in e.get("skills_used", []):
            if sid in rel and y0 < rel[sid]:
                out.append(_v("TECH_ANACHRONISM", f"experiences[{i}].skills_used",
                              f"dùng {sid} từ {y0}, trước năm ra đời {rel[sid]}"))

    edu_start = min((month(e["start"], as_of) for e in p.get("education", []) if e.get("start")),
                    default=None)
    for i, c in enumerate(p.get("certifications", [])):
        if not c.get("date"):
            continue
        d = month(c["date"], as_of)
        if d > now or (edu_start is not None and d < edu_start - 12):
            out.append(_v("CERT_DATE_INVALID", f"certifications[{i}].date",
                          f"ngày cấp {c['date']} không hợp lệ"))

    level = p.get("seniority")
    rules = seniority_rules()["levels"]
    if level in rules and p.get("origin") == "synthetic":
        lo, hi = rules[level]["min"], rules[level]["max"]
        if not (lo - 0.5 <= real_years <= hi + 1):
            out.append(_v("LEVEL_YEARS_MISMATCH", "seniority",
                          f"{level} nhưng {real_years} năm kinh nghiệm"))

    ordered = sorted(ft, key=lambda x: month(x[1]["start"], as_of))
    for (_, a), (ib, b) in zip(ordered, ordered[1:], strict=False):
        ra, rb = level_rank(a.get("level")), level_rank(b.get("level"))
        if ra is not None and rb is not None and rb - ra >= 2:
            months_in = month(a["end"], as_of) - month(a["start"], as_of)
            if months_in < 12:
                out.append(_v("TITLE_JUMP", f"experiences[{ib}].title",
                              f"từ {a.get('level')} lên {b.get('level')} sau {months_in} tháng"))
    return out


def check_design(p: dict[str, Any], jd: dict[str, Any] | None) -> list[dict[str, str]]:
    """Khớp thiết kế: S* phải đủ kỹ năng bắt buộc; P1 phải vắng các kỹ năng đã bỏ."""
    d = p.get("design", {})
    if jd is None or d.get("code") not in ("S1", "S2", "P1", "P2"):
        return []
    have = {s["skill"] for s in p.get("skills", [])}
    must = {s["skill"] for s in jd["must_skills"]} & set(d.get("must_considered", []))
    out = []
    removed = set(d.get("removed_must_skills", []))
    missing = (must - removed) - have
    if missing:
        out.append(_v("DESIGN_MISMATCH", "skills", f"{d['code']} thiếu {sorted(missing)}"))
    if removed:
        leaked = removed & have
        if leaked:
            out.append(_v("DESIGN_MISMATCH", "skills", f"{d['code']} vẫn có kỹ năng đã bỏ {sorted(leaked)}"))
    return out
