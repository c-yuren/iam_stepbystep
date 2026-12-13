"""Replay declared stock and operations without a CAD connection."""
from math import isfinite

ACTIONS = {"prepare", "measure", "mark", "cut", "drill", "tap", "orient",
           "assemble", "fasten", "adjust", "inspect", "test"}


def present(value):
    return isinstance(value, str) and value.strip() and "待確認" not in value


def positive(value):
    return type(value) in (int, float) and isfinite(value) and value > 0


def validate_hole(hole):
    if not isinstance(hole, dict) or not present(hole.get("id")):
        return "缺少孔號"
    if not present(hole.get("face")):
        return "缺少加工面"
    if not all(positive(hole.get(k)) for k in ("x", "y", "diameter")):
        return "缺少或無效的 X、Y 孔位或孔徑 (mm)"
    if hole.get("depth") != "through" and not positive(hole.get("depth")):
        return "須指定孔深 (mm) 或 through"


def audit(plan):
    issues = []
    parts = {c["id"]: c for c in plan["components"]}
    required, finished, loose, done = {}, set(), set(), {}
    installed = set()
    locations = set()
    codes = {}

    def block(where, reason):
        issues.append({"at": where, "reason": reason})

    for pid, part in parts.items():
        if not all(present(part.get(k)) for k in ("name", "spec")):
            block(pid, "缺少品名或辨識規格")
        code = part.get("code", pid)
        identity = (part.get("name"), part.get("spec"), part.get("stock"))
        if not present(code) or codes.setdefault(code, identity) != identity:
            block(pid, "相同料號的品名、規格或來料狀態不一致")
        stock = part.get("stock")
        if stock not in ("ready", "raw"):
            block(pid, "未指定來料狀態 ready / raw")
        needs = part.get("required_holes", [])
        if not isinstance(needs, list) or not all(present(x) for x in needs):
            block(pid, "required_holes 必須是孔號清單")
            needs = []
        if len(set(needs)) != len(needs):
            block(pid, "需求孔號重複")
        requirements = part.get("requires", [])
        if not isinstance(requirements, list) or not all(present(x) for x in requirements):
            block(pid, "requires 必須是前置步驟編號清單")
            requirements = []
        if stock == "raw" and not (needs or requirements):
            block(pid, "未加工件缺少加工需求")
        if stock == "ready" and needs:
            block(pid, "成品件仍列有待加工孔")
        specs = part.get("hole_specs", {})
        if not isinstance(specs, dict) or set(specs) != set(needs):
            block(pid, "請提供與需求孔號一致的獨立設計資料 hole_specs")
        required[pid] = (set(needs), set(requirements))

    for s in plan["steps"]:
        sid, op = s["id"], s.get("action", "assemble")
        refs, adds = s.get("uses", []), s.get("add", [])
        if not present(s.get("title")):
            block(sid, "缺少步驟標題")
        if not present(s.get("instructions")) or not present(s.get("check")):
            block(sid, "缺少操作說明或完成檢查")
        tools = s.get("tools")
        if not isinstance(tools, list) or not all(present(t) for t in tools) or (
                op in {"drill", "cut", "tap"} and not tools):
            block(sid, "缺少工具清單或加工工具")
        deps = s.get("after", [])
        if not isinstance(deps, list) or not all(present(d) and d in done for d in deps):
            block(sid, "前置步驟未完成或格式錯誤")
        if op == "drill":
            holes = s.get("holes")
            if len(refs) != 1 or not isinstance(holes, list) or not holes:
                block(sid, "鑽孔須指定一件工件與孔位清單")
            else:
                pid = refs[0]
                board = parts[pid].get("size_mm")
                if not isinstance(board, list) or len(board) != 3 or not all(map(positive, board)):
                    block(sid, f"{pid} 缺少加工時板寬、高、厚 (mm)")
                else:
                    w, h, thickness = board
                    for hole in holes:
                        reason = validate_hole(hole)
                        if reason:
                            block(sid, f"{pid} {reason}")
                            continue
                        hid = hole["id"]
                        key = (pid, hid)
                        r = hole["diameter"] / 2
                        location = (pid, hole["face"], hole["x"], hole["y"])
                        if hid not in required[pid][0] or key in finished:
                            block(sid, f"{pid} {hid} 未列入需求或重複鑽孔")
                        elif location in locations:
                            block(sid, f"{pid} {hid} 同面孔心重複")
                        elif not (r <= hole["x"] <= w-r and r <= hole["y"] <= h-r):
                            block(sid, f"{pid} {hid} 孔超出板面")
                        elif hole["depth"] != "through" and hole["depth"] >= thickness:
                            block(sid, f"{pid} {hid} 盲孔深度須小於板厚")
                        else:
                            locations.add(location)
                            finished.add(key)
                            specs = parts[pid].get("hole_specs")
                            expected = specs.get(hid) if isinstance(specs, dict) else None
                            for field in ("face", "x", "y", "diameter", "depth"):
                                if not isinstance(expected, dict) or expected.get(field) != hole[field]:
                                    block(sid, f"{pid} {hid} {field} 與設計要求不符")
        for pid in adds:
            needs, requirements = required[pid]
            missing = sorted(k for k in needs if (pid, k) not in finished)
            if missing:
                block(sid, f"{pid} 安裝前缺少鑽孔 " + ", ".join(missing))
            for dep in sorted(requirements):
                if dep not in done or pid not in done[dep]:
                    block(sid, f"{pid} 未完成指定前置作業 {dep}")
        installed.update(adds)
        if op == "fasten":
            if not set(refs) <= installed:
                block(sid, "鎖附對象尚未安裝")
            if s.get("stage") == "temporary":
                loose.update(refs)
            elif s.get("stage") == "final":
                loose.difference_update(refs)
            else:
                block(sid, "鎖附須指定 temporary / final")
        done[sid] = refs
    for pid in sorted(loose):
        block(pid, "暫鎖後尚未終鎖")
    return issues
