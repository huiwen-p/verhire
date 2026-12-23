"""Bước H — Pooling kiểu TREC, mẫu cho người gán thứ hai, đồng thuận (weighted kappa) và chỉ số xếp hạng."""

from __future__ import annotations

import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np


# ------------------------------------------------------------------------------------------
# H1 — pooling
# ------------------------------------------------------------------------------------------
def build_pool(
    rankings: dict[str, dict[str, list[tuple[str, float]]]],
    queries: list[dict[str, Any]],
    *,
    design_cvs: dict[str, list[str]],
    cv_role: dict[str, str],
    k: int = 20,
    n_random: int = 5,
    seed: int = 7,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """pool(q) = ∪ top-k từng mô hình ∪ CV thiết kế cho q ∪ n_random CV ngẫu nhiên cùng role_family."""
    rng = random.Random(seed)
    rows: list[dict[str, Any]] = []
    sizes = []
    for q in queries:
        qid = q["query_id"]
        src: dict[str, set[str]] = defaultdict(set)
        for model, rk in rankings.items():
            for cv_id, _ in rk.get(qid, [])[:k]:
                src[cv_id].add(f"top{k}:{model}")
        for cv_id in design_cvs.get(q["jd_id"], []):
            src[cv_id].add("design")
        same_role = sorted(c for c, r in cv_role.items() if r == q["role_family"] and c not in src)
        for cv_id in rng.sample(same_role, min(n_random, len(same_role))):
            src[cv_id].add("random_same_role")
        sizes.append(len(src))
        for cv_id in sorted(src):
            rows.append({"query_id": qid, "jd_id": q["jd_id"], "cv_id": cv_id,
                         "pool_sources": sorted(src[cv_id])})
    rep = {"pairs": len(rows), "queries": len(queries), "k": k,
           "pool_size_mean": round(sum(sizes) / len(sizes), 1) if sizes else 0,
           "pool_size_min": min(sizes, default=0), "pool_size_max": max(sizes, default=0),
           "models": sorted(rankings)}
    return rows, rep


def second_annotator_sample(labels_a: list[dict[str, Any]], alloc_group_of: dict[str, str],
                            frac: float = 0.2, seed: int = 11) -> list[dict[str, Any]]:
    """Mẫu phân tầng ~frac số cặp cho người gán B theo (nhánh của truy vấn, nhãn của A, nguồn gốc CV).

    ``labels_a`` là nhãn đã đổi mã mù về cv_id thật (``load_labels``); nhánh lấy từ queries.csv, nguồn gốc lấy
    từ tiền tố cv_id (syn_/real_). Thiếu thông tin tầng → lỗi, không lặng lẽ gộp thành một tầng.
    """
    rng = random.Random(seed)
    cells: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for r in labels_a:
        if r["query_id"] not in alloc_group_of:
            raise ValueError(f"query_id {r['query_id']} không có trong queries.csv")
        origin = "real" if r["cv_id"].startswith("real_") else "synthetic" if r["cv_id"].startswith("syn_") else None
        if origin is None:
            raise ValueError(f"cv_id {r['cv_id']} không rõ nguồn gốc — đã đổi mã mù chưa?")
        cells[(alloc_group_of[r["query_id"]], int(r["label"]), origin)].append(r)
    out = []
    for key in sorted(cells, key=str):
        lst = sorted(cells[key], key=lambda r: (r["query_id"], r["cv_id"]))
        n = max(1, round(len(lst) * frac))
        out.extend(rng.sample(lst, min(n, len(lst))))
    return out


# ------------------------------------------------------------------------------------------
# H3 — đồng thuận
# ------------------------------------------------------------------------------------------
def weighted_kappa(a: list[int], b: list[int], n_cat: int = 3, weights: str = "quadratic") -> float | None:
    """None khi kappa không xác định (không có cặp, hoặc cả hai người gán cùng một nhãn cho mọi cặp)."""
    if not a:
        return None
    obs = np.zeros((n_cat, n_cat))
    for x, y in zip(a, b, strict=True):
        obs[x, y] += 1
    N = obs.sum()
    E = np.outer(obs.sum(1), obs.sum(0)) / N
    i, j = np.indices((n_cat, n_cat))
    W = ((i - j) ** 2 if weights == "quadratic" else np.abs(i - j)) / (n_cat - 1) ** (
        2 if weights == "quadratic" else 1)
    den = (W * E).sum()
    return float(1 - (W * obs).sum() / den) if den else None


def cohen_kappa(a: list[int], b: list[int], n_cat: int = 3) -> float | None:
    if not a:
        return None
    obs = np.zeros((n_cat, n_cat))
    for x, y in zip(a, b, strict=True):
        obs[x, y] += 1
    N = obs.sum()
    po = np.trace(obs) / N
    pe = (obs.sum(1) @ obs.sum(0)) / N ** 2
    return float((po - pe) / (1 - pe)) if pe != 1 else None


def _r(x: float | None) -> float | None:
    return None if x is None else round(x, 4)


def agreement_report(pairs: list[tuple[int, int]], *, n_boot: int = 2000, seed: int = 3,
                     n_only_a: int = 0, n_only_b: int = 0) -> dict[str, Any]:
    a = [x for x, _ in pairs]
    b = [y for _, y in pairs]
    rng = np.random.default_rng(seed)
    n = len(pairs)
    boots = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        k = weighted_kappa([a[i] for i in idx], [b[i] for i in idx])
        if k is not None:
            boots.append(k)
    cm = np.zeros((3, 3), dtype=int)
    for x, y in pairs:
        cm[x, y] += 1
    binary_a = [int(x == 2) for x in a]
    binary_b = [int(y == 2) for y in b]
    wk = weighted_kappa(a, b)
    return {
        "n": n,
        "pairs_only_in_a": n_only_a,
        "pairs_only_in_b": n_only_b,
        "weighted_kappa_quadratic": _r(wk),
        "ci95": [round(float(np.percentile(boots, 2.5)), 4), round(float(np.percentile(boots, 97.5)), 4)]
        if boots else None,
        "cohen_kappa_unweighted": _r(cohen_kappa(a, b)),
        "binary_kappa_2_vs_01": _r(cohen_kappa(binary_a, binary_b, 2)),
        "percent_agreement": round(sum(int(x == y) for x, y in pairs) / n, 4) if n else None,
        "confusion_A_rows_B_cols": cm.tolist(),
        "pairs_differ_by_2": int(sum(1 for x, y in pairs if abs(x - y) == 2)),
        "interpretation": interpret_kappa(wk),
    }


def interpret_kappa(k: float | None) -> str:
    # Landis & Koch (1977)
    if k is None:
        return "không xác định (không có cặp chung hoặc phân bố nhãn suy biến)"
    if k < 0:
        return "kém hơn ngẫu nhiên"
    for hi, name in ((0.2, "rất thấp"), (0.4, "thấp"), (0.6, "trung bình"), (0.8, "tốt"), (1.01, "rất tốt")):
        if k <= hi:
            return name
    return "rất tốt"


def adjudication_list(labels_a: dict[tuple[str, str], int], labels_b: dict[tuple[str, str], int]
                      ) -> list[dict[str, Any]]:
    out = []
    for key, la in sorted(labels_a.items()):
        lb = labels_b.get(key)
        if lb is not None and abs(la - lb) == 2:
            out.append({"query_id": key[0], "cv_id": key[1], "label_a": la, "label_b": lb,
                        "final": "", "reason": ""})
    return out


def compile_qrels(labels_a: dict[tuple[str, str], int], labels_b: dict[tuple[str, str], int],
                  adjudication: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Nhãn người cuối cùng: nhãn của A; cặp lệch 2 bậc lấy ``final`` đã hội ý (bắt buộc có lý do).

    Cặp lệch 2 bậc chưa hội ý → lỗi (không tự chọn bên nào). Chỉ chứa nhãn NGƯỜI — không bao giờ trộn
    nhãn kỳ vọng của CV giả lập.
    """
    adj = {(r["query_id"], r["cv_id"]): r for r in adjudication}
    out, pending = [], []
    for key, la in sorted(labels_a.items()):
        lb = labels_b.get(key)
        label, source = la, "annotator_a"
        if lb is not None and abs(la - lb) == 2:
            r = adj.get(key)
            if not r or (r.get("final") or "").strip() not in ("0", "1", "2") or not (r.get("reason") or "").strip():
                pending.append(key)
                continue
            label, source = int(r["final"]), "adjudicated"
        out.append({"query_id": key[0], "cv_id": key[1], "label": label, "source": source})
    if pending:
        raise ValueError(f"{len(pending)} cặp lệch 2 bậc chưa hội ý (adjudication.csv thiếu final/reason), "
                         f"ví dụ {pending[:3]}")
    return out


def expected_vs_human(labels: list[dict[str, Any]], design: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """H4 — nhãn NGƯỜI so với nhãn KỲ VỌNG (suy từ hướng dẫn) của CV giả lập, chỉ cặp (JD đích, CV thiết kế cho nó).

    Đây là kiểm tra bộ sinh CV, không phải chỉ số chất lượng mô hình. Nhãn người vẫn là nhãn chuẩn.
    """
    by_code: dict[str, Counter[str]] = defaultdict(Counter)
    agree = total = 0
    for r in labels:
        d = design.get(r["cv_id"])
        exp = ((d or {}).get("expected_label") or {}).get("label")
        if not d or d.get("target_jd") != r["jd_id"] or exp is None:
            continue
        by_code[d["code"]][f"human{int(r['label'])}_expected{exp}"] += 1
        total += 1
        agree += int(int(r["label"]) == exp)
    return {"n": total, "exact_agreement": round(agree / total, 4) if total else None,
            "by_design_code": {k: dict(v) for k, v in sorted(by_code.items())},
            "note": "nhãn kỳ vọng = suy cơ học từ labeling_guide_v1 trên hồ sơ; không phải nhãn chuẩn"}


# ------------------------------------------------------------------------------------------
# Chỉ số xếp hạng (để kiểm tra nhanh; báo cáo chính nên dùng ranx/pytrec_eval trên qrels)
# ------------------------------------------------------------------------------------------
def ndcg_at_k(ranked: list[str], qrels: dict[str, int], k: int = 10) -> float:
    gains = [(2 ** qrels.get(d, 0) - 1) for d in ranked[:k]]
    dcg = sum(g / math.log2(i + 2) for i, g in enumerate(gains))
    ideal = sorted((2 ** v - 1 for v in qrels.values()), reverse=True)[:k]
    idcg = sum(g / math.log2(i + 2) for i, g in enumerate(ideal))
    return dcg / idcg if idcg else 0.0


def precision_at_k(ranked: list[str], qrels: dict[str, int], k: int = 10, min_rel: int = 1) -> float:
    return sum(1 for d in ranked[:k] if qrels.get(d, 0) >= min_rel) / k


def recall_at_k(ranked: list[str], qrels: dict[str, int], k: int = 10, min_rel: int = 1) -> float:
    rel = {d for d, v in qrels.items() if v >= min_rel}
    return len(rel & set(ranked[:k])) / len(rel) if rel else 0.0


def mrr(ranked: list[str], qrels: dict[str, int], min_rel: int = 2) -> float:
    for i, d in enumerate(ranked):
        if qrels.get(d, 0) >= min_rel:
            return 1 / (i + 1)
    return 0.0


def evaluate_run(run: dict[str, list[tuple[str, float]]], qrels: dict[str, dict[str, int]],
                 k: int = 10) -> dict[str, float]:
    rows = []
    for qid, rel in qrels.items():
        ranked = [d for d, _ in run.get(qid, [])]
        rows.append((ndcg_at_k(ranked, rel, k), precision_at_k(ranked, rel, k),
                     recall_at_k(ranked, rel, k), mrr(ranked, rel)))
    if not rows:
        return {}
    arr = np.array(rows)
    return {f"ndcg@{k}": round(float(arr[:, 0].mean()), 4), f"p@{k}": round(float(arr[:, 1].mean()), 4),
            f"recall@{k}": round(float(arr[:, 2].mean()), 4), "mrr": round(float(arr[:, 3].mean()), 4),
            "n_queries": len(rows)}


def write_qrels(path: str | Path, rows: list[dict[str, Any]]) -> None:
    """Định dạng TREC: query_id 0 cv_id label."""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for r in sorted(rows, key=lambda x: (x["query_id"], x["cv_id"])):
            f.write(f"{r['query_id']}\t0\t{r['cv_id']}\t{int(r['label'])}\n")
