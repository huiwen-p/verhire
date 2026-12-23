"""Sổ đăng ký phơi nhiễm (exposure registry) của tập Test.

``data/benchmark/exposure.jsonl`` — mỗi dòng một sự kiện, chỉ ghi thêm (append-only)::

    {"at": ..., "kind": "legacy_exposed", "jd_ids": [...], "reason": ..., "evidence": ...}
    {"at": ..., "kind": "test_evaluated", "split_manifest_sha256": ..., "run": ..., "by": ...}

- ``legacy_exposed``: JD đã được xem/chấm điểm trong giai đoạn phát triển trước (tập Test cũ đã bị
  tính chỉ số sanity). Các JD này không được làm truy vấn mới, nhóm công ty của chúng chỉ vào Dev.
- ``test_evaluated``: một lần chấm trên tập Test hiện tại. Lệnh đánh giá chỉ cho chấm Test MỘT lần
  cho mỗi split manifest; lần sau phải có tập Test mới (hoặc ghi rõ tập đã thành development-exposed).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .io import now_iso, read_csv

REGISTRY = Path("benchmark") / "exposure.jsonl"


def registry_path(data_dir: Path) -> Path:
    return data_dir / REGISTRY


def read_events(data_dir: Path) -> list[dict[str, Any]]:
    p = registry_path(data_dir)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def append_event(data_dir: Path, event: dict[str, Any]) -> None:
    p = registry_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"at": now_iso(), **event}, ensure_ascii=False) + "\n")


def exposed_jd_ids(data_dir: Path) -> frozenset[str]:
    out: set[str] = set()
    for e in read_events(data_dir):
        if e.get("kind") == "legacy_exposed":
            out.update(e["jd_ids"])
    return frozenset(out)


def register_legacy_queries(data_dir: Path, legacy_queries_csv: Path, reason: str) -> int:
    """Ghi các jd_id trong một queries.csv cũ là development-exposed (bỏ qua nếu đã ghi)."""
    ids = sorted({r["jd_id"] for r in read_csv(legacy_queries_csv)})
    if set(ids) <= exposed_jd_ids(data_dir):
        return 0
    append_event(data_dir, {"kind": "legacy_exposed", "jd_ids": ids, "reason": reason,
                            "evidence": legacy_queries_csv.as_posix()})
    return len(ids)


def evaluations_for(data_dir: Path, split_sha: str) -> list[dict[str, Any]]:
    return [e for e in read_events(data_dir)
            if e.get("kind") == "test_evaluated" and e.get("split_manifest_sha256") == split_sha]
