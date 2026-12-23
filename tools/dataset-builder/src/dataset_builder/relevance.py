"""Nhãn kỳ vọng (``expected_label``) của CV giả lập — suy CƠ HỌC từ hướng dẫn gán nhãn.

Định nghĩa nhãn có thẩm quyền duy nhất là ``docs/verihire-docs/04-data/labeling-guide.md`` (labeling_guide_v1,
mục 2 "Thứ tự ra quyết định"). Module này chỉ áp dụng đúng thứ tự đó lên **hồ sơ có cấu trúc** của CV giả lập
(không đọc văn bản CV) so với **danh sách yêu cầu đã trích xuất** của JD:

1. Loại vai trò: khác hẳn → 0. Giống hoặc lân cận (``catalog.ADJACENT_ROLES``) → tiếp.
2. Kỹ năng bắt buộc (kỹ năng cha/con tính là có, mục 3.2): đáp ứng < 1/2 → 0; thiếu ≥ 2 → tối đa 1;
   thiếu đúng 1 → **không xác định** (hướng dẫn phân biệt kỹ năng lõi/phụ — cần người).
3. Cấp bậc: thiếu ≥ 2 bậc → 0; thiếu 1 bậc → tối đa 1; dư ≥ 2 bậc → tối đa 1 (mục 3.1).
   Số năm (khi JD ghi rõ): thiếu > 0,5 năm so với ``years_min`` → tối đa 1.
4. Chứng chỉ/ngoại ngữ JD ghi bắt buộc mà hồ sơ không có → tối đa 1.
5. Còn lại → 2. Vai trò ngoài CNTT (N2 trùng từ khóa, N3) → 0 theo mục 3.5.

Giới hạn (ghi rõ để không bị hiểu nhầm là nhãn thật):
- Dựa trên danh sách kỹ năng bắt buộc do bộ trích xuất luật tạo ra, không phải người đọc JD.
- Không đánh giá văn bản: CV diễn đạt sai hồ sơ thì nhãn kỳ vọng vẫn tính theo hồ sơ.
- Vì vậy ``expected_label`` là **nhãn tổng hợp** (synthetic), chỉ dùng để (a) kiểm tra bộ sinh có tạo đúng
  loại CV mong muốn và (b) đối chiếu với nhãn người (``design_vs_human``). KHÔNG dùng làm qrels chính thức.
"""

from __future__ import annotations

from typing import Any

from .cv_synth.catalog import ADJACENT_ROLES
from .extract import level_rank
from .skills import Taxonomy

GUIDE_VERSION = "labeling_guide_v1"
NON_IT_ROLES = {"non_it", "non_it_keyword_trap"}


def _has(sid: str, have: set[str], tax: Taxonomy) -> bool:
    if sid in have:
        return True
    sk = tax.skills[sid]
    return any(h in sk.parents or sid in tax.skills[h].parents for h in have if h in tax.skills)


def role_relation(cv_role: str, jd_role: str) -> str:
    if cv_role in NON_IT_ROLES:
        return "different"
    if cv_role == jd_role:
        return "same"
    if cv_role in ADJACENT_ROLES.get(jd_role, []) or jd_role in ADJACENT_ROLES.get(cv_role, []):
        return "adjacent"
    return "different"


def expected_label(profile: dict[str, Any], jd: dict[str, Any], jd_level: str | None,
                   tax: Taxonomy) -> dict[str, Any]:
    """Trả về {"label": 0|1|2|None, "trace": [...], "undetermined": [...], "guide": GUIDE_VERSION}."""
    trace: list[str] = []
    undetermined: list[str] = []
    cap = 2

    rel = role_relation(profile["role_family"], jd["role_family"])
    trace.append(f"role:{rel}")
    if rel == "different":
        return {"label": 0, "trace": trace, "undetermined": [], "guide": GUIDE_VERSION}

    have = {s["skill"] for s in profile.get("skills", [])}
    must = sorted({s["skill"] for s in jd["must_skills"] if tax.skills[s["skill"]].kind == "skill"})
    missing = [s for s in must if not _has(s, have, tax)]
    covered = len(must) - len(missing)
    trace.append(f"must:{covered}/{len(must)}")
    if must and covered / len(must) < 0.5:
        return {"label": 0, "trace": trace + ["must<half"], "undetermined": [], "guide": GUIDE_VERSION}
    if len(missing) >= 2:
        cap = min(cap, 1)
    elif len(missing) == 1:
        undetermined.append(f"missing_one:{missing[0]}")  # lõi hay phụ — hướng dẫn cần người quyết

    cv_rank, jd_rank = level_rank(profile.get("seniority")), level_rank(jd_level)
    if cv_rank is not None and jd_rank is not None:
        gap = jd_rank - cv_rank
        trace.append(f"level_gap:{gap}")
        if gap >= 2:
            return {"label": 0, "trace": trace, "undetermined": [], "guide": GUIDE_VERSION}
        if gap == 1 or gap <= -2:
            cap = min(cap, 1)
    else:
        undetermined.append("level_unknown")
    ymin = jd.get("years_min")
    if ymin is not None:
        short = float(ymin) - float(profile.get("total_years") or 0)
        trace.append(f"years_short:{round(short, 1)}")
        if short > 0.5:
            cap = min(cap, 1)

    req_certs = {c["skill"] for c in jd.get("certifications", []) if c.get("required")}
    cv_certs = {c["skill"] for c in profile.get("certifications", [])}
    if any(not _has(c, cv_certs, tax) for c in req_certs):
        trace.append("required_cert_missing")
        cap = min(cap, 1)
    req_en = next((x for x in jd.get("languages", []) if x["lang"] == "english" and x["required"]), None)
    if req_en is not None:
        en = next((x for x in profile.get("languages", []) if x and x.get("lang") == "en"), None)
        if en is None or en.get("level") == "basic":
            trace.append("required_english_missing")
            cap = min(cap, 1)

    if undetermined and cap == 2:
        # các bước khác cho phép 2, nhưng điểm chưa xác định có thể kéo xuống 1 → không kết luận
        return {"label": None, "trace": trace, "undetermined": undetermined, "guide": GUIDE_VERSION}
    return {"label": cap, "trace": trace, "undetermined": undetermined, "guide": GUIDE_VERSION}
