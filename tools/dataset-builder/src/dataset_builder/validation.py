"""Xác nhận độ trung thành của văn bản CV giả lập — do NGƯỜI thực hiện.

Kiểm tra tự động bằng bộ trích xuất kỹ năng của M0 đã bị bỏ (làm benchmark thiên vị M0). Thay vào đó:

1. ``write_validation_kit``: với mỗi CV (văn bản do LLM viết, đã qua hậu kiểm tự động), ghi một phiếu gồm văn bản
   CV và **bảng kiểm** sinh từ hồ sơ: kỹ năng phải thể hiện, kỹ năng KHÔNG được xuất hiện (P1), số năm, cấp bậc,
   chứng chỉ/ngoại ngữ. Phiếu không ghi mã thiết kế (S1/P1…) hay nhãn để người xác nhận không bị neo.
2. Người xác nhận điền ``validation_TEMPLATE.csv`` → lưu thành tệp riêng (vd. ``validation_filled.csv``):
   ``cv_id, validator, faithful (yes|no), issues, checked_at``.
3. ``load_validations``: chỉ chấp nhận dòng điền đủ; CV ``faithful=yes`` mới vào tập CV chính thức.

Chưa có phiếu điền → tập CV giả lập chính thức RỖNG. Không có giá trị mặc định nào được coi là "đã xác nhận".
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .io import read_csv, write_csv, write_jsonl
from .skills import Taxonomy

FIELDS = ["cv_id", "validator", "faithful", "issues", "checked_at"]


def checklist(profile: dict[str, Any], tax: Taxonomy) -> dict[str, Any]:
    label = lambda sid: tax.skills[sid].label  # noqa: E731
    removed = profile["design"].get("removed_must_skills", [])
    return {
        "must_be_expressed": sorted(label(s["skill"]) for s in profile["skills"]),
        "must_be_absent": sorted(label(s) for s in removed),
        "total_fulltime_years": profile["total_years"],
        "seniority": profile["seniority"],
        "jobs": [{"title": e["title"], "start": e["start"], "end": e["end"], "type": e.get("type")}
                 for e in profile["experiences"]],
        "certifications": [label(c["skill"]) for c in profile["certifications"]],
        "languages": [lg.get("evidence") for lg in profile["languages"] if lg],
        "instructions": ("faithful=yes chỉ khi: mọi mục must_be_expressed có thể nhận ra trong văn bản (ghi tên hoặc "
                         "mô tả việc làm), không mục must_be_absent nào xuất hiện, không có kỹ năng/công ty/chức danh/"
                         "số năm/chứng chỉ ngoài hồ sơ, và mốc thời gian khớp. Sai bất kỳ điểm nào → no + ghi issues."),
    }


def write_validation_kit(profiles: dict[str, dict[str, Any]], texts: list[dict[str, Any]],
                         postchecks: dict[str, dict[str, Any]], tax: Taxonomy, out_dir: Path) -> int:
    rows = []
    for t in texts:
        if t.get("verbalizer") == "template":
            raise ValueError("Văn bản template chỉ để smoke test — không tạo phiếu xác nhận cho nó")
        pc = postchecks.get(t["cv_id"])
        if not pc or not pc["passed"]:
            continue
        rows.append({"cv_id": t["cv_id"], "text": t["text"], "checklist": checklist(profiles[t["cv_id"]], tax)})
    out_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(out_dir / "validation_kit.jsonl", rows)
    write_csv(out_dir / "validation_TEMPLATE.csv", [{"cv_id": r["cv_id"]} for r in rows], FIELDS)
    return len(rows)


def load_validations(path: Path) -> dict[str, dict[str, str]]:
    """Phiếu xác nhận đã điền. Dòng thiếu validator/faithful/checked_at → lỗi (không âm thầm bỏ qua)."""
    out: dict[str, dict[str, str]] = {}
    for n, r in enumerate(read_csv(path), start=2):
        if not any((r.get(k) or "").strip() for k in FIELDS[1:]):
            continue  # dòng chưa điền: CV đó chưa được xác nhận
        missing = [k for k in ("validator", "faithful", "checked_at") if not (r.get(k) or "").strip()]
        if missing:
            raise ValueError(f"{path}:{n}: thiếu {missing}")
        f = r["faithful"].strip().lower()
        if f not in ("yes", "no"):
            raise ValueError(f"{path}:{n}: faithful phải là yes|no, nhận '{r['faithful']}'")
        if f == "no" and not (r.get("issues") or "").strip():
            raise ValueError(f"{path}:{n}: faithful=no cần ghi issues")
        out[r["cv_id"]] = {**r, "faithful": f}
    return out


def official_cv_ids(texts: list[dict[str, Any]], postchecks: dict[str, dict[str, Any]],
                    validations: dict[str, dict[str, str]]) -> list[str]:
    """CV giả lập đủ điều kiện đánh giá chính thức: không phải template, qua hậu kiểm, người xác nhận yes."""
    return sorted(t["cv_id"] for t in texts
                  if t.get("verbalizer") != "template"
                  and (postchecks.get(t["cv_id"]) or {}).get("passed")
                  and (validations.get(t["cv_id"]) or {}).get("faithful") == "yes")
