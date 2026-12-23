"""Bước I — Kiểm soát chất lượng trước khi đóng băng, manifest có hash."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from .anonymize import pii_findings
from .select_queries import jaccard, shingles


def qc_checks(*, queries: list[dict[str, Any]], jds: dict[str, dict[str, Any]],
              cvs: list[dict[str, Any]] | None = None, postchecks: dict[str, dict[str, Any]] | None = None,
              labels: list[dict[str, Any]] | None = None, agreement: dict[str, Any] | None = None
              ) -> dict[str, Any]:
    res: dict[str, Any] = {}
    dev = [q for q in queries if q["split"] == "dev"]
    test = [q for q in queries if q["split"] == "test"]
    shared = {q["company_id"] for q in dev} & {q["company_id"] for q in test}
    res["no_company_in_both_splits"] = {"passed": not shared, "shared": sorted(shared)}
    shared_g = {q["company_group"] for q in dev} & {q["company_group"] for q in test}
    res["no_company_group_in_both_splits"] = {"passed": not shared_g, "shared": sorted(shared_g)}
    sh = {q["jd_id"]: shingles("\n".join(jds[q["jd_id"]]["matching_text"].values())) for q in queries}
    worst = max((jaccard(sh[a["jd_id"]], sh[b["jd_id"]]) for a in dev for b in test), default=0.0)
    res["dev_test_jaccard_lt_0.5"] = {"passed": worst < 0.5, "max": round(worst, 4)}
    if cvs is not None:
        leaks = Counter()
        for c in cvs:
            leaks.update({k: v for k, v in pii_findings(c["text"]).items() if v})
        res["no_pii_in_cvs"] = {"passed": not leaks, "found": dict(leaks)}
    if postchecks is not None:
        failed = [k for k, v in postchecks.items() if not v["passed"]]
        res["all_synthetic_pass_postcheck"] = {"passed": not failed, "n_failed": len(failed),
                                               "failed_ids": failed[:50]}
    if labels is not None:
        per_q: dict[str, Counter[int]] = defaultdict(Counter)
        for r in labels:
            per_q[r["query_id"]][int(r["label"])] += 1
        weak = [q for q, c in per_q.items() if c[2] < 2 or c[1] < 3]
        res["each_query_has_ge2_rel2_ge3_rel1"] = {"passed": not weak, "queries_failing": sorted(weak)}
        dist = Counter(int(r["label"]) for r in labels)
        res["label_distribution"] = {"passed": True, **{str(k): v for k, v in sorted(dist.items())}}
    if agreement is not None:
        k = agreement.get("weighted_kappa_quadratic")
        res["kappa_ge_0.6"] = {"passed": k is not None and k >= 0.6, "kappa": k,
                               "ci95": agreement.get("ci95")}
    res["all_passed"] = all(v["passed"] for v in res.values() if isinstance(v, dict))
    return res

