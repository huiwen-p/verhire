from typing import Any

import pytest

from dataset_builder.skills import load_taxonomy


@pytest.fixture(scope="session")
def tax():
    t = load_taxonomy()
    assert t.validate() == []
    return t


def make_jd(i: int, role: str, must: list[str], **over: Any) -> dict[str, Any]:
    d = {"jd_id": f"t:{i}", "company_id": f"c{i}", "company_group": f"g{i}", "company_status": "resolved",
         "role_family": role, "title_norm": "Engineer", "seniority": "middle", "seniority_source": "title",
         "seniority_inferred": None, "years_min": 2, "years_max": 4, "years_conflict": False,
         "languages": [], "certifications": [], "language": "vi",
         "education": {"level": "bachelor", "fields": ["network_telecom"]}, "location": ["Hà Nội"],
         "selection": {"method": "rule", "provenance": "documented"},
         "matching_text": {"requirements": "- Cấu hình OSPF BGP VLAN firewall Fortinet, Linux " + "x" * 300},
         "nice_skills": [{"skill": "python", "raw": "python", "section": "nice_to_have"}],
         "must_skills": [{"skill": s, "raw": s, "section": "requirements", "implicit": False} for s in must]}
    d.update(over)
    return d


MUST = {"network": ["ospf_bgp", "vlan", "firewall", "routing_switching"],
        "system_infra": ["linux", "windows_server", "virtualization", "backup_dr"],
        "security": ["siem_soc", "incident_response", "pentest", "vulnerability_management"]}


@pytest.fixture
def mini_jds() -> list[dict[str, Any]]:
    return [make_jd(i, role, MUST[role]) for i, role in enumerate(["network", "system_infra", "security"] * 3)]
