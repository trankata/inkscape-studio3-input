#!/usr/bin/env python3
"""Compare an imported .studio3 with a Silhouette Studio SVG export.

    compare-studio3-export.py FILE.studio3 EXPORT.svg

Prints page size, counts of cut paths (our 'Контури' layer vs red-stroked
paths in the export), images, and the bounding boxes of the cut paths so
mismatches are visible.
"""
import io
import re
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.expanduser('~/.config/inkscape/extensions'))
sys.path.insert(0, '/usr/share/inkscape/extensions')

import studio3_input  # noqa: E402


def path_bbox(d):
    """Bounding box of an SVG path (absolute or relative), via inkex."""
    try:
        from inkex import Path
        b = Path(d).to_absolute().bounding_box()
        return (b.left, b.top, b.right, b.bottom)
    except Exception:
        nums = [float(x) for x in re.findall(r'-?\d+(?:\.\d+)?', d)]
        if len(nums) < 2:
            return None
        xs = nums[0::2]; ys = nums[1::2]
        return (min(xs), min(ys), max(xs), max(ys))


def _style_of(el, inherited):
    st = dict(inherited)
    for part in (el.get('style') or '').split(';'):
        if ':' in part:
            k, v = part.split(':', 1)
            st[k.strip()] = v.strip()
    return st


def svg_info(text):
    from lxml import etree
    root = etree.fromstring(text.encode(), parser=etree.XMLParser(huge_tree=True))
    ns = {'svg': 'http://www.w3.org/2000/svg',
          'xlink': 'http://www.w3.org/1999/xlink'}
    info = {}
    w = root.get('width') or ''
    h = root.get('height') or ''
    try:
        info['page'] = (float(w.replace('mm', '')), float(h.replace('mm', '')))
    except ValueError:
        info['page'] = None
    info['images'] = len(root.findall('.//svg:image', ns))
    cuts = []
    for el in root.iter():
        if etree.QName(el).localname != 'path':
            continue
        st = _style_of(el, {})
        # inherit from parents
        p = el.getparent()
        chain = []
        while p is not None:
            chain.append(p); p = p.getparent()
        for p in reversed(chain):
            st = _style_of(p, st)
        stroke = st.get('stroke', '')
        if stroke.lower() == '#ff0000':
            bb = path_bbox(el.get('d') or '')
            if bb:
                cuts.append(bb)
    info['cut_paths'] = cuts
    return info


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    s3, exp = argv[0], argv[1]
    with open(s3, 'rb') as fh:
        doc = studio3_input.Studio3Input().load(io.BytesIO(fh.read()))
    try:
        ours = doc.tostring().decode()
    except Exception:
        from lxml import etree
        ours = etree.tostring(doc.getroot()).decode()
    a = svg_info(ours)
    with open(exp, encoding='utf-8', errors='replace') as f:
        b = svg_info(f.read())
    print('studio3 :', os.path.basename(s3))
    print('export  :', os.path.basename(exp))
    print('page    ours %s  export %s' % (a['page'], b['page']))
    print('images  ours %d  export %d' % (a['images'], b['images']))
    print('cuts    ours %d  export %d' % (len(a['cut_paths']), len(b['cut_paths'])))
    def bb_union(l):
        l = [x for x in l if x]
        if not l:
            return None
        return (min(x[0] for x in l), min(x[1] for x in l),
                max(x[2] for x in l), max(x[3] for x in l))
    ua, ub = bb_union(a['cut_paths']), bb_union(b['cut_paths'])
    print('cut bbox ours   %s' % (ua,))
    print('cut bbox export %s' % (ub,))
    if a['cut_paths'] and b['cut_paths']:
        # pair each of our cut paths with the nearest export cut path (centres)
        def c(bb):
            return ((bb[0] + bb[2]) / 2.0, (bb[1] + bb[3]) / 2.0)
        worst = 0.0; matched = 0
        for aa in a['cut_paths']:
            ca = c(aa)
            best = min(b['cut_paths'],
                       key=lambda bb: (c(bb)[0] - ca[0]) ** 2 + (c(bb)[1] - ca[1]) ** 2)
            dist = ((c(best)[0] - ca[0]) ** 2 + (c(best)[1] - ca[1]) ** 2) ** 0.5
            worst = max(worst, dist)
            if dist < 0.5:
                matched += 1
        print('cut match: %d/%d within 0.5 mm, worst centre distance %.3f mm'
              % (matched, len(a['cut_paths']), worst))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
