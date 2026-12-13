"""Generate a standalone step viewer from the same audited plan as the PDF."""
import argparse
import dimensions
import base64
from html import escape as esc
from pathlib import Path

from assembly_cli import evaluate, read_json, file_hash


def picture(job, name, label):
    folder = (job / "visuals").resolve()
    path = (folder / name).resolve()
    if path.parent != folder or path.suffix.lower() != ".png" or not path.is_file():
        raise ValueError(f"缺少 PNG 圖片或路徑無效 {name}")
    data = base64.b64encode(path.read_bytes()).decode()
    return f'<img alt="{esc(label)}" src="data:image/png;base64,{data}">'


def diagram(step, part):
    holes = step["holes"]
    if len({h["face"] for h in holes}) > 1:
        raise ValueError("不同加工面請拆步")
    w, h, t = part["size_mm"]
    r = min(780/w, 410/h)
    width, height = w*r, h*r
    svg = [f'<svg viewBox="-40 -35 {width+80} {height+85}" role="img" aria-label="孔位示意圖">',
           f'<rect width="{width}" height="{height}" fill="#f9efde" stroke="#163746" stroke-width="3"/>',
           f'<text y="{height+31}">0,0　X →</text><text x="-38">Y ↑</text>']
    if step.get("top_marker"):
        svg.append(f'<text x="{width/2}" y="25" text-anchor="middle">▲</text>')
    table = ['<table><tr><th>孔號<th>面<th>X<th>Y<th>直徑<th>深度']
    for hole in holes:
        x, y = hole["x"]*r, height-hole["y"]*r
        key = esc(hole["id"])
        depth = "貫穿" if hole["depth"] == "through" else hole["depth"]
        offset, anchor = (12, "start") if x < width/2 else (-12, "end")
        svg.append(f'<circle cx="{x}" cy="{y}" r="{max(4,hole["diameter"]*r/2)}" fill="#007568"/>'
                   f'<text x="{x+offset}" y="{y+6}" text-anchor="{anchor}">{key}</text>')
        table.append(f'<tr><td>{key}<td>{esc(hole["face"])}<td>{hole["x"]}<td>{hole["y"]}'
                     f'<td>Ø{hole["diameter"]}<td>{depth}')
    return ("".join(svg) + "</svg>", f'<p>{w} × {h} × {t} mm　面向加工面，左下角為原點。X 向右、Y 向上。表內單位 mm，勿按圖量取。</p>'
            + "".join(table) + "</table>")


def emit(job):
    plan = read_json(job / "plan.json")
    report = evaluate(plan)
    if report["errors"] or report["blockers"]:
        raise ValueError("請先修正 audit 列出的問題")
    parts = {p["id"]: p for p in plan["components"]}
    sections, used = [], set()
    for step in plan["steps"]:
        sid = step["id"]
        if step.get("visual", {}).get("arrows"):
            raise ValueError("HTML 尚未支援疊加箭頭，請使用已標示的圖片")
        groups = {}
        for field in ("add", "uses"):
            for pid in step.get(field, []):
                item = parts[pid]
                role = "使用" if pid in used or field == "uses" else "安裝"
                key = (role, item.get("code") or pid, item["name"], item["spec"], item.get("thumbnail"))
                groups[key] = groups.get(key, 0) + 1
                used.add(pid)
        cards = []
        for (role, code, name, spec, thumb), qty in groups.items():
            image = picture(job, thumb, name) if thumb else ""
            cards.append(f'<div class="card">{image}<div>{role}　<b>{esc(code)}　{esc(name)} × {qty}</b>'
                         f'<small>{esc(spec)}</small></div></div>')
        table = ""
        if step.get("action") == "drill":
            board = parts[step["uses"][0]]
            visual, table = diagram(step, board)
            scene = dimensions.layout(step, board["size_mm"])
            if scene and not (job / "visuals" / (sid+".png")).is_file():
                visual = dimensions.svg(scene)
                table = '<details><summary>孔位座標表</summary>' + table + '</details>'
        if not table or (job / "visuals" / (sid+".png")).is_file():
            visual = picture(job, sid+".png", step["title"])
        sections.append(f"""<section><h1><small>{esc(sid)}</small>{esc(step['title'])}</h1>
        <div class="cards">{''.join(cards)}</div>
        <div class="grid"><div><button class="zoom" aria-label="放大示意圖">{visual}</button>
        <small>點圖放大</small></div><div>
        <strong>工具</strong><p>{esc('、'.join(step['tools']) or '免工具')}</p>
        <strong>操作</strong><p>{esc(step['instructions'])}</p>{table}
        <label><input type="checkbox"> 完成檢查　{esc(step['check'])}</label>
        </div></div></section>""")
    dest = job / "output" / "manual.html"
    dest.parent.mkdir(exist_ok=True)
    with dest.open("x", encoding="utf8") as out:
        out.write(HEAD + "".join(sections) + FOOT.replace("PLAN_HASH", file_hash(job / "plan.json")))
    return dest


HEAD = """<!doctype html><html lang="zh-Hant"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>施工手冊｜草稿</title>
<style>
*{box-sizing:border-box}body{font:16px/1.6 system-ui,sans-serif;color:#173846;background:#f4f7f7;margin:auto;max-width:1140px;padding:0 4% 100px}
header,nav,.card,.cards{display:flex;align-items:center;gap:12px}header,nav{justify-content:space-between;padding:18px 0}
header{border-bottom:1px solid #b6cccf}small,strong{display:block;color:#07695f;font-size:14px}
h1{font-size:clamp(23px,4vw,34px);line-height:1.4}p{margin:3px 0 16px;white-space:pre-wrap}
.cards{flex-wrap:wrap;background:#f4f7f7;padding:8px 0;position:sticky;top:0;max-height:32vh;overflow:auto}
.card,label{background:#def1ed;border-radius:12px;padding:12px;flex:1 1 275px}
.card img{width:54px;height:44px;object-fit:contain}.grid{display:grid;grid-template-columns:1.55fr 1fr;gap:26px;margin-top:18px}
button{background:#09685f;border:none;color:white;border-radius:10px;padding:11px 18px;font:inherit;cursor:pointer}
button:disabled{opacity:.35;cursor:default}.zoom{width:100%;background:white;padding:3px;cursor:zoom-in}
.zoom img,svg,dialog img{width:100%;display:block}svg{font:19px system-ui;fill:#173846}
label{display:block;margin-top:18px;cursor:pointer}input{accent-color:#08685f;width:18px;height:18px}
details{margin:12px 0}summary{cursor:pointer;color:#006B60}table{width:100%;border-collapse:collapse;text-align:center;font-size:14px}td,th{border-bottom:1px solid #c5d6db;padding:5px}
nav{position:fixed;bottom:0;left:0;width:100%;background:white;justify-content:center;border-top:1px solid #dae4e4;padding:12px}
dialog{width:min(96vw,1300px);border:0;border-radius:16px}dialog div{min-width:760px}dialog button{position:sticky;left:0;top:0}dialog::backdrop{background:#163746aa}
@media(max-width:920px){.grid{grid-template-columns:1fr;gap:12px}.card{padding:7px}.cards{gap:5px}button{padding:9px 14px}}
@media print{section[hidden]{display:block}section{break-after:page}.cards{position:static;max-height:none}nav,dialog{display:none}}
</style><header><b>施工手冊　·　草稿</b><span id="count"></span></header>"""
FOOT = """<nav><button id="prev">上一步</button><b id="current"></b><button id="next">下一步</button></nav>
<dialog><button onclick="this.parentNode.close()">關閉</button><div></div></dialog>
<script>
const pages=[...document.querySelectorAll('section')], checks=pages.map(p=>p.querySelector('input'));
const get=id=>document.getElementById(id), modal=document.querySelector('dialog'), key='manual-PLAN_HASH';
let i=0;
try{const state=JSON.parse(localStorage.getItem(key)||'[]');checks.forEach((c,n)=>c.checked=!!state[n])}catch{}
function show(n){
 i=Math.min(pages.length-1,Math.max(0,n));
 pages.forEach((p,k)=>p.hidden=k!==i);
 get('prev').disabled=i===0;get('next').disabled=i===pages.length-1;
 get('current').textContent=(i+1)+' / '+pages.length;
 window.scrollTo(0,0);
}
function progress(){
 get('count').textContent='已檢查 '+checks.filter(c=>c.checked).length+' / '+pages.length;
 try{localStorage.setItem(key,JSON.stringify(checks.map(c=>c.checked)))}catch{}
}
checks.forEach(c=>c.onchange=progress);
document.querySelectorAll('.zoom').forEach(b=>b.onclick=()=>{
 modal.querySelector('div').replaceChildren(b.firstElementChild.cloneNode(true));modal.showModal();
});
get('prev').onclick=()=>show(i-1);get('next').onclick=()=>show(i+1);
document.onkeydown=e=>{if(!modal.open && ['ArrowLeft','ArrowRight'].includes(e.key))show(i+(e.key==='ArrowLeft'?-1:1))};
show(0);progress();
</script></html>"""

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", required=True, type=Path)
    print(emit(parser.parse_args().job))
