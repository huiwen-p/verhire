"""Bước B — Chọn 80 JD truy vấn (phân tầng theo nhánh, cấp bậc, ngôn ngữ) và chia Dev/Test theo công ty."""

from __future__ import annotations

import random
import re
import zlib
from collections import Counter, defaultdict
from typing import Any

from .normalize import fold

# Bảng B1 trong tài liệu quy trình: nhánh -> (dev, test)
ALLOCATION: dict[str, tuple[int, int]] = {
    "security": (4, 8),
    "system_infra": (4, 6),
    "network": (4, 6),
    "it_support": (2, 4),
    "software_dev": (4, 6),
    "data_ai": (4, 6),
    "ba_pm_product": (3, 5),
    "qa_test": (2, 3),
    "devops_cloud": (2, 3),
    "other": (1, 3),  # hardware_embedded + telecom + other_it
}
OTHER_GROUP = {"hardware_embedded", "telecom", "other_it"}
LEVEL_BUCKET = {"intern": "entry", "fresher": "entry", "junior": "entry", "middle": "mid",
                "senior": "senior", "lead": "senior", "manager": "senior"}


def alloc_group(role_family: str) -> str:
    return "other" if role_family in OTHER_GROUP else role_family


def shingles(text: str, k: int = 5) -> set[int]:
    toks = re.findall(r"[a-z0-9+#]+", fold(text))
    if len(toks) < k:
        return {zlib.crc32(" ".join(toks).encode())} if toks else set()
    return {zlib.crc32(" ".join(toks[i:i + k]).encode()) for i in range(len(toks) - k + 1)}


def jaccard(a: set[int], b: set[int]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def query_level(doc: dict[str, Any]) -> tuple[str | None, str | None]:
    """Cấp bậc dùng để thiết kế truy vấn và nguồn gốc của nó.

    ``explicit`` — tiêu đề/trường cấp bậc của nguồn; ``years_inferred`` — suy từ số năm tối thiểu
    ghi rõ trong JD (bảng from_years_min). Không có cả hai thì truy vấn không đủ điều kiện.
    """
    if doc["seniority"] != "unknown":
        return doc["seniority"], "explicit"
    if doc.get("seniority_inferred"):
        return doc["seniority_inferred"], "years_inferred"
    return None, None


def eligibility(doc: dict[str, Any], tax_kinds: dict[str, str],
                exposed: frozenset[str] = frozenset()) -> list[str]:
    """Danh sách lý do KHÔNG đủ điều kiện làm truy vấn (rỗng = đủ điều kiện)."""
    reasons = []
    hard = [s for s in doc["must_skills"] if tax_kinds.get(s["skill"], "skill") == "skill"]
    if len(hard) < 3:
        reasons.append("must_skills<3")
    if len(doc["matching_text"].get("requirements", "")) < 300:
        reasons.append("requirements<300_chars")
    if query_level(doc)[0] is None:
        reasons.append("no_explicit_seniority_or_years")
    if doc.get("years_conflict"):
        reasons.append("years_conflict")
    status = doc.get("company_status", "unknown")
    if status != "resolved":
        reasons.append(f"company_{status}")
    if (doc.get("selection") or {}).get("provenance") != "documented":
        reasons.append("selection_provenance_unavailable")
    if doc["jd_id"] in exposed:
        reasons.append("development_exposed")
    return reasons


def select_queries(
    docs: list[dict[str, Any]],
    tax_kinds: dict[str, str],
    *,
    seed: int = 2027,
    max_per_group: int = 2,
    near_dup: float = 0.5,
    en_target: float = 0.28,
    exposed: frozenset[str] = frozenset(),
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Chọn truy vấn và chia Dev/Test theo ``company_group``.

    ``exposed``: jd_id đã bị xem/chấm điểm trong lần phát triển trước. Không được làm truy vấn mới, và
    nhóm công ty chứa chúng chỉ được vào Dev (không bao giờ vào Test).
    """
    rng = random.Random(seed)
    ineligible = Counter()
    pools: dict[str, list[dict[str, Any]]] = defaultdict(list)
    exposed_groups = {d["company_group"] for d in docs if d["jd_id"] in exposed}
    for d in docs:
        r = eligibility(d, tax_kinds, exposed)
        if r:
            ineligible.update(r)
            continue
        pools[alloc_group(d["role_family"])].append(d)

    picked: list[dict[str, Any]] = []
    picked_sh: list[set[int]] = []
    per_group: Counter[str] = Counter()
    shortfalls = {}
    total_target = sum(a + b for a, b in ALLOCATION.values())

    for group, (n_dev, n_test) in ALLOCATION.items():
        need = n_dev + n_test
        cands = sorted(pools.get(group, []), key=lambda d: d["jd_id"])
        rng.shuffle(cands)
        buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for d in cands:
            buckets[LEVEL_BUCKET[query_level(d)[0]]].append(d)
        order = ["mid", "senior", "entry"]
        got = 0
        stalled = 0
        while got < need and stalled < len(order):
            stalled = 0
            for b in order:
                if got >= need:
                    break
                lst = buckets[b]
                en_share = sum(1 for p in picked if p.get("language") == "en") / max(1, len(picked))
                want_en = en_share < en_target
                # ưu tiên ứng viên đúng ngôn ngữ đang thiếu, nếu có
                lst.sort(key=lambda d: 0 if (d.get("language") == "en") == want_en else 1)
                chosen = None
                for i, d in enumerate(lst):
                    if per_group[d["company_group"]] >= max_per_group:
                        continue
                    sh = shingles("\n".join(d["matching_text"].values()))
                    if any(jaccard(sh, o) >= near_dup for o in picked_sh):
                        continue
                    chosen = lst.pop(i)
                    picked_sh.append(sh)
                    break
                if chosen is None:
                    stalled += 1
                    continue
                per_group[chosen["company_group"]] += 1
                picked.append(chosen)
                got += 1
        if got < need:
            shortfalls[group] = need - got

    split = split_by_group(picked, seed=seed, dev_only_groups=exposed_groups)
    rows = []
    for i, d in enumerate(sorted(picked, key=lambda x: (alloc_group(x["role_family"]), x["jd_id"]))):
        level, basis = query_level(d)
        rows.append({
            "query_id": f"q{i + 1:03d}",
            "jd_id": d["jd_id"],
            "split": split[d["jd_id"]],
            "alloc_group": alloc_group(d["role_family"]),
            "role_family": d["role_family"],
            "seniority": level,
            "seniority_basis": basis,
            "language": d.get("language"),
            "company_id": d["company_id"],
            "company_group": d["company_group"],
            "n_must_skills": len(d["must_skills"]),
            "years_min": d["years_min"],
            "title": d["title_norm"],
        })
    report = {
        "seed": seed,
        "target_total": total_target,
        "selected": len(rows),
        "eligible_by_group": {g: len(v) for g, v in pools.items()},
        "ineligible_reasons": dict(ineligible),
        "shortfalls": shortfalls,
        "by_split": dict(Counter(r["split"] for r in rows)),
        "by_group_split": {f"{g}/{s}": c for (g, s), c in
                           sorted(Counter((r["alloc_group"], r["split"]) for r in rows).items())},
        "by_seniority": dict(Counter(r["seniority"] for r in rows)),
        "by_seniority_basis": dict(Counter(r["seniority_basis"] for r in rows)),
        "by_language": dict(Counter(r["language"] for r in rows)),
        "max_queries_per_company_group": max(per_group.values()) if per_group else 0,
        "exposed_jds_registered": len(exposed),
        "groups_forced_to_dev_by_exposure": len(exposed_groups & {d["company_group"] for d in picked}),
    }
    report["leakage_check"] = validate_split(rows, {d["jd_id"]: d for d in picked}, near_dup,
                                             exposed=exposed, exposed_groups=exposed_groups)
    return rows, report


def split_by_group(picked: list[dict[str, Any]], *, seed: int,
                   dev_only_groups: set[str] | frozenset[str] = frozenset()) -> dict[str, str]:
    """Gán cả nhóm công ty (``company_group``) vào Dev hoặc Test, bám chỉ tiêu theo nhánh trong ALLOCATION.

    Nhóm trong ``dev_only_groups`` luôn vào Dev.
    """
    rng = random.Random(seed + 1)
    by_company: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for d in picked:
        by_company[d["company_group"]].append(d)
    companies = sorted(by_company)
    rng.shuffle(companies)
    # công ty có nhiều truy vấn xếp trước để dễ khớp chỉ tiêu
    companies.sort(key=lambda c: -len(by_company[c]))
    cap = {("dev", g): a for g, (a, b) in ALLOCATION.items()}
    cap.update({("test", g): b for g, (a, b) in ALLOCATION.items()})
    out = {}
    for c in companies:
        groups = Counter(alloc_group(d["role_family"]) for d in by_company[c])

        def slack(split: str, groups: Counter[str] = groups) -> float:
            return sum(cap[(split, g)] - n for g, n in groups.items())

        dev_ok = all(cap[("dev", g)] >= n for g, n in groups.items())
        test_ok = all(cap[("test", g)] >= n for g, n in groups.items())
        if c in dev_only_groups:
            split = "dev"
        elif dev_ok and not test_ok:
            split = "dev"
        elif test_ok and not dev_ok:
            split = "test"
        else:
            # tỉ lệ dư chỗ còn lại (chuẩn hóa theo chỉ tiêu) — chọn bên còn thiếu nhiều hơn
            def ratio(s: str, groups: Counter[str] = groups) -> float:
                return sum(cap[(s, g)] / max(1, ALLOCATION[g][0 if s == "dev" else 1])
                           for g in groups)
            split = "dev" if ratio("dev") > ratio("test") else "test"
            if slack(split) < 0 and slack("test" if split == "dev" else "dev") >= 0:
                split = "test" if split == "dev" else "dev"
        for g, n in groups.items():
            cap[(split, g)] -= n
        for d in by_company[c]:
            out[d["jd_id"]] = split
    return out


class SplitLeakageError(ValueError):
    """Dev và Test chia sẻ danh tính công ty, nhóm công ty, JD gần trùng, hoặc Test chứa JD đã lộ."""


def validate_split(rows: list[dict[str, Any]], docs: dict[str, dict[str, Any]], near_dup: float, *,
                   exposed: frozenset[str] = frozenset(),
                   exposed_groups: set[str] | frozenset[str] = frozenset()) -> dict[str, Any]:
    """Kiểm tra rò rỉ Dev/Test; vi phạm thì raise ``SplitLeakageError`` (không ghi tập chia lỗi)."""
    dev = [r for r in rows if r["split"] == "dev"]
    test = [r for r in rows if r["split"] == "test"]
    shared_ids = {r["company_id"] for r in dev} & {r["company_id"] for r in test}
    shared_groups = {r["company_group"] for r in dev} & {r["company_group"] for r in test}
    test_exposed = sorted(r["jd_id"] for r in test if r["jd_id"] in exposed)
    test_exposed_groups = sorted({r["company_group"] for r in test} & set(exposed_groups))
    bad_status = sorted(r["jd_id"] for r in rows if docs[r["jd_id"]].get("company_status") != "resolved")
    sh = {jid: shingles("\n".join(d["matching_text"].values())) for jid, d in docs.items()}
    worst, pairs = 0.0, []
    for a in dev:
        for b in test:
            j = jaccard(sh[a["jd_id"]], sh[b["jd_id"]])
            worst = max(worst, j)
            if j >= near_dup:
                pairs.append((a["jd_id"], b["jd_id"], round(j, 3)))
    out = {"company_ids_in_both_splits": sorted(shared_ids),
           "company_groups_in_both_splits": sorted(shared_groups),
           "exposed_jds_in_test": test_exposed, "exposed_groups_in_test": test_exposed_groups,
           "queries_without_resolved_company": bad_status,
           "max_dev_test_jaccard": round(worst, 4), "pairs_ge_threshold": pairs}
    problems = [k for k, v in out.items() if k != "max_dev_test_jaccard" and v]
    if problems:
        raise SplitLeakageError(f"Tập chia vi phạm: {problems}")
    out["passed"] = True
    return out
