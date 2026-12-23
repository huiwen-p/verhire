"""A1 — Chuẩn hóa văn bản tiếng Việt/Anh dùng chung cho JD và CV.

Thứ tự thao tác cố định (xem bảng A1 trong tài liệu quy trình). Hàm ``normalize_text`` là
idempotent: chạy hai lần cho cùng kết quả.
"""

from __future__ import annotations

import re
import unicodedata

# --- 2. Dấu thanh kiểu mới: hoà -> hòa, khoẻ -> khỏe, thuỷ -> thủy --------------------------
# Chỉ áp dụng khi cụm nguyên âm đứng cuối âm tiết (không có phụ âm cuối) — "hoàng" giữ nguyên.
_TONES = {
    "à": "ò", "á": "ó", "ả": "ỏ", "ã": "õ", "ạ": "ọ",
    "è": "ò", "é": "ó", "ẻ": "ỏ", "ẽ": "õ", "ẹ": "ọ",
}
_U_TONES = {"ỳ": "ù", "ý": "ú", "ỷ": "ủ", "ỹ": "ũ", "ỵ": "ụ"}
_PLAIN = {"à": "a", "á": "a", "ả": "a", "ã": "a", "ạ": "a",
          "è": "e", "é": "e", "ẻ": "e", "ẽ": "e", "ẹ": "e",
          "ỳ": "y", "ý": "y", "ỷ": "y", "ỹ": "y", "ỵ": "y"}

_OA_OE_RE = re.compile(r"(?<![qQ])([oO])([àáảãạèéẻẽẹ])(?![\wà-ỹ])")
_UY_RE = re.compile(r"(?<![qQ])([uU])([ỳýỷỹỵ])(?![\wà-ỹ])")


def _fix_oa(m: re.Match[str]) -> str:
    o, v = m.group(1), m.group(2)
    new_o = _TONES[v]
    if o.isupper():
        new_o = new_o.upper()
    return new_o + _PLAIN[v]


def _fix_uy(m: re.Match[str]) -> str:
    u, v = m.group(1), m.group(2)
    new_u = _U_TONES[v]
    if u.isupper():
        new_u = new_u.upper()
    return new_u + _PLAIN[v]


def normalize_tone_marks(text: str) -> str:
    text = _OA_OE_RE.sub(_fix_oa, text)
    return _UY_RE.sub(_fix_uy, text)


# --- 3. Ký tự đặc biệt -------------------------------------------------------------------
_BULLET_LINE_RE = re.compile(r"^[ \t]*[•●▪▫■□◆◇►▶➢➤✓✔☑❖*·○◦\-–—+]+[ \t]*", re.MULTILINE)
_INVISIBLE_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff\u00ad]")
_SPACES_RE = re.compile(r"[ \t\u00a0\u2000-\u200a\u202f\u205f\u3000]+")

# --- 5. Ký hiệu kỹ thuật -------------------------------------------------------------------
_TECH_FIXES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b([Cc])\s+\+\s*\+"), r"\1++"),
    (re.compile(r"\b([CcFf])\s+#"), r"\1#"),
    (re.compile(r"(?<![\w.])\.\s+(NET|Net|net)\b"), r".\1"),
    (re.compile(r"\b(Node|Vue|Next|Nuxt|Express|React|Angular|Three|D3)\s*\.\s+(js|JS|Js)\b"),
     r"\1.\2"),
    (re.compile(r"\bASP\s*\.\s*NET\b", re.IGNORECASE), "ASP.NET"),
]

# --- 6. Số và đơn vị -----------------------------------------------------------------------
_LEADING_ZERO_RE = re.compile(r"(?<![\d.,])0(\d)(\s*(?:\+\s*)?(?:năm|years?|yrs?|tháng|months?)\b)",
                              re.IGNORECASE)
_PLUS_YEARS_RE = re.compile(r"(\d)\s*\+\s*(năm|years?|yrs?)\b", re.IGNORECASE)

_PLACEHOLDER_RE = re.compile(r"\[(EMAIL|PHONE|ZALO|NAME|URL|ADDRESS|ID)\]")


def normalize_text(text: str | None) -> str:
    """Chuẩn hóa một văn bản. Giữ xuống dòng (cần cho tách mục) và giữ hoa/thường."""
    if not text:
        return ""
    t = unicodedata.normalize("NFC", text)
    t = _INVISIBLE_RE.sub("", t)
    t = t.replace("\r\n", "\n").replace("\r", "\n")
    t = normalize_tone_marks(t)
    t = _BULLET_LINE_RE.sub("- ", t)
    t = _SPACES_RE.sub(" ", t)
    for pat, rep in _TECH_FIXES:
        t = pat.sub(rep, t)
    t = _LEADING_ZERO_RE.sub(r"\1\2", t)
    t = _PLUS_YEARS_RE.sub(r"\1+ \2", t)
    lines = [ln.strip() for ln in t.split("\n")]
    out: list[str] = []
    blank = False
    for ln in lines:
        if not ln:
            if out and not blank:
                out.append("")
            blank = True
            continue
        blank = False
        out.append(ln)
    return "\n".join(out).strip()


def strip_placeholders(text: str) -> str:
    """Bỏ token ẩn danh ([EMAIL], [PHONE]...) trước khi đưa vào mô hình (bước G)."""
    return re.sub(r"[ \t]{2,}", " ", _PLACEHOLDER_RE.sub("", text))


def fold(text: str) -> str:
    """Chữ thường + bỏ dấu tiếng Việt (đ -> d). Dùng cho so khớp từ khóa, không dùng để hiển thị."""
    t = unicodedata.normalize("NFD", text.lower()).replace("đ", "d")
    return "".join(ch for ch in t if unicodedata.category(ch) != "Mn")


_VI_CHARS = set("ăâđêôơưàảãạáằẳẵặắầẩẫậấèẻẽẹéềểễệếìỉĩịíòỏõọóồổỗộốờởỡợớùủũụúừửữựứỳỷỹỵý")


def detect_language(text: str) -> str | None:
    """Cùng ngưỡng với jd-crawler: tỉ lệ ký tự đặc trưng tiếng Việt trên tổng chữ cái."""
    letters = [c for c in text.lower() if c.isalpha()]
    if len(letters) < 30:
        return None
    ratio = sum(c in _VI_CHARS for c in letters) / len(letters)
    if ratio > 0.06:
        return "vi"
    if ratio < 0.01:
        return "en"
    return "mixed"
