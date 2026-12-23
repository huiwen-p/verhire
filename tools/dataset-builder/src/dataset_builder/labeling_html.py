"""H2 — Sinh trang HTML gán nhãn MÙ (một tệp, chạy offline trong trình duyệt).

Không hiển thị: mô hình nào đề xuất, nguồn gốc CV (thật/giả), nhãn thiết kế. Thứ tự cặp xáo trộn,
gom theo JD. Kết quả tự lưu trong localStorage của trình duyệt và xuất ra CSV.
"""

from __future__ import annotations

import hashlib
import html
import json
import random
from pathlib import Path
from typing import Any


def load_labels(csv_path: Path, key_path: Path) -> list[dict[str, Any]]:
    """Đọc CSV xuất từ trang gán nhãn, đổi mã mù về cv_id thật."""
    from .io import read_csv

    key = {(r["query_id"], r["blind_id"]): r["cv_id"] for r in read_csv(key_path)}
    out = []
    for r in read_csv(csv_path):
        cid = key.get((r["query_id"], r["cv_id"]))
        if cid is None:
            raise ValueError(f"không tìm thấy mã mù {r['cv_id']} trong {key_path}")
        out.append({**r, "cv_id": cid, "blind_id": r["cv_id"], "label": int(r["label"])})
    return out


def build_labeling_page(pairs: list[dict[str, Any]], jd_text: dict[str, dict[str, str]],
                        cv_text: dict[str, str], out_path: Path, *, batch_id: str,
                        guide_version: str = "labeling_guide_v1", seed: int = 5) -> int:
    rng = random.Random(seed)

    def opaque(cv_id: str) -> str:
        # mã mù: không lộ tiền tố syn_/real_ (nguồn gốc CV) cho người gán
        return "cv" + hashlib.sha256(f"{batch_id}|{cv_id}".encode()).hexdigest()[:10]

    key_rows = []
    by_q: dict[str, list[dict[str, Any]]] = {}
    for p in pairs:
        by_q.setdefault(p["query_id"], []).append(p)
    qids = sorted(by_q)
    rng.shuffle(qids)
    groups = []
    for qid in qids:
        items = sorted(by_q[qid], key=lambda x: x["cv_id"])
        rng.shuffle(items)
        groups.append({
            "qid": qid,
            "title": jd_text[qid]["title"],
            "jd": jd_text[qid]["text"],
            "items": [{"cv": opaque(it["cv_id"]), "text": cv_text[it["cv_id"]]} for it in items],
        })
        key_rows += [(qid, opaque(it["cv_id"]), it["cv_id"]) for it in items]
    payload = json.dumps({"batch": batch_id, "guide": guide_version, "groups": groups},
                         ensure_ascii=False).replace("</", "<\\/")
    page = _TEMPLATE.replace("__DATA__", payload).replace("__BATCH__", html.escape(batch_id))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8", newline="\n")
    # khóa giải mã — KHÔNG gửi cho người gán
    with open(out_path.with_suffix(".key.csv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("query_id,blind_id,cv_id\n")
        f.writelines(f"{q},{b},{c}\n" for q, b, c in sorted(key_rows))
    return sum(len(g["items"]) for g in groups)


_TEMPLATE = r"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Gán nhãn JD–CV</title>
<style>
:root{--bg:#f7f7f5;--panel:#fff;--text:#1d1d1b;--muted:#6b6b66;--border:#deded8;--accent:#2f5d8a;--ok:#2e7d4f;--mid:#b07b12;--no:#a33b3b;--sel:#e8eef5}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#161615;--panel:#1f1f1d;--text:#ecece8;--muted:#9a9a93;--border:#34342f;--accent:#7fb0e0;--ok:#62c08a;--mid:#e0b04a;--no:#e07a7a;--sel:#263241}}
:root[data-theme="dark"]{--bg:#161615;--panel:#1f1f1d;--text:#ecece8;--muted:#9a9a93;--border:#34342f;--accent:#7fb0e0;--ok:#62c08a;--mid:#e0b04a;--no:#e07a7a;--sel:#263241}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
header{position:sticky;top:0;z-index:5;background:var(--panel);border-bottom:1px solid var(--border);padding:10px 16px;display:flex;flex-wrap:wrap;gap:10px;align-items:center}
header b{font-size:16px}.grow{flex:1}.muted{color:var(--muted)}
input,button,select{font:inherit;color:var(--text);background:var(--panel);border:1px solid var(--border);border-radius:6px;padding:6px 10px}
button{cursor:pointer}button:hover{border-color:var(--accent)}
.bar{height:6px;background:var(--border);border-radius:3px;overflow:hidden;width:160px}.bar>i{display:block;height:100%;background:var(--accent)}
main{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px;padding:16px;max-width:1500px;margin:auto}
section{background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:14px 16px;min-width:0}
.jd{position:sticky;top:70px;max-height:calc(100vh - 90px);overflow:auto}
pre{white-space:pre-wrap;word-wrap:break-word;font:inherit;margin:0}
h2{font-size:15px;margin:0 0 8px}.labels{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0}
.labels button{min-width:120px;padding:10px}.l2.on{background:var(--ok);color:#fff;border-color:var(--ok)}.l1.on{background:var(--mid);color:#fff;border-color:var(--mid)}.l0.on{background:var(--no);color:#fff;border-color:var(--no)}
textarea{width:100%;min-height:52px;font:inherit;color:var(--text);background:var(--bg);border:1px solid var(--border);border-radius:6px;padding:6px}
.nav{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
@media (max-width:900px){main{grid-template-columns:1fr}.jd{position:static;max-height:none}}
kbd{border:1px solid var(--border);border-bottom-width:2px;border-radius:4px;padding:0 4px;font-size:12px}
</style></head><body>
<header><b>Gán nhãn JD–CV</b><span class="muted">lô __BATCH__</span>
<label>Người gán <input id="ann" size="8" placeholder="mã"></label>
<span class="grow"></span><span id="prog" class="muted"></span><div class="bar"><i id="pbar" style="width:0"></i></div>
<button id="next0">Cặp chưa gán</button><button id="exp">Xuất CSV</button>
<button id="theme" title="Đổi giao diện sáng/tối">◐</button></header>
<main><section class="jd"><h2 id="jdt"></h2><div class="muted" id="jdq"></div><hr style="border:0;border-top:1px solid var(--border)"><pre id="jd"></pre></section>
<section><div class="nav"><button id="prev">← Trước</button><span id="pos" class="muted"></span><button id="next">Sau →</button></div>
<div class="labels"><button class="l2" data-v="2">2 · Phù hợp cao <kbd>2</kbd></button><button class="l1" data-v="1">1 · Một phần <kbd>1</kbd></button><button class="l0" data-v="0">0 · Không phù hợp <kbd>0</kbd></button></div>
<label><input type="checkbox" id="unsure"> Không chắc (cần hội ý)</label>
<textarea id="note" placeholder="Ghi chú lý do (tùy chọn): kỹ năng thiếu, cấp bậc..."></textarea>
<hr style="border:0;border-top:1px solid var(--border)"><pre id="cv"></pre></section></main>
<script>
const DATA = __DATA__;
const flat = []; DATA.groups.forEach((g,gi)=>g.items.forEach((it,ii)=>flat.push({gi,ii,qid:g.qid,cv:it.cv})));
const KEY = "verihire-label-"+DATA.batch;
let st = {}; try{ st = JSON.parse(localStorage.getItem(KEY)||"{}") }catch(e){ st = {} }
let ann = ""; try{ ann = localStorage.getItem(KEY+"-ann")||"" }catch(e){}
const $ = id=>document.getElementById(id); $("ann").value = ann;
let i = 0, shownAt = Date.now();
function k(x){return x.qid+"|"+x.cv}
function save(){ try{ localStorage.setItem(KEY, JSON.stringify(st)) }catch(e){} }
function render(){
  const x = flat[i], g = DATA.groups[x.gi], it = g.items[x.ii];
  $("jdt").textContent = g.title; $("jdq").textContent = "Truy vấn "+g.qid; $("jd").textContent = g.jd;
  $("cv").textContent = it.text; $("pos").textContent = (i+1)+" / "+flat.length;
  const r = st[k(x)]||{}; document.querySelectorAll(".labels button").forEach(b=>b.classList.toggle("on", String(r.label)===b.dataset.v));
  $("unsure").checked = !!r.unsure; $("note").value = r.note||"";
  const done = flat.filter(y=>st[k(y)] && st[k(y)].label!==undefined).length;
  $("prog").textContent = done+"/"+flat.length+" đã gán"; $("pbar").style.width = (100*done/flat.length)+"%";
  shownAt = Date.now(); window.scrollTo({top:0});
}
function setLabel(v){
  const x = flat[i], r = st[k(x)]||{};
  r.label = v; r.seconds = Math.round((r.seconds||0) + (Date.now()-shownAt)/1000); r.at = new Date().toISOString();
  r.unsure = $("unsure").checked; r.note = $("note").value; st[k(x)] = r; save();
  if (i < flat.length-1){ i++; } render();
}
document.querySelectorAll(".labels button").forEach(b=>b.onclick=()=>setLabel(Number(b.dataset.v)));
$("unsure").onchange = $("note").onchange = ()=>{ const x=flat[i]; const r=st[k(x)]||{}; r.unsure=$("unsure").checked; r.note=$("note").value; st[k(x)]=r; save(); };
$("prev").onclick=()=>{ if(i>0){i--;render()} }; $("next").onclick=()=>{ if(i<flat.length-1){i++;render()} };
$("next0").onclick=()=>{ const j = flat.findIndex(y=>!st[k(y)] || st[k(y)].label===undefined); if(j>=0){i=j;render()} };
$("ann").onchange=()=>{ ann=$("ann").value.trim(); try{localStorage.setItem(KEY+"-ann", ann)}catch(e){} };
document.addEventListener("keydown", e=>{ if(e.target.tagName==="TEXTAREA"||e.target.tagName==="INPUT") return;
  if(["0","1","2"].includes(e.key)) setLabel(Number(e.key)); if(e.key==="ArrowRight") $("next").click(); if(e.key==="ArrowLeft") $("prev").click(); });
$("exp").onclick=()=>{
  if(!ann){ alert("Nhập mã người gán trước khi xuất."); return; }
  const esc = s=>'"'+String(s??"").replace(/"/g,'""')+'"';
  const rows = [["query_id","cv_id","label","unsure","note","seconds","annotator","labeled_at","batch","guide"].join(",")];
  flat.forEach(x=>{ const r=st[k(x)]; if(r && r.label!==undefined) rows.push([x.qid,x.cv,r.label,r.unsure?1:0,esc(r.note),r.seconds||0,ann,r.at,DATA.batch,DATA.guide].join(",")); });
  const blob = new Blob(["\ufeff"+rows.join("\n")], {type:"text/csv;charset=utf-8"});
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "labels_"+DATA.batch+"_"+ann+".csv"; a.click();
};
$("theme").onclick=()=>{ const r=document.documentElement; const cur=r.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"); r.dataset.theme = cur==="dark"?"light":"dark"; };
render();
</script></body></html>
"""
