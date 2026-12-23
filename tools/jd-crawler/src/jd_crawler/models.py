"""Schema chuẩn hóa cho một bản ghi JD (một dòng JSONL)."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass
class JobPosting:
    source: str  # "vietnamworks" | "topcv"
    source_id: str
    url: str
    title: str
    company: str | None = None
    locations: list[str] = field(default_factory=list)
    salary_text: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    job_level: str | None = None
    experience_text: str | None = None
    years_of_experience: float | None = None
    employment_type: str | None = None
    job_function: str | None = None
    industries: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    description: str | None = None
    requirements: str | None = None
    benefits: str | None = None
    posted_at: str | None = None
    expires_at: str | None = None
    language: str | None = None  # "vi" | "en" | "mixed"
    # "full" = có nội dung JD đầy đủ; "summary" = chỉ thông tin tóm tắt từ trang danh sách
    completeness: str = "summary"
    crawled_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))
    content_hash: str | None = None

    def finalize(self) -> JobPosting:
        body = "\n".join(
            x or "" for x in (self.title, self.description, self.requirements, self.benefits)
        )
        norm = " ".join(body.lower().split())
        self.content_hash = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]
        return self

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def key(self) -> str:
        return f"{self.source}:{self.source_id}"
