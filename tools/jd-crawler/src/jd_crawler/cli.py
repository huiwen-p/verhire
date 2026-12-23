"""CLI: python -m jd_crawler <vietnamworks|topcv|export|stats> [...]"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from collections import Counter
from pathlib import Path

from jd_crawler.net import DEFAULT_UA, PoliteClient
from jd_crawler.sources import jsonld_sites, topcv, vietnamworks
from jd_crawler.store import JsonlStore, iter_jsonl

DATA_DIR = Path("data")


def _client(args: argparse.Namespace) -> PoliteClient:
    if args.delay < 1.0:
        sys.exit("--delay tối thiểu 1 giây để không gây tải cho máy chủ nguồn.")
    return PoliteClient(delay=args.delay, jitter=args.jitter, user_agent=args.user_agent)


def _title_filter(args: argparse.Namespace):  # type: ignore[no-untyped-def]
    if not getattr(args, "it_titles_only", False):
        return None
    from jd_crawler.clean import title_looks_it

    return title_looks_it


def cmd_vietnamworks(args: argparse.Namespace) -> int:
    client, store = _client(args), JsonlStore(Path(args.out))
    total: dict[str, dict[str, int]] = {}
    try:
        for query in args.query or [""]:
            total[query or "<all>"] = vietnamworks.crawl(
                client, store,
                query=query,
                job_function_ids=None if args.all_functions else args.job_function,
                max_jobs=args.max_jobs, max_pages=args.max_pages,
                fetch_detail=not args.no_detail,
                title_filter=_title_filter(args),
            )
    finally:
        client.close()
        store.close()
    logging.info("Hoàn tất VietnamWorks: %s -> %s", total, args.out)
    return 0


def cmd_topcv(args: argparse.Namespace) -> int:
    client, store = _client(args), JsonlStore(Path(args.out))
    try:
        stats = {}
        for cat in args.category:
            s = topcv.crawl(
                client, store, category=cat, start_page=args.start_page,
                max_jobs=args.max_jobs, max_pages=args.max_pages,
                fetch_detail=not args.no_detail,
            )
            stats[cat] = s
    finally:
        client.close()
        store.close()
    logging.info("Hoàn tất TopCV: %s -> %s", stats, args.out)
    return 0


def cmd_jsonld_site(args: argparse.Namespace) -> int:
    out = Path(args.out or DATA_DIR / "raw" / f"{args.cmd}.jsonl")
    client, store = _client(args), JsonlStore(out)
    try:
        stats = jsonld_sites.crawl(
            client, store, args.cmd, categories=args.category,
            max_jobs=args.max_jobs, max_pages=args.max_pages,
            title_filter=_title_filter(args),
        )
    finally:
        client.close()
        store.close()
    logging.info("Hoàn tất %s: %s", args.cmd, stats)
    return 0


def cmd_topcv_import(args: argparse.Namespace) -> int:
    store = JsonlStore(Path(args.out))
    try:
        stats = topcv.import_saved_pages([Path(p) for p in args.paths], store)
    finally:
        store.close()
    logging.info("Hoàn tất import TopCV: %s -> %s", stats, args.out)
    return 0


def _rank(rec: dict) -> tuple[bool, str]:
    return (rec.get("completeness") == "full", rec.get("crawled_at") or "")


def _merged(paths: list[Path]) -> dict[str, dict]:
    """Gộp nhiều file, mỗi tin giữ bản ghi tốt nhất (ưu tiên 'full', rồi bản mới nhất)."""
    best: dict[str, dict] = {}
    for p in paths:
        for rec in iter_jsonl(p):
            key = f"{rec['source']}:{rec['source_id']}"
            cur = best.get(key)
            if cur is None or _rank(rec) >= _rank(cur):
                best[key] = rec
    return best


def cmd_export(args: argparse.Namespace) -> int:
    records = list(_merged([Path(p) for p in args.inputs]).values())
    before = len(records)
    if args.only_full:
        records = [r for r in records if r.get("completeness") == "full"]
    if args.min_chars:
        records = [
            r for r in records
            if len((r.get("description") or "") + (r.get("requirements") or "")) >= args.min_chars
        ]
    # Loại tin trùng nội dung đăng lại trên nhiều nguồn/nhiều lần
    seen_hash: set[str] = set()
    uniq = []
    for r in records:
        h = r.get("content_hash")
        if r.get("completeness") == "full" and h:
            if h in seen_hash:
                continue
            seen_hash.add(h)
        uniq.append(r)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix.lower() == ".csv":
        fields = list(uniq[0].keys()) if uniq else []
        with out.open("w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            for r in uniq:
                w.writerow({k: "; ".join(v) if isinstance(v, list) else v for k, v in r.items()})
    else:
        with out.open("w", encoding="utf-8") as fh:
            for r in uniq:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    logging.info("Xuất %d/%d bản ghi -> %s", len(uniq), before, out)
    return 0


def cmd_clean(args: argparse.Namespace) -> int:
    from jd_crawler.clean import load_decisions, run_clean, write_outputs

    records = list(_merged([Path(p) for p in args.inputs]).values())
    if args.decisions and args.legacy_decisions:
        raise SystemExit("Chỉ dùng một trong --decisions / --legacy-decisions")
    decisions = None
    if args.decisions:
        decisions = load_decisions(Path(args.decisions))
    elif args.legacy_decisions:
        decisions = load_decisions(Path(args.legacy_decisions), legacy=True)
    kept, review, removed, report = run_clean(
        records, min_chars=args.min_chars, keep_borderline=args.keep_borderline,
        decisions=decisions,
    )
    write_outputs(Path(args.out_dir), kept, review, removed, report)
    from jd_crawler.report import write_review_html

    write_review_html(Path(args.out_dir) / "review.html", kept + review, removed, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    recs = list(_merged([Path(p) for p in args.inputs]).values())
    print(f"Tổng số tin (đã gộp trùng): {len(recs)}")
    for field in ("source", "completeness", "language"):
        print(f"\n[{field}]")
        for k, v in Counter(r.get(field) for r in recs).most_common():
            print(f"  {k}: {v}")
    print("\n[top 25 skills]")
    for k, v in Counter(s for r in recs for s in r.get("skills") or []).most_common(25):
        print(f"  {k}: {v}")
    lens = sorted(len((r.get("description") or "") + (r.get("requirements") or "")) for r in recs)
    if lens:
        print(f"\nĐộ dài mô tả+yêu cầu (ký tự): median={lens[len(lens) // 2]}, max={lens[-1]}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="jd-crawler",
        description="Thu thập JD công khai (TopCV, VietnamWorks) cho nghiên cứu phi thương mại.",
    )
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def net_opts(p: argparse.ArgumentParser) -> None:
        p.add_argument("--delay", type=float, default=3.0, help="giây giữa 2 request (>=1)")
        p.add_argument("--jitter", type=float, default=1.5, help="ngẫu nhiên thêm 0..N giây")
        p.add_argument("--user-agent", default=DEFAULT_UA)
        p.add_argument("--max-jobs", type=int, default=None, help="số tin tối đa ghi ra")
        p.add_argument("--max-pages", type=int, default=None)
        p.add_argument("--no-detail", action="store_true", help="chỉ lấy dữ liệu trang danh sách")
        p.add_argument("--it-titles-only", action="store_true",
                       help="chỉ tải chi tiết tin có tiêu đề mang tính IT (nên dùng khi cào "
                            "theo từ khóa để tránh request thừa)")

    p = sub.add_parser("vietnamworks", aliases=["vnw"], help="Thu thập từ VietnamWorks")
    p.add_argument("--query", nargs="+", default=None,
                   help="một hoặc nhiều từ khóa, vd --query network 'an toàn thông tin'")
    p.add_argument("--job-function", type=int, nargs="+",
                   default=[vietnamworks.IT_JOB_FUNCTION_ID],
                   help="ID nhóm ngành (mặc định 5 = IT/Viễn thông)")
    p.add_argument("--all-functions", action="store_true", help="không lọc theo nhóm ngành")
    p.add_argument("--out", default=str(DATA_DIR / "raw" / "vietnamworks.jsonl"))
    net_opts(p)
    p.set_defaults(func=cmd_vietnamworks)

    p = sub.add_parser("topcv", help="Thu thập từ TopCV")
    p.add_argument("--category", nargs="+", default=[topcv.DEFAULT_CATEGORY],
                   help="slug trang danh mục, vd tim-viec-lam-cong-nghe-thong-tin-cr257")
    p.add_argument("--start-page", type=int, default=1)
    p.add_argument("--out", default=str(DATA_DIR / "raw" / "topcv.jsonl"))
    net_opts(p)
    p.set_defaults(func=cmd_topcv)

    for name, site in jsonld_sites.SITES.items():
        p = sub.add_parser(name, help=f"Thu thập từ {name} (JSON-LD JobPosting)")
        p.add_argument("--category", nargs="+", default=None,
                       help=f"mặc định: {' '.join(site.categories)}")
        p.add_argument("--out", default=None)
        net_opts(p)
        p.set_defaults(func=cmd_jsonld_site)

    p = sub.add_parser("topcv-import", help="Đọc trang TopCV đã lưu thủ công từ trình duyệt")
    p.add_argument("paths", nargs="+", help="file .html hoặc thư mục chứa các file .html")
    p.add_argument("--out", default=str(DATA_DIR / "raw" / "topcv.jsonl"))
    p.set_defaults(func=cmd_topcv_import)

    p = sub.add_parser("export", help="Gộp, khử trùng, lọc và xuất JSONL/CSV")
    p.add_argument("inputs", nargs="+")
    p.add_argument("--out", default=str(DATA_DIR / "processed" / "jd_corpus.jsonl"))
    p.add_argument("--only-full", action="store_true", help="chỉ giữ tin có nội dung đầy đủ")
    p.add_argument("--min-chars", type=int, default=0)
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("clean", help="Lọc tin ngoài ngành IT, gom tin trùng/gần trùng")
    p.add_argument("inputs", nargs="+")
    p.add_argument("--out-dir", default=str(DATA_DIR / "processed"))
    p.add_argument("--min-chars", type=int, default=300)
    p.add_argument("--keep-borderline", action="store_true",
                   help="giữ cả tin 'borderline' trong jd_clean.jsonl")
    p.add_argument("--decisions", default=None,
                   help="CSV quyết định của người duyệt: cột decision (keep/drop), "
                        "reason, decided_by "
                        "(bắt buộc), vd bản sao của jd_review_borderline.csv đã điền")
    p.add_argument("--legacy-decisions", default=None,
                   help="CSV quyết định cũ KHÔNG có lý do: giữ nguyên quyết định nhưng ghi "
                        "provenance=unavailable cho từng tin")
    p.set_defaults(func=cmd_clean)

    p = sub.add_parser("stats", help="Thống kê nhanh bộ dữ liệu")
    p.add_argument("inputs", nargs="+")
    p.set_defaults(func=cmd_stats)
    return ap


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    return int(args.func(args))
