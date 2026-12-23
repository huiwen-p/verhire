"""Các nguồn có JSON-LD `JobPosting` (schema.org) trên trang chi tiết: CareerViet, CareerLink.

Danh sách lấy từ trang danh mục công khai, chi tiết đọc từ JSON-LD — định dạng chuẩn mà các trang
cung cấp cho Google for Jobs, ổn định hơn so với bóc DOM.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from jd_crawler.models import JobPosting
from jd_crawler.net import BlockedError, PoliteClient, RobotsDisallowed
from jd_crawler.text import detect_language, html_to_text, scrub_pii

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Site:
    name: str
    base: str
    categories: tuple[str, ...]
    page_url: str  # format với {category}, {page}
    job_link_re: re.Pattern[str]  # group(1) = id
    first_page_url: str | None = None


SITES: dict[str, Site] = {
    "careerviet": Site(
        name="careerviet",
        base="https://careerviet.vn",
        categories=("cntt-phan-mem-c1", "cntt-phan-cung-mang-c63", "buu-chinh-vien-thong-c32"),
        first_page_url="https://careerviet.vn/viec-lam/{category}-vi.html",
        page_url="https://careerviet.vn/viec-lam/{category}-trang-{page}-vi.html",
        job_link_re=re.compile(r'href="((?:https://careerviet\.vn)?/vi/tim-viec-lam/'
                               r'[a-z0-9-]+\.(35[0-9A-F]{6})\.html)"'),
    ),
    "careerlink": Site(
        name="careerlink",
        base="https://www.careerlink.vn",
        categories=("cntt-phan-mem/19", "cntt-phan-cung-mang/130", "vien-thong/32"),
        page_url="https://www.careerlink.vn/viec-lam/{category}?page={page}",
        job_link_re=re.compile(r'href="((?:https://www\.careerlink\.vn)?/tim-viec-lam/'
                               r'[a-z0-9-]+/(\d+))(?:\?[^"]*)?"'),
    ),
}

_REQ_HEAD_RE = re.compile(
    r"^(?:#+\s*)?(yêu cầu(?: công việc| ứng viên| kỹ năng)?|requirements?|job requirements?|"
    r"qualifications?)\s*:?\s*$",
    re.I | re.M,
)
_BENEFIT_HEAD_RE = re.compile(
    r"^(quyền lợi|phúc lợi|chế độ|benefits?|what we offer)[^\n]{0,30}$", re.I | re.M
)


def iter_listing(
    client: PoliteClient, site: Site, category: str, max_pages: int | None = None
) -> Iterator[tuple[str, str]]:
    seen: set[str] = set()
    page = 1
    while max_pages is None or page <= max_pages:
        if page == 1 and site.first_page_url:
            url = site.first_page_url.format(category=category)
        else:
            url = site.page_url.format(category=category, page=page)
        try:
            resp = client.get(url)
        except (BlockedError, RobotsDisallowed) as e:
            log.error("%s: không truy cập được danh sách (%s) — dừng danh mục", site.name, e)
            return
        if resp.status_code != 200:
            log.warning("%s HTTP %d tại %s — dừng danh mục", site.name, resp.status_code, url)
            return
        fresh = []
        for m in site.job_link_re.finditer(resp.text):
            job_id = m.group(2)
            if job_id not in seen:
                seen.add(job_id)
                fresh.append((job_id, urljoin(site.base, m.group(1))))
        log.info("%s %s trang %d: %d tin mới", site.name, category, page, len(fresh))
        if not fresh:  # hết trang
            if page == 1:
                log.warning(
                    "%s %s: trang 1 không có tin nào — có thể trang đang giới hạn truy cập. "
                    "Hãy chạy lại sau với --delay lớn hơn.", site.name, category,
                )
            return
        yield from fresh
        page += 1


def extract_jobposting(html: str) -> dict[str, Any] | None:
    soup = BeautifulSoup(html, "lxml")
    for s in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(s.string or "", strict=False)
        except json.JSONDecodeError:
            continue
        nodes = data if isinstance(data, list) else data.get("@graph", [data])
        for d in nodes:
            if isinstance(d, dict) and d.get("@type") == "JobPosting":
                return d
    return None


def _as_list(v: Any) -> list[Any]:
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def _split_csv(v: Any) -> list[str]:
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    if isinstance(v, str):
        return [x.strip() for x in v.split(",") if x.strip()]
    return []


def split_sections(text: str | None) -> tuple[str | None, str | None, str | None]:
    """Tách mô tả thành (mô tả, yêu cầu, quyền lợi) theo tiêu đề mục nếu có."""
    if not text:
        return None, None, None
    benefits = None
    bm = _BENEFIT_HEAD_RE.search(text)
    rm = _REQ_HEAD_RE.search(text)
    if bm and (not rm or bm.start() > rm.start()):
        benefits = text[bm.start():].strip()
        text = text[: bm.start()]
    if rm:
        return text[: rm.start()].strip() or None, text[rm.start():].strip() or None, benefits
    return text.strip() or None, None, benefits


def _salary(ld: dict[str, Any]) -> tuple[str | None, float | None, float | None, str | None]:
    bs = ld.get("baseSalary")
    if not isinstance(bs, dict):
        return None, None, None, None
    cur = bs.get("currency")
    val = bs.get("value") if isinstance(bs.get("value"), dict) else {}
    lo, hi, single = val.get("minValue"), val.get("maxValue"), val.get("value")
    if isinstance(single, str) and not single.replace(".", "").isdigit():
        return single, None, None, None
    lo = lo if lo is not None else single
    hi = hi if hi is not None else single
    try:
        lo_f = float(lo) if lo not in (None, "") else None
        hi_f = float(hi) if hi not in (None, "") else None
    except (TypeError, ValueError):
        return str(single or ""), None, None, None
    if lo_f is None and hi_f is None:
        return "Thương lượng", None, None, None
    if lo_f == hi_f or None in (lo_f, hi_f):
        text = f"{(lo_f or hi_f):,.0f} {cur or ''}".strip()
    else:
        text = f"{lo_f:,.0f} - {hi_f:,.0f} {cur or ''}".strip()
    return text, lo_f, hi_f, cur


def normalize(site: Site, job_id: str, url: str, ld: dict[str, Any]) -> JobPosting:
    full = html_to_text(ld.get("description"))
    description, requirements, benefits_text = split_sections(full)
    benefits = benefits_text or ", ".join(_split_csv(ld.get("jobBenefits"))) or None
    locations: list[str] = []
    for place in _as_list(ld.get("jobLocation")):
        addr = place.get("address") if isinstance(place, dict) else None
        if isinstance(addr, dict):
            loc = addr.get("addressRegion") or addr.get("addressLocality")
            if loc:
                locations.append(str(loc).strip())
    exp = ld.get("experienceRequirements")
    months = exp.get("monthsOfExperience") if isinstance(exp, dict) else None
    exp_text = exp.get("description") if isinstance(exp, dict) else None
    if isinstance(exp, str):
        exp_text = exp
    org = ld.get("hiringOrganization")
    sal_text, lo, hi, cur = _salary(ld)
    cat = ld.get("occupationalCategory")
    posting = JobPosting(
        source=site.name,
        source_id=job_id,
        url=str(ld.get("url") or url),
        title=str(ld.get("title") or "").strip(),
        company=org.get("name") if isinstance(org, dict) else None,
        locations=list(dict.fromkeys(locations)),
        salary_text=sal_text,
        salary_min=lo,
        salary_max=hi,
        salary_currency=cur,
        experience_text=exp_text,
        years_of_experience=round(months / 12, 1) if isinstance(months, (int, float)) else None,
        employment_type=", ".join(_as_list(ld.get("employmentType"))) or None,
        job_function=cat.get("name") if isinstance(cat, dict) else None,
        industries=_split_csv(ld.get("industry")),
        skills=_split_csv(ld.get("skills")),
        description=scrub_pii(description),
        requirements=scrub_pii(requirements),
        benefits=scrub_pii(benefits),
        posted_at=ld.get("datePosted"),
        expires_at=ld.get("validThrough"),
        completeness="full" if full else "summary",
    )
    posting.language = detect_language(posting.title, description, requirements)
    return posting


def crawl(
    client: PoliteClient,
    store: Any,
    site_name: str,
    categories: list[str] | None = None,
    max_jobs: int | None = None,
    max_pages: int | None = None,
    title_filter: Callable[[str], bool] | None = None,
) -> dict[str, int]:
    site = SITES[site_name]
    stats = {"seen": 0, "written": 0, "skipped": 0, "filtered": 0, "failed": 0}
    for category in categories or list(site.categories):
        for job_id, url in iter_listing(client, site, category, max_pages):
            if max_jobs is not None and stats["written"] >= max_jobs:
                return stats
            stats["seen"] += 1
            if store.has(f"{site.name}:{job_id}", need_full=True):
                stats["skipped"] += 1
                continue
            slug = url.rstrip("/").rsplit("/", 2)[-2 if site.name == "careerlink" else -1]
            if title_filter is not None and not title_filter(slug.split(".")[0]):
                stats["filtered"] += 1
                continue
            try:
                resp = client.get(url)
            except (BlockedError, RobotsDisallowed) as e:
                stats["failed"] += 1
                log.warning("%s %s bị chặn/không được phép: %s", site.name, job_id, e)
                continue
            ld = extract_jobposting(resp.text) if resp.status_code == 200 else None
            if ld is None:
                stats["failed"] += 1
                log.warning("%s %s: không có JobPosting (HTTP %d)", site.name, job_id,
                            resp.status_code)
                continue
            store.write(normalize(site, job_id, str(resp.url), ld))
            stats["written"] += 1
            log.info("[%d] %s %s — %s", stats["written"], site.name, job_id, ld.get("title"))
    return stats
