"""Làm sạch kho JD trước khi đưa vào thực nghiệm ML.

Quy trình (lệnh `clean`):
1. Chuẩn hóa: NFC, làm gọn tiêu đề (bỏ mã tin, tag địa điểm), lọc tin quá ngắn.
2. Lọc ngoài ngành: chấm điểm luật/từ khóa ở tiêu đề, kỹ năng và nội dung ->
   `it` (giữ) / `borderline` (cần người duyệt) / `non_it` (loại).
3. Gom tin trùng/gần trùng: Jaccard trên shingle 5 từ (so sánh toàn bộ các cặp, chính xác,
   đủ nhanh với vài nghìn tin) + union-find; mỗi cụm giữ một bản đại diện.
Mọi quyết định đều có lý do đi kèm để kiểm tra lại/viết vào báo cáo.
"""

from __future__ import annotations

import csv
import json
import re
import unicodedata
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Từ điển miền IT
# ---------------------------------------------------------------------------
# Thuật ngữ mạnh trong TIÊU ĐỀ (vai trò IT rõ ràng)
IT_TITLE_TERMS = [
    r"developer", r"\bdev\b", r"lập trình", r"programmer", r"software", r"phần mềm",
    r"full[\s-]?stack", r"front[\s-]?end", r"back[\s-]?end", r"mobile app", r"\bios\b",
    r"android", r"flutter", r"react", r"\.net\b", r"java\b", r"python", r"golang", r"\bphp\b",
    r"node\.?js", r"devops", r"devsecops", r"\bsre\b", r"site reliability", r"cloud",
    r"data engineer", r"data scien", r"data analy", r"phân tích dữ liệu", r"kỹ sư dữ liệu",
    r"dữ liệu", r"\bdata\b", r"\bbi\b", r"big data", r"machine learning", r"\bml\b", r"\bai\b",
    r"trí tuệ nhân tạo", r"\bllm\b", r"computer vision", r"\bnlp\b", r"tester", r"testing",
    r"kiểm thử", r"\bqa\b", r"\bqc\b", r"automation test", r"\bit\b", r"cntt",
    r"công nghệ thông tin", r"helpdesk", r"help desk", r"it support", r"system admin",
    r"sysadmin", r"quản trị hệ thống", r"quản trị mạng", r"network", r"\bmạng\b", r"\bdba\b",
    r"database", r"cơ sở dữ liệu", r"security", r"bảo mật", r"an toàn thông tin",
    r"an ninh mạng", r"cyber", r"\bsoc\b", r"pentest", r"\berp\b", r"\bsap\b", r"abap",
    r"odoo", r"embedded", r"nhúng", r"firmware", r"solution architect", r"kiến trúc sư giải pháp",
    r"technical lead", r"tech lead", r"\bcto\b", r"scrum master", r"product owner",
    r"business analyst", r"system analyst", r"ui/ux", r"\bux\b", r"\bui\b",
    r"game", r"blockchain", r"web", r"\bapi\b", r"\brpa\b", r"digital transformation",
    r"chuyển đổi số", r"hệ thống thông tin", r"information system", r"\bmes\b", r"\bhis\b",
    r"infrastructure", r"hạ tầng", r"\bcrm\b", r"salesforce", r"power bi", r"tableau",
    r"engineer.*(?:platform|backend|frontend|software|data|cloud|network|system)",
    r"presale", r"pre-sale", r"telecom", r"viễn thông", r"\bnoc\b", r"transmission",
    r"(?-i:\bBA\b)", r"phân tích nghiệp vụ", r"an ninh thông tin", r"\bitsm\b", r"\btest",
    r"agentic", r"(?:test|qa|software|rpa|it|cloud|devops) automation|automation (?:test|qa)",
    r"system operator", r"system engineer",
    r"vận hành hệ thống", r"kỹ thuật hệ thống", r"administrator", r"ruby", r"rails",
    r"phát triển ứng dụng", r"sản phẩm số", r"digital product", r"\bdx\b", r"\bhris\b",
    r"computer", r"máy tính", r"technical support", r"hỗ trợ kỹ thuật",
    r"technical project", r"phân tích yêu cầu", r"it audit",
    # Phần cứng máy tính / vi mạch / nhúng (danh mục "CNTT - Phần cứng")
    r"hardware", r"phần cứng", r"asic", r"fpga", r"\bpcb\b", r"vi mạch", r"bán dẫn",
    r"semiconductor", r"\bchip\b", r"verification engineer", r"\bsi/pi\b", r"\bhpc\b",
    # Vai trò CNTT khác
    r"agile", r"\bbrse\b", r"comtor", r"\bbpr\b", r"triển khai phần mềm", r"kỹ sư triển khai",
    r"documentation engineer", r"technical writer", r"\bict\b", r"công nghệ", r"technology",
    r"tech\b", r"digital", r"\bsố\b", r"điện toán", r"robotics",
]
# Thuật ngữ công nghệ trong NỘI DUNG / KỸ NĂNG (bằng chứng phụ)
TECH_TERMS = [
    r"python", r"\bjava\b", r"javascript", r"typescript", r"\bsql\b", r"mysql", r"postgres",
    r"oracle", r"mongodb", r"redis", r"react", r"angular", r"vue", r"node\.?js", r"spring",
    r"\.net\b", r"c#", r"c\+\+", r"golang", r"\bphp\b", r"laravel", r"django", r"fastapi",
    r"docker", r"kubernetes", r"\bk8s\b", r"\baws\b", r"azure", r"\bgcp\b", r"linux",
    r"\bapi\b", r"rest", r"microservice", r"\bgit\b", r"ci/cd", r"jenkins", r"terraform",
    r"kafka", r"spark", r"hadoop", r"airflow", r"power bi", r"tableau", r"etl", r"tensorflow",
    r"pytorch", r"\bllm\b", r"machine learning", r"deep learning", r"selenium", r"cypress",
    r"jira", r"agile", r"scrum", r"cisco", r"firewall", r"\bvpn\b", r"\blan\b", r"\bwan\b",
    r"tcp/ip", r"windows server", r"active directory", r"vmware", r"siem", r"\bsoc\b",
    r"html", r"css", r"ruby", r"rails", r"\bgo\b", r"rust", r"scala", r"bash", r"powershell",
    r"grafana", r"prometheus", r"elasticsearch", r"nginx", r"\bitil\b", r"\bccna\b",
    r"oop", r"unit test", r"postman", r"figma", r"\bjson\b", r"graphql", r"flutter", r"kotlin", r"swift", r"\bsap\b", r"\berp\b", r"\bunity\b",
    r"lập trình", r"phần mềm", r"cơ sở dữ liệu", r"hệ thống thông tin", r"mạng máy tính",
    r"công nghệ thông tin", r"khoa học máy tính", r"computer science", r"software",
]
# Tín hiệu ngoài ngành trong TIÊU ĐỀ
NON_IT_TITLE_TERMS = [
    r"kế toán", r"accountant", r"kiểm toán(?! (?:cntt|it|hệ thống))",
    r"xây dựng(?! (?:mô hình|hệ thống|phần mềm|ứng dụng|dữ liệu|nền tảng|giải pháp))", r"\bqs\b", r"dự toán", r"đấu thầu",
    r"giảng viên", r"bóc tách", r"kết cấu", r"công trình", r"chăm sóc khách hàng", r"tổng đài", r"telesale",
    r"customer service", r"bán hàng", r"(?<!pre-)(?<!pre)(?<!post-)\bsales?\b(?! engineer)", r"kinh doanh(?! dữ liệu)",
    r"lắp đặt", r"\bthợ\b", r"cơ khí", r"điện nhẹ", r"\bm&e\b", r"tuyển dụng",
    r"talent acquisition", r"recruit", r"nhân sự", r"\bhr\b", r"hành chính", r"marketing",
    r"bất động sản", r"phiên dịch", r"biên dịch", r"interpreter", r"quy trình sản xuất",
    r"\bgmp\b", r"dược", r"y tá", r"điều dưỡng", r"giáo viên", r"teacher", r"lái xe", r"tài xế",
    r"kho\b", r"logistics", r"thu mua", r"purchasing", r"pháp chế", r"luật", r"thiết kế nội thất",
    r"kiến trúc sư(?! giải pháp)", r"autocad", r"đào tạo và vận hành",
    r"bảo vệ(?! dữ liệu| thông tin| hệ thống)", r"lễ tân", r"supply", r"mạng lưới", r"đại lý",
    r"business development", r"phát triển kinh doanh", r"freight", r"an toàn lao động",
    r"\bhse\b", r"\behs\b", r"security guard", r"an ninh(?! mạng| thông tin| bảo mật)",
    r"mechanical", r"\bf&b\b", r"\bplc\b", r"electrical", r"điện[\s-]+(?:điều khiển|tự động)",
    r"kỹ sư điện\b", r"\bcad\b", r"\bsmt\b", r"\bot\b", r"manufacturing", r"tự động hóa nhà máy",
    r"tư vấn website", r"gắn kết khách hàng",
]

_IT_TITLE_RE = [re.compile(p, re.I) for p in IT_TITLE_TERMS]
_TECH_RE = [re.compile(p, re.I) for p in TECH_TERMS]
_NON_IT_RE = [re.compile(p, re.I) for p in NON_IT_TITLE_TERMS]


def fold(text: str) -> str:
    """Bỏ dấu tiếng Việt (để so khớp với slug URL không dấu)."""
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


_IT_TITLE_FOLDED = [re.compile(fold(p), re.I) for p in IT_TITLE_TERMS]
_NON_IT_FOLDED = [re.compile(fold(p), re.I) for p in NON_IT_TITLE_TERMS]


def title_looks_it(title: str) -> bool:
    """Lọc sơ bộ CHỈ theo tiêu đề (trước khi tải trang chi tiết) cho chế độ cào theo từ khóa:
    cần có từ chỉ vai trò IT và số từ IT nhiều hơn số từ ngoài ngành. Chạy được trên cả
    tiêu đề có dấu lẫn slug URL không dấu."""
    t = fold(title.replace("-", " "))
    it = sum(bool(p.search(t)) for p in _IT_TITLE_FOLDED)
    neg = sum(bool(p.search(t)) for p in _NON_IT_FOLDED)
    return it > 0 and it > neg


_QA_QC_PATTERNS = {r"\bqa\b", r"\bqc\b"}


def _hits(patterns: list[re.Pattern[str]], text: str) -> list[str]:
    return [p.pattern for p in patterns if p.search(text)]


# Thứ tự = độ ưu tiên: vai trò cụ thể trước, nhóm chung (infra/support) sau cùng
_SUBDOMAINS: list[tuple[str, re.Pattern[str]]] = [
    ("security", re.compile(r"security|bảo mật|an toàn thông tin|an ninh (?:mạng|thông tin)|pentest|penetration|\bsoc\b|cyber|siem", re.I)),
    ("devops_cloud", re.compile(r"devops|devsecops|\bsre\b|site reliability|cloud|platform engineer", re.I)),
    ("qa_test", re.compile(r"\btest|kiểm thử|\bqa\b|\bqc\b", re.I)),
    ("software_dev", re.compile(r"developer|\bdev\b|lập trình|programmer|software engineer|kỹ sư phần mềm|full[\s-]?stack|front[\s-]?end|back[\s-]?end|mobile|\bios\b|android|flutter|phát triển ứng dụng|phát triển phần mềm|abap|ruby|game", re.I)),
    # Quản trị CSDL là vận hành hạ tầng, phải xét trước "dữ liệu" của data_ai
    ("system_infra", re.compile(r"\bdba\b|database admin|quản trị cơ sở dữ liệu|quản trị csdl", re.I)),
    ("hardware_embedded", re.compile(r"hardware|phần cứng|asic|fpga|\bpcb\b|vi mạch|bán dẫn|semiconductor|\bchip\b|verification|\bsi/pi\b|\bhpc\b|embedded|nhúng|firmware", re.I)),
    ("data_ai", re.compile(r"\bdata\b|dữ liệu|\bai\b|machine learning|\bml\b|trí tuệ nhân tạo|\bbi\b|analytics|\bllm\b|computer vision|\bnlp\b", re.I)),
    ("ba_pm_product", re.compile(r"business analyst|(?-i:\bBA\b)|phân tích nghiệp vụ|phân tích yêu cầu|product|project|dự án|scrum|\bpmo\b|\bui\b|\bux\b|ui/ux", re.I)),
    ("network", re.compile(r"network|\bmạng\b(?! xã hội)|cisco|juniper|\bccna\b|\bccnp\b|\bnoc\b|\blan\b|\bwan\b|firewall|tường lửa", re.I)),
    ("telecom", re.compile(r"viễn thông|telecom|\bbts\b|transmission|truyền dẫn|\bran\b|teleport", re.I)),
    ("system_infra", re.compile(r"system admin|sysadmin|quản trị hệ thống|vận hành hệ thống|kỹ thuật hệ thống|system engineer|kỹ sư hệ thống|system operat|hạ tầng|infrastructure|server|máy chủ|datacenter|data center|trung tâm dữ liệu|\bdba\b|database admin|quản trị cơ sở dữ liệu|administrator|linux|windows|vmware|ảo hóa|virtualiz|it operation|vận hành cntt|vận hành công nghệ|hệ thống", re.I)),
    ("it_support", re.compile(r"helpdesk|help desk|it support|hỗ trợ|support|technician|kỹ thuật viên|\bit\b|cntt|công nghệ thông tin|erp|\bsap\b|application support", re.I)),
    ("software_dev", re.compile(r"software|phần mềm|\.net|java|python|golang|\bphp\b|react|node", re.I)),
]


def subdomain(title: str) -> str:
    for name, pat in _SUBDOMAINS:
        if pat.search(title):
            return name
    return "other_it"


@dataclass
class ItVerdict:
    label: str  # it | borderline | non_it
    score: float
    reason: str


def classify_it(rec: dict[str, Any]) -> ItVerdict:
    title = rec.get("title") or ""
    body = " ".join(
        [rec.get("description") or "", rec.get("requirements") or "", " ".join(rec.get("skills") or [])]
    )
    title_it = _hits(_IT_TITLE_RE, title)
    title_neg = _hits(_NON_IT_RE, title)
    tech = _hits(_TECH_RE, body)
    # Nhóm ngành do nền tảng gán (chỉ VietnamWorks có, tương đối đáng tin)
    jf = (rec.get("job_function") or "").lower()
    func_it = "information technology" in jf

    score = 3.0 * min(len(title_it), 2) + 0.5 * min(len(tech), 12) - 4.0 * min(len(title_neg), 2)
    if func_it:
        score += 1.0
    reason = (
        f"title_it={title_it[:3]} title_neg={title_neg[:3]} tech={len(tech)} func_it={func_it}"
    )
    # "QA/QC" là chức danh phổ biến của ngành sản xuất; chỉ coi là IT khi nội dung có công nghệ
    qa_qc_only = bool(title_it) and set(title_it) <= _QA_QC_PATTERNS
    if title_neg and not title_it:
        label = "non_it" if len(tech) < 6 else "borderline"
    elif qa_qc_only and len(tech) < 2:
        label = "borderline"
    elif title_it and not title_neg and (len(tech) >= 2 or func_it):
        label = "it"
    elif not title_neg and len(tech) >= 7:
        label = "it"  # tiêu đề chung chung nhưng nội dung đậm chất kỹ thuật
    elif score >= 6:
        label = "it"
    elif score < 2 and not (func_it and not title_neg):
        label = "non_it"
    else:
        label = "borderline"
    return ItVerdict(label, round(score, 1), reason)


# ---------------------------------------------------------------------------
# Chuẩn hóa
# ---------------------------------------------------------------------------
_TITLE_CODE_RE = re.compile(
    r"^\s*(?:[A-Z]{2,}\d{2,}\s*[|\-–:]\s*|\d{4,}\s*[|\-–:]\s*|\d{4,}\s+(?=[A-ZĐ]))"
)
_TITLE_TAG_RE = re.compile(r"^\s*[\[(][^\])]{1,40}[\])]\s*")


def clean_title(title: str) -> str:
    t = unicodedata.normalize("NFC", title or "").strip()
    for _ in range(3):
        new = _TITLE_TAG_RE.sub("", _TITLE_CODE_RE.sub("", t)).strip()
        if new == t:
            break
        t = new
    return re.sub(r"\s+", " ", t) or (title or "").strip()


def body_text(rec: dict[str, Any]) -> str:
    return "\n".join(x for x in (rec.get("description"), rec.get("requirements")) if x)


# ---------------------------------------------------------------------------
# Trùng lặp
# ---------------------------------------------------------------------------
_TOKEN_RE = re.compile(r"\w+", re.U)
_PII_TOKEN_RE = re.compile(r"\[(?:EMAIL|PHONE|ZALO)\]")


def tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", _PII_TOKEN_RE.sub(" ", text.lower()))
    return _TOKEN_RE.findall(text)


def shingles(text: str, k: int = 5) -> frozenset[int]:
    toks = tokens(text)
    if len(toks) < k:
        return frozenset({zlib.crc32(" ".join(toks).encode())}) if toks else frozenset()
    return frozenset(zlib.crc32(" ".join(toks[i : i + k]).encode()) for i in range(len(toks) - k + 1))


def jaccard(a: frozenset[int], b: frozenset[int]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    return inter / (len(a) + len(b) - inter)


class _UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def norm_key(text: str | None) -> str:
    """Chuẩn hóa để so khớp CHÍNH XÁC: chữ thường, NFC, bỏ dấu câu/khoảng trắng thừa."""
    return " ".join(tokens(text or ""))


# Cấp bậc suy ra từ tiêu đề. Bỏ trước các cụm vai trò chứa chữ "manager/quản lý" (PM, PO...).
_ROLE_PHRASES_RE = re.compile(
    r"project manager|product manager|program manager|delivery manager|quản lý dự án|"
    r"quản lý sản phẩm|quản lý chất lượng|quản trị", re.I
)
_LEVELS: list[tuple[str, re.Pattern[str]]] = [
    ("intern", re.compile(r"intern|thực tập|trainee|fresher", re.I)),
    ("junior", re.compile(r"junior|\bjr\b", re.I)),
    ("staff", re.compile(r"chuyên viên(?! cao cấp)|nhân viên|\bstaff\b|executive|officer(?! cao)|"
                         r"specialist|\bcv\b|\bcvc\b", re.I)),
    ("senior", re.compile(r"senior|\bsr\b|cao cấp|chuyên gia|expert|\bcvcc\b|principal", re.I)),
    ("lead", re.compile(r"leader|\blead\b|trưởng nhóm|team lead|tech lead", re.I)),
    ("manager", re.compile(r"trưởng phòng|phó phòng|phó trưởng|head of|\bhead\b|director|giám đốc|"
                           r"\bmanager\b|\bcto\b|\bcio\b", re.I)),
]


def seniority(title: str) -> frozenset[str]:
    t = _ROLE_PHRASES_RE.sub(" ", title or "")
    return frozenset(name for name, pat in _LEVELS if pat.search(t))


def different_position(t1: str, t2: str, content_sim: float) -> bool:
    """Hai tiêu đề chỉ ra hai vị trí khác nhau dù nội dung JD gần như giống (công ty tái dùng mẫu)."""
    l1, l2 = seniority(t1), seniority(t2)
    if l1 and l2 and not (l1 & l2):
        return True  # khác cấp bậc: vd Junior Tester vs Trưởng phòng Kiểm thử
    a, b = frozenset(tokens(t1)), frozenset(tokens(t2))
    title_sim = len(a & b) / max(1, len(a | b))
    return title_sim < 0.2 and content_sim < 0.95  # vai trò khác hẳn: RPA Engineer vs DevOps


def find_duplicates(
    recs: list[dict[str, Any]], threshold: float = 0.8
) -> tuple[list[list[int]], dict[tuple[int, int], dict[str, Any]]]:
    """Hai tin là trùng khi thỏa MỘT trong hai điều kiện (bảo thủ, tránh gộp nhầm):

    A. Nội dung (tiêu đề + mô tả + yêu cầu) trùng >= `threshold` (Jaccard shingle 5 từ), TRỪ KHI
       tiêu đề cho thấy hai vị trí khác nhau (khác cấp bậc / vai trò khác hẳn) -> giữ cả hai.
    B. Cùng tên công ty, cùng chính xác tiêu đề vị trí (sau chuẩn hóa chữ thường/dấu câu) và
       đến từ HAI NGUỒN KHÁC NHAU — cùng một tin đăng song song trên nhiều trang.
    Hai tin cùng công ty, cùng nguồn, khác nội dung (vd tuyển nhiều đợt/nhiều team) được giữ.
    """
    sh = [shingles(r["title"] + "\n" + body_text(r)) for r in recs]
    sizes = [len(x) for x in sh]
    uf = _UnionFind(len(recs))
    pairs: dict[tuple[int, int], dict[str, Any]] = {}

    # A. Trùng nội dung >= ngưỡng (so sánh mọi cặp; cắt tỉa theo kích thước vì J <= |A|/|B|)
    order = sorted(range(len(recs)), key=lambda i: sizes[i])
    for oi, i in enumerate(order):
        for j in order[oi + 1 :]:
            if sizes[i] < threshold * sizes[j]:
                break
            sim = jaccard(sh[i], sh[j])
            if sim >= threshold and not different_position(recs[i]["title"], recs[j]["title"], sim):
                uf.union(i, j)
                pairs[(min(i, j), max(i, j))] = {"rule": f"content>={threshold}",
                                                 "jaccard": round(sim, 3)}

    # B. Cùng công ty + cùng chính xác vị trí + khác nguồn
    by_key: dict[tuple[str, str], list[int]] = defaultdict(list)
    for i, r in enumerate(recs):
        company, title = norm_key(r.get("company")), norm_key(r.get("title"))
        if company and title:
            by_key[(company, title)].append(i)
    for idx in by_key.values():
        for a in range(len(idx)):
            for b in range(a + 1, len(idx)):
                i, j = idx[a], idx[b]
                if recs[i]["source"] == recs[j]["source"]:
                    continue
                key = (min(i, j), max(i, j))
                if key not in pairs:
                    pairs[key] = {"rule": "same_company+same_title+cross_source",
                                  "jaccard": round(jaccard(sh[i], sh[j]), 3)}
                uf.union(i, j)

    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(len(recs)):
        groups[uf.find(i)].append(i)
    return [g for g in groups.values() if len(g) > 1], pairs


_SOURCE_PRIORITY = {"vietnamworks": 3, "careerviet": 2, "topcv": 2, "careerlink": 1}


def pick_representative(recs: list[dict[str, Any]], idx: list[int]) -> int:
    def key(i: int) -> tuple[Any, ...]:
        r = recs[i]
        return (
            bool(r.get("requirements")),  # có tách mục yêu cầu riêng
            len(body_text(r)),
            _SOURCE_PRIORITY.get(r["source"], 0),
            r.get("crawled_at") or "",
        )

    return max(idx, key=key)


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Decision:
    """Quyết định keep/drop của người duyệt cho một tin biên.

    ``reason``/``decided_by`` là None khi nguồn quyết định không ghi lại (dữ liệu cũ): khi đó
    ``provenance = "unavailable"`` và tin KHÔNG được dùng ở nơi cần tiêu chí chọn giải thích được.
    """

    decision: str  # keep | drop
    reason: str | None = None
    decided_by: str | None = None

    @property
    def provenance(self) -> str:
        return "documented" if self.reason and self.decided_by else "unavailable"


def run_clean(
    records: list[dict[str, Any]],
    min_chars: int = 300,
    keep_borderline: bool = False,
    decisions: dict[str, Decision] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Trả về (kept, review, removed, report). Mỗi bản ghi có ``selection`` ghi rõ quyết định đến từ
    luật hay từ người duyệt, kèm lý do (hoặc ghi nhận lý do không có)."""
    removed: list[dict[str, Any]] = []
    review: list[dict[str, Any]] = []
    stage: list[dict[str, Any]] = []
    for r in records:
        r = dict(r)
        r["title_raw"] = r.get("title")
        r["title"] = clean_title(r.get("title") or "")
        if r.get("completeness") != "full" or len(body_text(r)) < min_chars:
            r["selection"] = {"method": "rule", "rule": "min_length", "provenance": "documented"}
            removed.append({**r, "removed_reason": f"too_short(<{min_chars} chars)/not_full"})
            continue
        v = classify_it(r)
        r.update(it_label=v.label, it_score=v.score, it_reason=v.reason)
        r["selection"] = {"method": "rule", "rule": "classify_it", "rule_label": v.label,
                          "provenance": "documented"}
        manual = (decisions or {}).get(f"{r['source']}:{r['source_id']}")
        if manual is not None:
            r["it_label"] = "it" if manual.decision == "keep" else "non_it"
            r["selection"] = {"method": "reviewer_decision", "rule_label": v.label,
                              "decision": manual.decision, "reason": manual.reason,
                              "decided_by": manual.decided_by, "provenance": manual.provenance}
            v = ItVerdict(r["it_label"], v.score, v.reason)
        if v.label == "non_it":
            removed.append({**r, "removed_reason": "non_it"})
            continue
        if v.label == "borderline":
            review.append(r)
            if not keep_borderline:
                continue
        r["it_subdomain"] = subdomain(r["title"])
        stage.append(r)

    groups, pairs = find_duplicates(stage)
    drop: set[int] = set()
    for g in groups:
        rep = pick_representative(stage, g)
        others = [i for i in g if i != rep]
        stage[rep]["duplicates"] = [f"{stage[i]['source']}:{stage[i]['source_id']}" for i in others]
        stage[rep]["also_on"] = sorted({stage[i]["source"] for i in g} - {stage[rep]["source"]})
        for i in others:
            info = pairs.get((min(i, rep), max(i, rep)), {"rule": "transitive", "jaccard": None})
            removed.append({
                **stage[i],
                "removed_reason": "duplicate",
                "duplicate_of": f"{stage[rep]['source']}:{stage[rep]['source_id']}",
                "duplicate_rule": info["rule"],
                "duplicate_jaccard": info["jaccard"],
            })
            drop.add(i)
    kept = [r for i, r in enumerate(stage) if i not in drop]

    selections = Counter((r["selection"]["method"], r["selection"]["provenance"]) for r in kept)
    report = {
        "input": len(records),
        "kept": len(kept),
        "review_borderline": len(review),
        "borderline_included": keep_borderline,
        "removed": dict(Counter(r["removed_reason"] for r in removed)),
        "removed_by_selection": dict(Counter(
            f"{r['selection']['method']}/{r['selection']['provenance']}" for r in removed)),
        "kept_by_selection": {f"{m}/{p}": c for (m, p), c in sorted(selections.items())},
        "duplicate_clusters": len(groups),
        "duplicate_by_rule": dict(Counter(
            r.get("duplicate_rule") for r in removed if r["removed_reason"] == "duplicate"
        )),
        "cross_source_clusters": sum(
            1 for g in groups if len({stage[i]["source"] for i in g}) > 1
        ),
        "kept_by_source": dict(Counter(r["source"] for r in kept)),
        "kept_by_language": dict(Counter(r.get("language") for r in kept)),
        "kept_by_subdomain": dict(Counter(r.get("it_subdomain") for r in kept).most_common()),
    }
    return kept, review, removed, report


_YES = ("keep", "k", "1")
_NO = ("drop", "d", "x", "0")


def load_decisions(path: Path, *, legacy: bool = False) -> dict[str, Decision]:
    """Đọc quyết định keep/drop của người duyệt.

    Mặc định bắt buộc cột ``reason`` và ``decided_by`` cho mọi dòng có quyết định — không có thì báo
    lỗi. ``legacy=True`` chỉ dùng cho tệp cũ không ghi lý do: quyết định được giữ nguyên nhưng
    ``provenance = "unavailable"`` (không suy diễn lý do).
    """
    out: dict[str, Decision] = {}
    with path.open(encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        cols = set(reader.fieldnames or [])
        if not legacy and not {"reason", "decided_by"} <= cols:
            raise ValueError(f"{path}: thiếu cột reason/decided_by. Tệp cũ không có lý do phải nạp "
                             "bằng --legacy-decisions (provenance sẽ là 'unavailable').")
        for n, row in enumerate(reader, start=2):
            d = (row.get("decision") or "").strip().lower()
            if d not in _YES + _NO:
                continue
            reason = (row.get("reason") or "").strip() or None
            who = (row.get("decided_by") or "").strip() or None
            if not legacy and not (reason and who):
                raise ValueError(f"{path}:{n}: quyết định '{d}' thiếu reason hoặc decided_by")
            out[f"{row['source']}:{row['source_id']}"] = Decision(
                "keep" if d in _YES else "drop", reason, who)
    return out


def write_outputs(
    out_dir: Path,
    kept: list[dict[str, Any]],
    review: list[dict[str, Any]],
    removed: list[dict[str, Any]],
    report: dict[str, Any],
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "jd_clean.jsonl").open("w", encoding="utf-8") as fh:
        for r in kept:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    cols = ["decision", "reason", "decided_by", "source", "source_id", "title", "company", "it_subdomain",
            "it_label", "it_score", "it_reason", "selection_method", "selection_provenance",
            "removed_reason", "duplicate_of", "duplicate_rule", "duplicate_jaccard", "url"]
    for name, rows in (("jd_review_borderline.csv", review), ("jd_removed.csv", removed)):
        with (out_dir / name).open("w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                sel = r.get("selection") or {}
                w.writerow({**r, "decision": "", "reason": sel.get("reason") or "",
                            "decided_by": sel.get("decided_by") or "",
                            "selection_method": sel.get("method"),
                            "selection_provenance": sel.get("provenance")})
    (out_dir / "clean_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
