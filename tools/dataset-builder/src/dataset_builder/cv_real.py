"""Bước D — Xử lý CV thật: trích văn bản, ẩn danh, cấu trúc hóa, rà soát.

Thư mục đầu vào (KHÔNG commit, nằm trong data/private/):
    data/private/cv_raw/<mã>.pdf|.docx|.txt
    data/private/consent_log.csv   (cột: cv_code, consent_date, channel, scope) — không ghi tên người

``services/doc-sandbox`` hiện mới là khung (chỉ có /health), nên bước trích văn bản tạm dùng pypdf /
python-docx ngay trong tiến trình này; khi sandbox xong thì chuyển sang gọi sandbox (D2).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .anonymize import EMAIL_RE, PHONE_RE, URL_RE
from .cv_synth.catalog import SURNAMES
from .extract import extract_cv_skills, split_cv
from .io import read_csv
from .normalize import detect_language, fold, normalize_text
from .skills import Taxonomy

SUPPORTED = {".pdf", ".docx", ".txt", ".md"}
CONSENT_FIELDS = ("cv_code", "consent_date", "channel", "scope")
# Họ Việt: danh sách mở rộng (phổ biến + ít gặp), so khớp sau khi bỏ dấu — CV hay viết không dấu ("Nguyen Van An").
_EXTRA_SURNAMES = """Âu Bạch Bế Biện Cái Cấn Cầm Châu Chúc Chung Công Cù Diệp Doãn Đàm Đào Điền Đồng Đới Giang Giáp
Hàn Hầu
Hứa Kha Khổng Khúc Kim La Lại Lạc Lăng Lò Lục Lữ Lương Mạc Mạch Mẫn Nghiêm Ngụy Nhan Ninh Nông Ông Phí Phó Phùng
Quan Quản Sầm Sơn Tăng Thạch Thái Thân Thi Tiêu Tôn Tống Trang Triệu Từ Ưng Văn Vi Viên Vương Xa Yên""".split()
_SURNAME_FOLDED = {fold(x) for x in [*SURNAMES, *_EXTRA_SURNAMES]}
_NAME_WORD = r"[A-ZĐÀ-Ỹ][a-zà-ỹ]+"
_UPPER_WORD = r"[A-ZĐÀ-Ỹ]{2,}"

_DOB_RE = re.compile(r"(?im)^.*\b(ngày sinh|năm sinh|date of birth|dob|birthday|sinh ngày)\b.*$")
_GENDER_RE = re.compile(r"(?im)^.*\b(giới tính|gender|sex|tình trạng hôn nhân|marital status|hôn nhân)\b.*$")
_ADDRESS_RE = re.compile(r"(?im)^(.*\b(địa chỉ|address|nơi ở|thường trú|tạm trú)\b\s*:?).*$")
_ID_RE = re.compile(r"(?<!\d)\d{9}(?:\d{3})?(?!\d)")
_SOCIAL_RE = re.compile(r"(?i)\b(?:facebook|fb|linkedin|github|zalo|skype|telegram)\.?(?:com)?/?\S*")
_LABELLED_NAME_RE = re.compile(r"(?im)^(\W*(?:họ và tên|họ tên|ho va ten|ho ten|full name|name|tên)\s*[:：-]\s*)(.+)$")
_NAME_LINE = re.compile(rf"^\s*#*\s*((?:{_NAME_WORD}|{_UPPER_WORD})(?:\s+(?:{_NAME_WORD}|{_UPPER_WORD})){{1,4}})\s*$")
_NAME_SEQ = re.compile(rf"\b(?:{_NAME_WORD}|{_UPPER_WORD})(?:\s+(?:{_NAME_WORD}|{_UPPER_WORD})){{1,3}}\b")


def _is_person_name(words: list[str]) -> bool:
    """Chuỗi 2–5 từ viết hoa, có họ Việt ở ĐẦU (Nguyễn Văn An) hoặc CUỐI (An Nguyen — kiểu tiếng Anh)."""
    return 2 <= len(words) <= 5 and (fold(words[0]) in _SURNAME_FOLDED or fold(words[-1]) in _SURNAME_FOLDED)


def extract_text(path: Path) -> dict[str, Any]:
    ext = path.suffix.lower()
    warnings: list[str] = []
    if ext == ".pdf":
        from pypdf import PdfReader  # optional dependency [docs]

        reader = PdfReader(str(path))
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
        if len(text.strip()) < 200:
            warnings.append("pdf_text_too_short_maybe_scanned")
    elif ext == ".docx":
        import docx  # python-docx

        d = docx.Document(str(path))
        parts = [p.text for p in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                parts.append(" | ".join(c.text for c in row.cells))
        text = "\n".join(parts)
    else:
        text = path.read_text(encoding="utf-8", errors="replace")
    return {"text": text, "chars": len(text), "parse_warnings": warnings,
            "extractor": "pypdf" if ext == ".pdf" else "python-docx" if ext == ".docx" else "plain"}


def anonymize_cv(text: str) -> tuple[str, dict[str, int]]:
    """Ẩn danh CV thật. Giữ tên công ty cũ và trường (cần cho đánh giá), xóa thuộc tính nhạy cảm."""
    counts: dict[str, int] = {}

    def sub(pat: re.Pattern[str], rep: str, key: str, t: str) -> str:
        new, n = pat.subn(rep, t)
        counts[key] = counts.get(key, 0) + n
        return new

    t = normalize_text(text)
    t = sub(EMAIL_RE, "[EMAIL]", "email", t)
    t = sub(_SOCIAL_RE, "[URL]", "social", t)
    t = sub(URL_RE, "[URL]", "url", t)
    t = sub(PHONE_RE, "[PHONE]", "phone", t)
    t = sub(_DOB_RE, "", "dob_line", t)
    t = sub(_GENDER_RE, "", "gender_line", t)
    t = sub(_ADDRESS_RE, r"\1 [ADDRESS]", "address", t)
    t = sub(_ID_RE, "[ID]", "id_number", t)
    # Họ tên (1): dòng có nhãn "Họ và tên: …" ở bất kỳ đâu
    names: list[list[str]] = []

    def labelled(m: re.Match[str]) -> str:
        names.append(m.group(2).split())
        counts["name"] = counts.get("name", 0) + 1
        return m.group(1) + "[NAME]"

    t = _LABELLED_NAME_RE.sub(labelled, t)
    # Họ tên (2): dòng chỉ gồm họ tên trong 6 dòng đầu (có dấu, không dấu, viết hoa, tên trước họ sau)
    lines = t.split("\n")
    for i, line in enumerate(lines[:6]):
        m = _NAME_LINE.match(line)
        if m and _is_person_name(m.group(1).split()):
            names.append(m.group(1).split())
            lines[i] = line.replace(m.group(1), "[NAME]")
            counts["name"] = counts.get("name", 0) + 1
            break
    t = "\n".join(lines)
    # Họ tên (3): mọi lần xuất hiện khác của họ tên đã thấy — đúng THỨ TỰ từ, không phân biệt hoa/thường/dấu
    for words in names:
        if len(words) < 2:
            continue
        pat = re.compile(r"(?i)\b" + r"\s+".join(re.escape(w) for w in words) + r"\b")
        t, n = pat.subn("[NAME]", t)
        # bản không dấu ("Nguyen Van An" khi dòng tiêu đề có dấu, hoặc ngược lại) — so trên bản bỏ dấu
        folded_pat = re.compile(r"\b" + r"\s+".join(re.escape(fold(w)) for w in words) + r"\b")
        out_lines = []
        for line in t.split("\n"):
            fl = fold(line)
            if len(fl) == len(line):  # bỏ dấu giữ nguyên độ dài → vị trí khớp dùng lại được trên dòng gốc
                for m2 in reversed(list(folded_pat.finditer(fl))):
                    line = line[:m2.start()] + "[NAME]" + line[m2.end():]
                    n += 1
            out_lines.append(line)
        t = "\n".join(out_lines)
        counts["name"] = counts.get("name", 0) + n
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip(), counts


# địa danh mở đầu bằng chữ trùng họ ("Hà Nội", "Cao Bằng") — không gắn cờ
_PLACES = {"ha noi", "ha giang", "ha nam", "ha tinh", "ha long", "ha dong", "cao bang", "lam dong", "dong nai",
           "dong thap", "dong da", "lang son", "kim ma", "kim lien", "phan thiet", "phan rang", "phu quoc",
           "mai dich", "tran duy hung", "le van luong", "nguyen trai", "ho chi minh", "thai binh", "thai nguyen",
           "quang ninh", "quang nam", "quang ngai", "quang tri", "quang binh", "bac ninh", "bac giang"}


def residual_name_flags(text: str) -> list[int]:
    """Số dòng (1-based) còn chuỗi trông như họ tên người Việt sau ẩn danh. Chỉ trả số dòng — không trả nội dung
    (tránh in PII ra log/báo cáo). Đây là cờ để người rà soát xem, KHÔNG phải bảo đảm đã ẩn danh hết."""
    out = []
    for i, line in enumerate(text.split("\n"), start=1):
        hit = False
        for m in _NAME_SEQ.finditer(line):
            w = m.group(0).split()
            for a in range(len(w)):
                for b in range(a + 2, min(len(w), a + 4) + 1):
                    win = w[a:b]
                    fw = fold(" ".join(win))
                    if fold(win[0]) in _SURNAME_FOLDED and not any(fw.startswith(pl) for pl in _PLACES):
                        hit = True
        if hit:
            out.append(i)
    return out


def load_consent(consent_csv: Path) -> tuple[dict[str, dict[str, str]], list[dict[str, str]]]:
    """Bản ghi đồng ý hợp lệ (đủ mọi cột, không rỗng) và danh sách dòng bị loại (kèm lý do, không kèm nội dung)."""
    if not consent_csv.exists():
        raise FileNotFoundError(f"{consent_csv}: không có sổ đồng ý — không xử lý CV thật nào")
    rows = read_csv(consent_csv)
    if rows and set(CONSENT_FIELDS) - set(rows[0]):
        raise ValueError(f"{consent_csv}: thiếu cột {sorted(set(CONSENT_FIELDS) - set(rows[0]))}")
    ok, bad = {}, []
    for n, r in enumerate(rows, start=2):
        missing = [k for k in CONSENT_FIELDS if not (r.get(k) or "").strip()]
        if missing:
            bad.append({"line": str(n), "reason": f"missing:{','.join(missing)}"})
        else:
            ok[r["cv_code"].strip()] = r
    return ok, bad


def eligible_real_cvs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """CV thật được dùng ở bước sau: đã có người rà (checked=true VÀ checked_by không rỗng)."""
    return [r for r in rows if r.get("review", {}).get("checked") is True
            and (r["review"].get("checked_by") or "").strip()]


def process_real_cvs(raw_dir: Path, consent_csv: Path, tax: Taxonomy) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    consent, bad_consent = load_consent(consent_csv)
    out, skipped = [], []
    for path in sorted(raw_dir.glob("*")):
        if path.suffix.lower() not in SUPPORTED:
            continue
        code = path.stem
        if code not in consent:
            skipped.append({"file_code": code, "reason": "no_valid_consent_record"})
            continue
        ext = extract_text(path)
        text, counts = anonymize_cv(ext["text"])
        sk = extract_cv_skills(text, tax)
        out.append({
            "cv_id": f"real_{code}",
            "origin": "real",
            "text": text,
            "language": detect_language(text),
            "sections_found": sorted(split_cv(text)),
            "skills_detected": sorted(sk["skills"]),
            "certifications_detected": sorted(sk["certifications"]),
            "anonymization": counts,
            "residual_name_lines": residual_name_flags(text),
            "parse": {k: v for k, v in ext.items() if k != "text"},
            "review": {"anonymized_by": "auto", "checked_by": "", "checked": False},
            "role_family": "",  # điền tay khi rà soát (D4)
            "seniority": "",
        })
    return out, {"n_processed": len(out), "skipped": skipped, "invalid_consent_rows": bad_consent,
                 "cvs_with_residual_name_flags": sum(1 for r in out if r["residual_name_lines"]),
                 "note": "Ẩn danh tự động KHÔNG hoàn hảo. Bắt buộc rà tay 100% (review.checked=true + checked_by) "
                         "trước khi dùng; CV chưa rà bị loại ở mọi bước sau."}
