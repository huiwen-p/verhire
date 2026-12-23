"""Bước G — Biểu diễn đầu vào và hai baseline chạy được ngay: M0 (luật/kỹ năng) và M1 (TF-IDF).

M2 (embedding) và M3 (LLM rerank) thuộc ``services/ai-engine``; ở đây chỉ cung cấp hàm dựng đầu vào
chung để mọi mô hình nhận CÙNG nội dung gốc (tránh so sánh lệch do tiền xử lý khác nhau).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from .cv_synth.rules import AS_OF, month
from .extract import extract_cv_skills, parse_years
from .normalize import fold, normalize_text, strip_placeholders
from .skills import Taxonomy

# ------------------------------------------------------------------------------------------
# Đầu vào chung
# ------------------------------------------------------------------------------------------
_SENSITIVE_LINE = re.compile(r"(?im)^.*\b(ngày sinh|năm sinh|giới tính|gender|date of birth|hôn nhân|marital)\b.*$")


def jd_input(doc: dict[str, Any], *, drop_boilerplate: bool = True) -> str:
    """Văn bản JD cho matching: trách nhiệm + yêu cầu + ưu tiên (không có giới thiệu/phúc lợi)."""
    if drop_boilerplate:
        parts = doc["matching_text"]
    else:
        parts = {k: v for k, v in doc["sections_full"].items()
                 if k in ("responsibilities", "requirements", "nice_to_have")}
    head = doc.get("title_norm") or ""
    return strip_placeholders(head + "\n" + "\n".join(parts.values())).strip()


def cv_input(text: str) -> str:
    """Văn bản CV cho matching: bỏ token ẩn danh và dòng thuộc tính nhạy cảm."""
    t = normalize_text(text)
    t = _SENSITIVE_LINE.sub("", t)
    t = re.sub(r"\[(NAME|EMAIL|PHONE|URL|ADDRESS|ID)\]", " ", t)
    return re.sub(r"[ \t]{2,}", " ", t).strip()


# ------------------------------------------------------------------------------------------
# Số năm kinh nghiệm từ văn bản CV (dùng cho M0 và cho phát hiện bất nhất trên văn bản)
# ------------------------------------------------------------------------------------------
_MONTH_YEAR = r"(?:(\d{1,2})\s*[/.\-]\s*)?((?:19|20)\d{2})(?:\s*[/.\-]\s*(\d{1,2}))?"
_END = r"(nay|hiện tại|hien tai|present|now|current|đến nay|den nay)"
_RANGE_DATES = re.compile(_MONTH_YEAR + r"\s*(?:–|-|—|~|đến|to)\s*(?:" + _MONTH_YEAR + r"|" + _END + r")",
                          re.IGNORECASE)


def date_spans(text: str, as_of: str = AS_OF) -> list[tuple[int, int, str]]:
    spans = []
    for line in text.split("\n"):
        for m in _RANGE_DATES.finditer(line):
            m1, y1, m1b, m2, y2, m2b, end_word = m.groups()
            sm = int(m1 or m1b or 1)
            s = int(y1) * 12 + max(1, min(sm, 12)) - 1
            if end_word:
                e = month(as_of)
            else:
                em = int(m2 or m2b or 12)
                e = int(y2) * 12 + max(1, min(em, 12)) - 1
            if e > s:
                spans.append((s, e, line.strip()))
    return spans


def cv_years(text: str, *, as_of: str = AS_OF, exclude: Callable[[str], bool] | None = None) -> float | None:
    """Số năm kinh nghiệm: ưu tiên hợp các khoảng thời gian trong mục kinh nghiệm; fallback câu tự khai."""
    from .extract import split_cv

    secs = split_cv(text)
    exp_text = secs.get("experience", "")
    lines = []
    for ln in exp_text.split("\n"):
        f = fold(ln)
        if exclude and exclude(ln):
            continue
        if re.search(r"(thuc tap|intern|part[- ]time|ban thoi gian|freelance)", f):
            continue
        lines.append(ln)
    spans = sorted((s, e) for s, e, _ in date_spans("\n".join(lines), as_of))
    if spans:
        total, cs, ce = 0, None, None
        for s, e in spans:
            if ce is None or s > ce:
                if ce is not None:
                    total += ce - cs
                cs, ce = s, e
            else:
                ce = max(ce, e)
        total += ce - cs
        return round(total / 12, 1)
    claims = parse_years(secs.get("summary", "") or text[:800])
    return float(claims[0]["min"]) if claims else None


# ------------------------------------------------------------------------------------------
# M0 — luật dựa trên kỹ năng chuẩn hóa
# ------------------------------------------------------------------------------------------
def m0_score(jd: dict[str, Any], cv_text: str, tax: Taxonomy, *, cache: dict[str, Any] | None = None,
             cv_id: str | None = None) -> dict[str, Any]:
    if cache is not None and cv_id in cache:
        cvinfo = cache[cv_id]
    else:
        found = extract_cv_skills(cv_text, tax)
        cvinfo = {"skills": set(found["skills"]) | set(found["certifications"]), "years": cv_years(cv_text)}
        if cache is not None and cv_id is not None:
            cache[cv_id] = cvinfo
    have = cvinfo["skills"]

    def best(sid: str) -> float:
        if sid in have:
            return 1.0
        return max((tax.closeness(sid, h) for h in have), default=0.0)

    must = [s["skill"] for s in jd["must_skills"] if tax.skills[s["skill"]].kind == "skill"]
    must += [c["skill"] for c in jd["certifications"] if c["required"]]
    nice = [s["skill"] for s in jd["nice_skills"]] + [c["skill"] for c in jd["certifications"] if not c["required"]]
    # kỹ năng lõi (không ngầm định) nặng gấp đôi kỹ năng chỉ xuất hiện trong phần mô tả công việc
    w = {s["skill"]: (1.0 if s.get("implicit") else 2.0) for s in jd["must_skills"]}
    must_cov = (sum(w.get(s, 2.0) * best(s) for s in must) / sum(w.get(s, 2.0) for s in must)) if must else 0.0
    nice_cov = (sum(best(s) for s in nice) / len(nice)) if nice else 0.0
    ymin = jd.get("years_min")
    cy = cvinfo["years"]
    if ymin is None or ymin == 0:
        yfit = 1.0
    elif cy is None:
        yfit = 0.5
    else:
        yfit = min(1.0, cy / ymin) if cy < ymin else 1.0
    score = 0.7 * must_cov + 0.15 * nice_cov + 0.15 * yfit
    matched = sorted(s for s in must if best(s) == 1.0)
    partial = sorted(s for s in must if 0 < best(s) < 1.0)
    missing = sorted(s for s in must if best(s) == 0.0)
    return {"score": round(score, 5), "must_coverage": round(must_cov, 4), "nice_coverage": round(nice_cov, 4),
            "years_fit": round(yfit, 3), "matched": matched, "partial": partial, "missing": missing}


def rank_m0(queries: list[dict[str, Any]], jds: dict[str, dict[str, Any]], cvs: list[dict[str, Any]],
            tax: Taxonomy) -> dict[str, list[tuple[str, float]]]:
    cache: dict[str, Any] = {}
    out = {}
    for q in queries:
        jd = jds[q["jd_id"]]
        scored = [(c["cv_id"], m0_score(jd, c["text"], tax, cache=cache, cv_id=c["cv_id"])["score"]) for c in cvs]
        out[q["query_id"]] = sorted(scored, key=lambda x: (-x[1], x[0]))
    return out


# ------------------------------------------------------------------------------------------
# M1 — TF-IDF
# ------------------------------------------------------------------------------------------
_TOKEN_RE = re.compile(r"[a-zà-ỹđ0-9]+(?:[+#]+|\.(?:js|net|io)\b)?|\.net\b|c\+\+|c#", re.IGNORECASE)
_STOP = set("""và của các có cho với là được trong để một những theo về từ tại khi các đã này các như
the and of to in for with on a an is are be as at by or from that this will you we our your""".split())


def syllable_tokens(text: str) -> list[str]:
    return [t for t in (m.group(0).lower() for m in _TOKEN_RE.finditer(text)) if t not in _STOP]


def pyvi_tokens(text: str) -> list[str]:
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        from pyvi import ViTokenizer
    seg = ViTokenizer.tokenize(text.replace("C++", "cplusplus").replace("C#", "csharp")
                               .replace(".NET", "dotnet").replace(".Net", "dotnet"))
    return [t.lower() for t in seg.split() if re.search(r"\w", t) and t.lower() not in _STOP]


def with_skill_ids(text: str, tax: Taxonomy) -> str:
    """Mở rộng alias -> ID kỹ năng chuẩn (ablation 'chuẩn hóa alias' của M1)."""
    ids = sorted(tax.skill_ids(text))
    return text + "\n" + " ".join(f"skill_{i}" for i in ids)


class TfidfRanker:
    def __init__(self, *, tokenizer: str = "syllable", ngram: tuple[int, int] = (1, 2),
                 expand_skills: bool = True, tax: Taxonomy | None = None) -> None:
        self.tokenizer = tokenizer
        self.expand = expand_skills and tax is not None
        self.tax = tax
        tok = syllable_tokens if tokenizer == "syllable" else pyvi_tokens
        self.vec = TfidfVectorizer(tokenizer=tok, lowercase=False, token_pattern=None, ngram_range=ngram,
                                   sublinear_tf=True, min_df=1, norm="l2")

    def _prep(self, t: str) -> str:
        return with_skill_ids(t, self.tax) if self.expand and self.tax else t

    def fit(self, corpus: list[str]) -> TfidfRanker:
        self.vec.fit([self._prep(t) for t in corpus])
        return self

    def rank(self, queries: dict[str, str], docs: dict[str, str]) -> dict[str, list[tuple[str, float]]]:
        d_ids = list(docs)
        D = self.vec.transform([self._prep(docs[i]) for i in d_ids])
        out = {}
        for qid, qt in queries.items():
            q = self.vec.transform([self._prep(qt)])
            s = (D @ q.T).toarray().ravel()
            order = np.lexsort((np.array(d_ids), -s))
            out[qid] = [(d_ids[i], round(float(s[i]), 6)) for i in order]
        return out


def run_m1(queries: list[dict[str, Any]], jds: dict[str, dict[str, Any]], cvs: list[dict[str, Any]],
           tax: Taxonomy, *, tokenizer: str = "syllable", expand_skills: bool = True,
           drop_boilerplate: bool = True) -> dict[str, list[tuple[str, float]]]:
    """IDF học trên toàn bộ JD + kho CV (không dùng nhãn nên không rò rỉ)."""
    jd_texts = {jid: jd_input(d, drop_boilerplate=drop_boilerplate) for jid, d in jds.items()}
    cv_texts = {c["cv_id"]: cv_input(c["text"]) for c in cvs}
    r = TfidfRanker(tokenizer=tokenizer, expand_skills=expand_skills, tax=tax)
    r.fit(list(jd_texts.values()) + list(cv_texts.values()))
    return r.rank({q["query_id"]: jd_texts[q["jd_id"]] for q in queries}, cv_texts)

