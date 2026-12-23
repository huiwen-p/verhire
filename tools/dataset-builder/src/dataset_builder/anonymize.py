"""A7 — Ẩn danh và chuẩn bị bản phát hành.

- Định danh công ty do ``companies.resolve_companies`` cấp (company_id/group_id/status); bảng ánh xạ
  tên thật để trong data/private/. Tên công ty trong văn bản được che bằng ``[COMPANY]``.
- Gỡ URL nguồn, quét PII còn sót (email, SĐT, tên người liên hệ dạng "Ms. Lan – HR").
"""

from __future__ import annotations

import re
from typing import Any


def company_mask_pattern(raw_name: str | None, brand_tokens: list[str]) -> re.Pattern[str] | None:
    """Mẫu tìm tên công ty trong văn bản: tên đầy đủ như nguồn ghi + các token thương hiệu.

    Chỉ che được những gì khớp chuỗi; tên viết khác (dịch, viết tắt lạ) vẫn có thể còn sót —
    báo cáo bước A đếm phần còn sót theo token thương hiệu, không khẳng định ẩn danh hoàn toàn.
    """
    alts = [re.escape(t) for t in brand_tokens if len(t) >= 3]
    if raw_name and len(raw_name.strip()) >= 4:
        alts.append(re.escape(raw_name.strip()))
    if not alts:
        return None
    alts.sort(key=len, reverse=True)
    return re.compile(r"(?<![\w])(" + "|".join(alts) + r")(?![\w])", re.IGNORECASE)


EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?84|0)(?:[ \t.\-]?\d){8,10}(?!\d)")
URL_RE = re.compile(r"\b(?:https?://|www\.)\S+", re.IGNORECASE)
CONTACT_NAME_RE = re.compile(
    r"\b(Mr|Ms|Mrs|Miss|Anh|Chị|Chi|Ông|Bà)\.?[ \t]+[A-ZĐ][a-zà-ỹ]+(?:[ \t]+[A-ZĐ][a-zà-ỹ]+){0,2}"
    r"(?=[ \t]*[-–:(]|[ \t]*\d|[ \t]+(?:HR|nhân sự|tuyển dụng)|$)", re.MULTILINE)


def scrub_text(text: str, company_re: re.Pattern[str] | None = None) -> tuple[str, dict[str, int]]:
    counts = {"email": 0, "phone": 0, "url": 0, "contact_name": 0, "company": 0}

    def sub(pat: re.Pattern[str], token: str, key: str, s: str) -> str:
        def rep(_: re.Match[str]) -> str:
            counts[key] += 1
            return token
        return pat.sub(rep, s)

    t = sub(EMAIL_RE, "[EMAIL]", "email", text)
    t = sub(URL_RE, "[URL]", "url", t)
    t = sub(PHONE_RE, "[PHONE]", "phone", t)
    t = sub(CONTACT_NAME_RE, "[NAME]", "contact_name", t)
    if company_re is not None:
        t = sub(company_re, "[COMPANY]", "company", t)
    return t, counts


def pii_findings(text: str) -> dict[str, int]:
    return {
        "email": len(EMAIL_RE.findall(text)),
        "phone": len(PHONE_RE.findall(text)),
        "url": len(URL_RE.findall(text)),
        "contact_name": len(CONTACT_NAME_RE.findall(text)),
    }


def anonymize_jd(doc: dict[str, Any], identity: dict[str, str],
                 company_re: re.Pattern[str] | None = None) -> tuple[dict[str, Any], dict[str, int]]:
    """Gắn định danh công ty, quét PII + che tên công ty trong mọi trường văn bản. Trả về (doc, số lần thay)."""
    total = {"email": 0, "phone": 0, "url": 0, "contact_name": 0, "company": 0}
    doc = dict(doc)
    doc.update(identity)
    for key in ("matching_text", "sections_full"):
        new = {}
        for name, text in doc.get(key, {}).items():
            t, c = scrub_text(text, company_re)
            for k, v in c.items():
                total[k] += v
            new[name] = t
        doc[key] = new
    for lst in ("must_skills", "nice_skills", "certifications", "languages"):
        for d in doc.get(lst, []):
            d["evidence"], _ = scrub_text(d["evidence"], company_re)
    for k in ("years_evidence", "title_raw", "title_norm"):
        if doc.get(k):
            doc[k], _ = scrub_text(doc[k], company_re)
    if doc.get("education") and doc["education"].get("evidence"):
        doc["education"]["evidence"], _ = scrub_text(doc["education"]["evidence"], company_re)
    return doc, total
