"""Định danh công ty: chuẩn hóa tên, gộp bí danh chắc chắn, nhóm "có thể cùng tổ chức" cho chia Dev/Test.

Hash tên công ty KHÔNG giải quyết được thực thể (cùng VPBank có thể ghi "VPBank (https://tuyendung…)" và
"Ngân hàng TMCP Thịnh Vượng VPBank"). Module này tách hai khái niệm:

- ``company_id`` — định danh đã gộp **chắc chắn** (cùng tên chuẩn hóa; tên chỉ là thương hiệu nằm trọn
  trong tên kia; hoặc tên kia = tên này + từ viết tắt/thương hiệu; hoặc người duyệt khai trong tệp
  override). Dùng cho giới hạn số truy vấn mỗi công ty, boilerplate, thống kê.
- ``group_id`` — thành phần liên thông của quan hệ "có thể cùng tổ chức" (chung một token thương hiệu,
  hoặc chung một cặp từ phân biệt liền nhau). Đây là quan hệ bảo thủ, KHÔNG gộp danh tính, chỉ dùng để
  chia Dev/Test: hai JD cùng ``group_id`` luôn nằm cùng một tập.

``status``: ``resolved`` | ``agency`` (tin của công ty tuyển dụng/ẩn tên — không biết nhà tuyển dụng thật)
| ``unknown`` (không có tên). Hai trạng thái sau không được làm truy vấn.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .io import read_csv, short_hash
from .normalize import fold

_URL_RE = re.compile(r"(https?://|www\.)\S+|\b[\w-]+(?:\.[\w-]+)*\.(?:com|vn|net|org|io)(?:\.vn)?\b", re.I)
_LEGAL_RE = re.compile(
    r"\b(cong ty|ctcp|cty|tnhh|co\s*ltd|ltd|jsc|corp(?:oration)?|inc|company|limited|tap doan|chi nhanh"
    r"|co phan|cp|trach nhiem huu han|mot thanh vien|mtv|viet nam|vietnam|vn|group|plc|llc|pte|tong|joint stock|co)\b")
# Cụm từ tiếng Việt chỉ ngành/loại hình/địa danh — so khớp theo CỤM (âm tiết đơn như "quan", "bao" có thể
# là một phần tên riêng, vd. "quân đội", "bảo việt", nên không được loại riêng lẻ).
_GENERIC_PHRASES = sorted("""ngan hang|tmcp|thuong mai|chung khoan|cong nghe|thong tin|giai phap|dich vu|phan mem
|he thong
|vien thong|buu chinh|tai chinh|bao hiem|nhan tho|dau tu|phat trien|san xuat|xuat nhap khau|trung tam|khoi
|doanh nghiep|kinh doanh|quoc gia|tu van|ky thuat|dien tu|truyen thong|hang khong|nha may|quoc te|toan cau
|thanh pho|tp|ho chi minh|hcm|hcmc|ha noi|hai phong|da nang|sai gon|bac ninh|binh duong|dong nai|benh vien|da khoa
|thoi trang|my pham|xay dung|xay lap|tieu dung|ban le|duoc pham|cang|au chau|dai hoc|truong|quan ly|kien truc
|thiet bi|cong nghiep|giao duc|tm|xnk|va|so""".replace("\n", "").split("|"), key=len, reverse=True)
_GENERIC_PHRASE_RE = re.compile(r"\b(" + "|".join(re.escape(x.strip()) for x in _GENERIC_PHRASES) + r")\b")
# Từ tiếng Anh chung — không phân biệt tổ chức
_GENERIC = set("""holdings holding technology technologies tech electronics electronic software systems system
center insurance finance financial services service industrial industries global university engineering capital
travel english stock credit business networks network securities fashion manufacturing search innovation innovate
digital public cosmetics brand express solutions solution consulting international partners bank asia apac
pacific and of the s vina one life land data hospital asset management logistics""".split())
_AGENCY_RE = re.compile(
    r"\b(navigos|headhunter|headhunt|hrchannels|client|careerlink|careerviet|vietnamworks|talentnet|rgf|hr agent"
    r"|recruitment|manpower|adecco|bao mat|an danh|confidential)\b")
_VN_SYLLABLE_RE = re.compile(
    r"(ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnprstvx])?(uye|uya|ie|ye|uo|ua|ia|ua|oa|oe|uy|ue|[aeiouy])"
    r"[aeiouy]?(ng|nh|ch|[cmnpt])?")


def normalize_company(name: str | None) -> str:
    """Tên công ty chuẩn hóa: bỏ URL, chữ thường không dấu, bỏ loại hình pháp lý."""
    if not name:
        return ""
    f = fold(_URL_RE.sub(" ", name))
    f = re.sub(r"[^a-z0-9 ]+", " ", f)
    f = _LEGAL_RE.sub(" ", f)
    return " ".join(f.split())


def _is_brand(tok: str) -> bool:
    """Token giống thương hiệu/viết tắt: không phải âm tiết tiếng Việt, không phải từ chung, ≥ 3 ký tự."""
    return (len(tok) >= 3 and tok not in _GENERIC and not _GENERIC_PHRASE_RE.fullmatch(tok)
            and not _VN_SYLLABLE_RE.fullmatch(tok))


def brand_tokens(normalized: str) -> list[str]:
    """Token thương hiệu của một tên đã chuẩn hóa (dùng để che tên công ty trong văn bản)."""
    return [t for t in normalized.split() if _is_brand(t)]


def distinctive_tokens(normalized: str) -> list[str]:
    """Token còn lại sau khi bỏ cụm/từ chung (dùng để đếm tên công ty còn sót trong văn bản)."""
    return _distinctive(normalized.split())


def _distinctive(tokens: list[str]) -> list[str]:
    rest = _GENERIC_PHRASE_RE.sub(" ", " ".join(tokens))
    return [t for t in rest.split() if t not in _GENERIC]


def _anchored(tokens: list[str]) -> bool:
    """Đủ phân biệt để gộp khi hai tên chỉ khác nhau ở từ chung: có thương hiệu hoặc ≥ 2 từ phân biệt."""
    d = _distinctive(tokens)
    return any(_is_brand(t) for t in d) or len(d) >= 2


def _bigrams(tokens: list[str]) -> set[str]:
    d = _distinctive(tokens)
    return {f"{a} {b}" for a, b in zip(d, d[1:], strict=False)}


@dataclass
class Identity:
    normalized: str
    company_id: str
    group_id: str
    status: str
    canonical: str
    merge_rule: str
    group_members: list[str] = field(default_factory=list)


def _load_overrides(path: Path | None) -> dict[str, str]:
    """Tệp override do người duyệt điền: normalized,canonical,decided_by,reason (bắt buộc đủ cột)."""
    if not path or not path.exists():
        return {}
    out = {}
    for n, r in enumerate(read_csv(path), start=2):
        if not all((r.get(k) or "").strip() for k in ("normalized", "canonical", "decided_by", "reason")):
            raise ValueError(f"{path}:{n}: override cần đủ normalized, canonical, decided_by, reason")
        out[r["normalized"].strip()] = r["canonical"].strip()
    return out


def resolve_companies(names: list[str | None], *, overrides_path: Path | None = None) -> dict[str, Identity]:
    """Danh tính cho mọi tên (khóa là tên chuẩn hóa). Tất định, không phụ thuộc thứ tự đầu vào."""
    overrides = _load_overrides(overrides_path)
    norms = sorted({normalize_company(n) for n in names})
    parent = {n: n for n in norms}
    rule = {n: "self" for n in norms}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str, why: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            lo, hi = sorted((ra, rb), key=lambda s: (len(s), s))
            parent[hi] = lo
            rule[b if find(b) == lo and b != lo else a] = why

    status = {}
    for n in norms:
        status[n] = "unknown" if not n else "agency" if _AGENCY_RE.search(n) else "resolved"
    real = [n for n in norms if status[n] == "resolved"]
    toks = {n: n.split() for n in real}
    for a in real:
        ta = set(toks[a])
        for b in real:
            if len(a) >= len(b) or a == b:
                continue
            tb = set(toks[b])
            if not ta <= tb:
                continue
            extra = tb - ta
            if all(_is_brand(t) for t in ta):
                union(a, b, "brand_contained")
            elif _distinctive(toks[a]) and extra and all(_is_brand(t) for t in extra):
                union(a, b, "name_plus_acronym")
            elif _anchored(toks[a]) and extra and _distinctive(toks[a]) == _distinctive(toks[b]):
                union(a, b, "generic_words_only")
    for n, canon in overrides.items():
        if n in parent:
            c = normalize_company(canon)
            parent.setdefault(c, c)
            status.setdefault(c, "resolved")
            union(c, n, "override")

    # nhóm "có thể cùng tổ chức" (chỉ cho chia tập)
    gparent = {n: find(n) for n in norms}

    def gfind(x: str) -> str:
        while gparent[x] != x:
            gparent[x] = gparent[gparent[x]]
            x = gparent[x]
        return x

    keys: dict[str, list[str]] = defaultdict(list)
    for n in real:
        for t in toks[n]:
            if _is_brand(t):
                keys["b:" + t].append(n)
        for bg in _bigrams(toks[n]):
            keys["g:" + bg].append(n)
    for members in keys.values():
        for m in members[1:]:
            ra, rb = gfind(find(members[0])), gfind(find(m))
            if ra != rb:
                gparent[max(ra, rb)] = min(ra, rb)

    groups: dict[str, list[str]] = defaultdict(list)
    for n in norms:
        groups[gfind(find(n))].append(find(n))
    out = {}
    for n in norms:
        canon = find(n)
        g = gfind(canon)
        st = status[n]
        out[n] = Identity(
            normalized=n,
            company_id="c_" + short_hash(canon or "unknown", 8),
            group_id=("g_" + short_hash(g or "unknown", 8)) if st == "resolved" else f"{st}:{short_hash(n, 8)}",
            status=st, canonical=canon, merge_rule=rule.get(n, "self") if canon != n else "self",
            group_members=sorted(set(groups[g])) if st == "resolved" else [canon])
    return out


def identity_report(idents: dict[str, Identity], counts: Counter[str]) -> dict[str, object]:
    """Tóm tắt (không chứa tên thật) để đưa vào báo cáo công khai."""
    by_status = Counter(i.status for i in idents.values())
    merged = Counter(i.merge_rule for i in idents.values() if i.merge_rule != "self")
    multi = {i.group_id for i in idents.values() if len(i.group_members) > 1}
    return {
        "names": len(idents),
        "jds_by_status": dict(Counter({i.status: 0 for i in idents.values()}) + Counter(
            {st: sum(counts[n] for n, i in idents.items() if i.status == st) for st in by_status})),
        "names_by_status": dict(by_status),
        "company_ids": len({i.company_id for i in idents.values() if i.status == "resolved"}),
        "names_merged_by_rule": dict(merged),
        "split_groups": len({i.group_id for i in idents.values() if i.status == "resolved"}),
        "groups_with_multiple_identities": len(multi),
    }
