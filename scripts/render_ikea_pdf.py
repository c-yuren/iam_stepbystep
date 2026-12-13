#!/usr/bin/env python3
"""IKEA-like visual PDF layout from *real, supplied* step PNGs.
Images must originate from actual CAD/manual review; missing images remain placeholders.
This is a DRAFT renderer, NOT a CAD path validation engine.
Optional dependency: pip install reportlab
"""
import argparse
import dimensions
import math
import os
import pathlib
import sys

from assembly_cli import read_json, evaluate, file_hash, save_json

try:
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A3, A4, landscape, portrait
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
except ImportError as e:
    raise SystemExit("缺少 ReportLab：python -m pip install reportlab") from e

def register_cjk_font():
    candidates = [os.environ.get('ASSEMBLY_PDF_FONT'),
                  r'C:\Windows\Fonts\msjh.ttc',
                  r'C:\Windows\Fonts\mingliu.ttc',
                  '/usr/share/fonts/truetype/arphic-bsmi00lp/bsmi00lp.ttf',
                  '/usr/share/fonts/truetype/arphic-bkai00mp/bkai00mp.ttf']
    for filename in candidates:
        if filename and pathlib.Path(filename).is_file():
            try:
                pdfmetrics.registerFont(TTFont('AssemblyCJK',filename,subfontIndex=0))
                return 'AssemblyCJK'
            except Exception:
                continue
    raise SystemExit('找不到可嵌入的中文字型，請指定 ASSEMBLY_PDF_FONT 為支援繁體中文的 .ttf/.ttc 字型檔路徑')

FONT = register_cjk_font()


def wrap(text, width, size):
    for paragraph in text.splitlines():
        line = ""
        for ch in paragraph:
            if pdfmetrics.stringWidth(line + ch, FONT, size) > width:
                yield line
                line = ""
            line += ch
        yield line


def draw_details(c, job, step, parts, used, x, y, width, scene):
    def label(value, size=12, color="#182D40", indent=0):
        nonlocal y
        c.setFillColor(color)
        c.setFont(FONT, size)
        for line in wrap(value, width-indent, size):
            y -= size+5
            c.drawString(x+indent, y, line)

    label(step["id"] + "    " + step["title"], 19)
    y -= 12
    groups = {}
    for field, role in (("add", "安裝"), ("uses", "使用")):
        for pid in step.get(field, []):
            part = parts[pid]
            key = ("使用" if pid in used else role, part.get("code") or pid, part.get("name", pid),
                   part.get("spec", "規格待確認"), part.get("thumbnail"))
            groups[key] = groups.get(key, 0) + 1
    for (role, code, name, spec, thumb), qty in groups.items():
        path = job / "visuals" / (thumb or "")
        if thumb and (path.parent.resolve() != (job / "visuals").resolve() or not path.is_file()):
            raise ValueError(f"{code} 缺少零件縮圖或路徑錯誤")
        lines = list(wrap(f"{role}   {code}   {name}   × {qty}      {spec}", width-64, 12))
        height = max(46, len(lines)*17+14)
        c.setFillColor("#EAF3F5")
        c.roundRect(x, y-height, width, height, 5, fill=1, stroke=0)
        if thumb:
            c.drawImage(str(path), x+5, y-height/2-19, 40, 38, preserveAspectRatio=True, mask="auto")
        else:
            c.setFillColor("#116562")
            c.setFont(FONT, 10)
            c.drawString(x+10, y-height/2-4, "零件")
        y -= (height-len(lines)*17)/2-2
        label("\n".join(lines), indent=51)
        y -= (height-len(lines)*17)/2+7
    tools = step.get("tools")
    label("工具    " + ("、".join(tools) or "免工具" if tools is not None else "待確認"), 11, "#116562")
    y -= 7
    label(step.get("instructions", "待確認"), 13)
    if step.get("action") == "drill" and not scene:
        dims = parts[step["uses"][0]]["size_mm"]
        label("板寬 × 高 × 厚    " + " × ".join(map(str, dims)) + " mm", 11)
        label("面向加工面，以左下角為原點，X 向右、Y 向上。尺寸單位 mm。", 11)
        for hole in step["holes"]:
            depth = "貫穿" if hole["depth"] == "through" else f'深 {hole["depth"]}'
            label(f'{hole["id"]}    {hole["face"]}    X {hole["x"]}    Y {hole["y"]}    Ø {hole["diameter"]}    {depth}', 11)
    y -= 6
    label("完成檢查    " + step.get("check", "待確認"), 12, "#116562")
    return y - 18


def draw_board(c, step, board, x, y, iw, ih):
    width, height, _ = board
    scale = min((iw-56)/width, (ih-48)/height)
    x += (iw-width*scale)/2
    y += (ih-height*scale)/2
    c.setStrokeColor("#1E4255")
    c.setFillColor("#F6F1E6")
    c.rect(x, y, width*scale, height*scale, fill=1)
    c.setFont(FONT, 10)
    c.setFillColor("#1E4255")
    c.drawString(x, y-18, "0,0     X →               示意圖，請依上表定位，勿按圖量取")
    c.drawString(x-23, y+height*scale-8, "Y ↑")
    if step.get("top_marker"):
        c.drawCentredString(x+width*scale/2, y+height*scale-13, "▲")
    boxes = []
    for hole in step["holes"]:
        a, b = x+hole["x"]*scale, y+hole["y"]*scale
        radius = hole["diameter"]*scale/2
        c.setFillColor("#116562")
        c.circle(a, b, radius, fill=1, stroke=0)
        c.line(a-5,b,a+5,b)
        c.line(a,b-5,a,b+5)
        tw = pdfmetrics.stringWidth(hole["id"], FONT, 10)
        left = a+radius+5 if a < x+width*scale/2 else a-radius-5-tw
        if left < x or left+tw > x+width*scale or any(
                abs(b-old_y)<14 and left<right and left+tw>old_x for old_x, right, old_y in boxes):
            raise ValueError("孔號過密，請提供局部視圖或拆步")
        boxes.append((left, left+tw, b))
        c.drawString(left, b-3, hole["id"])


def emit(job: pathlib.Path, require_images=False):
    plan_hash = file_hash(job / "plan.json")
    plan = read_json(job / 'plan.json')
    checked = evaluate(plan)
    if checked['errors']:
        raise ValueError('組裝計畫資料不完整：' + '; '.join(checked['errors']))
    size = A3 if plan['settings'].get('paper') == 'A3' else A4
    size = landscape(size) if plan['settings'].get('orientation') == 'landscape' else portrait(size)
    w, h = size
    margin = 42
    parts = {p["id"]: p for p in plan["components"]}
    slots = []
    missing = []
    for step in plan['steps']:
        if pathlib.Path(step["id"]).name != step["id"]:
            raise ValueError("步驟編號不可包含路徑")
        image = job / 'visuals' / f'{step["id"]}.png'
        if step.get("action") == "drill" and any(
                b["at"] in [step["id"], *step["uses"]] for b in checked["blockers"]):
            raise ValueError("請先修正鑽孔資料並執行 audit")
        if step.get("visual", {}).get("arrows") and not image.is_file():
            raise ValueError("箭頭須搭配原始圖片")
        if require_images and not image.is_file():
            raise ValueError(f'缺少真實 CAD 步驟圖片：{image}')
        slots.append((step, image if image.is_file() else None))
    out_dir = job / 'output'
    out_dir.mkdir(exist_ok=True)
    dest = out_dir / 'IKEA_Layout_DRAFT.pdf'
    if dest.exists():
        raise ValueError('目標 PDF 已存在。為避免覆寫請先改用新 job 或備份後自行處理。')
    c = canvas.Canvas(str(dest), pagesize=size, pageCompression=1)
    c.setTitle('Assembly Instructions - DRAFT (visual layout only)')
    used = set()
    pagecount = len(slots)
    for index, (step, source) in enumerate(slots):
        c.setStrokeColorRGB(.1,.1,.1)
        c.setFillColorRGB(.08,.08,.08)
        c.setFont(FONT, 17)
        c.drawString(margin, h-margin+7, '組裝說明  |  ASSEMBLY INSTRUCTIONS')
        c.setLineWidth(1.7)
        c.line(margin,h-margin-6,w-margin,h-margin-6)
        free_top = h-margin-22
        free_bottom = margin+34
        top, low = free_top, free_bottom
        scene = None
        if source is None and step.get("action") == "drill":
            scene = dimensions.layout(step, parts[step["uses"][0]]["size_mm"])
        bottom = draw_details(c, job, step, parts, used, margin, top, w-2*margin, scene)
        used.update(step.get("uses", []))
        x,y,iw,ih = margin, low+8, w-2*margin, bottom-low-8
        if ih < 148:
            raise ValueError(f"{step['id']} 內容過多，請拆步或改用 A3，未截斷內容")
        if source is not None:
            ir=ImageReader(str(source))
            pw,ph=ir.getSize()
            factor=min(iw/pw,ih/ph)
            rw,rh=pw*factor,ph*factor
            y += max(0, (ih-rh)/2 - 24)
            c.drawImage(ir,x+(iw-rw)/2,y+(ih-rh)/2,width=rw,height=rh,mask='auto')
            # Arrows must be explicitly approved and use normalized page-image coordinates.
            arrows = step.get('visual', {}).get('arrows', [])
            if arrows and step.get('review', {}).get('approved'):
                c.setStrokeColorRGB(0,0,0)
                c.setLineWidth(2.3)
                for arrow in arrows:
                    coords=arrow.get('from',[])+arrow.get('to',[])
                    if len(coords) != 4 or any(not isinstance(v,(float,int)) or not (0 <= v <= 1) for v in coords):
                        raise ValueError(f"箭頭座標無效：{step['id']}")
                    ax=x+(iw-rw)/2+coords[0]*rw
                    ay=y+(ih-rh)/2+(1-coords[1])*rh
                    bx=x+(iw-rw)/2+coords[2]*rw
                    by=y+(ih-rh)/2+(1-coords[3])*rh
                    c.line(ax,ay,bx,by)
                    a=math.atan2(by-ay,bx-ax)
                    size=9
                    for off in (0.48,-0.48):
                        c.line(bx,by,bx-size*math.cos(a+off),by-size*math.sin(a+off))
            elif arrows:
                raise ValueError(f'未經人工核准的箭頭不可輸出：{step["id"]}')
        elif scene:
            dimensions.pdf(c, scene, FONT, x,y,iw,ih)
        elif step.get("action") == "drill" and len({h["face"] for h in step["holes"]}) == 1:
            draw_board(c, step, parts[step["uses"][0]]["size_mm"], x, y, iw, ih)
        else:
            missing.append(step["id"])
            c.setStrokeColorRGB(.65,.65,.65)
            c.rect(x,y,iw,ih)
            c.setFillColorRGB(.46,.46,.46)
            c.setFont(FONT,12)
            c.drawCentredString(x+iw/2,y+ih/2,'尚未提供真實 CAD 視圖圖片')
        c.setFillColorRGB(.56,.1,.1)
        c.setFont(FONT,11)
        c.drawString(margin, margin-4,'DRAFT — 圖面與裝配順序尚須人工審核')
        c.setFillColorRGB(.1,.1,.1)
        c.drawRightString(w-margin,margin-4,f'{index+1} / {pagecount}')
        c.showPage()
    c.save()
    save_json(out_dir / "layout.json", {"plan": plan_hash,
                                        "pdf": file_hash(dest), "missing": missing})
    return dest


def main():
    parser = argparse.ArgumentParser(description='Visual IKEA-like PDF (draft) from verified step images')
    parser.add_argument('--job', required=True)
    parser.add_argument('--require-images', action='store_true')
    args = parser.parse_args()
    try:
        print('產生視覺版面草稿：',emit(pathlib.Path(args.job).resolve(),args.require_images))
    except (ValueError,OSError) as e:
        print('ERROR:',e,file=sys.stderr)
        return 2
    return 0

if __name__=='__main__':
    raise SystemExit(main())
