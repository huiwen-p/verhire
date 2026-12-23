"""Nguồn VietnamWorks.

- Danh sách: API tìm kiếm công khai mà chính trang web dùng
  (POST https://ms.vietnamworks.com/job-search/v1.0/search). Mô tả trong kết quả bị cắt ngắn.
- Chi tiết: trang công khai https://www.vietnamworks.com/<slug>-<id>-jv; nội dung đầy đủ được
  nhúng trong luồng React Server Components (`self.__next_f.push(...)`).
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Iterator
from typing import Any

from jd_crawler.models import JobPosting
from jd_crawler.net import BlockedError, PoliteClient, RobotsDisallowed
from jd_crawler.text import detect_language, html_to_text, scrub_pii

log = logging.getLogger(__name__)

SEARCH_URL = "https://ms.vietnamworks.com/job-search/v1.0/search"
DETAIL_URL = "https://www.vietnamworks.com/x-{job_id}-jv"
IT_JOB_FUNCTION_ID = 5  # "Information Technology/Telecommunications"
MAX_HITS_PER_PAGE = 50


def build_search_body(
    page: int, query: str = "", job_function_ids: list[int] | None = None, hits: int = 50
) -> dict[str, Any]:
    filters: list[dict[str, str]] = []
    if job_function_ids:
        value = [{"parentId": jid, "childrenIds": [-1]} for jid in job_function_ids]
        filters.append({"field": "jobFunction", "value": json.dumps(value)})
    return {
        "userId": 0,
        "query": query,
        "filter": filters,
        "ranges": [],
        "order": [],
        "hitsPerPage": min(hits, MAX_HITS_PER_PAGE),
        "page": page,
    }


def iter_search_hits(
    client: PoliteClient,
    query: str = "",
    job_function_ids: list[int] | None = None,
    max_pages: int | None = None,
) -> Iterator[dict[str, Any]]:
    page = 0
    while True:
        body = build_search_body(page, query, job_function_ids)
        resp = client.post(SEARCH_URL, json=body)
        resp.raise_for_status()
        payload = resp.json()
        hits = payload.get("data") or []
        meta = payload.get("meta") or {}
        log.info(
            "VNW trang %d/%s: %d tin (tổng %s)",
            page + 1, meta.get("nbPages"), len(hits), meta.get("nbHits"),
        )
        yield from hits
        page += 1
        if not hits or page >= int(meta.get("nbPages") or 0):
            break
        if max_pages is not None and page >= max_pages:
            break


# ---------------------------------------------------------------------------
# React Server Components payload
# ---------------------------------------------------------------------------
_PUSH_PREFIX = "self.__next_f.push([1,"
_DECODER = json.JSONDecoder()


def extract_rsc_stream(html: str) -> str:
    parts: list[str] = []
    pos = html.find(_PUSH_PREFIX)
    while pos != -1:
        start = pos + len(_PUSH_PREFIX)
        try:
            value, end = _DECODER.raw_decode(html, start)
            if isinstance(value, str):
                parts.append(value)
            pos = html.find(_PUSH_PREFIX, end)
        except json.JSONDecodeError:
            pos = html.find(_PUSH_PREFIX, start)
    return "".join(parts)


_ROW_RE = re.compile(rb"([0-9a-f]+):")
_TEXT_RE = re.compile(rb"T([0-9a-f]+),")


def parse_rsc_rows(stream: str) -> tuple[dict[str, str], list[Any]]:
    """Tách luồng RSC thành (text chunks, các dòng JSON).

    Dòng thường: `<id>:<json>\\n`. Dòng văn bản: `<id>:T<hexlen>,<nội dung>` với độ dài tính
    theo byte UTF-8 và KHÔNG có ký tự xuống dòng kết thúc, nên phải đọc tuần tự.
    """
    data = stream.encode("utf-8")
    chunks: dict[str, str] = {}
    rows: list[Any] = []
    pos, n = 0, len(data)
    while pos < n:
        m = _ROW_RE.match(data, pos)
        if not m:  # dòng lạ -> bỏ qua đến hết dòng
            nl = data.find(b"\n", pos)
            pos = n if nl == -1 else nl + 1
            continue
        row_id, pos = m.group(1).decode(), m.end()
        t = _TEXT_RE.match(data, pos)
        if t:
            start = t.end()
            end = start + int(t.group(1), 16)
            chunks[row_id] = data[start:end].decode("utf-8", "replace")
            pos = end
            continue
        nl = data.find(b"\n", pos)
        end = n if nl == -1 else nl
        try:
            rows.append(json.loads(data[pos:end]))
        except json.JSONDecodeError:
            pass
        pos = end + 1
    return chunks, rows


def _find_job_dict(node: Any, job_id: str) -> dict[str, Any] | None:
    stack = [node]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            if "jobDescription" in cur and str(cur.get("jobId", "")) == job_id:
                return cur
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
    return None


def parse_detail_html(html: str, job_id: str) -> dict[str, Any] | None:
    stream = extract_rsc_stream(html)
    if not stream:
        return None
    chunks, rows = parse_rsc_rows(stream)
    for row in rows:
        job = _find_job_dict(row, job_id)
        if job is None:
            continue

        def resolve(v: Any) -> Any:
            if isinstance(v, str) and re.fullmatch(r"\$[0-9a-f]+", v):
                return chunks.get(v[1:], v)
            return v

        return {k: resolve(v) for k, v in job.items()}
    return None


# ---------------------------------------------------------------------------
# Chuẩn hóa
# ---------------------------------------------------------------------------
def _names(items: Any, *keys: str) -> list[str]:
    out: list[str] = []
    for it in items or []:
        if isinstance(it, dict):
            for k in keys:
                if it.get(k):
                    out.append(str(it[k]).strip())
                    break
    return list(dict.fromkeys(out))


def _salary_text(job: dict[str, Any]) -> str | None:
    if job.get("prettySalary"):
        return str(job["prettySalary"])
    lo, hi, cur = job.get("salaryMin") or 0, job.get("salaryMax") or 0, job.get("salaryCurrency")
    if not job.get("isSalaryVisible") or (not lo and not hi):
        return "Thương lượng"
    return f"{lo:,} - {hi:,} {cur or ''}".strip()


def normalize(hit: dict[str, Any], detail: dict[str, Any] | None, url: str) -> JobPosting:
    job = {**hit, **{k: v for k, v in (detail or {}).items() if v not in (None, "", [])}}
    jf = job.get("jobFunction") or {}
    jf_text = None
    if isinstance(jf, dict):
        children = _names(jf.get("children"), "name", "childName")
        jf_text = " / ".join([jf.get("parentName") or "", ", ".join(children)]).strip(" /")
    benefits = [
        f"{b.get('benefitNameVI') or b.get('benefitName')}: {html_to_text(b.get('benefitValue'))}"
        for b in job.get("benefits") or []
        if isinstance(b, dict)
    ]
    description = scrub_pii(html_to_text(job.get("jobDescription")))
    requirements = scrub_pii(html_to_text(job.get("jobRequirement")))
    visible = bool(job.get("isSalaryVisible"))
    posting = JobPosting(
        source="vietnamworks",
        source_id=str(job["jobId"]),
        url=url,
        title=str(job.get("jobTitle") or "").strip(),
        company=job.get("companyName"),
        locations=_names(job.get("workingLocations"), "cityNameVI", "cityName"),
        salary_text=_salary_text(job),
        salary_min=(job.get("salaryMin") or None) if visible else None,
        salary_max=(job.get("salaryMax") or None) if visible else None,
        salary_currency=job.get("salaryCurrency") if visible else None,
        job_level=job.get("jobLevelVI") or job.get("jobLevel"),
        years_of_experience=job.get("yearsOfExperience"),
        job_function=jf_text or None,
        industries=_names(job.get("industriesV3"), "industryV3NameVI", "industryV3Name"),
        skills=_names(job.get("skills"), "skillName"),
        description=description,
        requirements=requirements,
        benefits=scrub_pii("\n".join(benefits)) or None,
        posted_at=job.get("approvedOn") or job.get("createdOn") or None,
        expires_at=job.get("expiredOn") or None,
        completeness="full" if detail else "summary",
    )
    posting.language = detect_language(posting.title, description, requirements)
    return posting


def crawl(
    client: PoliteClient,
    store: Any,
    query: str = "",
    job_function_ids: list[int] | None = None,
    max_jobs: int | None = None,
    max_pages: int | None = None,
    fetch_detail: bool = True,
    title_filter: Callable[[str], bool] | None = None,
) -> dict[str, int]:
    stats = {"seen": 0, "written": 0, "skipped": 0, "filtered": 0, "detail_failed": 0}
    for hit in iter_search_hits(client, query, job_function_ids, max_pages):
        if max_jobs is not None and stats["written"] >= max_jobs:
            break
        stats["seen"] += 1
        job_id = str(hit.get("jobId"))
        if store.has(f"vietnamworks:{job_id}", need_full=fetch_detail):
            stats["skipped"] += 1
            continue
        if title_filter is not None and not title_filter(str(hit.get("jobTitle") or "")):
            stats["filtered"] += 1
            continue
        url = DETAIL_URL.format(job_id=job_id)
        detail = None
        if fetch_detail:
            try:
                resp = client.get(url)
                url = str(resp.url)
                if resp.status_code == 200:
                    detail = parse_detail_html(resp.text, job_id)
                if detail is None:
                    stats["detail_failed"] += 1
                    log.warning("Không đọc được chi tiết VNW %s (HTTP %d)", job_id,
                                resp.status_code)
            except (BlockedError, RobotsDisallowed) as e:
                stats["detail_failed"] += 1
                log.warning("Bỏ qua chi tiết VNW %s: %s", job_id, e)
        store.write(normalize(hit, detail, url))
        stats["written"] += 1
        log.info("[%d] VNW %s — %s", stats["written"], job_id, hit.get("jobTitle"))
    return stats
