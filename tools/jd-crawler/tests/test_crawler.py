import json

from jd_crawler.cli import main
from jd_crawler.sources import topcv, vietnamworks
from jd_crawler.text import detect_language, html_to_text, scrub_pii


def _rsc_page(stream: str) -> str:
    return f"<html><script>self.__next_f.push([1,{json.dumps(stream)}])</script></html>"


def test_rsc_text_chunks_without_newline_and_multibyte():
    desc = "<p>Mô tả công việc • Python</p>"
    req = "<p>Yêu cầu: 2 năm</p>"
    n1, n2 = len(desc.encode()), len(req.encode())
    job = {"jobId": 42, "jobTitle": "Dev", "jobDescription": "$4d", "jobRequirement": "$4e"}
    stream = (
        f'1:"$Sreact.fragment"\n4d:T{n1:x},{desc}4e:T{n2:x},{req}'
        f'5:["$","div",null,{json.dumps({"job": job})}]\n'
    )
    detail = vietnamworks.parse_detail_html(_rsc_page(stream), "42")
    assert detail is not None
    assert detail["jobDescription"] == desc
    assert detail["jobRequirement"] == req


def test_vnw_normalize_full():
    hit = {"jobId": 1, "jobTitle": "Backend Engineer", "companyName": "ACME",
           "isSalaryVisible": True, "salaryMin": 1000, "salaryMax": 2000, "salaryCurrency": "USD",
           "skills": [{"skillName": "Go"}, {"skillName": "Go"}],
           "workingLocations": [{"cityNameVI": "Hà Nội"}]}
    detail = {"jobDescription": "<p>Build APIs. Contact hr@acme.com or 0912 345 678</p>",
              "jobRequirement": "<ul><li>Go</li><li>SQL</li></ul>"}
    p = vietnamworks.normalize(hit, detail, "u")
    assert p.completeness == "full"
    assert p.skills == ["Go"]
    assert "[EMAIL]" in p.description and "[PHONE]" in p.description
    assert p.requirements == "- Go\n\n- SQL"
    assert p.salary_min == 1000 and p.locations == ["Hà Nội"]


def test_scrub_pii():
    s = scrub_pii("Gửi CV: a.b@x.vn, ĐT +84 98.765.4321, zalo.me/0987654321. Năm 2024, 5000 USD")
    assert "a.b@x.vn" not in s and "765" not in s and "zalo.me" not in s
    assert "2024" in s and "5000" in s


def test_html_to_text_and_language():
    assert html_to_text("<p>A</p><p>B</p>") == "A\n\nB"
    assert detect_language("Phát triển phần mềm với đội ngũ kỹ sư giàu kinh nghiệm") == "vi"
    assert detect_language("Build and maintain scalable backend services for payments") == "en"


LISTING = """
<div class="job-item-search-result" data-job-id="777">
  <h3 class="title"><a href="https://www.topcv.vn/viec-lam/dev/777.html?ta_source=x">
    <span title="Lập trình viên Python">Lập trình viên Python</span></a></h3>
  <a class="company"><span class="company-name" title="Công ty A">Công ty A</span></a>
  <label class="salary"><span> 15 - 25 triệu </span></label>
  <span class="city-text"> Hà Nội </span><label class="exp"><span> 2 năm </span></label>
</div>"""

DETAIL = """<html><head><link rel="canonical" href="https://www.topcv.vn/viec-lam/dev/777.html">
</head><body><h1>Lập trình viên Python</h1>
<div class="job-description__item"><h3>Mô tả công việc</h3>
  <div class="job-description__item--content"><ul><li>Phát triển API</li></ul></div></div>
<div class="job-description__item"><h3>Yêu cầu ứng viên</h3>
  <div class="job-description__item--content"><p>Python, liên hệ 0901234567</p></div></div>
<div class="job-description__item"><h3>Quyền lợi</h3>
  <div class="job-description__item--content"><p>Lương tháng 13</p></div></div>
</body></html>"""


def test_topcv_listing_and_detail():
    items = topcv.parse_listing(LISTING)
    assert items[0]["url"] == "https://www.topcv.vn/viec-lam/dev/777.html"
    assert items[0]["salary_text"] == "15 - 25 triệu" and items[0]["location"] == "Hà Nội"
    p = topcv.normalize(items[0], topcv.parse_detail(DETAIL))
    assert p.completeness == "full"
    assert p.description == "- Phát triển API"
    assert "[PHONE]" in p.requirements and p.benefits == "Lương tháng 13"


def test_import_and_export(tmp_path):
    (tmp_path / "list.html").write_text(LISTING, encoding="utf-8")
    (tmp_path / "detail.html").write_text(DETAIL, encoding="utf-8")
    raw = tmp_path / "raw.jsonl"
    assert main(["topcv-import", str(tmp_path / "list.html"), "--out", str(raw)]) == 0
    assert main(["topcv-import", str(tmp_path / "detail.html"), "--out", str(raw)]) == 0
    out = tmp_path / "corpus.jsonl"
    assert main(["export", str(raw), "--out", str(out), "--only-full"]) == 0
    recs = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert len(recs) == 1 and recs[0]["completeness"] == "full"
