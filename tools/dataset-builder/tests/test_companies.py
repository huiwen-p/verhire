"""Định danh công ty: bí danh chắc chắn, nhóm "có thể cùng", công ty tuyển dụng, không gộp nhầm."""

from pathlib import Path

import pytest

from dataset_builder.anonymize import company_mask_pattern, scrub_text
from dataset_builder.companies import normalize_company, resolve_companies


def _id(idents, name):
    return idents[normalize_company(name)]


def test_url_and_legal_suffix_stripped():
    assert normalize_company("VPBank (https://tuyendung.vpbank.com.vn)") == "vpbank"
    assert normalize_company("Công ty TNHH ABC Việt Nam") == normalize_company("ABC Vietnam Co., Ltd.")


def test_brand_variants_merge_to_one_company_id():
    ids = resolve_companies(["VPBank (https://tuyendung.vpbank.com.vn)", "Ngân hàng TMCP Thịnh Vượng VPBank"])
    a, b = _id(ids, "VPBank"), _id(ids, "Ngân hàng TMCP Thịnh Vượng VPBank")
    assert a.company_id == b.company_id and a.group_id == b.group_id
    assert b.merge_rule == "brand_contained"


def test_name_plus_acronym_merges_and_generic_word_difference_merges():
    ids = resolve_companies(["Ngân hàng TMCP Quân Đội", "Ngân hàng TMCP Quân Đội MBBank",
                             "Ngân hàng Lộc Phát LPBank", "Ngân hàng TMCP Lộc Phát LPBank"])
    assert _id(ids, "Ngân hàng TMCP Quân Đội").company_id == _id(ids, "Ngân hàng TMCP Quân Đội MBBank").company_id
    assert _id(ids, "Ngân hàng Lộc Phát LPBank").company_id == _id(ids, "Ngân hàng TMCP Lộc Phát LPBank").company_id


def test_shared_brand_only_groups_without_merging_identity():
    ids = resolve_companies(["Công ty CP Bưu chính Viettel", "Công ty TNHH Viettel CHT"])
    a, b = _id(ids, "Công ty CP Bưu chính Viettel"), _id(ids, "Công ty TNHH Viettel CHT")
    assert a.company_id != b.company_id  # không tự gộp thực thể không chắc
    assert a.group_id == b.group_id  # nhưng luôn cùng phía khi chia Dev/Test


def test_generic_sector_words_do_not_link_unrelated_companies():
    ids = resolve_companies(["Ngân hàng TMCP Á Châu ACB", "Ngân hàng TMCP Kỹ Thương Techcombank",
                             "Công ty Cổ phần Công nghệ Thông tin ABC Soft", "Công ty TNHH Giải pháp Công nghệ XYZ"])
    groups = {i.group_id for i in ids.values()}
    assert len(groups) == 4


def test_agency_and_unknown_are_not_resolved():
    ids = resolve_companies(["Navigos Search's Client", "CareerViet's Client", "", None, "Talentnet"])
    assert {i.status for n, i in ids.items() if n} == {"agency"}
    assert ids[""].status == "unknown"
    assert all(not i.group_id.startswith("g_") for i in ids.values())


def test_override_file_requires_reviewer_and_reason(tmp_path: Path):
    f = tmp_path / "ov.csv"
    f.write_text("normalized,canonical,decided_by,reason\nabc soft,abc,,\n", encoding="utf-8")
    with pytest.raises(ValueError, match="override"):
        resolve_companies(["ABC Soft", "ABC"], overrides_path=f)
    f.write_text("normalized,canonical,decided_by,reason\nabc soft,abc,reviewer1,cùng MST\n", encoding="utf-8")
    ids = resolve_companies(["ABC Soft", "ABC"], overrides_path=f)
    assert _id(ids, "ABC Soft").company_id == _id(ids, "ABC").company_id


def test_company_name_masked_in_text():
    pat = company_mask_pattern("Ngân hàng TMCP Thịnh Vượng VPBank", ["vpbank"])
    t, c = scrub_text("Gia nhập VPBank – Ngân hàng TMCP Thịnh Vượng VPBank tuyển Java", pat)
    assert "VPBank" not in t and c["company"] == 2 and "Java" in t
