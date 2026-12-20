#!/usr/bin/env python3
"""Load .studio3 files with the importer and report what it decided.

    selftest.py FILE_OR_DIR ...

Needs inkex (Inkscape's extensions, usually /usr/share/inkscape/extensions).
Prints one line per file: page, shapes, refs placed/unmatched, fills,
textures, images, cut paths, and whether the image-frame fallback was used.
Exits non-zero if a file could not be loaded.
"""
import io
import os
import sys

sys.path.insert(0, os.path.expanduser('~/.config/inkscape/extensions'))
sys.path.insert(0, '/usr/share/inkscape/extensions')
import warnings
warnings.filterwarnings('ignore')

import studio3_input


def check(path):
    try:
        with open(path, 'rb') as fh:
            data = fh.read()
        doc = studio3_input.Studio3Input().load(io.BytesIO(data))
        out = []
        def capture(msg):
            out.append(msg)
        # count elements directly
        root = doc.getroot()
        from lxml import etree as E
        n_img = len(root.findall('.//{http://www.w3.org/2000/svg}image'))
        n_path = len(root.findall('.//{http://www.w3.org/2000/svg}path'))
        return True, 'images %d paths %d' % (n_img, n_path)
    except Exception as e:
        return False, '%s: %s' % (type(e).__name__, str(e)[:120])


def main(argv):
    files = []
    for a in argv:
        if os.path.isdir(a):
            for dp, dn, fn in os.walk(a):
                for f in fn:
                    if f.lower().endswith('.studio3'):
                        files.append(os.path.join(dp, f))
        else:
            files.append(a)
    bad = 0
    for f in sorted(files):
        ok, msg = check(f)
        if not ok:
            bad += 1
        print('%s %-60s %s' % ('OK  ' if ok else 'FAIL', os.path.basename(f), msg))
    print('\n%d file(s), %d failed' % (len(files), bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
