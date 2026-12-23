"""Ghi/đọc JSONL có hỗ trợ chạy tiếp (resume) và chống trùng."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

from jd_crawler.models import JobPosting


class JsonlStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.keys: set[str] = set()
        self.full_keys: set[str] = set()
        for rec in iter_jsonl(path):
            key = f"{rec['source']}:{rec['source_id']}"
            self.keys.add(key)
            if rec.get("completeness") == "full":
                self.full_keys.add(key)
        self._fh = self.path.open("a", encoding="utf-8")

    def has(self, key: str, need_full: bool = False) -> bool:
        return key in (self.full_keys if need_full else self.keys)

    def write(self, job: JobPosting) -> None:
        self._fh.write(json.dumps(job.finalize().to_dict(), ensure_ascii=False) + "\n")
        self._fh.flush()
        self.keys.add(job.key)
        if job.completeness == "full":
            self.full_keys.add(job.key)

    def close(self) -> None:
        self._fh.close()


def iter_jsonl(path: Path) -> Iterator[dict]:
    if not path.exists():
        return
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)
