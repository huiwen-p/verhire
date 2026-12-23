"""E6 — Hậu kiểm tự động CV giả lập (KHÔNG phải xác nhận độ trung thành).

Bốn kiểm tra độc lập với mô hình M0 và bộ trích xuất kỹ năng: rò rỉ câu chữ từ JD đích, ngôn ngữ, độ dài +
cấu trúc, PII. Kiểm tra "trung thành với hồ sơ" trước đây dùng chính bộ trích xuất kỹ năng của M0 để lọc CV
— làm benchmark thiên vị M0 — nên đã bị bỏ. Độ trung thành giờ do NGƯỜI xác nhận (``validation.py``).
"""

from __future__ import annotations

import re
from typing import Any

from ..anonymize import pii_findings
from ..normalize import detect_language, fold

LENGTH_BOUNDS = {"short": (600, 4000), "medium": (1200, 7000), "long": (2000, 11000)}
THRESHOLDS = {"jaccard_3gram": 0.10, "max_common_run": 8}
# tiêu đề mục — nhận dạng bằng mẫu riêng (không dùng split_cv của bộ trích xuất)
_SECTION_PATTERNS = {
    "experience": re.compile(r"^\W*(kinh nghiem|qua trinh (cong tac|lam viec)|work experience|experience"
                             r"|employment|professional experience)", re.M),
    "education": re.compile(r"^\W*(hoc van|trinh do hoc van|education|qua trinh hoc tap|academic)", re.M),
}


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9+#]+", fold(text))


def ngram_set(words: list[str], n: int) -> set[tuple[str, ...]]:
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def leakage(cv_text: str, jd_text: str) -> dict[str, Any]:
    cw, jw = _words(cv_text), _words(jd_text)
    a, b = ngram_set(cw, 3), ngram_set(jw, 3)
    jac = len(a & b) / len(a | b) if a and b else 0.0
    run = 0
    for n in range(THRESHOLDS["max_common_run"], 31):
        if ngram_set(cw, n) & ngram_set(jw, n):
            run = n
        else:
            break
    return {"jaccard_3gram": round(jac, 4), "common_run_ge": run}


def postcheck(profile: dict[str, Any], text: str, target_jd: dict[str, Any] | None) -> dict[str, Any]:
    res: dict[str, Any] = {}
    # 1. Rò rỉ câu chữ từ JD đích
    if target_jd:
        lk = leakage(text, "\n".join(target_jd["matching_text"].values()))
        lk["passed"] = (lk["jaccard_3gram"] < THRESHOLDS["jaccard_3gram"]
                        and lk["common_run_ge"] < THRESHOLDS["max_common_run"])
        res["leakage"] = lk
    else:
        res["leakage"] = {"passed": True, "skipped": "no target"}
    # 2. Ngôn ngữ
    lang = detect_language(text)
    want = profile["render"]["language"]
    # CV tiếng Anh của người Việt có tên riêng/địa danh có dấu -> bộ đo có thể trả "mixed"
    res["language"] = {"detected": lang, "expected": want,
                       "passed": lang == want or (want == "en" and lang == "mixed")}
    # 3. Độ dài, cấu trúc
    lo, hi = LENGTH_BOUNDS[profile["render"]["length"]]
    folded = fold(text)
    missing_secs = [k for k, pat in _SECTION_PATTERNS.items() if not pat.search(folded)]
    res["structure"] = {"chars": len(text), "bounds": [lo, hi], "missing_sections": missing_secs,
                        "passed": lo <= len(text) <= hi and not missing_secs}
    # 4. PII thật
    pii = {k: v for k, v in pii_findings(text).items() if v}
    res["pii"] = {"found": pii, "passed": not pii}
    res["passed"] = all(v["passed"] for v in res.values() if isinstance(v, dict))
    res["failed_checks"] = [k for k, v in res.items() if isinstance(v, dict) and not v["passed"]]
    res["fidelity"] = "requires_human_validation"
    return res
