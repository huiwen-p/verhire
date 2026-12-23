"""E5 — Diễn đạt hồ sơ JSON thành văn bản CV.

Hai bộ diễn đạt:
- ``LLMVerbalizer``: gọi API dạng OpenAI-compatible (OpenAI, Gemini OpenAI endpoint, máy chủ cục bộ…)
  qua biến môi trường VERIHIRE_LLM_BASE_URL / VERIHIRE_LLM_API_KEY / VERIHIRE_LLM_MODEL. Có cache.
  Họ mô hình phải KHÁC họ mô hình dùng ở M3 (nguyên tắc 3 trong tài liệu quy trình).
- ``TemplateVerbalizer``: diễn đạt tất định bằng mẫu câu — CHỈ để kiểm thử pipeline (smoke). Văn bản dùng
  đúng nhãn trong danh mục kỹ năng nên M0 khớp gần như tuyệt đối; mọi lệnh đánh giá chính thức TỪ CHỐI
  văn bản có ``verbalizer = "template"``.

Prompt KHÔNG chứa văn bản JD đích để tránh rò rỉ câu chữ.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
from pathlib import Path
from typing import Any, Protocol

import httpx

from ..skills import RESOURCES, Taxonomy

PROMPT_VERSION = "cv_verbalize_v2"  # v1 ép giữ nguyên tên từ danh mục kỹ năng — đã bỏ
PROMPT_PATH = RESOURCES / "prompts" / f"{PROMPT_VERSION}.md"


class Verbalizer(Protocol):
    name: str

    def __call__(self, profile: dict[str, Any], tax: Taxonomy) -> str: ...


def profile_for_prompt(p: dict[str, Any], tax: Taxonomy) -> dict[str, Any]:
    """Bản hồ sơ đưa vào prompt: bỏ phần design/nhãn, đổi ID kỹ năng thành dạng bề mặt."""
    sf = p["render"]["surface_forms"]

    def name(sid: str) -> str:
        return sf.get(sid) or tax.skills[sid].label

    exps = []
    for e in p["experiences"]:
        exps.append({
            "title": e["title"], "company": e["company"], "start": e["start"], "end": e["end"],
            "type": e.get("type", "full_time"),
            "skills_used": [name(s) for s in e.get("skills_used", [])],
            **({"tasks": e["tasks"]} if e.get("tasks") else {}),
        })
    out = {
        "persona": {"name": "[NAME]", "city": p["persona"]["city"],
                    "birth_year": p["persona"]["birth_year"]},
        "headline": p["headline"],
        "total_years": p["total_years"],
        "experiences": exps,
        "education": [{k: v for k, v in e.items() if k != "major_key"} for e in p["education"]],
        "certifications": [{"name": tax.skills[c["skill"]].label, "date": c["date"]}
                           for c in p["certifications"]],
        "skills": [{"name": name(s["skill"]), "years": s["years"], "level": s["level"]}
                   for s in p["skills"]],
        "languages": p["languages"],
        "skills_only_implicit": [name(s) for s in p["render"].get("implicit_only", [])],
    }
    if p["render"].get("keywords_as_products"):
        out["products_or_positions_handled"] = [name(s) for s in p["render"]["keywords_as_products"]]
    return out


def build_prompt(p: dict[str, Any], tax: Taxonomy) -> str:
    tmpl = PROMPT_PATH.read_text(encoding="utf-8")
    r = p["render"]
    lang = "tiếng Việt" if r["language"] == "vi" else "English"
    return (tmpl.replace("{language}", lang)
                .replace("{template}", r["template"])
                .replace("{length}", r["length"])
                .replace("{naming_style}", r.get("naming_style", "as_listed"))
                .replace("{profile_json}", json.dumps(profile_for_prompt(p, tax), ensure_ascii=False,
                                                       indent=1)))


class LLMVerbalizer:
    name = "llm"

    def __init__(self, *, base_url: str | None = None, api_key: str | None = None,
                 model: str | None = None, temperature: float = 0.8,
                 cache_dir: str | Path = "data/cache/verbalize", timeout: float = 120.0) -> None:
        self.base_url = (base_url or os.environ.get("VERIHIRE_LLM_BASE_URL", "")).rstrip("/")
        self.api_key = api_key or os.environ.get("VERIHIRE_LLM_API_KEY", "")
        self.model = model or os.environ.get("VERIHIRE_LLM_MODEL", "")
        if not (self.base_url and self.api_key and self.model):
            raise RuntimeError("Thiếu VERIHIRE_LLM_BASE_URL / VERIHIRE_LLM_API_KEY / VERIHIRE_LLM_MODEL")
        self.temperature = temperature
        self.cache = Path(cache_dir)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.client = httpx.Client(timeout=timeout)

    def __call__(self, profile: dict[str, Any], tax: Taxonomy) -> str:
        prompt = build_prompt(profile, tax)
        # nhiệt độ xoay vòng theo seed để đa dạng văn phong (ghi lại vào bản ghi)
        temp = self.temperature if profile["design"]["seed"] % 2 else max(0.3, self.temperature - 0.4)
        key = hashlib.sha256(f"{self.model}|{temp}|{PROMPT_VERSION}|{prompt}".encode()).hexdigest()
        path = self.cache / f"{key}.json"
        profile.setdefault("render", {})["llm"] = {"model": self.model, "temperature": temp,
                                                   "prompt_version": PROMPT_VERSION}
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))["text"]
        resp = self.client.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.model, "temperature": temp,
                  "messages": [{"role": "user", "content": prompt}]},
        )
        resp.raise_for_status()
        text = resp.json()["choices"][0]["message"]["content"].strip()
        path.write_text(json.dumps({"model": self.model, "temperature": temp,
                                    "prompt_version": PROMPT_VERSION, "text": text},
                                   ensure_ascii=False), encoding="utf-8")
        return text


# ------------------------------------------------------------------------------------------
# Bộ diễn đạt bằng mẫu (chỉ để kiểm thử)
# ------------------------------------------------------------------------------------------
_VI = {
    "contact": "Thông tin liên hệ", "objective": "Mục tiêu nghề nghiệp", "exp": "Kinh nghiệm làm việc",
    "edu": "Học vấn", "cert": "Chứng chỉ", "skills": "Kỹ năng", "lang": "Ngoại ngữ",
    "present": "nay", "years": "năm",
    "obj": "Có {y} năm kinh nghiệm ở vị trí {h}. Mong muốn phát triển chuyên môn trong môi trường chuyên nghiệp.",
    "obj0": "Sinh viên/ứng viên mới, mong muốn học hỏi và phát triển ở vị trí {h}.",
    "use": ["Triển khai và vận hành {s} cho các hệ thống của công ty.",
            "Phụ trách mảng {s}, phối hợp với các nhóm liên quan để xử lý yêu cầu.",
            "Tham gia dự án nội bộ sử dụng {s}, viết tài liệu hướng dẫn.",
            "Xử lý sự cố và tối ưu liên quan đến {s}."],
    "task": "Thực hiện: {t}.", "sell": "Tư vấn và bán các giải pháp/sản phẩm: {s}.",
    "intern": "Thực tập", "levels": {"basic": "cơ bản", "intermediate": "khá", "advanced": "thành thạo"},
}
_EN = {
    "contact": "Contact", "objective": "Summary", "exp": "Work Experience", "edu": "Education",
    "cert": "Certifications", "skills": "Skills", "lang": "Languages", "present": "Present",
    "years": "years",
    "obj": "{y} years of experience as {h}. Looking for a role to grow technical expertise.",
    "obj0": "Graduate seeking an entry position as {h}.",
    "use": ["Deployed and operated {s} for company systems.",
            "Owned {s}, working with other teams to handle requests.",
            "Contributed to internal projects using {s}; wrote runbooks.",
            "Troubleshot and optimized issues related to {s}."],
    "task": "Responsibilities: {t}.", "sell": "Sold and presented solutions/products: {s}.",
    "intern": "Internship", "levels": {"basic": "basic", "intermediate": "intermediate", "advanced": "advanced"},
}


class TemplateVerbalizer:
    name = "template"

    def __call__(self, p: dict[str, Any], tax: Taxonomy) -> str:
        r = p["render"]
        L = _VI if r["language"] == "vi" else _EN
        rng = random.Random(p["design"]["seed"])
        sf = r["surface_forms"]

        def nm(sid: str) -> str:
            return sf.get(sid) or tax.skills[sid].label

        lines = ["# [NAME]", f"**{p['headline']}**", "",
                 f"## {L['contact']}", f"[EMAIL] | [PHONE] | {p['persona']['city']}", "",
                 f"## {L['objective']}"]
        lines.append((L["obj"] if p["total_years"] >= 1 else L["obj0"]).format(
            y=p["total_years"], h=p["headline"]))
        lines += ["", f"## {L['exp']}"]
        for e in p["experiences"]:
            end = L["present"] if e["end"] == "present" else e["end"]
            kind = f" ({L['intern']})" if e.get("type") == "internship" else ""
            lines.append(f"### {e['title']}{kind} — {e['company']} ({e['start']} – {end})")
            for s in e.get("skills_used", []):
                lines.append("- " + rng.choice(L["use"]).format(s=nm(s)))
            if e.get("tasks"):
                lines.append("- " + L["task"].format(t=", ".join(e["tasks"])))
            if r.get("keywords_as_products"):
                lines.append("- " + L["sell"].format(s=", ".join(nm(s) for s in r["keywords_as_products"])))
        lines += ["", f"## {L['edu']}"]
        for ed in p["education"]:
            lines.append(f"- {ed['school']} — {ed['major']} ({ed['start'][:4]} – {ed['end'][:4]})")
        if p["certifications"]:
            lines += ["", f"## {L['cert']}"]
            lines += [f"- {tax.skills[c['skill']].label} ({c['date']})" for c in p["certifications"]]
        shown = [s for s in p["skills"] if s["skill"] not in set(r.get("implicit_only", []))]
        if shown:
            lines += ["", f"## {L['skills']}"]
            lines += [f"- {nm(s['skill'])}: {L['levels'][s['level']]}" for s in shown]
        if p["languages"]:
            lines += ["", f"## {L['lang']}"]
            lines += [f"- {'English' if lg['lang'] == 'en' else lg['lang']}: {lg['evidence']}"
                      for lg in p["languages"] if lg]
        return "\n".join(lines).strip() + "\n"

