"""Helpers for pairing .studio3 files with Silhouette Studio SVG exports."""
import io, os, re, sys
from lxml import etree as E

sys.path.insert(0, os.path.expanduser('~/.config/inkscape/extensions'))
sys.path.insert(0, '/usr/share/inkscape/extensions')


def _cuts_from_root(root):
    from inkex import Path
    out = []
    n_img = 0
    for el in root.iter():
        tag = E.QName(el).localname
        if tag == 'image':
            n_img += 1
            continue
        if tag != 'path':
            continue
        chain = []
        q = el
        while q is not None:
            chain.append(q); q = q.getparent()
        st = {}
        for q in reversed(chain):
            for part in (q.get('style') or '').split(';'):
                if ':' in part:
                    k, v = part.split(':', 1)
                    st[k.strip()] = v.strip()
            if q.get('stroke'):
                st.setdefault('stroke', q.get('stroke'))
        if st.get('stroke', '').lower() == '#ff0000':
            d = el.get('d') or ''
            try:
                b = Path(d).to_absolute().bounding_box()
                out.append((b.left, b.top, b.right, b.bottom))
            except Exception:
                pass
    return out, n_img


def info_from_svg_root(root):
    w = root.get('width') or ''
    h = root.get('height') or ''
    try:
        page = (float(w.replace('mm', '')), float(h.replace('mm', '')))
    except ValueError:
        page = None
    cuts, n_img = _cuts_from_root(root)
    return {'page': page, 'images': n_img, 'cuts': cuts}


def info_studio3(path):
    import studio3_input
    with open(path, 'rb') as fh:
        data = fh.read()
    doc = studio3_input.Studio3Input().load(io.BytesIO(data))
    return info_from_svg_root(doc.getroot())


def info_export(path):
    root = E.fromstring(open(path, 'rb').read(), parser=E.XMLParser(huge_tree=True))
    return info_from_svg_root(root)


def union(cuts):
    if not cuts:
        return None
    return (min(c[0] for c in cuts), min(c[1] for c in cuts),
            max(c[2] for c in cuts), max(c[3] for c in cuts))


def match(a, b):
    """Return (n_matched within 0.5mm, worst centre distance)."""
    def c(bb):
        return ((bb[0] + bb[2]) / 2.0, (bb[1] + bb[3]) / 2.0)
    worst = 0.0; n = 0
    for aa in a:
        ca = c(aa)
        best = min(b, key=lambda bb: (c(bb)[0] - ca[0]) ** 2 + (c(bb)[1] - ca[1]) ** 2)
        d = ((c(best)[0] - ca[0]) ** 2 + (c(best)[1] - ca[1]) ** 2) ** 0.5
        worst = max(worst, d)
        if d < 0.5:
            n += 1
    return n, worst
