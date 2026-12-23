"""Tích hợp CLI trên một kho JD nhỏ trong thư mục dữ liệu tạm: chạy các bước, kiểm tra từ chối khi cần."""

import json
from pathlib import Path

import pytest

from dataset_builder import cli
from dataset_builder.io import read_csv, read_json, read_jsonl
from dataset_builder.lineage import read_manifest

ROLES = {
    "network": ("Network Engineer",
                "Cấu hình OSPF, BGP, VLAN trên Cisco; quản trị firewall Fortinet; routing switching"),
    "security": ("SOC Analyst",
                 "Giám sát SIEM QRadar, xử lý sự cố bảo mật (incident response), pentest, quản lý lỗ hổng"),
    "system_infra": ("System Administrator", "Quản trị Linux, Windows Server, Active Directory, VMware ảo hóa, backup"),
    "software_dev": ("Java Developer", "Lập trình Java Spring Boot, REST API, PostgreSQL, Docker, Git, microservices"),
}
COMPANIES = ["Công ty TNHH Alpha Net", "Công ty CP Beta Secure", "Gamma Systems JSC", "Delta Soft Co., Ltd",
             "Công ty TNHH Epsilon Tech", "Zeta Cloud JSC", "Công ty CP Eta Data", "Theta Labs Co., Ltd",
             "Công ty TNHH Iota Infra", "Kappa Bank", "Lambda Retail JSC", "Navigos Search's Client"]


def _corpus(path: Path, n: int = 24, tweak: str = "") -> None:
    rows = []
    for i in range(n):
        role = list(ROLES)[i % len(ROLES)]
        title, skills = ROLES[role]
        lvl = ["Junior ", "Senior ", "", "Middle "][i % 4]
        rows.append({
            "source": "fixture", "source_id": str(i), "title": f"{lvl}{title}",
            "company": COMPANIES[i % len(COMPANIES)],
            "description": f"- Vận hành hệ thống cho khối {i} tại {COMPANIES[i % len(COMPANIES)]}\n- {skills}",
            "requirements": f"- Từ {1 + i % 4} năm kinh nghiệm vị trí tương đương\n- {skills}\n"
                            f"- Tốt nghiệp đại học CNTT; tiếng Anh đọc hiểu tài liệu{tweak}\n"
                            f"- Hiểu biết quy trình vận hành dịch vụ số {i}, phối hợp nhóm dự án nội bộ\n"
                            f"- Có khả năng viết tài liệu kỹ thuật, báo cáo định kỳ cho quản lý {i}",
            "benefits": "- Lương tháng 13", "it_subdomain": role, "language": "vi", "locations": ["Hà Nội"],
            "selection": {"method": "rule", "rule": "classify_it", "provenance": "documented"},
        })
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def run(data: Path, *args: str) -> None:
    cli.main(["--data-dir", str(data), *args])


@pytest.fixture
def workspace(tmp_path: Path):
    data = tmp_path / "data"
    legacy = data / "legacy-2026-12-23" / "benchmark"
    legacy.mkdir(parents=True)
    (legacy / "queries.csv").write_text("query_id,jd_id,split\nq1,fixture:0,test\n", encoding="utf-8")
    corpus = tmp_path / "jd_clean.jsonl"
    _corpus(corpus)
    run(data, "jd", "--input", str(corpus))
    run(data, "queries")
    return data, corpus


def test_pipeline_runs_with_lineage_and_valid_split(workspace):
    data, _ = workspace
    queries = read_csv(data / "benchmark" / "queries.csv")
    assert queries, "phải chọn được truy vấn"
    assert "fixture:0" not in {q["jd_id"] for q in queries}  # JD đã lộ không làm truy vấn mới
    docs = {d["jd_id"]: d for d in read_jsonl(data / "interim" / "jd_structured.jsonl")}
    assert all(docs[q["jd_id"]]["company_status"] == "resolved" for q in queries)  # công ty tuyển dụng bị loại
    # tên công ty trong văn bản đã được che
    assert not any("Alpha Net" in "\n".join(d["sections_full"].values()) for d in docs.values())
    split = read_json(data / "benchmark" / "split_manifest.json")
    assert split["validation"]["passed"]
    assert not set(split["splits"]["dev"]["company_groups"]) & set(split["splits"]["test"]["company_groups"])
    m = read_manifest(data / "benchmark" / "queries.csv")
    assert m["stage"] == "B" and "interim/jd_structured.jsonl" in m["ancestors"]
    assert m["code"]["source_sha256"]

    run(data, "profiles", "--n1", "2", "--n2", "1", "--n3", "1")
    run(data, "verbalize", "--mode", "template")
    run(data, "postcheck", "--texts", str(data / "interim" / "cv_texts_template.jsonl"))
    run(data, "inconsistency", "--n-clean", "4", "--n-hard-neg", "2")
    labels = read_jsonl(data / "benchmark" / "inconsistency" / "labels.jsonl")
    texts = {t["cv_id"]: t["text"] for t in read_jsonl(data / "benchmark" / "inconsistency" / "texts.jsonl")}
    for lb in labels:
        for e in lb["errors"]:
            assert all(ev in texts[lb["cv_id"]] for ev in e["evidence"])
    log = [json.loads(x)["step"] for x in (data / "run_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert log == ["A", "B", "E1-E4", "E5", "E6", "F"]


def test_official_commands_refuse_smoke_or_unvalidated_inputs(workspace):
    data, _ = workspace
    run(data, "profiles", "--n1", "1", "--n2", "0", "--n3", "0")
    run(data, "verbalize", "--mode", "template")
    texts = str(data / "interim" / "cv_texts_template.jsonl")
    for argv in (("baselines", "--texts", texts), ("validation-kit", "--texts", texts)):
        with pytest.raises(SystemExit, match="smoke"):
            run(data, *argv)
    with pytest.raises(SystemExit, match="qrels_test"):
        run(data, "evaluate", "--split", "test")


def test_rerun_upstream_makes_downstream_stale(workspace, tmp_path: Path):
    data, corpus = workspace
    _corpus(corpus, tweak=" (đã cập nhật)")
    run(data, "jd", "--input", str(corpus))  # jd_structured mới; queries.csv còn của lần trước
    with pytest.raises(SystemExit, match="Trộn artifact"):
        run(data, "profiles")


def test_hand_edited_artifact_is_rejected(workspace):
    data, _ = workspace
    q = data / "benchmark" / "queries.csv"
    q.write_text(q.read_text(encoding="utf-8-sig").replace("dev", "test", 1), encoding="utf-8")
    with pytest.raises(SystemExit, match="thay đổi"):
        run(data, "profiles")


def test_queries_refuse_without_exposure_information(tmp_path: Path):
    data = tmp_path / "data"
    corpus = tmp_path / "jd.jsonl"
    _corpus(corpus)
    run(data, "jd", "--input", str(corpus))
    with pytest.raises(SystemExit, match="sổ phơi nhiễm"):
        run(data, "queries")
