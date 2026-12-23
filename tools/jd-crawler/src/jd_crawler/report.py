"""Xuất trang HTML tĩnh để duyệt trực quan kết quả làm sạch (lệnh `review-html`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jd_crawler.clean import body_text

STATUS_LABEL = {
    "kept": "Giữ",
    "non_it": "Loại: ngoài ngành",
    "duplicate": "Loại: trùng",
    "too_short": "Loại: quá ngắn",
}


def build_rows(kept: list[dict[str, Any]], removed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for r, status in [(r, "kept") for r in kept] + [(r, r["removed_reason"]) for r in removed]:
        status = "too_short" if str(status).startswith("too_short") else status
        reason = r.get("it_reason") or ""
        sel = r.get("selection") or {}
        manual = sel.get("method") == "reviewer_decision"
        if manual:
            reason = (f"người duyệt: {sel.get('decided_by')} — {sel.get('reason')}"
                      if sel.get("provenance") == "documented"
                      else "quyết định cũ, không có lý do/người quyết định (provenance unavailable)"
                      ) + f" | luật: {reason}"
        body = body_text(r)
        rows.append({
            "k": f"{r['source']}:{r['source_id']}",
            "src": r["source"],
            "t": r.get("title") or "",
            "c": r.get("company") or "",
            "u": r.get("url") or "",
            "st": status,
            "by": "manual" if manual else "auto",
            "sub": r.get("it_subdomain") or "",
            "sc": r.get("it_score"),
            "why": reason,
            "dup": r.get("duplicate_of") or "",
            "dupr": r.get("duplicate_rule") or "",
            "dupj": r.get("duplicate_jaccard"),
            "also": r.get("duplicates") or [],
            "sk": (r.get("skills") or [])[:12],
            "lang": r.get("language") or "",
            "x": body[:700],
            "n": len(body),
        })
    return rows


def render(rows: list[dict[str, Any]], report: dict[str, Any]) -> str:
    data = json.dumps({"rows": rows, "report": report}, ensure_ascii=False).replace("</", "<\\/")
    return TEMPLATE.replace("__DATA__", data)


def write_review_html(path: Path, kept: list[dict[str, Any]], removed: list[dict[str, Any]],
                      report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(build_rows(kept, removed), report), encoding="utf-8", newline="\n")


TEMPLATE = r"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Duyệt dữ liệu JD</title>
<style>
:root{
  --bg:#f7f7f5;--panel:#ffffff;--ink:#1d1d1b;--muted:#6b6b66;--line:#e4e3de;
  --keep:#1f7a4d;--keep-bg:#e5f4ec;--drop:#b3261e;--drop-bg:#fbe9e7;
  --dup:#8a5a00;--dup-bg:#fbf0d9;--accent:#2f5bd3;--chip:#efeee9;
}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){
  --bg:#161615;--panel:#1f1f1d;--ink:#ecebe6;--muted:#a3a29c;--line:#33322f;
  --keep:#6fd3a0;--keep-bg:#183527;--drop:#ff8a80;--drop-bg:#3a1c1a;
  --dup:#f1c26b;--dup-bg:#3a2e14;--accent:#8fb0ff;--chip:#2a2a27;}}
:root[data-theme="dark"]{
  --bg:#161615;--panel:#1f1f1d;--ink:#ecebe6;--muted:#a3a29c;--line:#33322f;
  --keep:#6fd3a0;--keep-bg:#183527;--drop:#ff8a80;--drop-bg:#3a1c1a;
  --dup:#f1c26b;--dup-bg:#3a2e14;--accent:#8fb0ff;--chip:#2a2a27;}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
  font:14px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
header{padding:20px 16px 8px;max-width:1200px;margin:0 auto}
h1{font-size:20px;margin:0 0 4px}
.sub{color:var(--muted);margin:0}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;
  max-width:1200px;margin:12px auto;padding:0 16px}
.stat{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px 12px;
  cursor:pointer}
.stat b{display:block;font-size:22px;font-variant-numeric:tabular-nums}
.stat span{color:var(--muted);font-size:12px}
.stat.on{outline:2px solid var(--accent)}
.bar{position:sticky;top:0;z-index:2;background:var(--bg);border-bottom:1px solid var(--line)}
.filters{max-width:1200px;margin:0 auto;padding:10px 16px;display:flex;flex-wrap:wrap;gap:8px;
  align-items:center}
select,input{font:inherit;color:var(--ink);background:var(--panel);border:1px solid var(--line);
  border-radius:8px;padding:6px 8px}
input[type=search]{flex:1 1 220px;min-width:0}
.count{color:var(--muted);margin-left:auto;white-space:nowrap}
main{max-width:1200px;margin:0 auto;padding:8px 16px 40px}
.row{background:var(--panel);border:1px solid var(--line);border-radius:10px;margin:6px 0;
  overflow:hidden}
.head{display:grid;grid-template-columns:auto 1fr auto;gap:10px;align-items:start;padding:10px 12px;
  cursor:pointer}
.badge{font-size:12px;font-weight:600;padding:2px 8px;border-radius:999px;white-space:nowrap}
.kept{color:var(--keep);background:var(--keep-bg)}
.non_it,.too_short{color:var(--drop);background:var(--drop-bg)}
.duplicate{color:var(--dup);background:var(--dup-bg)}
.title{font-weight:600;overflow-wrap:anywhere}
.meta{color:var(--muted);font-size:12px;overflow-wrap:anywhere}
.tags{display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end}
.tag{font-size:11px;background:var(--chip);border-radius:6px;padding:1px 6px;white-space:nowrap}
.tag.manual{background:var(--accent);color:var(--panel)}
.detail{display:none;border-top:1px solid var(--line);padding:10px 12px;font-size:13px}
.row.open .detail{display:block}
.detail pre{white-space:pre-wrap;font:inherit;margin:6px 0 0;color:var(--ink)}
.kv{color:var(--muted)}
.kv code{font-size:12px;overflow-wrap:anywhere}
a{color:var(--accent)}
.more{display:block;margin:14px auto;padding:8px 16px;border-radius:8px;border:1px solid var(--line);
  background:var(--panel);color:var(--ink);font:inherit;cursor:pointer}
@media (max-width:640px){.head{grid-template-columns:1fr}.tags{justify-content:flex-start}}
</style>
</head>
<body>
<header>
  <h1>Duyệt dữ liệu JD sau làm sạch</h1>
  <p class="sub">Nhấn vào một tin để xem lý do và trích đoạn nội dung. Nhãn <span class="tag manual">duyệt tay</span>
  = quyết định của người duyệt (tệp --decisions hoặc --legacy-decisions); còn lại do luật tự động.</p>
</header>
<section class="stats" id="stats"></section>
<div class="bar"><div class="filters">
  <select id="fBy"><option value="">Mọi cách quyết định</option><option value="manual">Chỉ duyệt tay</option><option value="auto">Chỉ tự động</option></select>
  <select id="fSt"><option value="">Mọi trạng thái</option><option value="kept">Giữ</option><option value="non_it">Loại: ngoài ngành</option><option value="duplicate">Loại: trùng</option><option value="too_short">Loại: quá ngắn</option></select>
  <select id="fSub"><option value="">Mọi nhánh</option></select>
  <select id="fSrc"><option value="">Mọi nguồn</option></select>
  <input type="search" id="q" placeholder="Tìm tiêu đề, công ty, nội dung…">
  <span class="count" id="count"></span>
</div></div>
<main><div id="list"></div><button class="more" id="more">Xem thêm</button></main>
<script>
const D=__DATA__;
const LBL={kept:"Giữ",non_it:"Loại: ngoài ngành",duplicate:"Loại: trùng",too_short:"Loại: quá ngắn"};
const $=id=>document.getElementById(id);
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const rows=D.rows; rows.forEach(r=>r.hay=(r.t+" "+r.c+" "+r.x+" "+r.sk.join(" ")+" "+r.k).toLowerCase());
const uniq=k=>[...new Set(rows.map(r=>r[k]).filter(Boolean))].sort();
uniq("sub").forEach(v=>$("fSub").insertAdjacentHTML("beforeend",`<option>${esc(v)}</option>`));
uniq("src").forEach(v=>$("fSrc").insertAdjacentHTML("beforeend",`<option>${esc(v)}</option>`));
const cnt=f=>rows.filter(f).length;
const STATS=[
  ["Tổng tin",()=>true,{}],
  ["Giữ",r=>r.st==="kept",{fSt:"kept",fBy:""}],
  ["Loại: ngoài ngành",r=>r.st==="non_it",{fSt:"non_it",fBy:""}],
  ["Loại: trùng",r=>r.st==="duplicate",{fSt:"duplicate",fBy:""}],
  ["Duyệt tay: giữ",r=>r.by==="manual"&&r.st!=="non_it",{fBy:"manual",fSt:"kept"}],
  ["Duyệt tay: loại",r=>r.by==="manual"&&r.st==="non_it",{fBy:"manual",fSt:"non_it"}],
];
function drawStats(){
  $("stats").innerHTML=STATS.map((s,i)=>`<div class="stat" data-i="${i}"><b>${cnt(s[1])}</b><span>${s[0]}</span></div>`).join("");
  $("stats").querySelectorAll(".stat").forEach(el=>el.onclick=()=>{
    const p=STATS[+el.dataset.i][2]; $("fSt").value=p.fSt||""; $("fBy").value=p.fBy||"";
    $("stats").querySelectorAll(".stat").forEach(x=>x.classList.toggle("on",x===el)); apply();});
}
let view=[],shown=0;const PAGE=150;
function apply(){
  const by=$("fBy").value,st=$("fSt").value,sub=$("fSub").value,src=$("fSrc").value,q=$("q").value.trim().toLowerCase();
  view=rows.filter(r=>(!by||r.by===by)&&(!st||r.st===st)&&(!sub||r.sub===sub)&&(!src||r.src===src)&&(!q||r.hay.includes(q)));
  $("count").textContent=`${view.length} tin`; $("list").innerHTML=""; shown=0; more();
}
function card(r){
  const dup=r.st==="duplicate"?`<div class="kv">Trùng với <code>${esc(r.dup)}</code> · luật <code>${esc(r.dupr)}</code>${r.dupj!=null?` · Jaccard ${r.dupj}`:""}</div>`:"";
  const also=r.also.length?`<div class="kv">Đại diện cho cụm trùng: <code>${esc(r.also.join(", "))}</code></div>`:"";
  return `<div class="row"><div class="head">
    <span class="badge ${r.st}">${LBL[r.st]||r.st}</span>
    <div><div class="title">${esc(r.t)}</div><div class="meta">${esc(r.c)} · ${esc(r.src)} · ${r.n} ký tự</div></div>
    <div class="tags">${r.by==="manual"?'<span class="tag manual">duyệt tay</span>':""}${r.sub?`<span class="tag">${esc(r.sub)}</span>`:""}${r.sc!=null?`<span class="tag">điểm ${r.sc}</span>`:""}${r.lang?`<span class="tag">${esc(r.lang)}</span>`:""}</div>
  </div><div class="detail">
    <div class="kv">Mã: <code>${esc(r.k)}</code> · <a href="${esc(r.u)}" target="_blank" rel="noopener">mở tin gốc</a></div>
    <div class="kv">Lý do luật: <code>${esc(r.why)}</code></div>${dup}${also}
    ${r.sk.length?`<div class="kv">Kỹ năng: ${esc(r.sk.join(", "))}</div>`:""}
    <pre>${esc(r.x)}${r.n>700?"…":""}</pre></div></div>`;
}
function more(){
  const chunk=view.slice(shown,shown+PAGE); shown+=chunk.length;
  $("list").insertAdjacentHTML("beforeend",chunk.map(card).join(""));
  $("more").style.display=shown<view.length?"block":"none";
}
$("list").addEventListener("click",e=>{const h=e.target.closest(".head");if(h&&!e.target.closest("a"))h.parentElement.classList.toggle("open");});
["fBy","fSt","fSub","fSrc"].forEach(id=>$(id).onchange=apply); $("q").oninput=apply; $("more").onclick=more;
$("fBy").value="manual"; drawStats(); apply();
</script>
</body>
</html>
"""
