"""A2 + A3 — Tách mục JD và đánh dấu boilerplate theo dữ liệu.

Ba tầng tách mục (dừng ở tầng đầu cho kết quả):
1. ``source``    — trường do nguồn tách sẵn (VietnamWorks: description/requirements/benefits).
2. ``rule``      — dò dòng tiêu đề mục bằng từ điển song ngữ.
3. ``heuristic`` — khối không có tiêu đề (phổ biến ở CareerViet/CareerLink): phân loại từng dòng
   theo dấu hiệu "nhiệm vụ" / "yêu cầu" rồi chọn MỘT điểm cắt tối ưu (nhiệm vụ trước, yêu cầu sau).
   Tầng LLM trong tài liệu là tùy chọn, chưa bật (không có API key trong môi trường chạy hiện tại).
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .normalize import fold, normalize_text

SECTIONS = (
    "company_intro",
    "responsibilities",
    "requirements",
    "nice_to_have",
    "benefits",
    "application_info",
    "other",
)
MATCHING_SECTIONS = ("responsibilities", "requirements", "nice_to_have")

# ---------------------------------------------------------------------------------------------
# Tiêu đề mục — viết trên chuỗi đã fold (chữ thường, không dấu). Thứ tự kiểm tra có ý nghĩa.
# ---------------------------------------------------------------------------------------------
_HEADING_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("application_info", re.compile(
        r"^(cach thuc ung tuyen|huong dan ung tuyen|cach ung tuyen|ho so (gom|bao gom|ung tuyen|du tuyen)"
        r"|nop ho so|thong tin lien he|lien he|how to apply|application (process|method)|han nop"
        r"|thoi han nop|so luong tuyen)")),
    ("other", re.compile(
        r"^(dia diem( lam viec)?|thoi gian lam viec|gio lam viec|working (time|hours|location)"
        r"|work(ing)? location|location|noi lam viec)")),
    ("nice_to_have", re.compile(
        r"^(uu tien|diem cong|yeu to uu tien|cac yeu to uu tien|la mot loi the|loi the|nice[- ]?to[- ]?have"
        r"|preferred( qualifications| skills| requirements| experience)?|bonus( points)?|good to have"
        r"|it'?s a plus|plus points?|desirable|additional (qualifications|skills)|yeu cau uu tien"
        r"|optional)")),
    ("requirements", re.compile(
        r"^(yeu cau|tieu chuan|tieu chi|trinh do|bang cap|hoc van|kinh nghiem|ky nang|kien thuc"
        r"|nang luc|pham chat|chuyen mon|ngoai ngu|tin hoc|dieu kien|cac yeu cau|requirements?"
        r"|qualifications?|must[- ]?haves?|what we('re| are) looking for|what you('ll)? need|who you are"
        r"|your (skills|profile|qualifications|background|experience)|about you|experiences?|education"
        r"|educational|skills|technical (skills|requirements|expertise)|soft skills|knowledge"
        r"|competenc|languages?|job requirements|candidate requirements|required"
        r"|minimum (qualifications|requirements)|basic qualifications|you (have|bring|should have))")),
    ("responsibilities", re.compile(
        r"^(mo ta cong viec|mo ta|nhiem vu|trach nhiem|cong viec|chuc nang|muc tieu( cua)? (cong viec|vi tri)"
        r"|vai tro|pham vi cong viec|cac nhiem vu|noi dung cong viec|job (description|summary|purpose|responsibilit|duties|overview)"
        r"|(key |main |primary |core )?responsibilit|duties|what you('ll| will) (do|be doing)"
        r"|your (role|mission|responsibilities|tasks|impact)|the role|about the (role|job|position)"
        r"|role (overview|summary|description|purpose)|overview of the role|position (summary|overview)"
        r"|(key )?accountabilit|scope of (work|role)|day[- ]to[- ]day|in this role|tasks)")),
    ("company_intro", re.compile(
        r"^(ve chung toi|gioi thieu( ve)?( cong ty)?|ve cong ty|thong tin (ve )?cong ty|about (us|the company|the department|the team|our company)"
        r"|who we are|company (overview|profile|introduction|description)|our (company|story|mission)"
        r"|about [a-z0-9&.\- ]{2,20}$)")),
    ("benefits", re.compile(
        r"^(quyen loi|phuc loi|che do|dai ngo|thu nhap|muc luong|luong thuong|benefits?|what we offer"
        r"|what (the )?company offers|what you('ll| will) (get|receive|enjoy)|perks|compensation|why (join|you'll love|work)"
        r"|moi truong (lam viec|va che do)|dao tao|cham soc suc khoe|cac che do|working (conditions|environment)"
        r"|training( & development| and development)?|our offer|we offer|remuneration|great employment)")),
]

# Dòng siêu dữ liệu dạng "khóa: giá trị" (đuôi mô tả của CareerViet).
_METADATA_RE = re.compile(
    r"^(nganh nghe|kinh nghiem|cap bac|hinh thuc|dia diem|muc luong|luong|het han nop|ngay cap nhat)\s*:\s*(.+)$")
_METADATA_STRICT = {
    "kinh nghiem": re.compile(r"^(null|khong yeu cau|chua co kinh nghiem|\d{1,2}(\s*-\s*\d{1,2})?)\s*nam$"),
}
# Các dòng phúc lợi dạng "khóa: giá trị" (VietnamWorks/CareerViet).
_BENEFIT_KV_RE = re.compile(
    r"^(thuong|cham soc suc khoe|khac|can-?tin|may tinh xach tay|nghi phep|bao hiem|du lich"
    r"|phu cap|dong phuc|xe dua don|cong tac phi|chinh sach|tang luong|thu nhap)\s*:")

_PREFIX_RE = re.compile(
    r"^[\s\-*#>]*(?:\d{1,2}(?:\.\d{1,2})*\.?[)]?\s+|\d{1,2}(?:\.\d{1,2})*[.)/:\-]\s*"
    r"|[ivxIVX]{1,4}[.)]\s*|[a-zA-Z][.)]\s+)?")

_NICE_CUE_RE = re.compile(
    r"(uu tien|la mot loi the|la loi the|loi the lon|diem cong|duoc danh gia cao|is a plus|a plus"
    r"|\bplus\b|preferred|nice[- ]to[- ]have|advantage|advantageous|desirable|is a bonus|bonus point)")

_REQ_CUE_RE = re.compile(
    r"(tot nghiep|bang cap|trinh do|kinh nghiem|thanh thao|am hieu|co kien thuc|hieu biet|co kha nang"
    r"|ky nang|uu tien|chiu duoc ap luc|chiu ap luc|nang dong|trung thuc|cham chi|can than|tieng anh"
    r"|ngoai ngu|toeic|ielts|jlpt|chung chi|nam vung|su dung thanh thao|biet su dung|nhanh nhen"
    r"|tu duy|ham hoc hoi|tinh than trach nhiem|chuyen nganh|sinh vien|cu nhan|ky su (cntt|cong nghe)"
    r"|degree|graduat|bachelor|master|years? of (working |relevant |hands-on |professional )?experience"
    r"|experience (in|with|of)|proficien|knowledge of|familiar|understanding of|ability to|able to"
    r"|skills?\b|english|certificat|must have|strong|solid|hands-on|at least|minimum|toi thieu"
    r"|major|willing|proactive|detail[- ]oriented|careful|eager|fluent|team player|mindset)")

_RESP_START_RE = re.compile(
    r"^(thuc hien|tham gia|xay dung|phat trien|quan ly|quan tri|van hanh|giam sat|ho tro|phoi hop|tiep nhan"
    r"|xu ly|trien khai|bao cao|lap ke hoach|lap|nghien cuu|thiet ke|kiem tra|dam bao|cai dat|cau hinh"
    r"|bao tri|bao duong|theo doi|phan tich|viet|lam viec voi|cac cong viec khac|cong viec khac|thu thap"
    r"|danh gia|de xuat|tu van|dao tao|huong dan|chiu trach nhiem|to chuc|kiem thu|test|lap trinh|code"
    r"|toi uu|cap nhat|soan thao|tong hop|dieu phoi|chu tri|dam nhan|dam trach|sao luu|khac phuc|ra soat"
    r"|develop|design|implement|manage|maintain|monitor|support|assist|participate|work (closely )?with"
    r"|build|lead|coordinate|ensure|perform|conduct|create|review|analy[sz]e|collaborate|provide|prepare"
    r"|troubleshoot|configure|install|deploy|operate|update|document|research|track|help|record|explore"
    r"|write|own|drive|define|plan|test|identify|evaluate|investigate|handle|respond|resolve|oversee"
    r"|administer|automate|optimi[sz]e|migrate|integrate|deliver|translate|gather|report|mentor|train"
    r"|liaise|act as|serve as|be responsible|responsible for|other tasks)")

_INTRO_CUE_RE = re.compile(
    r"(chung toi la|duoc thanh lap|thanh lap nam|la mot trong nhung|hang dau|tap doan|la cong ty|la doanh nghiep"
    r"|is a leading|is one of|founded in|headquartered|we are a|we are an|our company|with over \d+ years"
    r"|established in|is a (global|vietnamese|japanese|korean|multinational)|tru so chinh|co tru so)")


_HEADING_FILLER = set("""cong viec ung vien chinh cu the chi tiet duoc huong va che do phuc loi bat buoc khac chung
toi yeu cau ky nang kinh nghiem trinh do job role you we the candidate position required requirements skill skills
details detail of and our benefits company offer what will do nhiem vu trach quyen ty nhan su ban than hoc van bang
cap thu nhap dai ngo moi truong lam so luoc gioi thieu ve mo ta toi thieu tham khao noi bat uu tien them neu co nang
luc chuyen mon kien thuc ngoai ngu tin pham chat ca tieu chuan tuyen dung dieu kien cac khi tai vi tri nay this for in
responsibilities responsibility description summary overview key main us about team are looking who need have
qualification qualifications experience education knowledge competencies requirement minimum preferred plus
must nice to bonus khac nhung muc tieu chuc nang thoi gian dia diem lien he ho so""".split())


def _strip_prefix(line: str) -> str:
    s = _PREFIX_RE.sub("", line, count=1).strip()
    return s.strip("*_#: ").strip()


@dataclass
class Line:
    text: str  # dòng gốc đã chuẩn hóa (A1)
    section: str = "other"
    boilerplate: bool = False
    origin_field: str = ""


@dataclass
class SectionedJD:
    lines: list[Line] = field(default_factory=list)
    section_source: str = "none"
    metadata: dict[str, str] = field(default_factory=dict)

    def text(self, name: str, *, drop_boilerplate: bool = True) -> str:
        return "\n".join(
            ln.text for ln in self.lines
            if ln.section == name and not (drop_boilerplate and ln.boilerplate)
        )

    def sections(self, *, drop_boilerplate: bool = False) -> dict[str, str]:
        out = {}
        for name in SECTIONS:
            t = self.text(name, drop_boilerplate=drop_boilerplate)
            if t:
                out[name] = t
        return out

    def matching_text(self) -> dict[str, str]:
        return {name: self.text(name) for name in MATCHING_SECTIONS if self.text(name)}


def classify_heading(line: str) -> tuple[str | None, str]:
    """Trả về (tên mục, phần nội dung còn lại trên cùng dòng) nếu ``line`` là tiêu đề mục."""
    raw_core = _PREFIX_RE.sub("", line, count=1).strip().rstrip("*_ ")
    ends_colon = raw_core.endswith(":")
    core = _strip_prefix(line)
    if not core or len(core) > 120:
        return None, ""
    head, sep, rest = core.partition(":")
    head_f = fold(head).strip()
    words = len(head_f.split())
    if not sep and ends_colon:
        if words > 10:
            return None, ""
    elif not sep:
        # Không có dấu ":" — chỉ nhận dòng rất ngắn hoặc viết HOA toàn bộ
        if words > 5 and not (core.isupper() and words <= 9):
            return None, ""
        if core.endswith((".", ";", ",")):
            return None, ""
    elif words > 9:
        return None, ""
    is_bullet = line.lstrip().startswith(("-", "+", "*", "•")) and not line.lstrip().startswith("**")
    for name, pat in _HEADING_PATTERNS:
        m = pat.match(head_f)
        if not m:
            continue
        if not sep and not ends_colon and not core.isupper():
            # Dòng không có dấu ":" chỉ là tiêu đề khi phần sau từ khóa toàn là từ "đệm" của tiêu đề
            # ("Yêu cầu công việc", "Quyền lợi được hưởng") — "Ưu tiên có CCNP" là nội dung.
            if is_bullet:
                return None, ""
            tail = re.findall(r"[a-z0-9+#]+", head_f[m.end():])
            if any(w not in _HEADING_FILLER for w in tail):
                return None, ""
        return name, rest.strip()
    return None, ""


def _is_metadata(line: str) -> tuple[str, str] | None:
    m = _METADATA_RE.match(fold(_strip_prefix(line)))
    if not m:
        return None
    key = m.group(1)
    strict = _METADATA_STRICT.get(key)
    if strict and not strict.match(m.group(2).strip()):
        return None
    raw_val = _strip_prefix(line).split(":", 1)[1].strip()
    return key, raw_val


def _split_by_headings(text: str, default: str, origin: str) -> tuple[list[Line], bool, dict[str, str]]:
    """Tách một trường theo tiêu đề. Trả về (dòng, có tìm thấy tiêu đề hay không, siêu dữ liệu)."""
    lines: list[Line] = []
    meta: dict[str, str] = {}
    current = default
    found = False
    for raw in text.split("\n"):
        s = raw.strip()
        if not s:
            continue
        md = _is_metadata(s)
        if md:
            meta.setdefault(md[0], md[1])
            continue
        name, rest = classify_heading(s)
        if name and not rest:
            found = True
            current = name
            continue
        if name and rest:
            # Dòng "khóa: nội dung" là mục con, KHÔNG chuyển mục ("Đào tạo: Tốt nghiệp ĐH..." trong
            # phần yêu cầu). Ngoại lệ: dòng ưu tiên -> nice_to_have; khóa yêu cầu/mô tả lớn ở đầu trường.
            if name == "nice_to_have":
                lines.append(Line(s, "nice_to_have", origin_field=origin))
                continue
            if not lines and name in ("requirements", "responsibilities", "benefits"):
                found = True
                current = name
            lines.append(Line(s, current, origin_field=origin))
            continue
        if current not in ("requirements", "nice_to_have") and _BENEFIT_KV_RE.match(fold(_strip_prefix(s))):
            lines.append(Line(s, "benefits", origin_field=origin))
            continue
        lines.append(Line(s, current, origin_field=origin))
    return lines, found, meta


def _mark_intro(lines: list[Line]) -> None:
    """Đoạn mở đầu (trước gạch đầu dòng đầu tiên) có dấu hiệu giới thiệu công ty -> company_intro."""
    for ln in lines:
        if ln.text.startswith("- "):
            break
        if ln.section != "responsibilities":
            break
        f = fold(ln.text)
        if _INTRO_CUE_RE.search(f) and not _RESP_START_RE.match(fold(_strip_prefix(ln.text))):
            ln.section = "company_intro"
        elif len(ln.text) > 40:
            break


def _heuristic_split(lines: list[Line]) -> bool:
    """Khối 'responsibilities' không tiêu đề: chọn điểm cắt k tối đa
    sum_{i<k}(resp_i - req_i) + sum_{i>=k}(req_i - resp_i). Trả về True nếu có cắt."""
    idx = [i for i, ln in enumerate(lines) if ln.section == "responsibilities"]
    if len(idx) < 3:
        return False
    sig = []
    for i in idx:
        f = fold(_strip_prefix(lines[i].text))
        resp = 1 if _RESP_START_RE.match(f) else 0
        req = 1 if _REQ_CUE_RE.search(f) else 0
        if resp and req:
            # "Có kinh nghiệm xây dựng..." bắt đầu bằng động từ nhưng là yêu cầu — ưu tiên yêu cầu
            # nếu dòng bắt đầu bằng cấu trúc "có ..." ; ngược lại hai tín hiệu triệt tiêu
            resp, req = (0, 1) if f.startswith(("co ", "biet ", "have ", "has ")) else (0, 0)
        sig.append(resp - req)
    if not any(s < 0 for s in sig):
        return False
    total_after = -sum(sig)  # điểm khi k = 0 (tất cả là yêu cầu)
    best_k, best = 0, total_after
    running = total_after
    for k in range(1, len(sig) + 1):
        running += 2 * sig[k - 1]
        if running > best:
            best, best_k = running, k
    if best_k >= len(sig):
        return False
    # cần ít nhất 2 dòng yêu cầu rõ ràng sau điểm cắt
    if sum(1 for s in sig[best_k:] if s < 0) < 2:
        return False
    for j in idx[best_k:]:
        lines[j].section = "requirements"
    return True


def _move_nice_lines(lines: list[Line]) -> None:
    for ln in lines:
        if ln.section == "requirements" and _NICE_CUE_RE.search(fold(ln.text)):
            ln.section = "nice_to_have"


def split_jd(rec: dict[str, Any]) -> SectionedJD:
    """Tách mục một bản ghi JD (schema jd-crawler)."""
    out = SectionedJD()
    found_any = False
    has_source_split = bool(rec.get("requirements"))
    for fld, default in (("description", "responsibilities"),
                         ("requirements", "requirements"),
                         ("benefits", "benefits")):
        text = normalize_text(rec.get(fld))
        if not text:
            continue
        lines, found, meta = _split_by_headings(text, default, fld)
        found_any |= found
        for k, v in meta.items():
            out.metadata.setdefault(k, v)
        out.lines.extend(lines)
    _mark_intro(out.lines)
    if found_any:
        out.section_source = "rule"
    elif has_source_split:
        out.section_source = "source"
    if not has_source_split and not any(ln.section == "requirements" for ln in out.lines):
        if _heuristic_split(out.lines):
            out.section_source = "heuristic"
        elif not found_any:
            out.section_source = "none"
    _move_nice_lines(out.lines)
    return out


# ---------------------------------------------------------------------------------------------
# A3 — boilerplate theo công ty
# ---------------------------------------------------------------------------------------------
def _line_key(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", fold(text)).split())


def mark_boilerplate(
    docs: list[tuple[str, SectionedJD]],
    has_skill: Callable[[str], bool],
    *,
    min_jds: int = 3,
    min_chars: int = 25,
) -> dict[str, Any]:
    """Đánh dấu dòng lặp ở >= ``min_jds`` JD của cùng công ty mà không chứa kỹ năng nào.

    ``docs``: danh sách (company_key, SectionedJD). Trả về thống kê cho data card.
    """
    by_company: dict[str, list[SectionedJD]] = defaultdict(list)
    for company, sj in docs:
        by_company[company].append(sj)
    stats: Counter[str] = Counter()
    per_company: Counter[str] = Counter()
    for company, sjs in by_company.items():
        if len(sjs) < min_jds:
            continue
        df: Counter[str] = Counter()
        for sj in sjs:
            df.update({_line_key(ln.text) for ln in sj.lines if len(ln.text) >= min_chars})
        frequent = {k for k, c in df.items() if c >= min_jds}
        if not frequent:
            continue
        for sj in sjs:
            for ln in sj.lines:
                if ln.section not in MATCHING_SECTIONS or len(ln.text) < min_chars:
                    continue
                if _line_key(ln.text) in frequent and not has_skill(ln.text):
                    ln.boilerplate = True
                    stats[ln.section] += 1
                    per_company[company] += 1
    return {
        "lines_marked_by_section": dict(stats),
        "companies_affected": len(per_company),
        "top_companies": per_company.most_common(20),
    }
