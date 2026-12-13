"""Board dimensions in a single, top-left drawing space shared by PDF and SVG."""
from html import escape

INK = "#19394A"
GREEN = "#006B60"
GUIDE = "#639891"
PAPER = "#FCF5E7"


def number(value):
    from decimal import Decimal
    return format(Decimal(str(value)).normalize(), "f")


def layout(step, board):
    # Only show shared edge dimensions when the columns and rows are unambiguous.
    from decimal import Decimal
    width, height, thickness = board
    holes = step["holes"]
    specs = {(h["face"], h["diameter"], h["depth"]) for h in holes}
    cols = sorted({h["x"] for h in holes})
    rows = sorted({h["y"] for h in holes}, reverse=True)
    if (len(specs) != 1 or len(cols) > 2 or len(rows) > 2 or
            len(holes) != len(cols)*len(rows) or
            any(axis[0] > size/2 or axis[-1] < size/2
                for axis, size in ((cols,width),(sorted(rows),height)) if len(axis)==2)):
        return None
    scale = min(560/width, 540/height)
    w, h = width*scale, height*scale
    face, dia, depth = next(iter(specs))
    spec = f"{len(holes)} × Ø{number(dia)}  " + ("貫穿" if depth == "through" else "深 "+number(depth))
    if min(w,h) < 215 or w < max(len(spec)*25, (len(face)+len(number(thickness))+4)*24):
        return None
    L, T = 88, 100
    R, B = L+w, T+h
    W, H = R+116, B+97
    ops = []
    labels = []
    def line(x,y,a,b,color=INK,weight=2):
        ops.append(("line",x,y,a,b,color,weight))

    def text(x,y,value,size=26,color=INK):
        half = sum(1 if ord(c)>127 else .68 for c in value)*size/2
        box = (x-half,y-size*.6,x+half,y+size*.6)
        labels.append(box)
        ops.append(("text",x,y,value,size,color))

    def arrow(x,y,dx,dy,color):
        ops.append(("poly",[(x,y),(x+dx*10-dy*4,y+dy*10+dx*4),
                            (x+dx*10+dy*4,y+dy*10-dx*4)],color))

    def dimension(a,b,pos,vertical=False,edge=False):
        color = GREEN if edge else INK
        def point(v):
            return (pos,v) if vertical else (v,pos)
        direction = -1 if b-a < 62 else 1
        pad = 19 if direction < 0 else 0
        line(*point(a-pad),*point(b+pad),color)
        dx,dy = (0,direction) if vertical else (direction,0)
        arrow(*point(a),dx,dy,color)
        arrow(*point(b),-dx,-dy,color)

    ops.append(("poly",[(L,T),(R,T),(R,B),(L,B)],PAPER))
    for x in cols:
        a = L+x*scale
        if min(a-L,R-a)<14:
            return None
        line(a,T,a,B,GUIDE,1.4)
        line(a,T-5,a,T-62,GREEN,1.6)
        left = x <= width/2
        edge = L if left else R
        line(edge,T-5,edge,T-62,GREEN,1.6)
        dimension(min(edge,a),max(edge,a),T-36,edge=True)
        distance = x if left else Decimal(str(width))-Decimal(str(x))
        text((edge+a)/2,T-73,number(distance),30,GREEN)
    for y in rows:
        b = B-y*scale
        if min(b-T,B-b)<14:
            return None
        line(L,b,R,b,GUIDE,1.4)
        line(R+5,b,R+51,b,GREEN,1.6)
        top = y > height/2
        edge = T if top else B
        line(R+5,edge,R+51,edge,GREEN,1.6)
        dimension(min(edge,b),max(edge,b),R+32,True,True)
        distance = Decimal(str(height))-Decimal(str(y)) if top else y
        text(R+78,(edge+b)/2,number(distance),30,GREEN)
    for x in (L,R):
        line(x,T,x,B,INK,3)
        line(x,B+6,x,B+52)
    for y in (T,B):
        line(L,y,R,y,INK,3)
        line(L-6,y,L-54,y)
    dimension(L,R,B+38)
    dimension(T,B,L-39,True)
    # Horizontal figures stay readable without turning the page.
    ops.append(("poly",[(0,T+h/2-20),(L-3,T+h/2-20),(L-3,T+h/2+20),(0,T+h/2+20)],"#FFFFFF"))
    text(L-40,T+h/2,number(height),25)
    text(L+w/2,B+70,number(width),26)
    text(R+68,B+69,"mm",22)
    if step.get("top_marker"):
        cx = L+w/2
        ops.append(("poly",[(cx,T+7),(cx-14,T+28),(cx+14,T+28)],INK))
    if any(abs(L+x*scale-(L+w/2)) < max(100,len(spec)*11) for x in cols) or any(
            abs(B-y*scale-(T+h/2)) < 60 for y in rows):
        return None
    text(L+w/2,T+h/2-23,face+"   厚 "+number(thickness),23)
    text(L+w/2,T+h/2+17,spec,31,GREEN)
    for hole in holes:
        a,b = L+hole["x"]*scale,B-hole["y"]*scale
        radius = max(7,dia*scale/2)
        if radius>14 or min(a-L,R-a,b-T,B-b) < radius+3:
            return None
        labels.append((a-radius-4,b-radius-4,a+radius+4,b+radius+4))
        ops.append(("circle",a,b,radius))
        line(a-radius-4,b,a+radius+4,b,GREEN)
        line(a,b-radius-4,a,b+radius+4,GREEN)
        side = 1 if a < L+w/2 else -1
        if len(hole["id"]) > 3 or not hole["id"].isascii():
            return None
        center = a+side*(radius+32)
        ops.append(("poly",[(center-25,b-12),(center+25,b-12),
                            (center+25,b+12),(center-25,b+12)],PAPER))
        text(center,b,hole["id"],22)
    for i,(x,y,u,v) in enumerate(labels):
        if min(x,y,W-u,H-v)<0 or any(x<c and u>a and y<d and v>b for a,b,c,d in labels[:i]):
            return None
    return W,H,ops


def svg(scene):
    w,h,ops = scene
    result = [f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="鑽孔尺寸圖，單位 mm" preserveAspectRatio="xMidYMid meet">']
    for op,*args in ops:
        if op == "line":
            x,y,a,b,color,weight = args
            result.append(f'<line x1="{x}" y1="{y}" x2="{a}" y2="{b}" stroke="{color}" stroke-width="{weight}"/>')
        elif op == "text":
            x,y,value,size,color = args
            result.append(f'<text x="{x}" y="{y}" text-anchor="middle" dominant-baseline="central" font-size="{size}" font-weight="600" fill="{color}">{escape(value)}</text>')
        elif op == "circle":
            x,y,r = args
            result.append(f'<circle cx="{x}" cy="{y}" r="{r}" stroke="{GREEN}" stroke-width="3" fill="white"/>')
        else:
            points,color = args
            coords = " ".join(f"{x},{y}" for x,y in points)
            result.append(f'<polygon points="{coords}" fill="{color}"/>')
    return "".join(result)+"</svg>"


def pdf(c, scene, font, x,y,iw,ih):
    w,h,ops = scene
    k = min(iw/w,ih/h)
    if k*21 < 8:
        raise ValueError("尺寸圖太小，請拆步或改用 A3")
    c.saveState()
    c.translate(x+(iw-w*k)/2,y+(ih-h*k)/2)
    c.scale(k,k)
    for op,*args in ops:
        if op == "line":
            a,b,u,v,color,weight = args
            c.setStrokeColor(color)
            c.setLineWidth(weight)
            c.line(a,h-b,u,h-v)
        elif op == "text":
            a,b,value,size,color = args
            c.setFillColor(color)
            c.setFont(font,size)
            c.drawCentredString(a,h-b-size*.35,value)
        elif op == "circle":
            a,b,r = args
            c.setFillColor("#FFFFFF")
            c.setStrokeColor(GREEN)
            c.setLineWidth(3)
            c.circle(a,h-b,r,fill=1)
        else:
            points,color = args
            path = c.beginPath()
            path.moveTo(points[0][0],h-points[0][1])
            for a,b in points[1:]:
                path.lineTo(a,h-b)
            path.close()
            c.setFillColor(color)
            c.drawPath(path,stroke=0,fill=1)
    c.restoreState()
