#!/usr/bin/env python3
"""Find files exported from Silhouette Studio.

Walks the given folders (default: $HOME) and reports every SVG (and PDF/EPS)
whose content carries the Silhouette Studio export marker, with the version
from the comment and the SVG layer ids/labels (Cut / No Cut).

Usage: find-studio-exports.py [--all] [--no-copy] [--ext svg,pdf] [PATH ...]

Намерените файлове се копират в подпапка "exports" до скрипта.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "exports")

SKIP_DIRS = {'.git', 'node_modules', 'snap', '.cache', '.config', '.local',
             '__pycache__', 'venv', '.venv', 'site-packages'}
MARK = re.compile(rb'Silhouette Studio[^\n\r<]{0,80}', re.I)
VER = re.compile(rb'(?:V|v)?\d+\.\d+(?:\.\d+)?\s*[a-z]{0,4}(?:be)?')


def scan(path, exts):
    try:
        with open(path, 'rb') as f:
            head = f.read(65536)
    except OSError:
        return None
    m = MARK.search(head)
    if not m:
        return None
    ver = VER.search(m.group(0))
    info = {
        'path': path,
        'size': os.path.getsize(path),
        'marker': m.group(0).decode('utf-8', 'replace'),
        'version': ver.group(0).decode() if ver else '',
    }
    if path.lower().endswith('.svg'):
        # броим и събираме етикетите по целия файл (могат да са далеч от началото)
        counts = {'images': 0, 'paths': 0, 'red': 0}
        pat = {'images': b'<image', 'paths': b'<path', 'red': b'stroke:#ff0000'}
        labels = set()
        lab = re.compile(rb'label="([^"]{1,40})"')
        try:
            with open(path, 'rb') as f:
                tail = b''
                while True:
                    chunk = f.read(1 << 20)
                    if not chunk:
                        break
                    buf = tail + chunk
                    for k, pat_b in pat.items():
                        counts[k] += buf.count(pat_b)
                    for mm in lab.finditer(buf):
                        labels.add(mm.group(1).decode('utf-8', 'replace'))
                    tail = buf[-256:]
        except OSError:
            pass
        info['layers'] = sorted(labels)
        info['cut_layer'] = 'Cut' in info['layers']
        info['print_layer'] = 'Print' in info['layers']
        info.update(counts)
    return info


def pick_dir():
    """Папка за търсене: диалог (yad/zenity/kdialog/tk) или въпрос в терминала.
    Връща (път, използван_диалог)."""
    title = "Къде да търся за Silhouette Studio експорти?"
    if os.environ.get("DISPLAY"):
        if shutil.which("yad"):
            try:
                out = subprocess.check_output(
                    ["yad", "--file", "--directory", "--title", title,
                     "--width=700"], stderr=subprocess.DEVNULL,
                    timeout=600).decode().strip()
                if out:
                    return out, True
            except Exception:
                pass
        for cmd in (["zenity", "--file-selection", "--directory",
                     "--title=" + title],
                    ["kdialog", "--getexistingdirectory", os.path.expanduser("~"),
                     "--title", title]):
            if shutil.which(cmd[0]):
                try:
                    out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL,
                                                  timeout=600).decode().strip()
                    if out:
                        return out, True
                except Exception:
                    continue
        try:
            import tkinter
            from tkinter import filedialog
            r = tkinter.Tk(); r.withdraw()
            out = filedialog.askdirectory(title=title) or ""
            r.destroy()
            if out:
                return out, True
        except Exception:
            pass
    try:
        ans = input("Къде да търся? [~]: ").strip()
    except (EOFError, KeyboardInterrupt):
        ans = ""
    return os.path.expanduser(ans or "~"), False


def show_text(title, text):
    """Показва резултата в прозорец, ако има GUI инструмент."""
    if os.environ.get("DISPLAY"):
        for cmd in (["yad", "--text-info", "--title", title, "--width=900",
                     "--height=600", "--fontname=Monospace 10"],
                    ["zenity", "--text-info", "--title=" + title,
                     "--width=900", "--height=600"]):
            if shutil.which(cmd[0]):
                try:
                    subprocess.run(cmd, input=text.encode(), check=False,
                                   timeout=600)
                    return True
                except Exception:
                    continue
    return False


def main(argv):
    show_all = '--all' in argv
    copy_files = '--no-copy' not in argv
    exts = {'.svg', '.pdf', '.eps'}
    args = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ('--all', '--no-copy'):
            i += 1
        elif a == '--ext' and i + 1 < len(argv):
            exts = {'.' + e.strip().lstrip('.') for e in argv[i + 1].split(',')}
            i += 2
        elif a.startswith('-'):
            i += 1
        else:
            args.append(a)
            i += 1
    gui = False
    if args:
        roots = args
    else:
        d, gui = pick_dir()
        roots = [d]
    found = []
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            if not show_all:
                dirnames[:] = [d for d in dirnames
                               if d not in SKIP_DIRS and not d.startswith('.')]
            for name in filenames:
                if os.path.splitext(name)[1].lower() not in exts:
                    continue
                p = os.path.join(dirpath, name)
                info = scan(p, exts)
                if info:
                    found.append(info)
    lines = []
    for info in found:
        lines.append('%s  (%d bytes)' % (info['path'], info['size']))
        lines.append('    marker : %s' % info['marker'])
        if info.get('version'):
            lines.append('    version: %s' % info['version'])
        if info.get('layers') is not None:
            lines.append('    layers : %s' % (', '.join(info['layers']) or '(none)'))
            lines.append('    cut    : %s   images: %d   paths: %d   red-cut: %d' % (
                'yes' if info.get('cut_layer') else 'no',
                info.get('images', 0), info.get('paths', 0), info.get('red', 0)))
    copied = []
    if copy_files and found:
        os.makedirs(OUT, exist_ok=True)
        known = {}
        for nm in os.listdir(OUT):
            fp = os.path.join(OUT, nm)
            if os.path.isfile(fp):
                try:
                    known[hashlib.sha256(open(fp, 'rb').read()).hexdigest()] = nm
                except OSError:
                    pass
        for info in found:
            src = info['path']
            try:
                with open(src, 'rb') as f:
                    h = hashlib.sha256(f.read()).hexdigest()
                if h in known:
                    info['copied'] = 'same as ' + known[h]
                    continue
                name = os.path.basename(src)
                dst = os.path.join(OUT, name)
                base, ext = os.path.splitext(name)
                n = 2
                while os.path.exists(dst):
                    dst = os.path.join(OUT, '%s_%d%s' % (base, n, ext))
                    n += 1
                shutil.copy2(src, dst)
                known[h] = os.path.basename(dst)
                info['copied'] = os.path.basename(dst)
                copied.append(dst)
            except OSError as e:
                info['copied'] = 'ГРЕШКА: %s' % e
    for info in found:
        if info.get('copied'):
            lines.append('    copied : %s' % info['copied'])
    if copy_files and found:
        lines.append('')
        lines.append('Копирани в %s: %d нови файла' % (OUT, len(copied)))

    lines.append('')
    lines.append('%d file(s) exported from Silhouette Studio' % len(found))
    if not found:
        lines.append('(няма намерени; пробвай с --all, за да включиш скритите папки)')
    text = '\n'.join(lines)
    print(text)
    if gui:
        show_text('Silhouette Studio експорти: ' + ', '.join(roots), text)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
