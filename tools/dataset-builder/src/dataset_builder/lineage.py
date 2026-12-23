"""Hợp đồng lineage cho mọi artifact của pipeline.

Mỗi artifact ``X`` có tệp đi kèm ``X.manifest.json``::

    {"schema": "verihire.artifact/1", "stage": "...", "sha256": "<hash của X>",
     "created_at": "...", "inputs": {"<vai trò>": {"path": "...", "sha256": "..."}},
     "ancestors": {"<đường dẫn>": "<sha256>", ...},   # bao đóng: mọi tổ tiên trực tiếp và gián tiếp
     "config": {...}, "code": {"source_sha256": "...", "git_commit": ..., "git_tracked": ...}}

Quy tắc (``Lineage.consume``):
1. Artifact phải có manifest và hash trên đĩa phải khớp hash trong manifest (không thì: bị sửa tay
   hoặc bị ghi đè sau khi tạo -> từ chối).
2. Đúng ``stage`` mong đợi.
3. Nhất quán chéo: mọi đường dẫn xuất hiện trong input đang dùng hoặc trong bao đóng tổ tiên của
   chúng phải có CÙNG một hash. Bắt trường hợp: hồ sơ CV sinh lại nhưng văn bản CV còn của lần
   chạy cũ; danh mục kỹ năng đã sửa sau khi sinh hồ sơ; v.v.

Artifact cũ không có manifest được coi là ``lineage unknown`` và không được tiêu thụ — không bịa
metadata cho quá khứ.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any

from .io import now_iso, sha256_file

SCHEMA = "verihire.artifact/1"
SUFFIX = ".manifest.json"
_PKG = Path(__file__).resolve().parent
_RESOURCES = _PKG.parents[1] / "resources"


class LineageError(RuntimeError):
    """Artifact thiếu lineage, đã bị thay đổi, sai bước, hoặc trộn từ các lần chạy khác nhau."""


def manifest_path(path: Path) -> Path:
    return path.with_name(path.name + SUFFIX)


@lru_cache(maxsize=1)
def code_version() -> dict[str, Any]:
    """Định danh mã nguồn: hash nội dung src + resources (luôn có), kèm commit git nếu có."""
    h = hashlib.sha256()
    for root in (_PKG, _RESOURCES):
        for p in sorted(root.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                h.update(p.relative_to(root.parent).as_posix().encode())
                h.update(p.read_bytes())
    out: dict[str, Any] = {"source_sha256": h.hexdigest(), "git_commit": None, "git_tracked": False}
    try:
        cwd = str(_PKG)
        out["git_commit"] = subprocess.run(["git", "rev-parse", "HEAD"], cwd=cwd, capture_output=True,
                                           text=True, timeout=10, check=True).stdout.strip() or None
        tracked = subprocess.run(["git", "ls-files", "--error-unmatch", str(_PKG / "lineage.py")],
                                 cwd=cwd, capture_output=True, timeout=10)
        out["git_tracked"] = tracked.returncode == 0
    except (OSError, subprocess.SubprocessError):
        pass
    return out


def _rel(path: Path, base: Path) -> str:
    """Đường dẫn tương đối theo thư mục dữ liệu; khác ổ đĩa (Windows) thì dùng đường dẫn tuyệt đối."""
    try:
        return Path(os.path.relpath(path.resolve(), base.resolve())).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def read_manifest(path: Path) -> dict[str, Any]:
    mp = manifest_path(path)
    if not path.exists():
        raise LineageError(f"{path}: không tồn tại")
    if not mp.exists():
        raise LineageError(f"{path}: lineage unknown (không có {mp.name}); hãy chạy lại bước tạo ra nó")
    m = json.loads(mp.read_text(encoding="utf-8"))
    if m.get("schema") != SCHEMA:
        raise LineageError(f"{mp}: schema không hỗ trợ ({m.get('schema')})")
    actual = sha256_file(path)
    if actual != m["sha256"]:
        raise LineageError(f"{path}: nội dung đã thay đổi sau khi tạo (sha256 {actual[:12]} ≠ manifest "
                           f"{m['sha256'][:12]}) — artifact cũ/bị sửa tay")
    return m


class Lineage:
    """Theo dõi input của một lần chạy một bước, rồi ghi manifest cho output."""

    def __init__(self, base: Path, stage: str) -> None:
        self.base = base
        self.stage = stage
        self.inputs: dict[str, dict[str, str]] = {}
        self.ancestors: dict[str, str] = {}
        self._seen: dict[str, tuple[str, str]] = {}  # path -> (sha, ai ghi nhận)

    def _note(self, rel: str, sha: str, who: str) -> None:
        prev = self._seen.get(rel)
        if prev and prev[0] != sha:
            raise LineageError(
                f"Trộn artifact từ các lần chạy khác nhau: '{rel}' có hash {prev[0][:12]} (theo {prev[1]}) "
                f"nhưng {sha[:12]} (theo {who}). Chạy lại các bước phía sau '{rel}'.")
        self._seen.setdefault(rel, (sha, who))

    def consume(self, role: str, path: Path, *, stage: str | tuple[str, ...] | None = None) -> dict[str, Any]:
        """Nhận một artifact có manifest; kiểm tra hash, bước và nhất quán chéo. Trả về manifest."""
        m = read_manifest(path)
        stages = (stage,) if isinstance(stage, str) else stage
        if stages and m["stage"] not in stages:
            raise LineageError(f"{path}: là output của bước '{m['stage']}', cần {stages}")
        rel = _rel(path, self.base)
        self._note(rel, m["sha256"], "đang dùng")
        for anc, sha in m["ancestors"].items():
            self._note(anc, sha, f"tổ tiên của {rel}")
        self.ancestors.update(m["ancestors"])
        self.ancestors[rel] = m["sha256"]
        self.inputs[role] = {"path": rel, "sha256": m["sha256"]}
        return m

    def consume_source(self, role: str, path: Path) -> None:
        """Nhận một tệp nguồn không do pipeline tạo (JD đã làm sạch, danh mục kỹ năng, tệp người điền)."""
        rel = _rel(path, self.base)
        sha = sha256_file(path)
        self._note(rel, sha, "đang dùng")
        self.ancestors[rel] = sha
        self.inputs[role] = {"path": rel, "sha256": sha}

    def record(self, path: Path, config: dict[str, Any] | None = None, **extra: Any) -> dict[str, Any]:
        """Ghi manifest cho một output vừa ghi xong."""
        m = {"schema": SCHEMA, "stage": self.stage, "sha256": sha256_file(path), "created_at": now_iso(),
             "inputs": dict(self.inputs), "ancestors": dict(sorted(self.ancestors.items())),
             "config": config or {}, "code": code_version(), **extra}
        manifest_path(path).write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return m
