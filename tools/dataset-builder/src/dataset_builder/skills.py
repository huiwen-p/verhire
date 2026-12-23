"""A5 — Danh mục kỹ năng song ngữ và bộ so khớp kỹ năng có dẫn chứng (evidence).

So khớp theo từng dòng để dẫn chứng luôn là một dòng nguyên văn của văn bản đầu vào.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from .normalize import fold

RESOURCES = Path(__file__).resolve().parents[2] / "resources"
DEFAULT_TAXONOMY = RESOURCES / "skill_taxonomy.yaml"

_FOLD_LEFT = r"(?<![a-z0-9+#])"
_FOLD_RIGHT = r"(?![a-z0-9+#])"


@dataclass(frozen=True)
class Skill:
    id: str
    label: str
    group: str
    kind: str = "skill"
    aliases: tuple[str, ...] = ()
    related: tuple[str, ...] = ()
    parents: tuple[str, ...] = ()


@dataclass
class SkillHit:
    skill: str
    raw: str  # chuỗi khớp trong văn bản gốc (hoặc đã fold)
    line_no: int
    evidence: str  # dòng nguyên văn


def _alias_pattern(alias: str) -> tuple[re.Pattern[str], bool, str | None]:
    """Trả về (pattern, case_sensitive_on_original, needle).

    ``needle`` là chuỗi con bắt buộc phải có (lọc nhanh bằng ``in`` trước khi chạy regex).
    """
    if alias.startswith("re:"):
        return re.compile(alias[3:]), True, None
    if any(ch.isupper() for ch in alias):
        body = re.escape(alias)
        left = r"(?<![\w+#])" if alias[0].isalnum() else r"(?<![\w])"
        right = r"(?![\w+#])" if alias[-1].isalnum() else ""
        return re.compile(left + body + right), True, alias
    folded = fold(alias)
    parts = folded.split()
    body = r"[\s\-_]?".join(re.escape(p) for p in parts)
    left = _FOLD_LEFT if folded[0].isalnum() else r"(?<![a-z0-9])"
    right = _FOLD_RIGHT if folded[-1].isalnum() else r"(?![a-z0-9])"
    return re.compile(left + body + right), False, max(parts, key=len)


@dataclass
class Taxonomy:
    skills: dict[str, Skill]
    _fold_patterns: list[tuple[str, re.Pattern[str], str | None]] = field(default_factory=list)
    _case_patterns: list[tuple[str, re.Pattern[str], str | None]] = field(default_factory=list)
    source: Path | None = None  # tệp YAML đã nạp (để ghi lineage)

    @classmethod
    def load(cls, path: str | Path = DEFAULT_TAXONOMY) -> Taxonomy:
        with open(path, encoding="utf-8") as f:
            raw: dict[str, dict[str, Any]] = yaml.safe_load(f)
        skills: dict[str, Skill] = {}
        for sid, d in raw.items():
            aliases = [str(a) for a in d.get("aliases", [])]
            # nhãn hiển thị cũng là một alias (để CV dùng đúng nhãn vẫn được nhận ra)
            # chỉ với nhãn nhiều từ — nhãn một từ (React, Python) đã có alias kiểm soát ranh giới
            label_key = fold(d["label"])
            if " " in d["label"] and not any(
                    not a.startswith("re:") and fold(a) == label_key for a in aliases):
                aliases.append(d["label"].lower())
            skills[sid] = Skill(
                id=sid,
                label=d["label"],
                group=d["group"],
                kind=d.get("kind", "skill"),
                aliases=tuple(aliases),
                related=tuple(d.get("related", [])),
                parents=tuple(d.get("parents", [])),
            )
        tax = cls(skills, source=Path(path))
        tax._compile()
        return tax

    def _compile(self) -> None:
        for sid, sk in self.skills.items():
            for a in sk.aliases:
                pat, case, needle = _alias_pattern(a)
                (self._case_patterns if case else self._fold_patterns).append((sid, pat, needle))
        # sắp xếp alias dài trước để báo raw dài nhất
        self._fold_patterns.sort(key=lambda x: -len(x[1].pattern))

    def validate(self) -> list[str]:
        """Kiểm tra tham chiếu related/parents tồn tại và alias không trùng giữa hai kỹ năng."""
        errors = []
        seen: dict[str, str] = {}
        for sid, sk in self.skills.items():
            for ref in (*sk.related, *sk.parents):
                if ref not in self.skills:
                    errors.append(f"{sid}: tham chiếu không tồn tại '{ref}'")
            for a in sk.aliases:
                key = a if a.startswith("re:") or any(c.isupper() for c in a) else fold(a)
                if key in seen and seen[key] != sid:
                    errors.append(f"alias '{a}' trùng giữa {seen[key]} và {sid}")
                seen[key] = sid
        return errors

    def match_line(self, line: str) -> list[tuple[str, str]]:
        """Các (skill_id, raw) khớp trong một dòng."""
        out: dict[str, str] = {}
        f = fold(line)
        for sid, pat, needle in self._fold_patterns:
            if sid in out or (needle is not None and needle not in f):
                continue
            m = pat.search(f)
            if m:
                out[sid] = m.group(0)
        for sid, pat, needle in self._case_patterns:
            if sid in out or (needle is not None and needle not in line):
                continue
            m = pat.search(line)
            if m:
                out[sid] = m.group(0)
        return list(out.items())

    def find(self, text: str) -> list[SkillHit]:
        hits: list[SkillHit] = []
        for i, line in enumerate(text.split("\n")):
            if not line.strip():
                continue
            for sid, raw in self.match_line(line):
                hits.append(SkillHit(sid, raw, i, line.strip()))
        return hits

    def skill_ids(self, text: str) -> set[str]:
        return {h.skill for h in self.find(text)}

    def has_skill(self, text: str, *, include_soft: bool = False) -> bool:
        for sid, _ in self.match_line(text):
            if include_soft or self.skills[sid].kind not in ("soft",):
                return True
        return False

    def closeness(self, a: str, b: str) -> float:
        """1.0 cùng kỹ năng; 0.5 nếu cha/con hoặc liên quan; 0 nếu không."""
        if a == b:
            return 1.0
        sa, sb = self.skills.get(a), self.skills.get(b)
        if not sa or not sb:
            return 0.0
        if b in sa.parents or a in sb.parents or b in sa.related or a in sb.related:
            return 0.5
        return 0.0

    def coverage_report(self, texts: list[str]) -> dict[str, Any]:
        per_skill: Counter[str] = Counter()
        per_group: Counter[str] = Counter()
        docs_with_skill = 0
        for t in texts:
            ids = self.skill_ids(t)
            if any(self.skills[s].kind == "skill" for s in ids):
                docs_with_skill += 1
            per_skill.update(ids)
            per_group.update({self.skills[s].group for s in ids})
        unused = [s for s in self.skills if per_skill[s] == 0]
        return {
            "n_docs": len(texts),
            "docs_with_any_hard_skill": docs_with_skill,
            "skills_total": len(self.skills),
            "skills_used": len(self.skills) - len(unused),
            "docs_by_group": dict(per_group.most_common()),
            "top_skills": per_skill.most_common(60),
            "unused_skills": unused,
        }


@lru_cache(maxsize=4)
def load_taxonomy(path: str = str(DEFAULT_TAXONOMY)) -> Taxonomy:
    return Taxonomy.load(path)


def candidate_terms(texts: list[str], tax: Taxonomy, *, top: int = 300) -> list[tuple[str, int]]:
    """Gợi ý thuật ngữ kỹ thuật chưa có trong danh mục (để người duyệt bổ sung — A5 bước 2).

    Lấy các token dạng 'kỹ thuật' (có chữ hoa giữa từ, có số, có ký tự . + # /) xuất hiện nhiều mà
    không nằm trong dòng đã khớp alias nào.
    """
    tok_re = re.compile(r"\b[A-Za-z][A-Za-z0-9+#.\-/]{1,24}\b")
    stop = {"and", "the", "with", "for", "you", "our", "are", "will", "have", "from", "this", "that",
            "your", "team", "work", "able", "good", "strong", "experience", "years", "skills"}
    cnt: Counter[str] = Counter()
    for t in texts:
        for line in t.split("\n"):
            matched = {raw.lower() for _, raw in tax.match_line(line)}
            for tok in tok_re.findall(line):
                low = tok.lower().strip(".-/")
                if len(low) < 2 or low in stop or low in matched:
                    continue
                techy = (any(c.isdigit() for c in tok) or any(c in "+#./" for c in tok)
                         or (tok[0].isupper() and any(c.isupper() for c in tok[1:])))
                if techy:
                    cnt[tok.strip(".-/")] += 1
    known = set()
    for sk in tax.skills.values():
        for a in sk.aliases:
            if not a.startswith("re:"):
                known.add(fold(a))
    return [(t, c) for t, c in cnt.most_common(top * 3) if fold(t) not in known][:top]
