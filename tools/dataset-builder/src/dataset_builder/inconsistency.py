"""Bước F — Bộ CV kiểm thử bất nhất (inconsistency benchmark).

Ba phần TÁCH RỜI:

1. **Chèn lỗi** (``inject``): sửa hồ sơ có cấu trúc; chỉ trả về *nhật ký chèn* (đã cố làm gì). Nhật ký không
   phải nhãn.
2. **Biểu diễn được đánh giá** (``render_cv``): văn bản CV tất định, hiển thị mọi trường mà định nghĩa lỗi
   cần (ngày bắt đầu/kết thúc, loại hình công việc, số năm tự khai, số năm từng kỹ năng, ngày cấp chứng chỉ,
   ngày cập nhật CV). Bộ phát hiện chỉ được thấy văn bản này.
3. **Nhãn đúng** (``ground_truth``): áp các vị từ định nghĩa (``DEFINITIONS``) lên hồ sơ CUỐI CÙNG (sau mọi
   phép chèn) bằng đúng các giá trị đã in ra văn bản; mỗi lỗi kèm ``evidence`` = các dòng nguyên văn trong
   văn bản. ``check_observable`` khẳng định mọi evidence có mặt trong văn bản — không thì dừng.

Không có bước nào lọc bản ghi theo kết quả của một bộ phát hiện. Hiệu ứng phụ của phép chèn được GHI NHÃN
(theo định nghĩa), không bị loại bỏ. Bộ phát hiện được đánh giá bằng ``evaluate_detector`` trên tệp dự đoán
do nó tạo ra từ văn bản (lệnh ``evaluate-inconsistency --predictions``).

Loại đã bỏ: TITLE_JUMP (cấp bậc nội bộ của công việc không hiện trong văn bản — 26/28 ca không quan sát được),
CERT_DATE trước ngày đi học (không có định nghĩa kiểm chứng được), AGE_AT_GRAD / LEVEL_YEARS_MISMATCH (năm
sinh và "cấp bậc chuẩn" không có trong CV).
"""

from __future__ import annotations

import copy
import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any

from .cv_synth.rules import AS_OF, career_years, fmt, month, release_years
from .cv_synth.sampler import Context, generate_profiles
from .skills import Taxonomy


@dataclass(frozen=True)
class Definition:
    code: str
    what: str
    injected_by: str
    appears_in: str
    ground_truth: str
    detector_evidence: str


DEFINITIONS = {d.code: d for d in [
    Definition("TL_OVERLAP", "Hai công việc full-time chồng nhau > 1 tháng.",
               "Kéo dài ngày kết thúc công việc trước vào 3–8 tháng đầu của công việc sau.",
               "Dòng ngày tháng + loại hình (Full-time) của hai công việc.",
               "Vị từ trên các khoảng [bắt đầu, kết thúc) của công việc loại full-time như in ra.",
               "Hai dòng ngày tháng của hai công việc."),
    Definition("TL_EDU_AFTER_JOB", "Tốt nghiệp đại học/cao đẳng (không phải vừa học vừa làm) sau khi bắt đầu "
               "công việc full-time đầu tiên hơn 1 tháng.",
               "Dời ngày tốt nghiệp tới 6–14 tháng sau ngày bắt đầu công việc full-time đầu tiên.",
               "Dòng học vấn (bậc, ngày) + dòng ngày tháng công việc full-time đầu tiên.",
               "Vị từ trên ngày tốt nghiệp và ngày bắt đầu full-time sớm nhất như in ra.",
               "Dòng học vấn và dòng ngày tháng công việc đầu tiên."),
    Definition("YEARS_INFLATED", "Số năm kinh nghiệm tự khai ở phần tóm tắt lớn hơn tổng thời gian full-time "
               "(hợp các khoảng) hơn 0,75 năm.",
               "Tăng số năm tự khai thêm 2–5 năm.",
               "Dòng tóm tắt (số năm tự khai) + mọi dòng ngày tháng công việc.",
               "Vị từ: số tự khai − hợp các khoảng full-time > 0,75.",
               "Dòng tóm tắt; các dòng ngày tháng."),
    Definition("SKILL_YEARS_GT_CAREER", "Số năm ghi cho một kỹ năng lớn hơn tổng thời gian full-time hơn 0,25 năm.",
               "Đặt số năm của một kỹ năng = sự nghiệp + 1–3 năm.",
               "Dòng kỹ năng ('<kỹ năng> — N năm') + mọi dòng ngày tháng công việc.",
               "Vị từ: số năm kỹ năng − hợp các khoảng full-time > 0,25.",
               "Dòng kỹ năng."),
    Definition("TECH_ANACHRONISM", "Một công việc liệt kê công nghệ mà năm bắt đầu công việc sớm hơn năm phát hành "
               "công khai của công nghệ đó (bảng tech_release_years.yaml).",
               "Thêm công nghệ có trong bảng vào một công việc bắt đầu trước năm phát hành.",
               "Dòng ngày tháng + dòng 'Công nghệ sử dụng' của công việc đó.",
               "Vị từ trên năm bắt đầu như in ra và bảng năm phát hành (dữ kiện bên ngoài, xem bảng).",
               "Dòng ngày tháng và dòng công nghệ của công việc."),
    Definition("CERT_DATE_FUTURE", "Ngày cấp chứng chỉ sau ngày cập nhật CV.",
               "Đặt ngày cấp 3–12 tháng sau ngày cập nhật CV (chỉ với chứng chỉ đã có trong hồ sơ).",
               "Dòng chứng chỉ (ngày cấp) + dòng 'Cập nhật CV'.",
               "Vị từ: ngày cấp > ngày cập nhật CV như in ra.",
               "Dòng chứng chỉ và dòng ngày cập nhật."),
]}
ERROR_CODES = list(DEFINITIONS)
# công nghệ phổ biến dùng khi hồ sơ không có sẵn công nghệ nào để gây lỗi lệch thời đại
_COMMON_TECH = ("kubernetes", "docker", "flutter", "nestjs", "fastapi", "nextjs", "react", "typescript")

# ------------------------------------------------------------------------------------------
# Biểu diễn được đánh giá
# ------------------------------------------------------------------------------------------
_L = {
    "vi": {"updated": "Cập nhật CV", "summary": "Tóm tắt", "claim": "{y} năm kinh nghiệm làm việc full-time, "
           "vị trí {h}.", "exp": "Kinh nghiệm làm việc", "tech": "Công nghệ sử dụng", "edu": "Học vấn",
           "cert": "Chứng chỉ", "issued": "cấp", "skills": "Kỹ năng", "years": "năm", "present": "nay",
           "types": {"full_time": "Full-time", "part_time": "Bán thời gian", "freelance": "Freelance",
                     "internship": "Thực tập"},
           "degree": {"bachelor": "Cử nhân/Kỹ sư", "college": "Cao đẳng", "master": "Thạc sĩ"},
           "part_time_edu": "(vừa học vừa làm)"},
    "en": {"updated": "CV updated", "summary": "Summary", "claim": "{y} years of full-time experience as {h}.",
           "exp": "Work Experience", "tech": "Technologies", "edu": "Education", "cert": "Certifications",
           "issued": "issued", "skills": "Skills", "years": "years", "present": "Present",
           "types": {"full_time": "Full-time", "part_time": "Part-time", "freelance": "Freelance",
                     "internship": "Internship"},
           "degree": {"bachelor": "Bachelor", "college": "College", "master": "Master"},
           "part_time_edu": "(part-time)"},
}


def _num(x: float) -> str:
    return f"{float(x):g}"


@dataclass
class Rendered:
    text: str
    lines: dict[str, str]  # khóa trường -> dòng nguyên văn trong văn bản


def render_cv(p: dict[str, Any], tax: Taxonomy, as_of: str = AS_OF) -> Rendered:
    L = _L["en" if p["render"]["language"] == "en" else "vi"]
    lines: dict[str, str] = {}
    out = ["# [NAME]"]

    def put(key: str, line: str) -> None:
        lines[key] = line
        out.append(line)

    put("as_of", f"{L['updated']}: {as_of}")
    out += ["", f"## {L['summary']}"]
    put("total_years", L["claim"].format(y=_num(p["total_years"]), h=p["headline"]))
    out += ["", f"## {L['exp']}"]
    for i, e in enumerate(p["experiences"]):
        out.append(f"### {e['title']} — {e['company']}")
        end = L["present"] if e["end"] == "present" else e["end"]
        put(f"experiences[{i}].dates", f"{e['start']} – {end} | {L['types'][e.get('type', 'full_time')]}")
        if e.get("skills_used"):
            put(f"experiences[{i}].skills_used",
                f"- {L['tech']}: " + ", ".join(tax.skills[s].label for s in e["skills_used"]))
    out += ["", f"## {L['edu']}"]
    for i, ed in enumerate(p["education"]):
        pt = f" {L['part_time_edu']}" if ed.get("part_time") else ""
        put(f"education[{i}]", f"- {L['degree'].get(ed['degree'], ed['degree'])} {ed['major']} — {ed['school']} | "
                               f"{ed['start']} – {ed['end']}{pt}")
    if p["certifications"]:
        out += ["", f"## {L['cert']}"]
        for i, c in enumerate(p["certifications"]):
            put(f"certifications[{i}]", f"- {tax.skills[c['skill']].label} — {L['issued']} {c['date']}")
    if p["skills"]:
        out += ["", f"## {L['skills']}"]
        for i, s in enumerate(p["skills"]):
            put(f"skills[{i}]", f"- {tax.skills[s['skill']].label} — {_num(s['years'])} {L['years']}")
    return Rendered("\n".join(out) + "\n", lines)


# ------------------------------------------------------------------------------------------
# Nhãn đúng = vị từ định nghĩa trên hồ sơ cuối cùng
# ------------------------------------------------------------------------------------------
def _ft(p: dict[str, Any]) -> list[int]:
    idx = [i for i, e in enumerate(p["experiences"]) if e.get("type", "full_time") == "full_time"]
    return sorted(idx, key=lambda i: month(p["experiences"][i]["start"]))


def ground_truth(p: dict[str, Any], r: Rendered, as_of: str = AS_OF) -> list[dict[str, Any]]:
    exps = p["experiences"]
    ft = _ft(p)
    errs: list[dict[str, Any]] = []

    def add(code: str, field: str, keys: list[str]) -> None:
        errs.append({"code": code, "field": field, "evidence": [r.lines[k] for k in keys]})

    for a in range(len(ft)):
        for b in range(a + 1, len(ft)):
            ia, ib = ft[a], ft[b]
            ov = min(month(exps[ia]["end"], as_of), month(exps[ib]["end"], as_of)) - max(
                month(exps[ia]["start"], as_of), month(exps[ib]["start"], as_of))
            if ov > 1:
                add("TL_OVERLAP", f"experiences[{ia}]~[{ib}]",
                    [f"experiences[{ia}].dates", f"experiences[{ib}].dates"])
    if ft:
        first = ft[0]
        for i, ed in enumerate(p["education"]):
            if ed["degree"] in ("bachelor", "college") and not ed.get("part_time") \
                    and month(ed["end"], as_of) > month(exps[first]["start"], as_of) + 1:
                add("TL_EDU_AFTER_JOB", f"education[{i}].end", [f"education[{i}]", f"experiences[{first}].dates"])
    career = career_years(p, as_of)
    dates = [f"experiences[{i}].dates" for i in ft]
    if float(p["total_years"]) - career > 0.75:
        add("YEARS_INFLATED", "total_years", ["total_years", *dates])
    for i, s in enumerate(p["skills"]):
        if float(s["years"]) - career > 0.25:
            add("SKILL_YEARS_GT_CAREER", f"skills[{i}]", [f"skills[{i}]"])
    rel = release_years()
    for i, e in enumerate(exps):
        for sid in e.get("skills_used", []):
            if sid in rel and int(e["start"][:4]) < rel[sid]:
                add("TECH_ANACHRONISM", f"experiences[{i}].skills_used:{sid}",
                    [f"experiences[{i}].dates", f"experiences[{i}].skills_used"])
    for i, c in enumerate(p["certifications"]):
        if month(c["date"], as_of) > month(as_of):
            add("CERT_DATE_FUTURE", f"certifications[{i}].date", [f"certifications[{i}]", "as_of"])
    return errs


class NotObservableError(AssertionError):
    """Nhãn tham chiếu thông tin không có trong văn bản được đánh giá."""


def check_observable(text: str, errors: list[dict[str, Any]]) -> None:
    for e in errors:
        for ev in e["evidence"]:
            if ev not in text:
                raise NotObservableError(f"{e['code']}: dòng bằng chứng không có trong văn bản: {ev!r}")


# ------------------------------------------------------------------------------------------
# Chèn lỗi (chỉ sửa hồ sơ + ghi nhật ký; không tạo nhãn)
# ------------------------------------------------------------------------------------------
def recompute(p: dict[str, Any]) -> None:
    p["total_years"] = career_years(p)
    for sk in p["skills"]:
        used = {"experiences": [e for e in p["experiences"] if sk["skill"] in e.get("skills_used", [])]}
        sk["years"] = round(career_years(used), 1)


def inject(p: dict[str, Any], code: str, rng: random.Random, as_of: str = AS_OF) -> dict[str, Any] | None:
    """Chèn một lỗi vào hồ sơ (sửa tại chỗ). Trả về nhật ký {code, target} hoặc None nếu không khả thi."""
    exps = p["experiences"]
    ft = _ft(p)
    now = month(as_of)
    if code == "TL_OVERLAP":
        if len(ft) < 2:
            return None
        k = rng.randrange(len(ft) - 1)
        a, b = exps[ft[k]], exps[ft[k + 1]]
        new_end = min(month(b["start"]) + rng.randint(3, 8), now - 1)
        if new_end - month(b["start"]) < 3:
            return None
        a["end"] = fmt(new_end)
        recompute(p)
        return {"code": code, "target": f"experiences[{ft[k]}]~[{ft[k + 1]}]"}
    if code == "TL_EDU_AFTER_JOB":
        if not ft or not p["education"] or p["education"][0]["degree"] not in ("bachelor", "college"):
            return None
        new_end = month(exps[ft[0]]["start"]) + rng.randint(6, 14)
        if new_end >= now:
            return None
        p["education"][0]["end"] = fmt(new_end)
        return {"code": code, "target": "education[0].end"}
    if code == "YEARS_INFLATED":
        real = career_years(p)
        if real < 0.5:
            return None
        p["total_years"] = round(real + rng.choice([2, 3, 4, 5]), 1)
        return {"code": code, "target": "total_years"}
    if code == "SKILL_YEARS_GT_CAREER":
        if not p["skills"]:
            return None
        k = rng.randrange(len(p["skills"]))
        p["skills"][k]["years"] = round(career_years(p) + rng.choice([1, 2, 3]), 1)
        return {"code": code, "target": f"skills[{k}]"}
    if code == "TECH_ANACHRONISM":
        rel = release_years()
        own = {s["skill"] for s in p["skills"]}
        options = [(i, sid) for i, e in enumerate(exps) for sid, y in sorted(rel.items())
                   if int(e["start"][:4]) < y and sid not in e.get("skills_used", [])]
        pool = [(i, s) for i, s in options if s in own] or [(i, s) for i, s in options if s in _COMMON_TECH]
        if not pool:
            return None
        i, sid = rng.choice(pool)
        exps[i].setdefault("skills_used", []).append(sid)
        if sid not in own:
            p["skills"].append({"skill": sid, "years": 0, "level": "intermediate"})
        recompute(p)
        return {"code": code, "target": f"experiences[{i}].skills_used:{sid}"}
    if code == "CERT_DATE_FUTURE":
        if not p["certifications"]:
            return None  # không bịa thêm chứng chỉ chỉ để có chỗ chèn lỗi
        bad = fmt(now + rng.randint(3, 12))
        k = rng.randrange(len(p["certifications"]))
        p["certifications"][k]["date"] = bad
        return {"code": code, "target": f"certifications[{k}].date"}
    raise ValueError(code)


# ------------------------------------------------------------------------------------------
# Ca "trông như lỗi nhưng hợp lệ"
# ------------------------------------------------------------------------------------------
HARD_NEGATIVE_KINDS = ["parallel_part_time", "master_while_working", "freelance_overlap", "career_gap"]


def hard_negative(p: dict[str, Any], kind: str, rng: random.Random, as_of: str = AS_OF) -> bool:
    exps = p["experiences"]
    ft = _ft(p)
    now = month(as_of)
    vi = p["render"]["language"] != "en"
    if kind == "parallel_part_time" and ft:
        s = month(exps[ft[-1]]["start"]) + 2
        exps.insert(0, {"title": "Giảng viên thỉnh giảng" if vi else "Guest Lecturer",
                        "company": "Trung tâm Đào tạo (giả lập)" if vi else "Training Center (fictional)",
                        "start": fmt(s), "end": fmt(min(s + 10, now)), "type": "part_time", "skills_used": []})
        return s < now
    if kind == "master_while_working" and ft:
        s = month(exps[ft[-1]]["start"]) + 3
        p["education"].append({"degree": "master", "major": "Hệ thống Thông tin" if vi else "Information Systems",
                               "school": "Viện Sau đại học (giả lập)" if vi else "Graduate School (fictional)",
                               "start": fmt(s), "end": fmt(s + 24), "part_time": True,
                               "expected": s + 24 > now})
        return s < now
    if kind == "freelance_overlap" and ft:
        s = month(exps[ft[-1]]["start"]) + 1
        exps.insert(0, {"title": "Freelance", "company": "Tự do" if vi else "Self-employed", "start": fmt(s),
                        "end": fmt(min(s + 8, now)), "type": "freelance", "skills_used": []})
        return s < now
    if kind == "career_gap" and len(ft) >= 2:
        # khoảng nghỉ 12 tháng — dời các công việc cũ và học vấn sớm hơn 1 năm
        for i in ft[:-1]:
            exps[i]["start"] = fmt(month(exps[i]["start"]) - 12)
            exps[i]["end"] = fmt(month(exps[i]["end"]) - 12)
        for ed in p["education"]:
            ed["start"], ed["end"] = fmt(month(ed["start"]) - 12), fmt(month(ed["end"]) - 12)
        recompute(p)
        return True
    return False


# ------------------------------------------------------------------------------------------
# Lắp bộ dữ liệu
# ------------------------------------------------------------------------------------------
RENDERER = "inconsistency_renderer_v1"
MIN_SUPPORT = 20


def _record(p: dict[str, Any], variant: str, injections: list[dict[str, Any]],
            ctx: Context) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    r = render_cv(p, ctx.tax, ctx.as_of)
    errs = ground_truth(p, r, ctx.as_of)
    check_observable(r.text, errs)
    p = {**p, "set": "inconsistency", "variant": variant}
    text = {"cv_id": p["cv_id"], "origin": "synthetic", "verbalizer": RENDERER, "as_of": ctx.as_of, "text": r.text}
    label = {"cv_id": p["cv_id"], "variant": variant, "errors": errs, "injections": injections}
    return p, text, label


def build_inconsistency_set(ctx: Context, *, n_clean: int = 150, n_hard_neg: int = 20, seed: int = 4242,
                            exclude_jds: set[str] | frozenset[str] = frozenset()
                            ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]],
                                       dict[str, Any]]:
    """Trả về (profiles, texts, labels, report). Nhãn chính thức = ``labels[*].errors`` (vị từ định nghĩa)."""
    rng = random.Random(seed)
    jd_ids = sorted(j for j, d in ctx.jds.items() if len(d["must_skills"]) >= 3 and j not in exclude_jds)
    rng.shuffle(jd_ids)
    plan = [{"cv_id": f"inc_{i + 1:04d}", "code": "S1", "target_jd": jid, "source_jd": jid,
             "intended_label": None, "purpose": "inconsistency",
             "language": "vi" if rng.random() < 0.7 else "en",
             "length": rng.choice(["short", "medium", "medium", "long"]),
             "template": "t01_classic_one_column", "naming_style": "as_listed", "seed": seed * 1000 + i}
            for i, jid in enumerate(jd_ids[: n_clean + n_hard_neg])]
    base_profiles, gen_rep = generate_profiles(plan, ctx)
    profiles: list[dict[str, Any]] = []
    texts: list[dict[str, Any]] = []
    labels: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    clean_base = base_profiles[:n_clean]

    def keep(rec: tuple[dict[str, Any], dict[str, Any], dict[str, Any]]) -> None:
        for lst, x in zip((profiles, texts, labels), rec, strict=True):
            lst.append(x)

    for p in clean_base:
        rec = _record(copy.deepcopy(p), "clean", [], ctx)
        if rec[2]["errors"]:
            counts["clean_candidate_has_errors_relabelled"] += 1
            rec[2]["variant"] = "injected"  # theo định nghĩa nó có lỗi → ghi nhãn đúng, không giả vờ sạch
        keep(rec)

    for p in clean_base:
        q = copy.deepcopy(p)
        q["cv_id"] = p["cv_id"].replace("inc_", "incE_")
        n_err = 1 if rng.random() < 0.7 else 2
        ranked = sorted(ERROR_CODES, key=lambda c: (counts[f"injected:{c}"], rng.random()))
        log: list[dict[str, Any]] = []
        for code in ranked:
            if len(log) >= n_err:
                break
            entry = inject(q, code, rng, ctx.as_of)
            if entry:
                log.append(entry)
        if not log:
            counts["no_feasible_injection"] += 1
            continue
        rec = _record(q, "injected", log, ctx)
        gt = {e["code"] for e in rec[2]["errors"]}
        for e in log:
            counts[f"injected:{e['code']}"] += 1
            if e["code"] not in gt:
                counts[f"injection_masked:{e['code']}"] += 1  # phép chèn sau làm mất lỗi — nhãn theo định nghĩa
        for c in gt - {e["code"] for e in log}:
            counts[f"side_effect_labelled:{c}"] += 1
        if not gt:
            rec[2]["variant"] = "clean"
        keep(rec)

    for i, p in enumerate(base_profiles[n_clean:]):
        q = copy.deepcopy(p)
        kind = HARD_NEGATIVE_KINDS[i % len(HARD_NEGATIVE_KINDS)]
        if not hard_negative(q, kind, rng, ctx.as_of):
            counts[f"hard_negative_not_applicable:{kind}"] += 1
            continue
        q["cv_id"] = p["cv_id"].replace("inc_", "incH_")
        rec = _record(q, f"hard_negative:{kind}", [], ctx)
        if rec[2]["errors"]:
            counts[f"hard_negative_invalid:{kind}"] += 1  # biến đổi tạo lỗi thật → không phải ca âm khó, bỏ
            continue
        counts[f"hard_negative:{kind}"] += 1
        keep(rec)

    errors_by_code = Counter(e["code"] for lb in labels for e in lb["errors"])
    report = {
        "n_profiles": len(profiles),
        "by_variant": dict(Counter(lb["variant"].split(":")[0] for lb in labels)),
        "cvs_with_errors": sum(1 for lb in labels if lb["errors"]),
        "ground_truth_errors_by_code": {c: errors_by_code.get(c, 0) for c in ERROR_CODES},
        "construction": dict(counts),
        "base_generation_failures": gen_rep["counts"].get("failed", 0),
        "definitions": {c: vars(d) for c, d in DEFINITIONS.items()},
        "representation": f"{RENDERER} (văn bản tất định, không qua LLM)",
    }
    return profiles, texts, labels, report


# ------------------------------------------------------------------------------------------
# Đánh giá một bộ phát hiện (dự đoán từ văn bản)
# ------------------------------------------------------------------------------------------
def evaluate_detector(predictions: dict[str, list[dict[str, Any]]], labels: list[dict[str, Any]]) -> dict[str, Any]:
    """predictions: cv_id -> [{code, ...}]. Tính theo (CV, mã lỗi). CV không có trong dự đoán = dự đoán rỗng."""
    unknown = set(predictions) - {lb["cv_id"] for lb in labels}
    if unknown:
        raise ValueError(f"Dự đoán cho cv_id không có trong bộ nhãn: {sorted(unknown)[:5]}")
    tp: Counter[str] = Counter()
    fp: Counter[str] = Counter()
    fn: Counter[str] = Counter()
    clean_total = clean_flagged = 0
    by_variant: dict[str, Counter[str]] = defaultdict(Counter)
    for lb in labels:
        pred_codes = {x["code"] for x in predictions.get(lb["cv_id"], []) if x.get("code") in DEFINITIONS}
        gold_codes = {e["code"] for e in lb["errors"]}
        for c in pred_codes & gold_codes:
            tp[c] += 1
        for c in pred_codes - gold_codes:
            fp[c] += 1
        for c in gold_codes - pred_codes:
            fn[c] += 1
        if not gold_codes:
            clean_total += 1
            clean_flagged += int(bool(pred_codes))
            by_variant[lb["variant"]]["flagged" if pred_codes else "ok"] += 1

    def prf(t: int, p: int, n: int) -> dict[str, Any]:
        pr = t / (t + p) if t + p else None
        rc = t / (t + n) if t + n else None
        f1 = (2 * pr * rc / (pr + rc) if pr + rc else 0.0) if pr is not None and rc is not None else None
        return {"precision": None if pr is None else round(pr, 4), "recall": None if rc is None else round(rc, 4),
                "f1": None if f1 is None else round(f1, 4), "tp": t, "fp": p, "fn": n}

    per_code = {}
    for c in ERROR_CODES:
        m = prf(tp[c], fp[c], fn[c])
        m["support"] = tp[c] + fn[c]
        m["reportable"] = m["support"] >= MIN_SUPPORT  # quá ít ca thì không báo cáo chỉ số riêng cho mã lỗi
        per_code[c] = m
    return {"per_code": per_code, "min_support": MIN_SUPPORT,
            "micro": prf(sum(tp.values()), sum(fp.values()), sum(fn.values())),
            "fpr_on_clean_cvs": round(clean_flagged / clean_total, 4) if clean_total else None,
            "clean_by_variant": {k: dict(v) for k, v in by_variant.items()},
            "n_predicted_cvs": len(predictions), "n_labelled_cvs": len(labels)}
