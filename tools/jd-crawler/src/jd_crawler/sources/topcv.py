"""Nguồn TopCV.

- Danh sách: trang danh mục công khai, ví dụ https://www.topcv.vn/tim-viec-lam-cong-nghe-thong-tin-cr257?page=N
  -> lấy được tiêu đề, công ty, mức lương, địa điểm, kinh nghiệm (bản ghi "summary").
- Chi tiết: https://www.topcv.vn/viec-lam/<slug>/<id>.html. Trang chi tiết thường được bảo vệ
  bằng Cloudflare challenge. Tool KHÔNG vượt challenge: khi bị chặn thì giữ bản ghi "summary"
  và ghi nhận số lần bị chặn; nếu bị chặn liên tiếp nhiều lần sẽ ngừng thử chi tiết.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from bs4 import BeautifulSoup, Tag

from jd_crawler.models import JobPosting
from jd_crawler.net import BlockedError, PoliteClient, RobotsDisallowed
from jd_crawler.text import clean_text, detect_language, html_to_text, scrub_pii

log = logging.getLogger(__name__)

BASE = "https://www.topcv.vn"
DEFAULT_CATEGORY = "tim-viec-lam-cong-nghe-thong-tin-cr257"
_JOB_ID_RE = re.compile(r"/(\d+)\.html")

SECTION_MAP = {
    "mô tả công việc": "description",
    "yêu cầu ứng viên": "requirements",
    "yêu cầu công việc": "requirements",
    "quyền lợi": "benefits",
    "phúc lợi": "benefits",
}


def _txt(node: Tag | None) -> str | None:
    if node is None:
        return None
    return clean_text(node.get_text(" ", strip=True))


def canonical_url(url: str) -> str:
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, p.path, "", ""))


# ---------------------------------------------------------------------------
# Trang danh sách
# ---------------------------------------------------------------------------
def parse_listing(html: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "lxml")
    items: list[dict[str, Any]] = []
    for card in soup.select("div.job-item-search-result[data-job-id]"):
        link = card.select_one("h3.title a[href]")
        if link is None:
            continue
        href = str(link["href"])
        title_span = link.select_one("span[title]")
        company = card.select_one(".company-name")
        items.append(
            {
                "job_id": str(card["data-job-id"]),
                "url": canonical_url(href),
                "title": (title_span.get("title") if title_span else None) or _txt(link),
                "company": (company.get("title") if company else None) or _txt(company),
                "salary_text": _txt(card.select_one("label.salary")),
                "location": _txt(card.select_one(".city-text")),
                "experience_text": _txt(card.select_one("label.exp")),
                "is_brand_page": "/brand/" in href,
            }
        )
    return items


def iter_listing(
    client: PoliteClient, category: str, start_page: int = 1, max_pages: int | None = None
) -> Iterator[dict[str, Any]]:
    page = start_page
    seen: set[str] = set()
    while max_pages is None or page < start_page + max_pages:
        url = f"{BASE}/{category}?page={page}"
        try:
            resp = client.get(url)
        except (BlockedError, RobotsDisallowed) as e:
            log.error(
                "TopCV chặn truy cập tự động (%s). Tool không vượt cơ chế chống bot; hãy dùng "
                "lệnh `topcv-import` với các trang bạn tự lưu từ trình duyệt.", e,
            )
            break
        if resp.status_code != 200:
            log.warning("TopCV danh sách HTTP %d tại %s — dừng", resp.status_code, url)
            break
        items = parse_listing(resp.text)
        fresh = [it for it in items if it["job_id"] not in seen]
        log.info("TopCV trang %d: %d tin (%d mới)", page, len(items), len(fresh))
        if not fresh:  # hết trang (TopCV lặp lại trang cuối khi vượt số trang)
            break
        for it in fresh:
            seen.add(it["job_id"])
            yield it
        page += 1


# ---------------------------------------------------------------------------
# Trang chi tiết
# ---------------------------------------------------------------------------
def _jsonld_jobposting(soup: BeautifulSoup) -> dict[str, Any] | None:
    for s in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(s.string or "")
        except json.JSONDecodeError:
            continue
        for d in data if isinstance(data, list) else data.get("@graph", [data]):
            if isinstance(d, dict) and d.get("@type") == "JobPosting":
                return d
    return None


def parse_detail(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "lxml")
    out: dict[str, Any] = {}

    # 1) Các mục nội dung hiển thị trên trang
    for item in soup.select(".job-description__item"):
        head = item.find(["h2", "h3", "h4"])
        body = item.select_one(".job-description__item--content") or item
        if head is None:
            continue
        name = (_txt(head) or "").lower()
        for label, field in SECTION_MAP.items():
            if label in name and field not in out:
                if body is item:
                    head.extract()
                out[field] = html_to_text(str(body))
                break

    # 2) Thông tin chung
    for sec in soup.select(".job-detail__info--section, .box-general-group"):
        label = (_txt(sec.select_one(".job-detail__info--section-content-title, "
                                     ".box-general-group-info-title")) or "").lower()
        value = _txt(sec.select_one(".job-detail__info--section-content-value, "
                                    ".box-general-group-info-value"))
        if not value:
            continue
        if "lương" in label or "thu nhập" in label:
            out.setdefault("salary_text", value)
        elif "kinh nghiệm" in label:
            out.setdefault("experience_text", value)
        elif "địa điểm" in label:
            out.setdefault("locations", [v.strip() for v in value.split(",") if v.strip()])
        elif "cấp bậc" in label:
            out.setdefault("job_level", value)
        elif "hình thức" in label:
            out.setdefault("employment_type", value)

    skills = [_txt(a) for a in soup.select(".job-tags a, .box-category-tag, .item.search-from-tag")]
    if skills:
        out["skills"] = list(dict.fromkeys(s for s in skills if s))

    # 3) JSON-LD (Google for Jobs) làm nguồn bổ sung/dự phòng
    ld = _jsonld_jobposting(soup)
    if ld:
        out.setdefault("title", ld.get("title"))
        org = ld.get("hiringOrganization")
        if isinstance(org, dict):
            out.setdefault("company", org.get("name"))
        out.setdefault("posted_at", ld.get("datePosted"))
        out.setdefault("expires_at", ld.get("validThrough"))
        out.setdefault("employment_type", ld.get("employmentType"))
        if "description" not in out and ld.get("description"):
            out["description"] = html_to_text(ld["description"])
        if "skills" not in out and isinstance(ld.get("skills"), str):
            out["skills"] = [s.strip() for s in ld["skills"].split(",") if s.strip()]
    deadline = soup.select_one(".job-detail__info--deadline, .deadline")
    if deadline is not None:
        out.setdefault("deadline_text", _txt(deadline))
    return {k: v for k, v in out.items() if v not in (None, "", [])}


def normalize(item: dict[str, Any], detail: dict[str, Any] | None) -> JobPosting:
    d = detail or {}
    has_body = bool(d.get("description") or d.get("requirements"))
    description = scrub_pii(d.get("description"))
    requirements = scrub_pii(d.get("requirements"))
    posting = JobPosting(
        source="topcv",
        source_id=item["job_id"],
        url=item["url"],
        title=d.get("title") or item.get("title") or "",
        company=d.get("company") or item.get("company"),
        locations=d.get("locations") or ([item["location"]] if item.get("location") else []),
        salary_text=d.get("salary_text") or item.get("salary_text"),
        job_level=d.get("job_level"),
        experience_text=d.get("experience_text") or item.get("experience_text"),
        employment_type=d.get("employment_type"),
        skills=d.get("skills") or [],
        description=description,
        requirements=requirements,
        benefits=scrub_pii(d.get("benefits")),
        posted_at=d.get("posted_at"),
        expires_at=d.get("expires_at") or d.get("deadline_text"),
        completeness="full" if has_body else "summary",
    )
    posting.language = detect_language(posting.title, description, requirements)
    return posting


def _page_url(soup: BeautifulSoup) -> str | None:
    for sel, attr in (('link[rel="canonical"]', "href"), ('meta[property="og:url"]', "content")):
        tag = soup.select_one(sel)
        if tag is not None and tag.get(attr):
            return str(tag[attr])
    return None


def import_saved_pages(paths: list[Path], store: Any) -> dict[str, int]:
    """Đọc các trang TopCV người dùng tự lưu từ trình duyệt (Ctrl+S, định dạng HTML)."""
    stats = {"files": 0, "listing_items": 0, "detail_pages": 0, "unrecognized": 0, "skipped": 0}
    files: list[Path] = []
    for p in paths:
        files.extend(sorted(p.rglob("*.htm*")) if p.is_dir() else [p])
    for f in files:
        stats["files"] += 1
        html = f.read_text(encoding="utf-8", errors="replace")
        if "job-item-search-result" in html:
            for item in parse_listing(html):
                key = f"topcv:{item['job_id']}"
                if store.has(key):
                    stats["skipped"] += 1
                    continue
                store.write(normalize(item, None))
                stats["listing_items"] += 1
            continue
        soup = BeautifulSoup(html, "lxml")
        url = _page_url(soup) or ""
        m = _JOB_ID_RE.search(url) or _JOB_ID_RE.search(f.name)
        detail = parse_detail(html)
        if not m or not (detail.get("description") or detail.get("requirements")):
            stats["unrecognized"] += 1
            log.warning("Không nhận diện được trang JD TopCV: %s", f)
            continue
        h1 = soup.select_one("h1")
        item = {"job_id": m.group(1), "url": canonical_url(url) if url else f.name,
                "title": _txt(h1)}
        if store.has(f"topcv:{item['job_id']}", need_full=True):
            stats["skipped"] += 1
            continue
        store.write(normalize(item, detail))
        stats["detail_pages"] += 1
    return stats


def crawl(
    client: PoliteClient,
    store: Any,
    category: str = DEFAULT_CATEGORY,
    start_page: int = 1,
    max_jobs: int | None = None,
    max_pages: int | None = None,
    fetch_detail: bool = True,
    max_consecutive_blocks: int = 5,
) -> dict[str, int]:
    stats = {"seen": 0, "written": 0, "skipped": 0, "full": 0, "blocked": 0}
    consecutive_blocks = 0
    for item in iter_listing(client, category, start_page, max_pages):
        if max_jobs is not None and stats["written"] >= max_jobs:
            break
        stats["seen"] += 1
        key = f"topcv:{item['job_id']}"
        if store.has(key, need_full=fetch_detail):
            stats["skipped"] += 1
            continue
        detail = None
        # Trang /brand/ là landing page riêng của doanh nghiệp, cấu trúc khác -> chỉ lấy summary
        if fetch_detail and not item["is_brand_page"]:
            try:
                resp = client.get(item["url"])
                if resp.status_code == 200:
                    detail = parse_detail(resp.text)
                consecutive_blocks = 0
            except (BlockedError, RobotsDisallowed) as e:
                stats["blocked"] += 1
                consecutive_blocks += 1
                log.warning("TopCV chi tiết %s bị chặn: %s", item["job_id"], e)
                if consecutive_blocks >= max_consecutive_blocks:
                    log.warning(
                        "Bị chặn %d lần liên tiếp — ngừng lấy chi tiết TopCV, chỉ lưu bản tóm tắt",
                        consecutive_blocks,
                    )
                    fetch_detail = False
        posting = normalize(item, detail)
        if posting.completeness == "summary" and store.has(key):
            stats["skipped"] += 1
            continue
        store.write(posting)
        stats["written"] += 1
        stats["full"] += posting.completeness == "full"
        log.info("[%d] TopCV %s (%s) — %s", stats["written"], item["job_id"],
                 posting.completeness, posting.title)
    return stats
