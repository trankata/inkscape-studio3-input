#!/usr/bin/env python3
"""Silhouette Studio (.studio3) вход за Inkscape.

- Векторните контури се добавят винаги (точни, от файла).
- Обект, който реферира картинка с бял фон (стикер/клипарт), получава
  картинката в пълна резолюция, подрязана по контура си.
- Ако в документа има и снимка без фон (full-bleed), цялата композиция
  се показва от вграденото превю, за да не се разминава с контура.
"""
import os
import shutil
import tempfile
import base64
import struct
import json
import re
import math

import warnings
import inkex
from inkex.extensions import InputExtension

SIG = b'\x89PNG\r\n\x1a\n'
END = b'IEND\xaeB`\x82'


# ---------- геометрия ----------

def path_data(path, digits=3):
    f = lambda n: round(n, digits)
    parts = []
    for sp in path.get("subpaths", []):
        pts = sp.get("points", [])
        if not pts:
            continue
        parts.append("M%s %s" % (f(pts[0]["x"]), f(pts[0]["y"])))
        def seg(a, b):
            if not a.get("out") and not b.get("in"):
                return "L%s %s" % (f(b["x"]), f(b["y"]))
            c1 = (a["x"] + a["out"][0], a["y"] + a["out"][1]) if a.get("out") else (a["x"], a["y"])
            c2 = (b["x"] + b["in"][0], b["y"] + b["in"][1]) if b.get("in") else (b["x"], b["y"])
            return "C%s %s %s %s %s %s" % (f(c1[0]), f(c1[1]), f(c2[0]), f(c2[1]), f(b["x"]), f(b["y"]))
        for i in range(1, len(pts)):
            parts.append(seg(pts[i - 1], pts[i]))
        if sp.get("closed"):
            if len(pts) > 1 and (pts[-1].get("out") or pts[0].get("in")):
                parts.append(seg(pts[-1], pts[0]))
            parts.append("Z")
    return "".join(parts)


def bbox_of(path):
    pts = [p for sp in (path or {}).get("subpaths", []) for p in sp.get("points", [])]
    if not pts:
        return None
    xs = [p["x"] for p in pts]; ys = [p["y"] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


# ---------- изображения ----------

def min_area_rect(pts):
    best = None
    for i in range(0, 720):
        th = math.radians(i * 0.25)
        c, sn = math.cos(th), math.sin(th)
        xs = [p[0] * c + p[1] * sn for p in pts]
        ys = [-p[0] * sn + p[1] * c for p in pts]
        w = max(xs) - min(xs); h = max(ys) - min(ys)
        if best is None or w * h < best[0]:
            best = (w * h, th, w, h, min(xs), min(ys))
    _, th, w, h, xmin, ymin = best
    return th, w, h, xmin, ymin


def frame_rect(pts):
    """Рамка: ъгъл в [0,180), ширина = дългата страна, котва = ъгъл на проекцията."""
    th, rw, rh, xmin, ymin = min_area_rect(pts)
    if rw < rh:
        th += math.pi / 2
    while th >= math.pi:
        th -= math.pi
    while th < 0:
        th += math.pi
    c, sn = math.cos(th), math.sin(th)
    xs = [p[0] * c + p[1] * sn for p in pts]
    ys = [-p[0] * sn + p[1] * c for p in pts]
    return th, max(xs) - min(xs), max(ys) - min(ys), min(xs), min(ys)


def fill_colour(d, record_offset):
    """Плътният цвят на обекта (RGBA в block A), или None."""
    try:
        s0 = struct.unpack_from('<Q', d, 0x10)[0]
        sec = d[0x400:0x400 + s0]
        rec = sec[record_offset:]
        size = struct.unpack_from('<I', rec, 2)[0]
        body = rec[5:5 + size - 4]
    except Exception:
        return None
    i = 0
    while i < len(body) - 8:
        try:
            n = struct.unpack_from('<I', body, i)[0]
        except Exception:
            break
        if 2 <= n <= 32 and i + 4 + n < len(body) and re.fullmatch(rb'[ -~]+', body[i + 4:i + 4 + n]):
            t = body[i + 4 + n]
            if t == 5:
                ln = struct.unpack_from('<I', body, i + 5 + n)[0]
                if ln < 4096:
                    i += 9 + n + ln
                    continue
            if t == 1 and i + 5 + n + 16 <= len(body):
                r, g, b, a = struct.unpack_from('<4f', body, i + 5 + n)
                if all(0 <= v <= 1.0001 for v in (r, g, b, a)) and a > 0.02:
                    col = "#%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255))
                    return (col, a)
            i += 5 + n
            continue
        i += 1
    return None


def preview_fit(png, shapes):
    """Превю -> (numpy rgb, (мащаб, отместване)) за сверка на ориентацията."""
    try:
        import numpy as np
        from io import BytesIO
        from PIL import Image
    except Exception:
        return None, None
    ib = ink_bbox("png", png)
    if not ib:
        return None, None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            arr = np.asarray(Image.open(BytesIO(png)).convert("RGB")).astype(float)
    except Exception:
        return None, None
    boxes = [bbox_of(s.get("path")) for s in shapes]
    boxes = [b for b in boxes if b]
    if not boxes:
        return None, None
    ix0, iy0, ix1, iy1 = ib
    iw, ih = ix1 - ix0, iy1 - iy0
    bx0 = min(b[0] for b in boxes); by0 = min(b[1] for b in boxes)
    bx1 = max(b[2] for b in boxes); by1 = max(b[3] for b in boxes)
    if iw <= 0 or ih <= 0 or bx1 <= bx0 or by1 <= by0:
        return None, None
    sc = (bx1 - bx0) / iw if iw >= ih else (by1 - by0) / ih
    return arr, (1.0 / sc, (bx0 + bx1) / 2.0 - (ix0 + iw / 2.0) * sc,
                 (by0 + by1) / 2.0 - (iy0 + ih / 2.0) * sc)


def group_angles(d):
    """Ъгли на груповите трансформации в документа: [(отместване, ъгъл rad)]."""
    try:
        s0 = struct.unpack_from('<Q', d, 0x10)[0]
        sec = d[0x400:0x400 + s0]
    except Exception:
        return []
    out = []
    for p in range(13, len(sec) - 40):
        try:
            m = struct.unpack_from('<9f', sec, p)
        except Exception:
            break
        if abs(m[6]) > 1e-6 or abs(m[7]) > 1e-6 or abs(m[8] - 1) > 1e-6:
            continue
        sc = math.hypot(m[0], m[3])
        if abs(sc - 1.0) > 1e-3:
            continue
        if abs(m[0] * m[4] - m[3] * m[1] - 1.0) > 1e-3:
            continue
        ang = math.atan2(m[3], m[0])
        if abs(ang) > 0.05:
            out.append((p, ang))
    return out


def sh_signature(sh):
    m = sh.get("matrix") or [0, 0, 0, 0, 0, 0]
    n = sum(len(sp.get("points", [])) for sp in (sh.get("path") or {}).get("subpaths", []))
    return (round(m[0], 4), round(m[1], 4), round(m[3], 4), round(m[4], 4), n)


def object_size(d, record_offset):
    """Размерът на обекта на страницата от 65-те байта (полуразмери), или None."""
    try:
        s0 = struct.unpack_from('<Q', d, 0x10)[0]
        sec = d[0x400:0x400 + s0]
        size = struct.unpack_from('<I', sec, record_offset + 2)[0]
        a_end = record_offset + 2 + size
        ext = struct.unpack_from('<4f', sec, a_end + 44)
        w = 2 * abs(ext[0]); h = 2 * abs(ext[3])
        if 0.5 < w < 2000 and 0.5 < h < 2000:
            return (w, h)
    except Exception:
        return None
    return None


def instance_matrices(d):
    """Матриците на копията (групите): [(отместване, 9 float)] по ред във файла."""
    try:
        s0 = struct.unpack_from('<Q', d, 0x10)[0]
        sec = d[0x400:0x400 + s0]
    except Exception:
        return []
    out = []
    for p in range(13, len(sec) - 40):
        try:
            m = struct.unpack_from('<9f', sec, p)
        except Exception:
            break
        if not all(math.isfinite(v) for v in m):
            continue
        if abs(m[6]) > 1e-6 or abs(m[7]) > 1e-6 or abs(m[8] - 1) > 1e-6:
            continue
        if abs(math.hypot(m[0], m[1]) - 1.0) > 1e-3:
            continue
        if abs(m[0] - m[4]) > 1e-3 or abs(m[1] + m[3]) > 1e-3:
            continue
        if abs(m[0] - 1) < 1e-4 and abs(m[1]) < 1e-4:
            continue
        out.append((p, m))
    return out


def _bez(p0, p1, p2, p3, t):
    u = 1 - t
    return (u*u*u*p0[0] + 3*u*u*t*p1[0] + 3*u*t*t*p2[0] + t*t*t*p3[0],
            u*u*u*p0[1] + 3*u*u*t*p1[1] + 3*u*t*t*p2[1] + t*t*t*p3[1])


def _extrema(a, b, c):
    """Корени на производната на 1D кубична крива (a,b,c са коефициентите на t^3,t^2,t)."""
    out = []
    A = 3*a; B = 2*b; C = c
    if abs(A) < 1e-12:
        if abs(B) > 1e-12:
            out.append(-C / B)
    else:
        disc = B*B - 4*A*C
        if disc >= 0:
            sq = math.sqrt(disc)
            out.append((-B + sq) / (2*A)); out.append((-B - sq) / (2*A))
    return [t for t in out if 0 < t < 1]


def frame_bbox(shape, G):
    """Точен обхват на контура в координатите на копието (с кривите)."""
    gi = [G[0], G[1], G[2], G[3], G[4], G[5]]
    det = gi[0]*gi[4] - gi[1]*gi[3]
    if abs(det) < 1e-12:
        return None
    ia, ib = gi[4]/det, -gi[1]/det
    ic, idd = -gi[3]/det, gi[0]/det
    ie = -(ia*gi[2] + ib*gi[5]); iff = -(ic*gi[2] + idd*gi[5])

    def pt(x, y):
        return (ia*x + ib*y + ie, ic*x + idd*y + iff)

    def vec(dx, dy):
        return (ia*dx + ib*dy, ic*dx + idd*dy)

    xs, ys = [], []
    for sp in (shape.get("path") or {}).get("subpaths", []):
        pts = sp.get("points") or []
        if not pts:
            continue
        n = len(pts)
        base = [pt(p["x"], p["y"]) for p in pts]
        for p in base:
            xs.append(p[0]); ys.append(p[1])
        last = n if sp.get("closed") else n - 1
        for i in range(last):
            a = pts[i]; b2 = pts[(i + 1) % n]
            pa = base[i]; pb = base[(i + 1) % n]
            ha = a.get("out"); hb = b2.get("in")
            c1 = (pa[0] + vec(*ha)[0], pa[1] + vec(*ha)[1]) if ha else pa
            c2 = (pb[0] + vec(*hb)[0], pb[1] + vec(*hb)[1]) if hb else pb
            for dim, arr in ((0, xs), (1, ys)):
                p0, p1, p2, p3 = pa[dim], c1[dim], c2[dim], pb[dim]
                a3 = -p0 + 3*p1 - 3*p2 + p3
                a2 = 3*p0 - 6*p1 + 3*p2
                a1 = -3*p0 + 3*p1
                for t in _extrema(a3, a2, a1):
                    arr.append(_bez(pa, c1, c2, pb, t)[dim])
    if not xs or not ys:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def image_transform(shape, G, iw, ih):
    """Матрица картинка->страница по правилото: G · обхват(G⁻¹ · контур)."""
    bb = frame_bbox(shape, G)
    if not bb:
        return None
    xmin, ymin, xmax, ymax = bb
    if xmax - xmin <= 1e-6 or ymax - ymin <= 1e-6:
        return None
    # понякога картинката е по-голяма от контура и се подрязва от него:
    # размерът ѝ тогава е 2× мащаба в собствената матрица на обекта
    _mat = shape.get("matrix") or []
    if len(_mat) >= 5:
        _sw = 2.0 * abs(_mat[0]); _sh = 2.0 * abs(_mat[4])
        _fw = xmax - xmin; _fh = ymax - ymin
        if 0.5 * _fw < _sw < 4.0 * _fw and 0.5 * _fh < _sh < 4.0 * _fh:
            _cx = (xmin + xmax) / 2.0; _cy = (ymin + ymax) / 2.0
            xmin = _cx - _sw / 2.0; xmax = _cx + _sw / 2.0
            ymin = _cy - _sh / 2.0; ymax = _cy + _sh / 2.0
    sx = (xmax - xmin) / float(iw)
    sy = (ymax - ymin) / float(ih)
    # S: картинка (px) -> рамка, после G
    # SVG ред: matrix(a,b,c,d,e,f), където x' = a*u + c*v + e, y' = b*u + d*v + f
    return [G[0]*sx, G[3]*sx, G[1]*sy, G[4]*sy,
            G[0]*xmin + G[1]*ymin + G[2], G[3]*xmin + G[4]*ymin + G[5]]


def _point_records(block):
    """The per-point records of the local outline embedded in block A.

    Each point is: 01 <type> 00 00 00, anchor (x,y), two handle flags (each
    optionally followed by a relative handle x,y), then 3 trailer bytes.
    <type> + 1 is the total record size, which doubles as a checksum.
    """
    out = []
    n = len(block)
    for s in range(5, n - 8):
        if block[s] != 1 or block[s + 2:s + 5] != b'\x00\x00\x00':
            continue
        t = block[s + 1]
        if t not in (0x11, 0x19, 0x21):
            continue
        q = s + 5
        try:
            x, y = struct.unpack_from('<ff', block, q)
            q += 8
            for _ in range(2):
                fl = block[q]
                q += 1
                if fl not in (0, 1):
                    raise ValueError
                if fl:
                    q += 8
            q += 3
        except Exception:
            continue
        if q - s == t + 1:
            out.append((x, y))
    return out


def _fit_affine(src, dst):
    """Least-squares affine x'=a*x+b*y+tx, y'=c*x+d*y+ty; None if poor fit."""
    n = len(src)
    if n < 3 or n != len(dst):
        return None
    mx = sum(p[0] for p in src) / n
    my = sum(p[1] for p in src) / n
    Xm = sum(p[0] for p in dst) / n
    Ym = sum(p[1] for p in dst) / n
    sxx = sxy = syy = 0.0
    bx1 = bx2 = by1 = by2 = 0.0
    for (x, y), (X, Y) in zip(src, dst):
        dx = x - mx
        dy = y - my
        dX = X - Xm
        dY = Y - Ym
        sxx += dx * dx
        sxy += dx * dy
        syy += dy * dy
        bx1 += dx * dX
        bx2 += dy * dX
        by1 += dx * dY
        by2 += dy * dY
    det = sxx * syy - sxy * sxy
    if abs(det) < 1e-18:
        return None
    a = (bx1 * syy - bx2 * sxy) / det
    b = (-bx1 * sxy + bx2 * sxx) / det
    c = (by1 * syy - by2 * sxy) / det
    d = (-by1 * sxy + by2 * sxx) / det
    tx = Xm - a * mx - b * my
    ty = Ym - c * mx - d * my
    for (x, y), (X, Y) in zip(src, dst):
        if abs(a * x + b * y + tx - X) > 0.5 or \
           abs(c * x + d * y + ty - Y) > 0.5:
            return None
    return [a, b, tx, c, d, ty]


def pattern_matrix(d, record_offset, ref_name):
    """3x3 fill-pattern matrix (image pixels -> local object frame), row major.

    It sits 56 bytes into the fill block that follows the image reference
    (12 zero bytes after the reference string), e.g. [2/W,0,-1; 0,2/H,-1].
    """
    try:
        s0 = struct.unpack_from('<Q', d, 0x10)[0]
        sec = d[0x400:0x400 + s0]
        rec = sec[record_offset:]
        size = struct.unpack_from('<I', rec, 2)[0]
        block = rec[1:2 + size]
    except Exception:
        return None
    key = str(ref_name).encode('utf-8', 'replace')
    starts = []
    pos = 0
    while True:
        pos = block.find(key, pos)
        if pos < 0:
            break
        starts.append(pos + len(key) + 12)
        pos += 1
    # fallback: the fill block always starts with 08 00 04 00 00 80 3f
    sig = b'\x08\x00\x04\x00\x00\x80\x3f'
    pos = 0
    while True:
        pos = block.find(sig, pos)
        if pos < 0:
            break
        starts.append(pos)
        pos += 1
    for p in starts:
        if p + 92 > len(block) or block[p:p + 2] != b'\x08\x00':
            continue
        m = struct.unpack_from('<9f', block, p + 56)
        if not all(math.isfinite(v) for v in m):
            continue
        if abs(m[6]) > 1e-4 or abs(m[7]) > 1e-4 or abs(m[8] - 1) > 1e-4:
            continue
        if abs(m[0]) + abs(m[3]) < 1e-9 or abs(m[1]) + abs(m[4]) < 1e-9:
            continue
        return list(m)
    return None


def fill_placement(d, record_offset, shape, ref_name, dims=None):
    """Image -> page SVG matrix (a,b,c,d,e,f).

    The object stores its outline twice: a local copy inside block A (the
    original traced geometry) and the current page outline in block P.  The
    fill pattern is defined in local coordinates, so the image's placement is
    T * P where T maps the local points onto the page points and P is the
    3x3 pattern matrix.  (The 65-byte matrix is only an older reference
    transform and is not the live placement.)
    """
    try:
        s0 = struct.unpack_from('<Q', d, 0x10)[0]
        sec = d[0x400:0x400 + s0]
        size = struct.unpack_from('<I', sec, record_offset + 2)[0]
        block = sec[record_offset + 1:record_offset + 2 + size]
    except Exception:
        return None
    local = _point_records(block)
    page = [(p['x'], p['y']) for sp in (shape.get('path') or {}).get('subpaths', [])
            for p in sp.get('points', [])]
    if len(local) < 3 or len(page) != len(local):
        # a stray point record may precede the outline; keep the tail
        if len(local) >= len(page) >= 3:
            local = local[-len(page):]
        else:
            return None
    pm = pattern_matrix(d, record_offset, ref_name)
    if pm is None and dims and dims[0] > 0 and dims[1] > 0:
        # различен вид блок за запълване: търсим нормализирана матрица
        # [±2/W,0,∓1; 0,±2/H,∓1] в тялото на обекта
        _iw, _ih = float(dims[0]), float(dims[1])
        for _p in range(0, len(block) - 36):
            _m9 = struct.unpack_from('<9f', block, _p)
            if not all(math.isfinite(v) for v in _m9):
                continue
            if abs(_m9[6]) > 1e-4 or abs(_m9[7]) > 1e-4 or abs(_m9[8] - 1) > 1e-4:
                continue
            if abs(abs(_m9[0]) - 2.0 / _iw) < 0.02 * 2.0 / _iw and \
               abs(abs(_m9[4]) - 2.0 / _ih) < 0.02 * 2.0 / _ih and \
               abs(abs(_m9[2]) - 1.0) < 0.02 and abs(abs(_m9[5]) - 1.0) < 0.02:
                pm = list(_m9)
                break
    if pm is None:
        return None
    T = _fit_affine(local, page)
    if T is None:
        return None
    a, b, tx, c, dd, ty = T
    p0, p1, p2, p3, p4, p5, p6, p7, p8 = pm
    if abs(p6) > 1e-4 or abs(p7) > 1e-4 or abs(p8 - 1) > 1e-4:
        return None
    # An identity pattern means the image is already in the object's local
    # (pixel) coordinates.  When T maps the image pixels onto the frame size,
    # T itself is the exact placement (this keeps e.g. an even white margin
    # inside an offset cut line); otherwise keep the old image-fit path.
    if abs(p0 - 1) < 1e-4 and abs(p1) < 1e-4 and abs(p2) < 1e-4 and \
       abs(p3) < 1e-4 and abs(p4 - 1) < 1e-4 and abs(p5) < 1e-4:
        if dims and dims[0] > 0 and dims[1] > 0:
            _bb = bbox_of(shape.get("path"))
            if _bb:
                _fw = _bb[2] - _bb[0]; _fh = _bb[3] - _bb[1]
                _xs = [a * u + b * v + tx for u in (0, dims[0]) for v in (0, dims[1])]
                _ys = [c * u + dd * v + ty for u in (0, dims[0]) for v in (0, dims[1])]
                _sw = max(_xs) - min(_xs); _sh = max(_ys) - min(_ys)
                _mat = shape.get("matrix") or []
                _same = len(_mat) >= 6 and all(
                    abs(_t - _m) < 1e-3 * (1.0 + abs(_m))
                    for _t, _m in zip((a, b, tx, c, dd, ty), _mat[:6])
                ) if False else None
                # приемаме T само ако обектът не е местен от създаването си
                # (T съвпада със записаната матрица) и рамката съвпада по размер
                if len(_mat) >= 6:
                    _vals = (a, b, tx, c, dd, ty)
                    _same = all(abs(_t - _m) < 1e-3 * (1.0 + abs(_m))
                                for _t, _m in zip(_vals, _mat[:6]))
                if _same and _fw > 0 and _fh > 0 and \
                   0.85 <= _sw / _fw <= 1.15 and 0.85 <= _sh / _fh <= 1.15:
                    return [a, c, b, dd, tx, ty]
        return None
    # Понякога шаблонът е в пикселни единици (мащаб ~1, отместване ±W/2),
    # а локалният контур е нормализиран в [-1,1] — тогава го нормализираме.
    if dims and (abs(p0) > 0.1 or abs(p4) > 0.1) and dims[0] > 0 and dims[1] > 0:
        sx = 2.0 / float(dims[0]); sy = 2.0 / float(dims[1])
        p0 *= sx; p1 *= sx; p2 *= sx
        p3 *= sy; p4 *= sy; p5 *= sy
    return [a * p0 + b * p3, c * p0 + dd * p3,
            a * p1 + b * p4, c * p1 + dd * p4,
            a * p2 + b * p5 + tx, c * p2 + dd * p5 + ty]


def mostly_off_page(tr6, iw, ih, page_w, page_h):
    """Дали правоъгълникът на картинката е основно извън страницата."""
    if not page_w or not page_h:
        return False
    a, b, c, d, e, f = tr6
    xs, ys = [], []
    for u, v in ((0, 0), (iw, 0), (iw, ih), (0, ih)):
        xs.append(a * u + c * v + e)
        ys.append(b * u + d * v + f)
    x0, x1 = min(xs), max(xs); y0, y1 = min(ys), max(ys)
    area = max(1e-9, (x1 - x0) * (y1 - y0))
    ox = max(0.0, min(x1, page_w) - max(x0, 0.0))
    oy = max(0.0, min(y1, page_h) - max(y0, 0.0))
    return (ox * oy) / area < 0.10


def jpeg_len(b, start):
    i = start + 2
    while i < len(b) - 1:
        if b[i] != 0xFF:
            i += 1
            continue
        m = b[i + 1]
        if m == 0xD9:
            return i + 2 - start
        if m == 0xDA:
            i += 2
            while i < len(b) - 1:
                if b[i] == 0xFF and b[i + 1] == 0xD9:
                    return i + 2 - start
                if b[i] == 0xFF and (b[i + 1] == 0 or 0xD0 <= b[i + 1] <= 0xD7):
                    i += 2
                    continue
                i += 1
            return len(b) - start
        ln = struct.unpack_from('>H', b, i + 2)[0]
        if ln < 2:
            return len(b) - start
        i += 2 + ln
    return len(b) - start


def _key(blob_ctx, at):
    head = blob_ctx[max(0, at - 700):at]
    k = re.search(rb'[0-9a-f]{32}', head)
    if k:
        return ("hex", k.group(0).decode())
    n = re.search(rb'[0-9A-Za-z_.\-]{0,90}[0-9A-Za-z_\-]\.(?:jpg|png)_\d+', head)
    if n:
        return ("name", n.group(0).decode('latin1'))
    return None


def _img_name(sec, a):
    """Име на изображението (напр. 'Горно.tiff_3751090771') преди данните му."""
    try:
        win = sec[max(0, a - 400):a]
        hits = re.findall(rb'[0-9A-Za-z_.\-\x80-\xff]{2,120}_\d{5,}', win)
        if hits:
            return hits[-1].decode('utf-8', 'replace')
    except Exception:
        pass
    return None


def store_images(d):
    out = []
    try:
        s0, s1 = struct.unpack_from('<2Q', d, 0x10)
        sec = d[0x400 + s0:0x400 + s0 + s1]
        i = 0
        while True:
            a = sec.find(SIG, i)
            if a < 0:
                break
            b = sec.find(END, a)
            if b < 0:
                break
            out.append(dict(kind="png", blob=sec[a:b + 8], key=_key(sec, a),
                            name=_img_name(sec, a)))
            i = b + 8
        p = 0
        while True:
            a = sec.find(b'\xff\xd8\xff', p)
            if a < 0:
                break
            n = jpeg_len(sec, a)
            if n <= 0:
                break
            out.append(dict(kind="jpeg", blob=sec[a:a + n], key=_key(sec, a),
                            name=_img_name(sec, a)))
            p = a + max(n, 3)
    except Exception:
        pass
    return out


def shape_refs(d, shapes):
    refs = {}
    try:
        s0 = struct.unpack_from('<Q', d, 0x10)[0]
        sec = d[0x400:0x400 + s0]
        offs = sorted(s["recordOffset"] for s in shapes)
        for i, off in enumerate(offs):
            end = offs[i + 1] if i + 1 < len(offs) else len(sec)
            body = sec[off:end]
            k = re.search(rb'[0-9a-f]{32}', body[:400])
            n = re.search(rb'[0-9A-Za-z_.\-]{0,90}[0-9A-Za-z_\-]\.(?:jpg|png)_\d+', body[:800])
            if not n:
                n = re.search(rb'[0-9A-Za-z_.\-]{0,60}[0-9A-Za-z_\-]_\d{5,}', body[:800])
            if k:
                refs[off] = ("hex", k.group(0).decode())
            elif n:
                refs[off] = ("name", n.group(0).decode('latin1'))
    except Exception:
        pass
    return refs


def img_dims(kind, blob):
    try:
        if kind == "png":
            return struct.unpack('>II', blob[16:24])
        i = 2
        while i < len(blob) - 9:
            if blob[i] == 0xFF and blob[i + 1] in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack_from('>HH', blob, i + 5)
                return w, h
            if blob[i] != 0xFF:
                i += 1
                continue
            i += 2 + max(struct.unpack_from('>H', blob, i + 2)[0], 2)
    except Exception:
        pass
    return None


def ink_bbox(kind, blob):
    from io import BytesIO
    try:
        import numpy as np
        from PIL import Image
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            im = Image.open(BytesIO(blob)).convert("RGB")
        a = np.asarray(im).astype(int)
        m = a.sum(2) < 735
        if not m.any():
            return (0, 0, im.size[0], im.size[1])
        ys, xs = np.nonzero(m)
        return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    except Exception:
        return None


def white_bg(kind, blob):
    from io import BytesIO
    try:
        import numpy as np
        from PIL import Image
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            im = Image.open(BytesIO(blob)).convert("RGB")
        a = np.asarray(im).astype(int)
        b = np.concatenate([a[0, :], a[-1, :], a[:, 0], a[:, -1]])
        return float((b.sum(1) > 735).mean()) >= 0.90
    except Exception:
        return False




# ---------- четене на .studio3 (пренос на studio3svg) ----------

MAGIC = b'silhouette05;'
TRANSFORM_BYTES = 65
PAGE_SIZE_AT = 0x29


def read_path(b, p, end):
    if p + 4 > end:
        return None
    last_sub = struct.unpack_from('<i', b, p)[0]
    p += 4
    if last_sub < -1 or end - p < 9 * (last_sub + 1):
        return None
    subpaths = []
    for _ in range(last_sub + 1):
        start = p
        if p + 9 > end:
            return None
        size = struct.unpack_from('<I', b, p)[0]
        p += 4
        closed = b[p]
        p += 1
        if closed > 1:
            return None
        last_pt = struct.unpack_from('<i', b, p)[0]
        p += 4
        if last_pt < -1 or end - p < 10 * (last_pt + 1):
            return None
        points = []
        for _ in range(last_pt + 1):
            if p + 8 > end:
                return None
            x, y = struct.unpack_from('<ff', b, p)
            p += 8
            handles = [None, None]
            for k in range(2):
                if p >= end:
                    return None
                flag = b[p]
                p += 1
                if flag > 1:
                    return None
                if flag:
                    if p + 8 > end:
                        return None
                    handles[k] = list(struct.unpack_from('<ff', b, p))
                    p += 8
            points.append({"x": x, "y": y, "in": handles[0], "out": handles[1]})
        if p - start != size:
            return None
        subpaths.append({"closed": closed == 1, "points": points})
    if p != end:
        return None
    return {"subpaths": subpaths}


def parse_studio3(data):
    """Чете .studio3 и връща {page, shapes} (същия вид, който даваше CLI-ят)."""
    if data[:len(MAGIC)] != MAGIC:
        raise ValueError('не е Silhouette Studio 5 файл')
    if len(data) < 0x400:
        raise ValueError('файлът е отрязан')
    sections = []
    offset = 0x400
    for at in range(0x10, 0x3e8, 8):
        size = struct.unpack_from('<Q', data, at)[0]
        if size == 0 and at > 0x10 + 8 * 13:
            break
        if offset + size > len(data):
            if not sections:
                raise ValueError('документът излиза извън файла')
            break
        sections.append((offset, size))
        offset += size
    sections = [x for x in sections if x[1] > 0]
    if not sections:
        raise ValueError('няма секции')
    doc = data[sections[0][0]:sections[0][0] + sections[0][1]]

    blocks = {}
    for q in range(len(MAGIC), len(doc) - 5):
        if doc[q] != 1:
            continue
        size = struct.unpack_from('<I', doc, q + 1)[0]
        if size >= 4 and q + 1 + size <= len(doc):
            blocks[q] = q + 1 + size

    page = None
    first = len(MAGIC) + 5
    first_end = blocks.get(first)
    root_end = blocks.get(len(MAGIC))
    if first_end is not None and first_end in blocks and root_end:
        at = first_end + 5 + PAGE_SIZE_AT
        if at + 8 <= root_end:
            w, h = struct.unpack_from('<ff', doc, at)
            if 0 < w < 1e5 and 0 < h < 1e5:
                page = {"widthMm": w, "heightMm": h}

    shapes = []
    seen = set()
    for a_start in sorted(blocks):
        if a_start == 0 or doc[a_start - 1] != 0:
            continue
        a_end = blocks[a_start]
        p_start = a_end + TRANSFORM_BYTES
        p_end = blocks.get(p_start)
        if p_end is None or p_start in seen:
            continue
        seen.add(p_start)
        path = read_path(doc, p_start + 5, p_end)
        if path is None:
            continue
        m = list(struct.unpack_from('<9f', doc, a_end))
        name = ''
        serial = None
        if doc[p_end] == 1 and (p_end + 9) in blocks:
            serial = struct.unpack_from('<Q', doc, p_end + 1)[0]
            name_at = blocks[p_end + 9]
            if name_at + 4 <= len(doc):
                ln = struct.unpack_from('<I', doc, name_at)[0]
                if ln < 4096 and name_at + 4 + ln <= len(doc):
                    name = doc[name_at + 4:name_at + 4 + ln].decode('utf-8', 'replace')
        if not any(sp["points"] for sp in path["subpaths"]):
            continue
        shapes.append({"name": name, "serial": serial, "matrix": m,
                       "path": path, "recordOffset": a_start - 1})
    return {"page": page, "shapes": shapes}


class Studio3Input(InputExtension):
    def load(self, stream):
        data = stream.read()
        try:
            doc = parse_studio3(data)
        except Exception as exc:
            raise inkex.AbortExtension('Не мога да прочета .studio3: %s' % exc)

        page = doc.get("page") or {}
        W = float(page.get("widthMm") or 210)
        H = float(page.get("heightMm") or 297)
        shapes = doc.get("shapes", [])
        images = store_images(data)
        refs = shape_refs(data, shapes)

        root = inkex.load_svg(
            '<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:xlink="http://www.w3.org/1999/xlink" width="%gmm" height="%gmm" '
            'viewBox="0 0 %g %g"/>' % (W, H, W, H)).getroot()

        # --- кои обекти могат да получат своята картинка ---
        plan = []
        for s in shapes:
            ref = refs.get(s["recordOffset"])
            if not ref:
                continue
            match = None
            for im in images:
                k = im.get("key")
                nm = im.get("name")
                if k == ref or (k and ref[1] in k[1]) or (k and k[1] in ref[1]) \
                   or (nm and ref[1] in nm) or (nm and nm in ref[1]):
                    match = im
                    break
            if not match:
                continue
            bb = bbox_of(s.get("path"))
            dims = img_dims(match["kind"], match["blob"])
            ib = ink_bbox(match["kind"], match["blob"])
            if not bb or not dims or not ib:
                continue
            aw = (bb[2] - bb[0]) / (bb[3] - bb[1])
            ai = (ib[2] - ib[0]) / (ib[3] - ib[1])
            if ai <= 0:
                continue
            pts2 = [p for sp in (s.get("path") or {}).get("subpaths", []) for p in sp.get("points", [])]
            th_r, rw_r, rh_r, xmin_r, ymin_r = frame_rect([(p["x"], p["y"]) for p in pts2])
            ok_box = 0.72 <= (aw / ai) <= 1.38
            ok_rect = 0.72 <= (rw_r / rh_r) / ai <= 1.38 or 0.72 <= (rw_r / rh_r) * ai <= 1.38
            # (проверката за съотношение е премахната: при завъртени копия
            # обхватът на рамката не пасва на картинката, но картинката си е за нея)
            # мащабът е по СЪДЪРЖАНИЕТО: то покрива контура, а белите полета
            # на картинката остават извън подрязването
            plan.append((s, match, bb, ib, dims, th_r, rw_r, rh_r, xmin_r, ymin_r, len(pts2)))

        n_refs = sum(1 for s in shapes if refs.get(s["recordOffset"]))
        use_preview = False  # превюто не се показва

        # превюто се ползва само за да изберем вярната ориентация на картинките
        prev_img, pmap = (None, None)
        try:
            _s0, _s1, _s2 = struct.unpack_from('<3Q', data, 0x10)
            _ch = data[0x400 + _s0 + _s1:0x400 + _s0 + _s1 + _s2]
            _a = _ch.find(b'\x89PNG\r\n\x1a\n')
            if _a >= 0:
                _b = _ch.find(b'IEND\xaeB`\x82', _a)
                if _b > 0:
                    prev_img, pmap = preview_fit(_ch[_a:_b + 8], shapes)
        except Exception:
            prev_img, pmap = (None, None)

        # плътни цветове (запълнени обекти) — под изображенията
        filled = {}
        white_fill = {}
        fill_alpha = {}
        for s0_ in shapes:
            cf = fill_colour(data, s0_["recordOffset"])
            if not cf:
                continue
            c, al = cf
            _r = int(c[1:3], 16); _g = int(c[3:5], 16); _b = int(c[5:7], 16)
            if min(_r, _g, _b) >= 0xF0 and al >= 0.999:
                white_fill[s0_["recordOffset"]] = c
            else:
                filled[s0_["recordOffset"]] = c
                fill_alpha[s0_["recordOffset"]] = al
        def _area(sh):
            sp = (sh.get("path") or {}).get("subpaths") or []
            pts = [p for x in sp for p in x.get("points", [])]
            if len(pts) < 3:
                return None
            xs = [p["x"] for p in pts]; ys = [p["y"] for p in pts]
            return (min(xs), min(ys), max(xs), max(ys))

        def _nested_white(sh):
            bx = _area(sh)
            if not bx:
                return False
            area = (bx[2] - bx[0]) * (bx[3] - bx[1])
            for o in shapes:
                if o is sh:
                    continue
                ob = _area(o)
                if not ob:
                    continue
                oa = (ob[2] - ob[0]) * (ob[3] - ob[1])
                if oa > area and ob[0] <= bx[0] + 0.01 and ob[1] <= bx[1] + 0.01 \
                   and ob[2] >= bx[2] - 0.01 and ob[3] >= bx[3] - 0.01:
                    return True
            return False

        white_boxes = []
        for s0_ in shapes:
            if white_fill.get(s0_["recordOffset"]) and _nested_white(s0_):
                filled[s0_["recordOffset"]] = "#FFFFFF"
                wb = _area(s0_)
                if wb:
                    white_boxes.append(wb)

        # Цветовете и картинките се рисуват в реда на записите (долу -> горе),
        # за да не се скрива текст/шейп, който в файла е над картинката.
        content = inkex.Layer.new('Съдържание')
        content.set('style', 'fill-rule:evenodd')
        root.append(content)
        _emitted = set()

        def _emit_refills(until_off):
            for _s in shapes:
                _o = _s["recordOffset"]
                if _o >= until_off:
                    continue
                if _o in _emitted or not filled.get(_o):
                    continue
                _dd = path_data(_s.get("path") or {})
                if not _dd:
                    continue
                _pp = inkex.etree.SubElement(content, inkex.addNS('path', 'svg'))
                _pp.set('d', _dd)
                _pp.set('fill', filled[_o])
                _al = fill_alpha.get(_o, 1.0)
                if _al < 0.999:
                    _pp.set('fill-opacity', '%.4f' % _al)
                _emitted.add(_o)

        n_filled = sum(1 for _s in shapes if fill_colour(data, _s["recordOffset"]))
        inst = instance_matrices(data)
        try:
            _s0 = struct.unpack_from('<Q', data, 0x10)[0]
            _sec = data[0x400:0x400 + _s0]
            _shape_mx = set()
            for _sh in shapes:
                _o = _sh["recordOffset"]
                _sz = struct.unpack_from('<I', _sec, _o + 2)[0]
                _shape_mx.add(_o + 2 + _sz)
            inst = [x for x in inst if x[0] not in _shape_mx]
        except Exception:
            pass
        inst_of = {}
        for _s in shapes:
            if not refs.get(_s["recordOffset"]):
                continue
            _off = _s["recordOffset"]
            after = [x for x in inst if x[0] > _off]
            if after:
                inst_of[_off] = min(after, key=lambda x: x[0])[1]
            elif inst:
                inst_of[_off] = max(inst, key=lambda x: x[0])[1]
        g_angles = group_angles(data)
        dup_sigs = {}
        for _s in shapes:
            _sig = sh_signature(_s)
            dup_sigs[_sig] = dup_sigs.get(_sig, 0) + 1

        frame_ds = []
        if plan:
            layer = content
            for i, (s, match, bb, ib, dims, th_r, rw_r, rh_r, xmin_r, ymin_r, npts) in enumerate(plan):
                _emit_refills(s["recordOffset"])
                d = path_data(s.get("path") or {})
                if not d:
                    continue
                bx0, by0, bx1, by1 = bb
                ix0, iy0, ix1, iy1 = ib
                iw, ih = ix1 - ix0, iy1 - iy0
                if iw <= 0 or ih <= 0 or bx1 <= bx0 or by1 <= by0:
                    continue
                sx = (bx1 - bx0) / iw
                sy = (by1 - by0) / ih
                ang = abs(((math.degrees(th_r) + 45) % 90) - 45)
                # завъртаме, когато: формата е (почти) правоъгълник, ИЛИ рамката пасва
                # значително по-добре на картинката от правоъгълния обхват
                box_asp = (bb[2] - bb[0]) / max(1e-6, bb[3] - bb[1])
                rect_asp = rw_r / max(1e-6, rh_r)
                img_asp = dims[0] / float(dims[1])
                fits_rect = abs(rect_asp / img_asp - 1) <= 0.05 and abs(box_asp / img_asp - 1) > 0.20
                use_rect = ang > 15.0 and (npts <= 10 or fits_rect)
                # Точната позиция: локалният контур (block A) -> page контура
                # (block P), композирано с матрицата на шаблона за запълване.
                _ref = refs.get(s["recordOffset"])
                new_tr = None
                if _ref:
                    try:
                        new_tr = fill_placement(data, s["recordOffset"], s, _ref[1], dims)
                    except Exception:
                        new_tr = None
                if new_tr and all(math.isfinite(v) for v in new_tr):
                    # правоъгълна рамка + илюстрация от вектори => картинката е референция
                    if npts <= 4 and n_filled >= 5:
                        _bbp = bbox_of(s.get("path"))
                        if _bbp and (_bbp[2] - _bbp[0]) * (_bbp[3] - _bbp[1]) >= 0.5 * W * H:
                            continue
                    frame_ds.append(d)
                    cid = "clip%04d" % i
                    cp = inkex.etree.SubElement(root, inkex.addNS('clipPath', 'svg'))
                    cp.set('id', cid)
                    cp.set('clipPathUnits', 'userSpaceOnUse')
                    ph = inkex.etree.SubElement(cp, inkex.addNS('path', 'svg'))
                    ph.set('d', d)
                    ph.set('clip-rule', 'evenodd')
                    g = inkex.etree.SubElement(layer, inkex.addNS('g', 'svg'))
                    g.set('clip-path', 'url(#%s)' % cid)
                    im_el = inkex.etree.SubElement(g, inkex.addNS('image', 'svg'))
                    im_el.set('x', '0'); im_el.set('y', '0')
                    im_el.set('width', str(dims[0])); im_el.set('height', str(dims[1]))
                    im_el.set('preserveAspectRatio', 'none')
                    im_el.set('transform', 'matrix(%.6f,%.6f,%.6f,%.6f,%.4f,%.4f)' % tuple(new_tr))
                    mime = "image/png" if match["kind"] == "png" else "image/jpeg"
                    im_el.set(inkex.addNS('href', 'xlink'),
                              'data:%s;base64,%s' % (mime, base64.b64encode(match["blob"]).decode()))
                    continue
                Gm = inst_of.get(s["recordOffset"])
                if Gm is not None and len(Gm) >= 9:
                    Gm = Gm[:6]
                if Gm is not None:
                    tr6 = image_transform(s, Gm, iw, ih)
                    # правоъгълна рамка + илюстрация от вектори => картинката е референция
                    if npts <= 4 and n_filled >= 5:
                        _bbp = bbox_of(s.get("path"))
                        if _bbp and (_bbp[2] - _bbp[0]) * (_bbp[3] - _bbp[1]) >= 0.5 * W * H:
                            continue
                    if tr6 and all(math.isfinite(v) for v in tr6):
                        a_m, b_m, c_m, d_m, tx_m, ty_m = tr6
                        tx_m -= a_m * ix0 + c_m * iy0
                        ty_m -= b_m * ix0 + d_m * iy0
                        frame_ds.append(d)
                        cid = "clip%04d" % i
                        cp = inkex.etree.SubElement(root, inkex.addNS('clipPath', 'svg'))
                        cp.set('id', cid)
                        cp.set('clipPathUnits', 'userSpaceOnUse')
                        ph = inkex.etree.SubElement(cp, inkex.addNS('path', 'svg'))
                        ph.set('d', d)
                        ph.set('clip-rule', 'evenodd')
                        g = inkex.etree.SubElement(layer, inkex.addNS('g', 'svg'))
                        g.set('clip-path', 'url(#%s)' % cid)
                        im_el = inkex.etree.SubElement(g, inkex.addNS('image', 'svg'))
                        im_el.set('x', '0'); im_el.set('y', '0')
                        im_el.set('width', str(dims[0])); im_el.set('height', str(dims[1]))
                        im_el.set('preserveAspectRatio', 'none')
                        im_el.set('transform', 'matrix(%.6f,%.6f,%.6f,%.6f,%.4f,%.4f)' % (
                            a_m, b_m, c_m, d_m, tx_m, ty_m))
                        mime = "image/png" if match["kind"] == "png" else "image/jpeg"
                        im_el.set(inkex.addNS('href', 'xlink'),
                                  'data:%s;base64,%s' % (mime, base64.b64encode(match["blob"]).decode()))
                        continue

                # ъгъл от групата — само когато обектът е едно от копия
                obj_rot = 0.0
                obj_flip = 1.0
                _mat = s.get("matrix") or []
                if len(_mat) >= 5:
                    _m00, _m01, _m10, _m11 = _mat[0], _mat[1], _mat[3], _mat[4]
                    obj_rot = math.atan2(_m10, _m00)
                    if _m00 * _m11 - _m01 * _m10 < 0:
                        obj_flip = -1.0
                g_ang = None
                if dup_sigs.get(sh_signature(s)):
                    for (goff, gang) in g_angles:
                        if goff > s["recordOffset"]:
                            g_ang = gang
                            break
                if use_rect:
                    sc = rw_r / float(dims[0])
                    c_r, sn_r = math.cos(th_r), math.sin(th_r)
                    a_m, b_m, c_m, d_m = sc * c_r, sc * sn_r, -sc * sn_r, sc * c_r
                    tx_m = xmin_r * c_r - ymin_r * sn_r
                    ty_m = xmin_r * sn_r + ymin_r * c_r
                else:
                    # мащаб по СЪДЪРЖАНИЕТО: то покрива рамката, а полетата на
                    # картинката остават извън подрязването
                    osz = object_size(data, s["recordOffset"])
                    if osz:
                        hmm = osz[1]
                        wmm = osz[0]
                    else:
                        hmm = rh_r
                        wmm = hmm * (iw / float(ih))
                    ccx = (bx0 + bx1) / 2.0
                    ccy = (by0 + by1) / 2.0
                    k = wmm / float(iw)
                    _ang_tot = obj_rot + (g_ang if g_ang is not None else 0.0)
                    ca, sa = math.cos(_ang_tot), math.sin(_ang_tot)
                    a_m, b_m, c_m, d_m = k * ca, k * sa, -k * sa * obj_flip, k * ca * obj_flip
                    tx_m = ccx - (a_m * (ix0 + iw / 2.0) + c_m * (iy0 + ih / 2.0))
                    ty_m = ccy - (b_m * (ix0 + iw / 2.0) + d_m * (iy0 + ih / 2.0))
                frame_ds.append(d)
                cid = "clip%04d" % i
                cp = inkex.etree.SubElement(root, inkex.addNS('clipPath', 'svg'))
                cp.set('id', cid)
                cp.set('clipPathUnits', 'userSpaceOnUse')
                ph = inkex.etree.SubElement(cp, inkex.addNS('path', 'svg'))
                ph.set('d', d)
                ph.set('clip-rule', 'evenodd')
                g = inkex.etree.SubElement(layer, inkex.addNS('g', 'svg'))
                g.set('clip-path', 'url(#%s)' % cid)
                im_el = inkex.etree.SubElement(g, inkex.addNS('image', 'svg'))
                im_el.set('x', '0'); im_el.set('y', '0')
                im_el.set('width', str(dims[0])); im_el.set('height', str(dims[1]))
                im_el.set('preserveAspectRatio', 'none')
                if not all(math.isfinite(v) for v in (a_m, b_m, c_m, d_m, tx_m, ty_m)):
                    continue
                im_el.set('transform', 'matrix(%.6f,%.6f,%.6f,%.6f,%.4f,%.4f)' % (
                    a_m, b_m, c_m, d_m, tx_m, ty_m))
                mime = "image/png" if match["kind"] == "png" else "image/jpeg"
                im_el.set(inkex.addNS('href', 'xlink'),
                          'data:%s;base64,%s' % (mime, base64.b64encode(match["blob"]).decode()))
        _emit_refills(float('inf'))

        # --- контури за рязане ---
        # Затворени контури, които са вложени в друг голям затворен контур, не се режат
        # (това са очертанията на картинките, не линии за рязане). Малките отвори остават.
        def _closed_area(sh):
            sp = (sh.get("path") or {}).get("subpaths") or []
            if not sp or not all(x.get("closed") for x in sp):
                return None
            pts = [p for x in sp for p in x.get("points", [])]
            if len(pts) < 3:
                return None
            xs = [p["x"] for p in pts]; ys = [p["y"] for p in pts]
            return (min(xs), min(ys), max(xs), max(ys))

        # вложеност се смята само между кандидатите за рязане, иначе истинският
        # контур изчезва, защото е вътре в запълнената форма
        boxes = []
        for sh in shapes:
            if refs.get(sh["recordOffset"]) or filled.get(sh["recordOffset"]):
                continue
            bx = _closed_area(sh)
            if bx:
                boxes.append((bx, (bx[2] - bx[0]) * (bx[3] - bx[1])))

        def _inner_of_big(sh):
            bx = _closed_area(sh)
            if not bx:
                return False
            area = (bx[2] - bx[0]) * (bx[3] - bx[1])
            if area <= 0:
                return False
            for ob, oa in boxes:
                if oa > area and ob[0] <= bx[0] + 0.01 and ob[1] <= bx[1] + 0.01 \
                   and ob[2] >= bx[2] - 0.01 and ob[3] >= bx[3] - 0.01:
                    if area >= 0.30 * oa:
                        return True
            return False

        cut = inkex.Layer.new('Контури')
        cut.set('style', 'fill:none;stroke:#ff0000;stroke-width:0.1;stroke-linejoin:round')
        _ncut = 0
        for s in shapes:
            # обектите с картинка са рамки на изображението, не линии за рязане;
            # запълнените с цвят също не са контури
            if refs.get(s["recordOffset"]) or filled.get(s["recordOffset"]):
                continue
            if _inner_of_big(s):
                continue
            d = path_data(s.get("path") or {})
            if not d:
                continue
            p = inkex.etree.SubElement(cut, inkex.addNS('path', 'svg'))
            p.set('d', d)
            _ncut += 1
        if _ncut == 0:
            # няма отделни линии за рязане — значи се реже очертанието на
            # рамката на картинката (сламки, топерки и подобни)
            for s in shapes:
                if not refs.get(s["recordOffset"]):
                    continue
                _sp = (s.get("path") or {}).get("subpaths") or []
                _n = sum(len(x.get("points", [])) for x in _sp)
                if _n <= 4 and len(_sp) <= 1:
                    continue          # обикновен правоъгълник не е контур за рязане
                d = path_data(s.get("path") or {})
                if not d:
                    continue
                p = inkex.etree.SubElement(cut, inkex.addNS('path', 'svg'))
                p.set('d', d)
        root.append(cut)


        # --- превю (когато не всичко е покрито с картинки) ---
        if use_preview:
            png = None
            try:
                s0, s1, s2 = struct.unpack_from('<3Q', data, 0x10)
                ch = data[0x400 + s0 + s1:0x400 + s0 + s1 + s2]
                a = ch.find(SIG)
                if a >= 0:
                    b = ch.find(END, a)
                    if b > 0:
                        png = ch[a:b + 8]
            except Exception:
                png = None
            if png:
                geom = (0.0, 0.0, W, H)
                try:
                    ib = ink_bbox("png", png)
                    allb = [bbox_of(s.get("path")) for s in shapes]
                    allb = [b for b in allb if b]
                    if ib and allb:
                        ix0, iy0, ix1, iy1 = ib
                        iw, ih = ix1 - ix0, iy1 - iy0
                        bx0 = min(b[0] for b in allb); by0 = min(b[1] for b in allb)
                        bx1 = max(b[2] for b in allb); by1 = max(b[3] for b in allb)
                        pw, ph = struct.unpack('>II', png[16:24])
                        if iw > 0 and ih > 0 and bx1 > bx0 and by1 > by0:
                            sc = (bx1 - bx0) / iw if iw >= ih else (by1 - by0) / ih
                            cx = (bx0 + bx1) / 2.0; cy = (by0 + by1) / 2.0
                            geom = (cx - (ix0 + iw / 2.0) * sc, cy - (iy0 + ih / 2.0) * sc,
                                    pw * sc, ph * sc)
                except Exception:
                    pass
                mask_id = None
                if frame_ds:
                    mask_id = "imgmask"
                    mk = inkex.etree.SubElement(root, inkex.addNS('mask', 'svg'))
                    mk.set('id', mask_id)
                    mk.set('maskUnits', 'userSpaceOnUse')
                    mk.set('x', '0'); mk.set('y', '0')
                    mk.set('width', str(W)); mk.set('height', str(H))
                    r = inkex.etree.SubElement(mk, inkex.addNS('rect', 'svg'))
                    r.set('x', '0'); r.set('y', '0')
                    r.set('width', str(W)); r.set('height', str(H))
                    r.set('fill', '#ffffff')
                    for fd in frame_ds:
                        mp = inkex.etree.SubElement(mk, inkex.addNS('path', 'svg'))
                        mp.set('d', fd)
                        mp.set('fill', '#000000')
                lay = inkex.Layer.new('Превю')
                lay.set('sodipodi:insensitive', 'true')
                el = inkex.etree.SubElement(lay, inkex.addNS('image', 'svg'))
                el.set('x', '%.4f' % geom[0]); el.set('y', '%.4f' % geom[1])
                el.set('width', '%.4f' % geom[2]); el.set('height', '%.4f' % geom[3])
                el.set(inkex.addNS('href', 'xlink'),
                       'data:image/png;base64,' + base64.b64encode(png).decode())
                root.insert(0, lay)

        import lxml.etree as ET
        return ET.ElementTree(root)


if __name__ == '__main__':
    Studio3Input().run()
