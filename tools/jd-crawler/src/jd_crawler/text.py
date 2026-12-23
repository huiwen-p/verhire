"""Chuyển HTML -> văn bản, ẩn thông tin liên hệ cá nhân, nhận diện ngôn ngữ."""

from __future__ import annotations

import re
import unicodedata

from bs4 import BeautifulSoup

_BLOCK_TAGS = ("p", "div", "li", "br", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "ul", "ol")

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# Số điện thoại VN: +84/84/0 + 9-10 chữ số, cho phép dấu cách/chấm/gạch ngang
PHONE_RE = re.compile(r"(?<!\d)(?:\+?84|0)(?:[\s.\-]?\d){8,10}(?!\d)")
ZALO_RE = re.compile(r"(?:https?://)?zalo\.me/\S+", re.I)

_VI_CHARS = set(
    "ăâđêôơưàảãạáằẳẵặắầẩẫậấèẻẽẹéềểễệếìỉĩịíòỏõọóồổỗộốờởỡợớùủũụúừửữựứỳỷỹỵý"
)


def html_to_text(html: str | None) -> str | None:
    if not html:
        return None
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    for tag in soup.find_all(_BLOCK_TAGS):
        if tag.name == "li":
            tag.insert_before("\n- ")
        else:
            tag.insert_before("\n")
        tag.insert_after("\n")
    text = soup.get_text()
    return clean_text(text)


def clean_text(text: str | None) -> str | None:
    if not text:
        return None
    text = unicodedata.normalize("NFC", text).replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    out: list[str] = []
    for ln in lines:
        if ln in ("", "-"):
            if out and out[-1] != "":
                out.append("")
            continue
        out.append(ln)
    result = "\n".join(out).strip()
    return result or None


def scrub_pii(text: str | None) -> str | None:
    """Ẩn email, số điện thoại, link Zalo của người liên hệ tuyển dụng."""
    if not text:
        return text
    text = EMAIL_RE.sub("[EMAIL]", text)
    text = ZALO_RE.sub("[ZALO]", text)
    text = PHONE_RE.sub("[PHONE]", text)
    return text


def detect_language(*parts: str | None) -> str | None:
    text = " ".join(p for p in parts if p).lower()
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 30:
        return None
    ratio = sum(c in _VI_CHARS for c in letters) / len(letters)
    if ratio > 0.06:
        return "vi"
    if ratio < 0.01:
        return "en"
    return "mixed"
