"""Hợp đồng lineage: hash, artifact cũ, sai bước, trộn lần chạy."""

import json
from pathlib import Path

import pytest

from dataset_builder.lineage import Lineage, LineageError, manifest_path, read_manifest


def _produce(base: Path, name: str, content: str, stage: str, inputs: list[tuple[str, Path, str]] = ()) -> Path:
    lin = Lineage(base, stage)
    for role, path, st in inputs:
        lin.consume(role, path, stage=st)
    p = base / name
    p.write_text(content, encoding="utf-8")
    lin.record(p, {"k": 1})
    return p


def test_manifest_records_hash_inputs_and_code(tmp_path: Path):
    a = _produce(tmp_path, "a.txt", "A1", "A")
    b = _produce(tmp_path, "b.txt", "B1", "B", [("a", a, "A")])
    m = read_manifest(b)
    assert m["stage"] == "B" and m["inputs"]["a"]["path"] == "a.txt"
    assert m["ancestors"]["a.txt"] == read_manifest(a)["sha256"]
    assert m["code"]["source_sha256"] and m["config"] == {"k": 1}


def test_modified_artifact_is_rejected(tmp_path: Path):
    a = _produce(tmp_path, "a.txt", "A1", "A")
    a.write_text("sửa tay", encoding="utf-8")
    with pytest.raises(LineageError, match="thay đổi"):
        Lineage(tmp_path, "B").consume("a", a, stage="A")


def test_artifact_without_manifest_is_lineage_unknown(tmp_path: Path):
    legacy = tmp_path / "old.jsonl"
    legacy.write_text("{}\n", encoding="utf-8")
    with pytest.raises(LineageError, match="lineage unknown"):
        Lineage(tmp_path, "B").consume("x", legacy)


def test_wrong_stage_is_rejected(tmp_path: Path):
    a = _produce(tmp_path, "a.txt", "A1", "A")
    with pytest.raises(LineageError, match="bước"):
        Lineage(tmp_path, "C").consume("a", a, stage="B")


def test_stale_downstream_mixed_with_rerun_upstream_is_rejected(tmp_path: Path):
    """B sinh từ A cũ; A chạy lại; C dùng A mới + B cũ → phải bị từ chối (artifact cũ lẫn vào)."""
    a = _produce(tmp_path, "a.txt", "A1", "A")
    b = _produce(tmp_path, "b.txt", "B1", "B", [("a", a, "A")])
    a = _produce(tmp_path, "a.txt", "A2", "A")
    lin = Lineage(tmp_path, "C")
    lin.consume("a", a, stage="A")
    with pytest.raises(LineageError, match="Trộn artifact"):
        lin.consume("b", b, stage="B")


def test_transitive_staleness_two_levels_deep(tmp_path: Path):
    a = _produce(tmp_path, "a.txt", "A1", "A")
    b = _produce(tmp_path, "b.txt", "B1", "B", [("a", a, "A")])
    c = _produce(tmp_path, "c.txt", "C1", "C", [("b", b, "B")])
    a = _produce(tmp_path, "a.txt", "A2", "A")
    lin = Lineage(tmp_path, "D")
    lin.consume("a", a, stage="A")
    with pytest.raises(LineageError, match="Trộn artifact"):
        lin.consume("c", c, stage="C")


def test_manifest_schema_mismatch_rejected(tmp_path: Path):
    a = _produce(tmp_path, "a.txt", "A1", "A")
    mp = manifest_path(a)
    m = json.loads(mp.read_text(encoding="utf-8"))
    m["schema"] = "other/0"
    mp.write_text(json.dumps(m), encoding="utf-8")
    with pytest.raises(LineageError, match="schema"):
        read_manifest(a)
