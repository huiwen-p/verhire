"""E1–E4 — Ma trận phủ, bộ lấy mẫu hồ sơ CV có cấu trúc và vòng sinh-kiểm tra.

Hồ sơ được sinh trước ở dạng JSON (kiểm soát kỹ năng, số năm, cấp bậc), chỉ sau đó mới diễn đạt
thành văn bản (verbalize.py). Mọi lựa chọn ngẫu nhiên đi qua ``random.Random(seed)`` của từng CV.
"""

from __future__ import annotations

import random
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any

from ..companies import normalize_company
from ..extract import level_rank, seniority_from_years, seniority_rules
from ..normalize import fold
from ..relevance import expected_label
from ..skills import Taxonomy
from . import catalog as C
from .rules import AS_OF, check_design, check_profile, fmt, month, release_years

DESIGN_LABEL = {"S1": 2, "S2": 2, "P1": 1, "P2": 1, "N1": None, "N2": 0, "N3": 0}
LENGTHS = (("short", 0.3), ("medium", 0.5), ("long", 0.2))
N_JOBS = {"intern": (0, 0), "fresher": (0, 1), "junior": (1, 2), "middle": (2, 3), "senior": (2, 4),
          "lead": (3, 4), "manager": (3, 5)}
LEVELS = ["intern", "fresher", "junior", "middle", "senior", "lead", "manager"]


def _seed(*parts: Any) -> int:
    return zlib.crc32("|".join(str(p) for p in parts).encode())


def _weighted(rng: random.Random, items: list[Any], weights: list[float]) -> Any:
    return rng.choices(items, weights=weights, k=1)[0]


@dataclass
class Context:
    tax: Taxonomy
    jds: dict[str, dict[str, Any]]
    role_skill_freq: dict[str, Counter[str]] = field(default_factory=dict)
    blocked_companies: set[str] = field(default_factory=set)
    global_seed: int = 2027
    as_of: str = AS_OF

    @classmethod
    def build(cls, tax: Taxonomy, docs: list[dict[str, Any]], *, blocked_companies: set[str],
              global_seed: int = 2027) -> Context:
        freq: dict[str, Counter[str]] = defaultdict(Counter)
        for d in docs:
            freq[d["role_family"]].update(
                s["skill"] for s in d["must_skills"] + d["nice_skills"]
                if tax.skills[s["skill"]].kind == "skill")
        return cls(tax=tax, jds={d["jd_id"]: d for d in docs}, role_skill_freq=dict(freq),
                   blocked_companies=blocked_companies, global_seed=global_seed)


# ------------------------------------------------------------------------------------------
# E1 — ma trận phủ
# ------------------------------------------------------------------------------------------
def build_design_plan(queries: list[dict[str, Any]], ctx: Context, *, n_n1: int = 40,
                      n_n2: int = 10, n_n3: int = 10, vi_share: float = 0.7) -> list[dict[str, Any]]:
    rng = random.Random(ctx.global_seed)
    plan: list[dict[str, Any]] = []
    query_ids = {q["jd_id"] for q in queries}

    level_of = {q["jd_id"]: (q.get("seniority") or None, q.get("seniority_basis") or None) for q in queries}

    def spec(code: str, target: str | None, source: str | None, k: int) -> dict[str, Any]:
        r = random.Random(_seed(ctx.global_seed, code, target, source, k))
        length = _weighted(r, [x for x, _ in LENGTHS], [w for _, w in LENGTHS])
        lvl, basis = level_of.get(target, (None, None)) if target else (None, None)
        return {"code": code, "target_jd": target, "source_jd": source,
                "intended_label": DESIGN_LABEL[code], "target_level": lvl, "target_level_basis": basis,
                "language": "vi" if r.random() < vi_share else "en",
                "length": length, "template": r.choice(C.TEMPLATES),
                # S2: ứng viên tự gọi tên công nghệ theo cách của mình (không lấy từ danh mục kỹ năng)
                "naming_style": "own_words" if code == "S2" else "as_listed"}

    for q in queries:
        for code in ("S1", "S2", "P1", "P2"):
            plan.append(spec(code, q["jd_id"], q["jd_id"], 0))

    # N1 — vai trò lân cận: CV "đúng" cho một JD KHÁC (không phải truy vấn) thuộc nhánh lân cận
    by_role: dict[str, list[str]] = defaultdict(list)
    for jid, d in sorted(ctx.jds.items()):
        if jid not in query_ids and len(d["must_skills"]) >= 3:
            by_role[d["role_family"]].append(jid)
    qs = list(queries)
    rng.shuffle(qs)
    for k in range(n_n1):
        q = qs[k % len(qs)]
        adj = [r for r in C.ADJACENT_ROLES.get(q["role_family"], []) if by_role.get(r)]
        if not adj:
            continue
        src = rng.choice(by_role[rng.choice(adj)])
        plan.append(spec("N1", q["jd_id"], src, k))
    for k in range(n_n2):
        q = qs[(k * 7) % len(qs)]
        plan.append(spec("N2", q["jd_id"], q["jd_id"], k))
    for k in range(n_n3):
        plan.append(spec("N3", None, None, k))
    for i, p in enumerate(plan):
        p["cv_id"] = f"syn_{i + 1:04d}"
        p["seed"] = _seed(ctx.global_seed, p["cv_id"], p["code"], p["target_jd"])
    return plan


# ------------------------------------------------------------------------------------------
# E3 — bộ lấy mẫu
# ------------------------------------------------------------------------------------------
def _hard(ctx: Context, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [s for s in items if ctx.tax.skills[s["skill"]].kind == "skill"]


def _target_years(jd: dict[str, Any], level: str, rng: random.Random) -> float:
    rules = seniority_rules()["levels"]
    lo, hi = rules[level]["min"], rules[level]["max"]
    if jd.get("years_min") is not None:
        ymin = float(jd["years_min"])
        ymax = float(jd["years_max"]) if jd.get("years_max") is not None else ymin + 2.5
        lvl_max = hi
        lo, hi = max(lo, ymin), min(hi, max(ymax, ymin + 0.5))
        if lo > hi:
            # JD ghi cấp bậc cao nhưng khoảng năm thấp (vd. "Manager, 3–5 năm"): giữ số năm khớp CẤP BẬC
            # (vẫn ≥ years_min) — vượt years_max không bị hướng dẫn trừ điểm, lệch cấp bậc thì có
            lo, hi = lo, min(lvl_max, lo + 1.5)
    y = rng.uniform(lo, hi) if hi > lo else lo
    y = min(y, rules[level]["max"])
    return round(y * 2) / 2  # làm tròn 0,5 năm


def _level_for(jd: dict[str, Any], years: float) -> str:
    lv = jd.get("seniority")
    if lv in LEVELS:
        rules = seniority_rules()["levels"][lv]
        if rules["min"] - 0.5 <= years <= rules["max"] + 1:
            return lv
    return seniority_from_years(years) or "middle"


def _background(ctx: Context, role: str, exclude: set[str], rng: random.Random, k: int) -> list[str]:
    freq = ctx.role_skill_freq.get(role, Counter())
    cands = [(s, c) for s, c in freq.most_common(40) if s not in exclude]
    out: list[str] = []
    while cands and len(out) < k:
        s = _weighted(rng, [x for x, _ in cands], [c for _, c in cands])
        out.append(s)
        cands = [(x, c) for x, c in cands if x != s]
    return out


def _excluded_by(ctx: Context, removed: set[str]) -> set[str]:
    """Kỹ năng đã bỏ + các kỹ năng gần (cha/con/liên quan) để P1 không 'lén' bù lại."""
    out = set(removed)
    for sid, sk in ctx.tax.skills.items():
        for r in removed:
            if r in sk.related or r in sk.parents or sid in ctx.tax.skills[r].related \
                    or sid in ctx.tax.skills[r].parents:
                out.add(sid)
    return out


def _with_family(ctx: Context, removed: list[str], must: list[str]) -> list[str]:
    """Bỏ một kỹ năng thì bỏ luôn kỹ năng cha/con của nó trong danh sách bắt buộc
    (bỏ 'SQL' mà giữ 'SQL Server' thì người gán vẫn coi là có SQL)."""
    out = set(removed)
    for r in removed:
        for s in must:
            sk, rk = ctx.tax.skills[s], ctx.tax.skills[r]
            if r in sk.parents or s in rk.parents:
                out.add(s)
    return sorted(out)


def _clear_triggers(ctx: Context, rng: random.Random, lang: str, role: str, removed: list[str],
                    jobs: list[dict[str, Any]], edu: dict[str, Any], certs: list[dict[str, Any]]) -> None:
    """Tên công ty, chuyên ngành, chứng chỉ không được 'gợi' lại kỹ năng đã bỏ
    (ví dụ bỏ telecom_general mà công ty tên 'Công ty CP Viễn thông …', bỏ networking mà chuyên ngành
    'Mạng máy tính', bỏ Juniper mà vẫn có chứng chỉ JNCIA)."""
    if not removed:
        return
    banned = _excluded_by(ctx, set(removed))

    def triggers(text: str) -> bool:
        return any(sid in banned for sid, _ in ctx.tax.match_line(text))

    for j in jobs:
        tries = 0
        while triggers(j["company"]) and tries < 30:
            j["company"] = _company(ctx, rng, lang, role)
            tries += 1
    if triggers(edu["major"]):
        for key in ("information_technology", "computer_science", "software_engineering", "information_systems"):
            cand = C.MAJORS[key][1 if lang == "en" else 0]
            if not triggers(cand):
                edu["major"], edu["major_key"] = cand, key
                break
    certs[:] = [c for c in certs if c["skill"] not in banned
                and not triggers(ctx.tax.skills[c["skill"]].label)]


def _company(ctx: Context, rng: random.Random, lang: str, role: str) -> str:
    for _ in range(50):
        b = C.brand(rng)
        if role in ("it_support", "system_infra", "network", "security") and rng.random() < 0.45 \
                and lang == "vi":
            name = rng.choice(C.COMPANY_ENTERPRISE_VI).format(b=b)
        elif lang == "en" and rng.random() < 0.6:
            name = rng.choice(C.COMPANY_TYPES_EN).format(b=b)
        else:
            name = rng.choice(C.COMPANY_TYPES_VI).format(b=b)
        if normalize_company(name) not in ctx.blocked_companies:
            return name
    raise RuntimeError("không sinh được tên công ty hư cấu không trùng")


def _persona(rng: random.Random, jd: dict[str, Any] | None) -> dict[str, Any]:
    gender = "male" if rng.random() < 0.5 else "female"
    sur = _weighted(rng, C.SURNAMES, C.SURNAME_WEIGHTS)
    mid = rng.choice(C.MIDDLE_MALE if gender == "male" else C.MIDDLE_FEMALE)
    given = rng.choice(C.GIVEN_MALE if gender == "male" else C.GIVEN_FEMALE)
    city = _weighted(rng, C.CITIES, C.CITY_WEIGHTS)
    if jd and jd.get("location") and rng.random() < 0.7:
        loc = jd["location"][0]
        city = next((c for c in C.CITIES if fold(c) in fold(loc)), city)
    return {"name": f"{sur} {mid} {given}", "gender": gender, "city": city}


def _title(role: str, level: str, lang: str, rng: random.Random, idx: int | None = None) -> str:
    vi, en = C.ROLE_TITLES.get(role, C.ROLE_TITLES["other_it"])[
        idx if idx is not None else rng.randrange(len(C.ROLE_TITLES.get(role, C.ROLE_TITLES["other_it"])))]
    pv, pe = C.LEVEL_PREFIX.get(level, ("", ""))
    if lang == "en":
        return f"{pe} {en}".strip()
    if level == "senior" and rng.random() < 0.5:
        return f"{vi} cấp cao"
    if level in C.VI_LEVEL_SUFFIX:
        return f"{vi} {C.VI_LEVEL_SUFFIX[level]}"  # CV tiếng Việt vẫn ghi cấp bậc (Junior/Fresher/Senior)
    return f"{pv} {vi}".strip() if pv else vi


def _timeline(years: float, level: str, rng: random.Random, as_of: str) -> list[dict[str, Any]]:
    """Danh sách công việc (cũ -> mới) có tổng full-time = years (tháng)."""
    total = int(round(years * 12))
    lo, hi = N_JOBS[level]
    n = rng.randint(lo, hi) if hi else 0
    n = max(1 if total >= 6 else 0, min(n, total // 8 if total >= 8 else 1))
    if total < 3:
        n = 0
    jobs: list[dict[str, Any]] = []
    now = month(as_of)
    if n == 0:
        return jobs
    # chia tổng tháng thành n đoạn, mỗi đoạn >= 6 tháng (trừ khi tổng nhỏ)
    cuts = sorted(rng.sample(range(1, total), n - 1)) if n > 1 else []
    durs = [b - a for a, b in zip([0, *cuts], [*cuts, total], strict=True)]
    while any(d < 6 for d in durs) and len(durs) > 1:
        i = durs.index(min(durs))
        d = durs.pop(i)
        durs[i - 1 if i > 0 else 0] += d
    gaps = [rng.choice([0, 0, 1, 2, 3]) for _ in durs]
    end = now if rng.random() < 0.85 else now - rng.randint(1, 3)
    current = end == now
    spans = []
    for d, g in zip(reversed(durs), reversed(gaps), strict=True):
        start = end - d
        spans.append((start, end))
        end = start - g
    spans.reverse()
    for k, (s, e) in enumerate(spans):
        jobs.append({"start": fmt(s), "end": "present" if (current and k == len(spans) - 1) else fmt(e),
                     "type": "full_time"})
    return jobs


def _assign_skills(jobs: list[dict[str, Any]], core: list[str], other: list[str],
                   rng: random.Random) -> None:
    rel = release_years()
    if not jobs:
        return
    for j in jobs:
        j["skills_used"] = []
    last = len(jobs) - 1
    for s in core:
        jobs[last]["skills_used"].append(s)
        # dùng liên tục từ một công việc trước đó (xác suất giảm dần)
        k = last - 1
        while k >= 0 and rng.random() < 0.6:
            jobs[k]["skills_used"].append(s)
            k -= 1
    for s in other:
        jobs[rng.randrange(len(jobs))]["skills_used"].append(s)
    # bỏ công nghệ khỏi công việc bắt đầu trước năm ra đời (giữ ở công việc sau)
    for j in jobs:
        y0 = int(j["start"][:4])
        keep = [s for s in j["skills_used"] if not (s in rel and y0 < rel[s])]
        dropped = set(j["skills_used"]) - set(keep)
        j["skills_used"] = keep
        if dropped and j is not jobs[last]:
            for s in dropped:
                if s not in jobs[last]["skills_used"]:
                    jobs[last]["skills_used"].append(s)


def _skill_years(jobs: list[dict[str, Any]], sid: str, as_of: str) -> float:
    months = sum(month(j["end"], as_of) - month(j["start"], as_of)
                 for j in jobs if sid in j.get("skills_used", []) and j["type"] == "full_time")
    return round(months / 12, 1)


def _lang_req(jd: dict[str, Any], lang: str) -> dict[str, Any] | None:
    return next((x for x in jd.get("languages", []) if x["lang"] == lang and x["required"]), None)


def _english(jd: dict[str, Any] | None, rng: random.Random, weaker: bool) -> dict[str, Any] | None:
    req = _lang_req(jd, "english") if jd else None
    if weaker:
        return {"lang": "en", "level": "basic", "evidence": rng.choice(["Đọc hiểu cơ bản", "TOEIC 400"])}
    if req and req.get("score"):
        if req["level"] == "toeic":
            v = max(int(req["score"]), 450) + rng.choice([0, 30, 60, 100])
            return {"lang": "en", "level": "good", "evidence": f"TOEIC {min(v, 990)}"}
        if req["level"] == "ielts":
            v = float(str(req["score"]).replace(",", ".")) + rng.choice([0, 0.5])
            return {"lang": "en", "level": "good", "evidence": f"IELTS {v:.1f}"}
    if req or rng.random() < 0.7:
        lvl = rng.choice(["intermediate", "good", "good", "fluent"]) if req else rng.choice(
            ["basic", "intermediate", "good"])
        ev = {"basic": "Đọc hiểu tài liệu kỹ thuật", "intermediate": "TOEIC 650",
              "good": rng.choice(["TOEIC 780", "IELTS 6.5", "Giao tiếp tốt"]),
              "fluent": rng.choice(["IELTS 7.5", "Thành thạo"])}[lvl]
        return {"lang": "en", "level": lvl, "evidence": ev}
    return None


def _education(jd: dict[str, Any] | None, role: str, first_start: int, rng: random.Random,
               lang: str, student: bool, as_of: str) -> dict[str, Any]:
    fields = (jd or {}).get("education", {}) or {}
    cands = [f for f in fields.get("fields", []) if f in C.MAJORS and f != "business_economics"]
    major_key = rng.choice(cands) if cands else C.DEFAULT_MAJOR_BY_ROLE.get(role, "information_technology")
    degree = "college" if fields.get("level") == "college" and rng.random() < 0.3 else "bachelor"
    years = 3 if degree == "college" else rng.choice([4, 4, 4, 5])
    if student:
        end = month(as_of) + rng.randint(3, 9)
    else:
        end = first_start - rng.randint(0, 5)
    start = end - years * 12 + 3
    if lang == "en":
        tmpl = [t for t in C.SCHOOL_TYPES_EN if ("College" in t) == (degree == "college")]
    else:
        tmpl = [t for t in C.SCHOOL_TYPES if ("Cao đẳng" in t) == (degree == "college")]
    return {"degree": degree, "major": C.MAJORS[major_key][1 if lang == "en" else 0],
            "major_key": major_key, "school": rng.choice(tmpl).format(p=C.place(rng, lang)),
            "start": fmt(start), "end": fmt(end), "expected": student}


def _certs(jd: dict[str, Any] | None, include_required: bool, rng: random.Random,
           first_start: int, as_of: str) -> list[dict[str, Any]]:
    if not jd:
        return []
    out = []
    now = month(as_of)
    for c in jd.get("certifications", []):
        if c["required"] and not include_required:
            continue
        if not c["required"] and rng.random() < 0.5:
            continue
        lo = min(first_start + 3, now - 2)
        out.append({"skill": c["skill"], "date": fmt(rng.randint(lo, now - 1))})
    return out


def sample_profile(spec: dict[str, Any], ctx: Context, attempt: int = 0) -> dict[str, Any]:
    rng = random.Random(spec["seed"] + attempt)
    code, lang = spec["code"], spec["language"]
    target = ctx.jds.get(spec["target_jd"]) if spec["target_jd"] else None
    source = ctx.jds.get(spec["source_jd"]) if spec["source_jd"] else None
    design: dict[str, Any] = {"target_jd": spec["target_jd"], "source_jd": spec["source_jd"],
                              "code": code, "intended_label": spec["intended_label"],
                              "seed": spec["seed"], "attempt": attempt}
    if code == "N3":
        return _non_it_profile(spec, ctx, rng, design)
    if code == "N2":
        return _keyword_trap_profile(spec, ctx, rng, design, target)

    jd = source if code == "N1" else target
    assert jd is not None
    role = jd["role_family"]
    must = [s["skill"] for s in _hard(ctx, jd["must_skills"])]
    nice = [s["skill"] for s in _hard(ctx, jd["nice_skills"])]
    core = [s["skill"] for s in _hard(ctx, jd["must_skills"])
            if not s.get("implicit") and ctx.tax.skills[s["skill"]].group not in ("tools",)]
    title_idx = rng.randrange(len(C.ROLE_TITLES.get(role, C.ROLE_TITLES["other_it"])))
    vi_t, en_t = C.ROLE_TITLES.get(role, C.ROLE_TITLES["other_it"])[title_idx]
    in_title = {sid for sid, _ in ctx.tax.match_line(f"{vi_t} / {en_t}")}
    # kỹ năng có thể bỏ (P1/P2): không nằm trong chức danh, không phải nhóm công cụ chung
    removable = [s for s in core if s not in in_title]
    removed: list[str] = []
    variant = None
    if code in ("S1", "S2", "P1", "P2") and spec.get("target_level") in LEVELS:
        level = spec["target_level"]  # cấp bậc của truy vấn (explicit hoặc suy từ số năm JD ghi rõ)
        years = _target_years(jd, level, rng)
    else:
        level = jd.get("seniority") if jd.get("seniority") in LEVELS else (jd.get("seniority_inferred")
                                                                            or "middle")
        years = _target_years(jd, level, rng)
        level = _level_for(jd, years)
    weaker_lang, include_req_certs = False, True

    if code == "P1":
        # thiếu ≥ 2 kỹ năng bắt buộc nhưng vẫn đáp ứng ≥ 1/2 (hướng dẫn: nhãn 1, không mơ hồ lõi/phụ)
        max_k = len(must) // 2
        if max_k < 2:
            raise InfeasibleDesign(f"P1 cần ≥ 4 kỹ năng bắt buộc, JD có {len(must)}")
        k = rng.randint(2, max_k)
        pool = removable if len(removable) >= k else [
            s for s in must if s not in in_title and ctx.tax.skills[s].group != "tools"]
        removed = sorted(rng.sample(pool, min(k, len(pool))))
        removed = _with_family(ctx, removed, must)
    elif code == "P2":
        has_req_cert = any(c["required"] for c in jd.get("certifications", []))
        has_req_lang = _lang_req(jd, "english") is not None
        can_level = level_rank(level) is not None and level_rank(level) >= 1
        options = (["level"] if can_level else []) + (["cert_lang"] if has_req_cert or has_req_lang else [])
        if not options:
            raise InfeasibleDesign("P2 cần JD có cấp bậc > intern hoặc chứng chỉ/ngoại ngữ bắt buộc")
        variant = rng.choice(options)
        if variant == "level":
            # thiếu đúng 1 bậc (hướng dẫn: thiếu 1 bậc → tối đa 1; thiếu 2 bậc → 0)
            level = LEVELS[level_rank(level) - 1]
            rules = seniority_rules()["levels"][level]
            years = round(rng.uniform(rules["min"], max(rules["min"], min(rules["max"],
                          (jd.get("years_min") or rules["max"]) - 1))) * 2) / 2
            years = max(0.0, years)
        else:
            weaker_lang = has_req_lang
            include_req_certs = not has_req_cert
        design["p2_variant"] = variant

    keep = [s for s in must if s not in removed]
    exclude = _excluded_by(ctx, set(removed)) | set(keep)
    extra_nice = rng.sample(nice, min(len(nice), rng.choice([1, 2]))) if code in ("S1", "S2", "N1") else []
    extra_nice = [s for s in extra_nice if s not in exclude]
    background = _background(ctx, role, exclude | set(extra_nice), rng, rng.randint(2, 4))
    skill_ids = list(dict.fromkeys(keep + extra_nice + background))

    student = level == "intern"
    if student:
        years = 0.0  # thực tập sinh: chưa có kinh nghiệm full-time
    jobs = _timeline(years, level, rng, ctx.as_of)
    first_start = month(jobs[0]["start"], ctx.as_of) if jobs else month(ctx.as_of) - rng.randint(0, 4)
    edu = _education(jd, role, first_start, rng, lang, student, ctx.as_of)
    if level in ("intern", "fresher") or (level == "junior" and rng.random() < 0.4):
        # thực tập trước tốt nghiệp (không tính vào kinh nghiệm full-time)
        intern_end = min(month(edu["end"], ctx.as_of), first_start) - rng.randint(0, 1)
        if intern_end > month(ctx.as_of):
            intern_end = month(ctx.as_of)
        jobs.insert(0, {"start": fmt(intern_end - rng.randint(3, 6)),
                        "end": "present" if intern_end >= month(ctx.as_of) else fmt(intern_end),
                        "type": "internship"})
    for i, j in enumerate(jobs):
        if j["type"] == "internship":
            j["level"] = "intern"
        else:
            steps_back = sum(1 for x in jobs[i + 1:] if x["type"] == "full_time")
            j["level"] = LEVELS[max(1 if level != "intern" else 0,
                                    LEVELS.index(level) - (steps_back >= 2) - (steps_back >= 3))]
        j["title"] = _title(role, j["level"], lang, rng, title_idx)
        j["company"] = _company(ctx, rng, lang, role)
    core_now = [s for s in skill_ids if s in keep or s in extra_nice]
    _assign_skills(jobs, core_now, [s for s in skill_ids if s not in core_now], rng)
    total_years = round(sum(month(j["end"], ctx.as_of) - month(j["start"], ctx.as_of)
                            for j in jobs if j["type"] == "full_time") / 12, 1)
    skills = []
    for s in skill_ids:
        y = _skill_years(jobs, s, ctx.as_of)
        lvl = "advanced" if y >= 4 else "intermediate" if y >= 1.5 else "basic"
        skills.append({"skill": s, "years": y, "level": lvl})

    # tên hiển thị = nhãn chuẩn; KHÔNG chọn bí danh từ danh mục kỹ năng (tránh vòng lặp với M0)
    surface = {s: ctx.tax.skills[s].label for s in skill_ids}
    n_implicit = max(1, len(skill_ids) // 3)
    implicit_only = sorted(rng.sample(skill_ids, min(n_implicit, len(skill_ids)))) if skill_ids else []

    by = int(edu["end"][:4]) - rng.choice([22, 22, 23])
    persona = {**_persona(rng, target), "birth_year": by}
    en = _english(target if code != "N1" else None, rng, weaker_lang)
    langs = [en] if en else []
    certs = _certs(jd, include_req_certs, rng, first_start, ctx.as_of)

    _clear_triggers(ctx, rng, lang, role, removed, jobs, edu, certs)
    design.update({"removed_must_skills": removed, "must_considered": must})
    return {
        "cv_id": spec["cv_id"],
        "origin": "synthetic",
        "design": design,
        "persona": persona,
        "headline": _title(role, level, lang, rng, title_idx),
        "role_family": role,
        "seniority": level,
        "total_years": total_years,
        "experiences": list(reversed(jobs)),  # mới nhất trước, như CV thật
        "education": [edu],
        "certifications": certs,
        "skills": skills,
        "languages": langs,
        "render": {"language": lang, "template": spec["template"], "length": spec["length"],
                   "surface_forms": surface, "implicit_only": implicit_only,
                   "naming_style": spec.get("naming_style", "as_listed")},
    }


def _non_it_profile(spec: dict[str, Any], ctx: Context, rng: random.Random,
                    design: dict[str, Any]) -> dict[str, Any]:
    vi, en, tasks_vi, tasks_en = rng.choice(C.NON_IT_ROLES)
    lang = spec["language"]
    years = rng.choice([1.5, 2.5, 3.5, 5.0])
    level = seniority_from_years(years) or "middle"
    jobs = _timeline(years, level, rng, ctx.as_of)
    first_start = month(jobs[0]["start"], ctx.as_of)
    for j in jobs:
        j.update({"title": en if lang == "en" else vi, "level": level, "skills_used": [],
                  "company": _company(ctx, rng, lang, "other_it"),
                  "tasks": tasks_en if lang == "en" else tasks_vi})
    edu = {"degree": "bachelor", "major": "Quản trị Kinh doanh" if lang == "vi" else "Business Administration",
           "major_key": "business_economics", "school": rng.choice(C.SCHOOL_TYPES[-1:]).format(p=C.place(rng)),
           "start": fmt(first_start - 50), "end": fmt(first_start - 2), "expected": False}
    excel = ["excel"] if "excel" in ctx.tax.skills else []
    return {
        "cv_id": spec["cv_id"], "origin": "synthetic", "design": {**design, "non_it_role": en},
        "persona": {**_persona(rng, None), "birth_year": int(edu["end"][:4]) - 22},
        "headline": en if lang == "en" else vi, "role_family": "non_it", "seniority": level,
        "total_years": round(sum(month(j["end"], ctx.as_of) - month(j["start"], ctx.as_of) for j in jobs) / 12, 1),
        "experiences": list(reversed(jobs)), "education": [edu], "certifications": [],
        "skills": [{"skill": s, "years": years, "level": "intermediate"} for s in excel],
        "languages": [_english(None, rng, False)] if rng.random() < 0.5 else [],
        "render": {"language": lang, "template": spec["template"], "length": spec["length"],
                   "surface_forms": {s: ctx.tax.skills[s].label for s in excel}, "implicit_only": []},
    }


def _keyword_trap_profile(spec: dict[str, Any], ctx: Context, rng: random.Random,
                          design: dict[str, Any], target: dict[str, Any] | None) -> dict[str, Any]:
    """N2: người làm kinh doanh/mua hàng/tuyển dụng quanh sản phẩm CNTT — nhắc tên công nghệ như
    'sản phẩm đã bán / vị trí đã tuyển', không có kinh nghiệm kỹ thuật thực tế."""
    vi, en = rng.choice(C.KEYWORD_TRAP_ROLES)
    lang = spec["language"]
    years = rng.choice([2.0, 3.0, 4.5])
    level = seniority_from_years(years) or "middle"
    jobs = _timeline(years, level, rng, ctx.as_of)
    first_start = month(jobs[0]["start"], ctx.as_of)
    mentioned = [s["skill"] for s in _hard(ctx, (target or {}).get("must_skills", []))][:5]
    for j in jobs:
        j.update({"title": en if lang == "en" else vi, "level": level, "skills_used": [],
                  "company": _company(ctx, rng, lang, "other_it")})
    edu = {"degree": "bachelor", "major": "Quản trị Kinh doanh" if lang == "vi" else "Business Administration",
           "major_key": "business_economics", "school": C.SCHOOL_TYPES[-1].format(p=C.place(rng)),
           "start": fmt(first_start - 50), "end": fmt(first_start - 2), "expected": False}
    return {
        "cv_id": spec["cv_id"], "origin": "synthetic",
        "design": {**design, "trap_role": en, "keywords_mentioned": mentioned},
        "persona": {**_persona(rng, target), "birth_year": int(edu["end"][:4]) - 22},
        "headline": en if lang == "en" else vi, "role_family": "non_it_keyword_trap",
        "seniority": level,
        "total_years": round(sum(month(j["end"], ctx.as_of) - month(j["start"], ctx.as_of) for j in jobs) / 12, 1),
        "experiences": list(reversed(jobs)), "education": [edu], "certifications": [], "skills": [],
        "languages": [_english(None, rng, False)] if rng.random() < 0.7 else [],
        "render": {"language": lang, "template": spec["template"], "length": spec["length"],
                   "surface_forms": {s: ctx.tax.skills[s].label for s in mentioned},
                   "implicit_only": [], "keywords_as_products": mentioned},
    }


# ------------------------------------------------------------------------------------------
# E4 — vòng sinh + kiểm tra
# ------------------------------------------------------------------------------------------
class InfeasibleDesign(ValueError):
    """Mã thiết kế không thể tạo được cho JD này mà vẫn đúng hướng dẫn gán nhãn."""


def _label_issue(p: dict[str, Any], spec: dict[str, Any], ctx: Context) -> list[dict[str, str]]:
    """Nhãn kỳ vọng (theo hướng dẫn) phải khớp nhãn thiết kế; N1 phải xác định được."""
    if spec.get("purpose") == "inconsistency":
        return []  # hồ sơ nền cho bộ bất nhất: không dùng cho relevance, không gắn nhãn kỳ vọng
    jd = ctx.jds.get(spec["target_jd"]) if spec["target_jd"] else None
    if jd is None:
        p["design"]["expected_label"] = {"label": 0, "trace": ["no_target:non_it"], "undetermined": []}
        return []
    ex = expected_label(p, jd, spec.get("target_level"), ctx.tax)
    p["design"]["expected_label"] = ex
    want = spec["intended_label"]
    bad = ex["label"] is None or (want is not None and ex["label"] != want) or (
        spec["code"] == "N1" and ex["label"] == 2)  # N1 là nhiễu khó: vai trò lân cận, không được đủ chuẩn
    if bad:
        return [{"code": "LABEL_MISMATCH", "field": "design",
                 "detail": f"{spec['code']}: kỳ vọng {ex['label']} ≠ thiết kế {want} ({ex['trace']})",
                 "severity": "design"}]
    return []


def generate_profiles(plan: list[dict[str, Any]], ctx: Context, *, max_attempts: int = 8
                      ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    out: list[dict[str, Any]] = []
    stats: Counter[str] = Counter()
    failures = []
    for spec in plan:
        last_issues: list[dict[str, str]] = []
        accepted = False
        for attempt in range(max_attempts):
            try:
                p = sample_profile(spec, ctx, attempt)
            except InfeasibleDesign as e:
                last_issues = [{"code": "INFEASIBLE", "field": "design", "detail": str(e), "severity": "design"}]
                stats["INFEASIBLE"] += 1
                break
            jd = ctx.jds.get(spec["target_jd"]) if spec["code"] in ("S1", "S2", "P1", "P2") else None
            issues = check_profile(p, as_of=ctx.as_of) + check_design(p, jd)
            if not issues:
                issues = _label_issue(p, spec, ctx)
            if not issues:
                p["design"]["validator"] = {"passed": True, "attempts": attempt + 1}
                out.append(p)
                stats["passed"] += 1
                stats[f"attempts_{attempt + 1}"] += 1
                accepted = True
                break
            last_issues = issues
            stats.update(i["code"] for i in issues)
        if not accepted:  # bị loại (không đạt sau max_attempts, hoặc không khả thi) — luôn ghi lý do
            stats["failed"] += 1
            failures.append({"cv_id": spec["cv_id"], "code": spec["code"], "issues": last_issues})
    return out, {"counts": dict(stats), "failures": failures,
                 "by_code": dict(Counter(p["design"]["code"] for p in out)),
                 "planned_by_code": dict(Counter(sp["code"] for sp in plan)),
                 "expected_label_by_code": {f"{c}:{lab}": n for (c, lab), n in sorted(Counter(
                     (p["design"]["code"], (p["design"].get("expected_label") or {}).get("label"))
                     for p in out).items())}}
