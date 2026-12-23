"""A4 — Trích xuất có cấu trúc bằng luật (rule-based), dùng chung schema cho JD và CV.

Phần LLM trong tài liệu (phân loại kỹ năng ngầm, cấp bậc khó) là lớp bổ sung tùy chọn; bản này
chạy hoàn toàn bằng luật + danh mục kỹ năng nên tái lập 100% và không tốn chi phí API.
Mọi kỹ năng/chứng chỉ trích ra đều có ``evidence`` là dòng nguyên văn.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

import yaml

from .normalize import fold, normalize_text
from .sections import _NICE_CUE_RE, SectionedJD, split_jd
from .skills import RESOURCES, Taxonomy

EXTRACTOR_VERSION = "rules_v2"

# ------------------------------------------------------------------------------------------
# Số năm kinh nghiệm
# ------------------------------------------------------------------------------------------
_EXP_CUE = re.compile(r"(kinh nghiem|experience|\bexp\b|lam viec|working|yoe|nam trong (nghe|linh vuc))")
_UNIT = r"\s*\+?\s*(?:nam|years?|yrs?)\b"
_NUM = r"(\d{1,2}(?:[.,]5)?)"
_RANGE_RE = re.compile(r"(?<![\d.,])" + _NUM + r"\s*(?:-|–|~|den|toi|to)\s*" + _NUM + _UNIT)
_MAXONLY_RE = re.compile(r"(?:duoi|less than|under|up to|khong qua|toi da|it hon)\s*" + _NUM + _UNIT)
_MIN_RE = re.compile(r"(?<![\d.,])" + _NUM + r"(\s*\+)?" + _UNIT)
_MIN_QUALIFIER = re.compile(r"(toi thieu|it nhat|tren|hon|^-? ?tu|\btu\b|at least|minimum|min\.?|over|more than"
                            r"|>=?|≥|\d\s*\+)")
_ZERO_RE = re.compile(
    r"(chua co kinh nghiem|khong yeu cau kinh nghiem|khong can kinh nghiem|khong yeu cau nam kinh nghiem"
    r"|no (prior )?experience (is )?(required|needed)|fresh graduates?|fresher|moi tot nghiep"
    r"|sinh vien nam (cuoi|3|4)|final[- ]year students?|recent graduates?)")
_NOT_PERSONAL = re.compile(r"(thanh lap|founded|established|co mat tai|in the market|tren thi truong"
                           r"|hop dong|contract|bao hanh|warranty|thoi han|cam ket|commit|gan bo"
                           r"|lich su|history|\btuoi\b|\bage\b|do tuoi"
                           # kế hoạch/tương lai: "trong 3 năm tới", "in the next 2 years", "lộ trình 5 năm"
                           r"|nam toi|nam sau|in the next|next \d+ years|within \d+ years|lo trinh|roadmap)")


def _num(s: str) -> float:
    v = float(s.replace(",", "."))
    return int(v) if v.is_integer() else v


def parse_years(text: str, *, require_cue: bool = True) -> list[dict[str, Any]]:
    """Tất cả mệnh đề số năm kinh nghiệm trong văn bản: [{min, max, evidence}].

    ``require_cue=False`` (dùng cho mục yêu cầu): chấp nhận "Từ 2–4 năm triển khai hạ tầng" dù
    không có chữ "kinh nghiệm", nhưng vẫn cần từ chỉ mức tối thiểu hoặc khoảng năm.
    """
    out: list[dict[str, Any]] = []
    for line in text.split("\n"):
        f = fold(line)
        if not f.strip() or _NOT_PERSONAL.search(f):
            continue
        has_cue = bool(_EXP_CUE.search(f))
        m = _RANGE_RE.search(f)
        if m and (has_cue or not require_cue):
            lo, hi = _num(m.group(1)), _num(m.group(2))
            if lo <= hi <= 25:
                out.append({"min": lo, "max": hi, "evidence": line.strip()})
                continue
        m = _MAXONLY_RE.search(f)
        if m and has_cue:
            out.append({"min": 0, "max": _num(m.group(1)), "evidence": line.strip()})
            continue
        m = _MIN_RE.search(f)
        if m and (has_cue or (not require_cue and _MIN_QUALIFIER.search(f))):
            lo = _num(m.group(1))
            if lo <= 25:
                out.append({"min": lo, "max": None, "evidence": line.strip()})
                continue
        if _ZERO_RE.search(f):
            out.append({"min": 0, "max": None, "evidence": line.strip()})
    return out


# ------------------------------------------------------------------------------------------
# Cấp bậc
# ------------------------------------------------------------------------------------------
_TITLE_LEVELS: list[tuple[str, re.Pattern[str]]] = [
    ("intern", re.compile(r"\b(intern|internship|thuc tap|tts|trainee)\b")),
    ("fresher", re.compile(r"\b(fresher|fresh graduate|moi tot nghiep|entry[- ]level|graduate program)\b")),
    ("manager", re.compile(r"\b(manager|head of|truong phong|pho phong|giam doc|director|cto|ciso|cio"
                           r"|truong ban|pho ban|truong bo phan|vp|vice president)\b")),
    # "giám sát" (giám sát hệ thống = monitoring) và "quản lý" đứng một mình (quản lý dữ liệu, quản trị…)
    # KHÔNG phải cấp bậc — đã bỏ khỏi luật (kiểm toán 2026-12: đọc nhầm thành lead/manager).
    ("lead", re.compile(r"\b(lead|leader|truong nhom|principal|staff engineer|architect|kien truc su"
                        r"|truong ca|supervisor)\b")),
    ("senior", re.compile(r"\b(senior|sr\.?|cao cap|chuyen vien chinh|chuyen vien cao cap|chuyen gia|expert)\b")),
    ("middle", re.compile(r"\b(middle|mid[- ]?level|mid)\b")),
    ("junior", re.compile(r"\b(junior|jr\.?)\b")),
]
# Cụm vai trò chứa "manager/quản lý" nhưng không phải cấp quản lý
_ROLE_PHRASES = re.compile(r"(product manager|project manager|quan ly du an|quan ly san pham|account manager"
                           r"|delivery manager|test manager|scrum master|product owner|quan tri mang"
                           r"|quan tri he thong|quan ly chat luong|service delivery manager|quan ly van hanh)")
_SOURCE_LEVELS = [
    ("intern", re.compile(r"(thuc tap|intern|sinh vien)")),
    ("fresher", re.compile(r"(moi tot nghiep|fresher|entry)")),
    ("manager", re.compile(r"(quan ly|giam doc|truong phong|manager|director|pho giam doc|tong giam doc)")),
    ("lead", re.compile(r"(truong nhom|giam sat|team lead|supervisor|truong nhom/giam sat)")),
]


@lru_cache(maxsize=1)
def seniority_rules() -> dict[str, Any]:
    with open(RESOURCES / "seniority_rules.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def level_rank(level: str | None) -> int | None:
    if not level or level == "unknown":
        return None
    return seniority_rules()["levels"][level]["rank"]


def seniority_from_title(title: str) -> str | None:
    f = _ROLE_PHRASES.sub(" ", fold(title))
    for level, pat in _TITLE_LEVELS:
        if pat.search(f):
            return level
    return None


def seniority_from_source(job_level: str | None) -> str | None:
    if not job_level:
        return None
    f = fold(job_level)
    for level, pat in _SOURCE_LEVELS:
        if pat.search(f):
            return level
    return None  # "Nhân viên"/"Chuyên viên" không đủ để suy cấp bậc


def seniority_from_years(years_min: float | None) -> str | None:
    """Cấp bậc SUY RA từ số năm (bảng from_years_min). Chỉ ghi vào ``seniority_inferred``, không bao giờ
    vào ``seniority`` — JD không nói cấp bậc thì cấp bậc là ``unknown``."""
    if years_min is None:
        return None
    for rule in seniority_rules()["from_years_min"]:
        if years_min < rule["lt"]:
            return rule["level"]
    return None


# ------------------------------------------------------------------------------------------
# Học vấn, ngoại ngữ
# ------------------------------------------------------------------------------------------
_EDU_LEVELS = [
    ("phd", re.compile(r"(tien si|\bphd\b|ph\.d|doctorate)")),
    ("master", re.compile(r"(thac si|\bmaster'?s?\b(?! data)|\bmsc\b|\bm\.sc\b|\bmba\b|cao hoc)")),
    ("bachelor", re.compile(r"(dai hoc|cu nhan|ky su|bachelor|university degree|college degree|\bdegree\b"
                            r"|\bbsc\b|\bb\.sc\b|graduated from (a )?university)")),
    ("college", re.compile(r"(cao dang|trung cap|associate degree|vocational)")),
]
_EDU_CUE = re.compile(r"(tot nghiep|bang|trinh do|hoc van|degree|graduat|bachelor|master|education|cu nhan"
                      r"|ky su|thac si|cao dang|dai hoc|chuyen nganh|major)")
_EDU_FIELDS = [
    ("computer_science", r"(khoa hoc may tinh|computer science|\bcs\b|computer engineering|ky thuat may tinh)"),
    ("information_technology", r"(cong nghe thong tin|\bcntt\b|information technology|\bit\b(?= (or|hoac|,|/))|tin hoc)"),
    ("information_systems", r"(he thong thong tin|information systems?|\bmis\b)"),
    ("software_engineering", r"(ky thuat phan mem|software engineering|cong nghe phan mem)"),
    ("network_telecom", r"(mang may tinh|truyen thong va mang|network(ing)? (engineering|and communication)|vien thong|telecommunication|dien tu vien thong)"),
    ("information_security", r"(an toan thong tin|an ninh mang|information security|cyber ?security)"),
    ("electronics", r"(dien tu|electronics?|electrical|dien - dien tu|ky thuat dien|automation|tu dong hoa)"),
    ("data_math", r"(toan|mathematics|\bmath\b|statistics|thong ke|data science|khoa hoc du lieu|applied math)"),
    ("business_economics", r"(kinh te|economics|business|quan tri kinh doanh|tai chinh|finance|ngan hang|banking|ke toan|accounting)"),
]
_EDU_FIELDS_RE = [(k, re.compile(p)) for k, p in _EDU_FIELDS]
_PREFERRED = _NICE_CUE_RE

_LANG_LEVEL_PATTERNS = [
    ("toeic", re.compile(r"toeic\s*(?:tu|tren|>=?|≥|from|over|min(?:imum)?)?\s*:?\s*(\d{3})")),
    ("ielts", re.compile(r"ielts\s*(?:tu|tren|>=?|≥|from|over|min(?:imum)?)?\s*:?\s*(\d(?:[.,]\d)?)")),
    ("jlpt", re.compile(r"\b(?:jlpt\s*)?(n[1-5])\b")),
    ("topik", re.compile(r"topik\s*(\d)")),
]
_LANG_DESC = [
    ("fluent", re.compile(r"(thanh thao|trôi chay|troi chay|fluent|fluency|proficient|xuat sac|native|advanced"
                          r"|giao tiep tot|excellent)")),
    ("good", re.compile(r"(tot|good|strong|giao tiep|communicat|business english)")),
    ("reading", re.compile(r"(doc hieu|doc tai lieu|reading|read technical|basic|co ban|doc, hieu)")),
]


def _language_level(f_line: str) -> tuple[str, str | None]:
    for name, pat in _LANG_LEVEL_PATTERNS:
        m = pat.search(f_line)
        if m:
            return name, m.group(1).upper() if name == "jlpt" else m.group(1)
    for name, pat in _LANG_DESC:
        if pat.search(f_line):
            return name, None
    return "unspecified", None


# ------------------------------------------------------------------------------------------
# Trích xuất kỹ năng theo mục
# ------------------------------------------------------------------------------------------
_SECTION_STRENGTH = {"requirements": 3, "responsibilities": 2, "nice_to_have": 1}


def _skills_from_sections(sj: SectionedJD, tax: Taxonomy) -> dict[str, Any]:
    best: dict[str, dict[str, Any]] = {}
    for ln in sj.lines:
        if ln.boilerplate or ln.section not in _SECTION_STRENGTH:
            continue
        nice_line = ln.section == "nice_to_have" or bool(_NICE_CUE_RE.search(fold(ln.text)))
        strength = 1 if nice_line else _SECTION_STRENGTH[ln.section]
        for sid, raw in tax.match_line(ln.text):
            cur = best.get(sid)
            if cur is None or strength > cur["_s"]:
                best[sid] = {"skill": sid, "raw": raw, "evidence": ln.text.strip(),
                             "section": ln.section, "_s": strength}
    must, nice, certs, langs, soft = [], [], [], [], []
    for sid, d in best.items():
        kind = tax.skills[sid].kind
        s = d.pop("_s")
        if kind == "cert":
            d["required"] = s >= 2
            certs.append(d)
        elif kind == "language":
            langs.append(d)
        elif kind == "soft":
            soft.append(d)
        elif s == 1:
            nice.append(d)
        else:
            d["implicit"] = s == 2
            must.append(d)
    key = lambda d: d["skill"]  # noqa: E731
    return {"must_skills": sorted(must, key=key), "nice_skills": sorted(nice, key=key),
            "certifications": sorted(certs, key=key), "_lang_hits": langs,
            "soft_skills": sorted(d["skill"] for d in soft)}


def _education(text: str) -> dict[str, Any] | None:
    best_level, fields, evidence, required = None, set(), None, True
    order = [lv for lv, _ in _EDU_LEVELS]
    for line in text.split("\n"):
        f = fold(line)
        if not _EDU_CUE.search(f):
            continue
        for lv, pat in _EDU_LEVELS:
            if pat.search(f):
                # mức THẤP nhất được chấp nhận (JD hay ghi "cao đẳng trở lên")
                if best_level is None or order.index(lv) > order.index(best_level):
                    best_level, evidence = lv, line.strip()
                    required = not bool(_PREFERRED.search(f))
        for k, pat in _EDU_FIELDS_RE:
            if pat.search(f):
                fields.add(k)
    if best_level is None and not fields:
        return None
    return {"level": best_level, "fields": sorted(fields), "required": required, "evidence": evidence}


def _languages(lang_hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for h in lang_hits:
        f = fold(h["evidence"])
        level, score = _language_level(f)
        out.append({"lang": h["skill"].removeprefix("lang_"), "level": level, "score": score,
                    "required": not bool(_PREFERRED.search(f)) and h["section"] != "nice_to_have",
                    "evidence": h["evidence"]})
    return sorted(out, key=lambda d: d["lang"])


def _parse_meta_years(v: str | None) -> int | None:
    if not v:
        return None
    m = re.match(r"\s*(\d{1,2})", v)
    return int(m.group(1)) if m else (0 if "khong" in fold(v) or "chua" in fold(v) else None)


def extract_jd(rec: dict[str, Any], tax: Taxonomy, sj: SectionedJD | None = None) -> dict[str, Any]:
    """Một bản ghi jd-crawler -> schema ``jd_structured`` (chưa gồm company_id; xem anonymize)."""
    sj = sj or split_jd(rec)
    title = rec.get("title") or ""
    sk = _skills_from_sections(sj, tax)

    # Kỹ năng trong tiêu đề (ví dụ "Java Developer") là bắt buộc dù mô tả không nhắc lại
    must_ids = {d["skill"] for d in sk["must_skills"]}
    for sid, raw in tax.match_line(title):
        if tax.skills[sid].kind == "skill" and sid not in must_ids:
            sk["nice_skills"] = [d for d in sk["nice_skills"] if d["skill"] != sid]
            sk["must_skills"].append({"skill": sid, "raw": raw, "evidence": title, "section": "title",
                                      "implicit": False})
    sk["must_skills"].sort(key=lambda d: d["skill"])

    req_text = sj.text("requirements") + "\n" + sj.text("nice_to_have")
    years = (parse_years(req_text) or parse_years(req_text, require_cue=False)
             or parse_years(sj.text("responsibilities")))
    years_min = years[0]["min"] if years else None
    years_max = years[0]["max"] if years else None
    years_source = "text" if years else None
    structured_years = rec.get("years_of_experience")
    if structured_years is None:
        structured_years = _parse_meta_years(sj.metadata.get("kinh nghiem"))
    if structured_years is not None and structured_years < 0:
        structured_years = None  # giá trị canh (-1 = "không ghi") của nguồn, không phải số năm
    if years_min is None and structured_years is not None:
        years_min, years_source = structured_years, "source_field"
    # Văn bản và trường có cấu trúc của nguồn lệch nhau ≥ 2 năm → không biết bên nào đúng
    years_conflict = (years_source == "text" and structured_years is not None
                      and abs(years_min - structured_years) >= 2)

    lvl = seniority_from_title(title)
    lvl_source = "title" if lvl else None
    if not lvl:
        lvl = seniority_from_source(rec.get("job_level") or sj.metadata.get("cap bac"))
        lvl_source = "source_field" if lvl else None
    inferred = None if lvl or years_conflict else seniority_from_years(years_min)

    all_text = "\n".join(t for t in (sj.text("requirements"), sj.text("nice_to_have")) if t)
    return {
        "jd_id": f"{rec['source']}:{rec['source_id']}",
        "title_raw": rec.get("title_raw") or title,
        "title_norm": title,
        "role_family": rec.get("it_subdomain") or "other_it",
        # explicit (title/source_field) | unknown — không lấp chỗ trống bằng suy luận
        "seniority": lvl or "unknown",
        "seniority_source": lvl_source,
        "seniority_inferred": inferred,
        "seniority_inferred_method": "years_min_table" if inferred else None,
        "years_min": years_min,
        "years_max": years_max,
        "years_source": years_source,
        "years_evidence": years[0]["evidence"] if years else None,
        "years_structured": structured_years,
        "years_conflict": years_conflict,
        # >1 mệnh đề số năm có thể là yêu cầu theo từng kỹ năng — chỉ ghi nhận, không tự chọn lại
        "years_mentions": len(years),
        "must_skills": sk["must_skills"],
        "nice_skills": sk["nice_skills"],
        "soft_skills": sk["soft_skills"],
        "certifications": sk["certifications"],
        "languages": _languages(sk["_lang_hits"]),
        "education": _education(all_text or sj.text("responsibilities")),
        "location": rec.get("locations") or [],
        "employment_type": rec.get("employment_type") or sj.metadata.get("hinh thuc"),
        "language": rec.get("language"),
        "source": rec["source"],
        # cách bản ghi được giữ lại ở bước làm sạch (luật / quyết định người duyệt) và độ tin của nó
        "selection": rec.get("selection") or {"method": "unknown", "provenance": "unavailable"},
        "section_source": sj.section_source,
        "matching_text": sj.matching_text(),
        "sections_full": sj.sections(drop_boilerplate=False),
        "boilerplate_lines": sum(1 for ln in sj.lines if ln.boilerplate),
        "extraction": {"method": EXTRACTOR_VERSION, "taxonomy_skills": len(tax.skills)},
    }


# ------------------------------------------------------------------------------------------
# CV
# ------------------------------------------------------------------------------------------
_CV_HEADINGS = [
    ("summary", r"^(muc tieu( nghe nghiep)?|gioi thieu( ban than)?|tom tat|summary|profile|objective|career objective|about me)"),
    ("experience", r"^(kinh nghiem( lam viec)?|qua trinh (cong tac|lam viec)|work experience|experience|employment( history)?|professional experience)"),
    ("projects", r"^(du an|cac du an|projects?|personal projects?|du an tieu bieu)"),
    ("education", r"^(hoc van|trinh do hoc van|education|qua trinh hoc tap|academic)"),
    ("certifications", r"^(chung chi|bang cap( va chung chi)?|certifications?|certificates?|licenses?)"),
    ("skills", r"^(ky nang|skills?|technical skills|ky nang chuyen mon|cong nghe|tech stack)"),
    ("languages", r"^(ngoai ngu|languages?)"),
    ("other", r"^(thong tin( ca nhan| lien he)?|contact|personal (info|details)|so thich|hobbies|interests|giai thuong|awards?|hoat dong|activities|nguoi tham chieu|references?)"),
]
_CV_HEADINGS_RE = [(k, re.compile(p)) for k, p in _CV_HEADINGS]


def split_cv(text: str) -> dict[str, str]:
    t = normalize_text(text)
    cur = "header"
    out: dict[str, list[str]] = {}
    for line in t.split("\n"):
        s = line.strip()
        if not s:
            continue
        core = fold(re.sub(r"^[#*\-\s]+", "", s)).rstrip(": ")
        if len(core.split()) <= 6:
            for name, pat in _CV_HEADINGS_RE:
                if pat.match(core):
                    cur = name
                    break
            else:
                out.setdefault(cur, []).append(s)
                continue
            continue
        out.setdefault(cur, []).append(s)
    return {k: "\n".join(v) for k, v in out.items()}


def extract_cv_skills(text: str, tax: Taxonomy) -> dict[str, Any]:
    """Kỹ năng/chứng chỉ/ngoại ngữ trong CV (dùng ở E6-1 và M0)."""
    skills, certs, langs = {}, {}, []
    for h in tax.find(normalize_text(text)):
        kind = tax.skills[h.skill].kind
        target = certs if kind == "cert" else skills if kind == "skill" else None
        if target is not None:
            target.setdefault(h.skill, h.evidence)
        elif kind == "language":
            f = fold(h.evidence)
            level, score = _language_level(f)
            langs.append({"lang": h.skill.removeprefix("lang_"), "level": level, "score": score})
    return {"skills": skills, "certifications": certs, "languages": langs}
