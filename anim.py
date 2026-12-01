"""Read a downloaded Roblox animation (.rbxm, binary) into per-joint tracks the viewer can play.
No Qt in here so it can be tested on its own (see test_core.py)."""
import struct

ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"
EASING_STYLE = {0: "Linear", 1: "Constant", 2: "Elastic", 3: "Cubic", 4: "Bounce", 5: "CubicV2"}
EASING_DIR = {0: "In", 1: "Out", 2: "InOut"}


class AnimError(Exception):
    pass


def lz4_block(src, size):
    out, i = bytearray(), 0
    while i < len(src):
        token = src[i]
        i += 1
        n = token >> 4
        if n == 15:
            while True:
                b = src[i]
                i += 1
                n += b
                if b != 255:
                    break
        out += src[i:i + n]
        i += n
        if i >= len(src):
            break
        off = src[i] | src[i + 1] << 8
        i += 2
        m = token & 15
        if m == 15:
            while True:
                b = src[i]
                i += 1
                m += b
                if b != 255:
                    break
        m += 4
        start = len(out) - off
        if off <= 0 or start < 0:
            raise AnimError("corrupt LZ4 data")
        for k in range(m):  # byte by byte: copies may overlap themselves
            out.append(out[start + k])
    if len(out) != size:
        raise AnimError("LZ4 size mismatch")
    return bytes(out)


def _interleaved(buf, p, n):
    """n big-endian u32s stored as 4 byte planes -> list of ints."""
    planes = [buf[p + k * n:p + (k + 1) * n] for k in range(4)]
    return [planes[0][i] << 24 | planes[1][i] << 16 | planes[2][i] << 8 | planes[3][i] for i in range(n)]


def _zigzag(v):
    return (v >> 1) ^ -(v & 1)


def _rbxfloat(v):
    return struct.unpack("<f", struct.pack("<I", ((v >> 1) | (v << 31)) & 0xFFFFFFFF))[0]


def _rot_from_id(i):
    """Axis-aligned rotation ids (0x02..0x23) -> row-major 3x3."""
    axes = [(1, 0, 0), (0, 1, 0), (0, 0, 1), (-1, 0, 0), (0, -1, 0), (0, 0, -1)]
    a, b = divmod(i - 1, 6)
    x, y = axes[a], axes[b]  # right and up vectors (columns)
    z = (x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0])
    return [x[0], y[0], z[0], x[1], y[1], z[1], x[2], y[2], z[2]]


def read_rbxm(data):
    """-> {referent: {"class", "props", "parent"}} for a binary .rbxm (only the property types animations use)."""
    if not data.startswith(b"<roblox!"):
        raise AnimError("not a binary .rbxm (XML animations aren't supported)")
    p, inst, classes = 32, {}, {}
    while p + 16 <= len(data):
        name = data[p:p + 4].rstrip(b"\0")
        clen, ulen = struct.unpack_from("<II", data, p + 4)
        p += 16
        if clen:
            raw = data[p:p + clen]
            p += clen
            if raw.startswith(ZSTD_MAGIC):
                raise AnimError("this file uses zstd compression, which the previewer can't read yet")
            body = lz4_block(raw, ulen)
        else:
            body = data[p:p + ulen]
            p += ulen
        if name == b"END":
            break
        q = 0
        if name == b"INST":
            cid, sl = struct.unpack_from("<iI", body, 0)
            cname = body[8:8 + sl].decode("utf-8", "replace")
            q = 8 + sl + 1
            n, = struct.unpack_from("<I", body, q)
            refs, acc = [], 0
            for v in _interleaved(body, q + 4, n):
                acc += _zigzag(v)
                refs.append(acc)
            classes[cid] = refs
            for r in refs:
                inst[r] = {"class": cname, "props": {}, "types": {}, "parent": None, "children": []}
        elif name == b"PROP":
            cid, sl = struct.unpack_from("<iI", body, 0)
            pname = body[8:8 + sl].decode("utf-8", "replace")
            q = 8 + sl
            ptype = body[q]
            q += 1
            refs = classes.get(cid, [])
            n = len(refs)
            vals = None
            if ptype == 0x01:  # String
                vals = []
                for _ in range(n):
                    L, = struct.unpack_from("<I", body, q)
                    vals.append(body[q + 4:q + 4 + L].decode("utf-8", "replace"))
                    q += 4 + L
            elif ptype == 0x02:  # Bool
                vals = [b != 0 for b in body[q:q + n]]
            elif ptype == 0x03:  # Int32
                vals = [_zigzag(v) for v in _interleaved(body, q, n)]
            elif ptype == 0x04:  # Float32
                vals = [_rbxfloat(v) for v in _interleaved(body, q, n)]
            elif ptype == 0x05:  # Float64
                vals = list(struct.unpack_from(f"<{n}d", body, q))
            elif ptype == 0x1B:  # Int64 (IntValue.Value): 8 interleaved big-endian byte planes, zigzag
                planes = [body[q + k * n:q + (k + 1) * n] for k in range(8)]
                vals = [_zigzag(int.from_bytes(bytes(pl[i] for pl in planes), "big")) for i in range(n)]
            elif ptype == 0x12:  # Enum
                vals = _interleaved(body, q, n)
            elif ptype == 0x0E:  # Vector3
                xyz = [[_rbxfloat(v) for v in _interleaved(body, q + k * 4 * n, n)] for k in range(3)]
                vals = [list(v) for v in zip(*xyz)]
            elif ptype == 0x13:  # Referent
                vals, acc = [], 0
                for v in _interleaved(body, q, n):
                    acc += _zigzag(v)
                    vals.append(acc)
            elif ptype in (0x10, 0x11):  # CFrame / Quaternion-CFrame
                rots = []
                for _ in range(n):
                    rid = body[q]
                    q += 1
                    if rid == 0:
                        if ptype == 0x10:
                            rots.append(list(struct.unpack_from("<9f", body, q)))
                            q += 36
                        else:
                            qx, qy, qz, qw = struct.unpack_from("<4f", body, q)
                            q += 16
                            rots.append([1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy - qz * qw), 2 * (qx * qz + qy * qw),
                                         2 * (qx * qy + qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz - qx * qw),
                                         2 * (qx * qz - qy * qw), 2 * (qy * qz + qx * qw), 1 - 2 * (qx * qx + qy * qy)])
                    else:
                        rots.append(_rot_from_id(rid))
                xyz = [[_rbxfloat(v) for v in _interleaved(body, q + k * 4 * n, n)] for k in range(3)]
                vals = [[xyz[0][i], xyz[1][i], xyz[2][i], *rots[i]] for i in range(n)]
            if vals is not None:
                for r, v in zip(refs, vals):
                    inst[r]["props"][pname] = v
                    inst[r]["types"][pname] = ptype
        elif name == b"PRNT":
            n, = struct.unpack_from("<I", body, 1)
            kids, par, acc = [], [], 0
            for v in _interleaved(body, 5, n):
                acc += _zigzag(v)
                kids.append(acc)
            acc = 0
            for v in _interleaved(body, 5 + 4 * n, n):
                acc += _zigzag(v)
                par.append(acc)
            for k, pr in zip(kids, par):
                if k in inst:
                    inst[k]["parent"] = pr if pr in inst else None
                    if pr in inst:
                        inst[pr]["children"].append(k)
    return inst


def _slim(o):
    """Like the vault's rbxl_read.py: floats to 6 significant digits, Pose defaults dropped."""
    if isinstance(o, float):
        if o == 0 or o != o or o in (float("inf"), float("-inf")):
            return o
        r = float(f"{o:.6g}")
        return 0.0 if abs(r) < 1e-6 else r
    if isinstance(o, list):
        return [_slim(x) for x in o]
    if isinstance(o, dict):
        if o.get("c") == "Pose" and "p" in o:
            p = o["p"]
            if p.get("Weight") == 1.0:
                p.pop("Weight")
            for k in ("EasingStyle", "EasingDirection"):
                if p.get(k) == ["EV", 0]:
                    p.pop(k)
        return {k: _slim(v) for k, v in o.items()}
    return o


# internal properties rbxl_read.py leaves out (shortcut: attributes are dropped too, not written as "a")
_VFX_DROP = {"Name", "Tags", "AttributesSerialize", "SourceAssetId", "UniqueId", "HistoryId", "Capabilities",
             "DefinesCapabilities"}


def to_vfx_json(data, source, place, saved_at, extra=None):
    """Animation bytes -> the vault's claude-vfx/1 JSON (what rbxl_read.py / vfx_save.luau write):
    the KeyframeSequence tree nested as in Studio, {"c": class, "n": name, "p": props, "k": children}."""
    inst = read_rbxm(data)
    seqs = [r for r, i in inst.items() if i["class"] == "KeyframeSequence"]
    if not seqs:
        decode(data)  # raises the same clear error (curve animation / no KeyframeSequence)
    stats = {}

    def node(ref):
        i = inst[ref]
        stats[i["class"]] = stats.get(i["class"], 0) + 1
        n = {"c": i["class"], "n": i["props"].get("Name", "?"), "p": {}}
        for k, v in i["props"].items():
            t = i["types"][k]
            if k in _VFX_DROP or t == 0x13:  # referents can't point outside the file
                continue
            n["p"][k] = (["CF", v] if t in (0x10, 0x11) else ["EV", v] if t == 0x12
                         else ["V3", *v] if t == 0x0E else v)
        kids = [node(c) for c in i["children"]]
        if kids:
            n["k"] = kids
        return n

    tree = node(seqs[0])
    return _slim({"format": "claude-vfx/1", "source": source, "place": place, "savedAt": saved_at,
                  "pivot": ["CF", [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1]], "stats": stats, "assets": {},
                  "extra": extra, "tree": tree})


def decode(data):
    """Animation bytes -> {"length", "loop", "priority", "joints": {"Parent>Part": [[t, cf12, style, dir], ...]}}.
    cf12 = x, y, z, then the 3x3 rotation row-major (the Pose's CFrame = the joint's Transform)."""
    inst = read_rbxm(data)
    kids = {}
    for r, i in inst.items():
        kids.setdefault(i["parent"], []).append(r)
    seqs = [r for r, i in inst.items() if i["class"] == "KeyframeSequence"]
    if not seqs:
        if any(i["class"] == "CurveAnimation" for i in inst.values()):
            raise AnimError("this is a curve animation; the previewer only plays keyframe animations so far")
        raise AnimError("no KeyframeSequence in this file")
    seq = inst[seqs[0]]
    joints = {}

    def walk(ref, parent_name, t):
        for c in kids.get(ref, []):
            i = inst[c]
            if i["class"] != "Pose":
                continue
            name, pr = i["props"].get("Name", ""), i["props"]
            if parent_name and "CFrame" in pr:
                joints.setdefault(f"{parent_name}>{name}", []).append(
                    [t, [round(x, 6) for x in pr["CFrame"]],
                     EASING_STYLE.get(pr.get("EasingStyle", 0), "Linear"), EASING_DIR.get(pr.get("EasingDirection", 0), "In")])
            walk(c, name, t)

    length = 0.0
    for k in kids.get(seqs[0], []):
        if inst[k]["class"] == "Keyframe":
            t = float(inst[k]["props"].get("Time", 0.0))
            length = max(length, t)
            walk(k, "", t)
    for track in joints.values():
        track.sort(key=lambda e: e[0])
    return {"length": length, "loop": bool(seq["props"].get("Loop", False)),
            "priority": seq["props"].get("Priority", 0), "joints": joints}
