# Silhouette Studio `.studio3` input for Inkscape

An Inkscape input extension that opens **Silhouette Studio `.studio3`**
files on Linux (and other systems where Inkscape and Node.js run), without
Silhouette Studio.

It uses the open-source [studio3svg](https://github.com/zaydmulani09/studio3svg)
parser to read the file, then adds:

- the vector cut contours as a **`Контури`** layer;
- the embedded images at full resolution in an **`Изображения (пълна
  резолюция)`** layer, clipped by their contours.

The extension is useful for viewing a `.studio3` design, exporting it to SVG,
or preparing it for another cutter. It does not cut directly.

> **Status:** tested with the author's `.studio3` files. The format is not
> documented by Silhouette, so unusual files may still need work.
> The extension was written with AI assistance.

---

## Requirements

| package | why | check |
|---|---|---|
| Inkscape **1.x** | runs the extension (`inkex`) | `inkscape --version` |
| Python 3 | the extension is Python | `python3 --version` |
| Node.js **22+** | `studio3svg` parses the file | `node --version` |
| `python3-numpy` | image analysis | `python3 -c "import numpy"` |
| `python3-pil` (Pillow) | PNG/JPEG reading | `python3 -c "import PIL"` |
| `studio3svg` CLI | the parser | `ls ~/.local/share/studio3svg/bin` |
| `git` | only for cloning the CLI | `git --version` |

`studio3svg` is plain Node — **no npm dependencies**, just `git clone`.
The extension needs only the Python standard library + `inkex` (shipped with
Inkscape) + numpy/Pillow.

Debian/Ubuntu:

```bash
sudo apt install inkscape python3-numpy python3-pil
# Node 22+ (distro packages are often older):
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash - && sudo apt install nodejs
```

Fedora: `sudo dnf install inkscape python3-numpy python3-pillow nodejs`
Arch: `sudo pacman -S inkscape python-numpy python-pillow nodejs`

### Install studio3svg

```bash
git clone https://github.com/zaydmulani09/studio3svg ~/.local/share/studio3svg
```

The default path is:

```
~/.local/share/studio3svg/bin/studio3svg.js
```

To use another location:

```bash
export STUDIO3SVG=/path/to/studio3svg.js
```

---

## Install the extension

```bash
git clone https://github.com/trankata/inkscape-studio3-input.git
cd inkscape-studio3-input
./install.sh
```

This copies `studio3_input.py` and `studio3_input.inx` into:

```
${XDG_CONFIG_HOME:-~/.config}/inkscape/extensions/
```

Restart Inkscape.

### Remove

```bash
./uninstall.sh
```

---

## Troubleshooting

- **"Node.js not found"** — Node is missing (install 22+), or Inkscape started
  from the menu does not see the shell PATH. The extension now also searches
  `/usr/bin`, `/usr/local/bin`, `/snap/bin`, `~/.nvm/...`, `~/.volta/...`,
  `~/.local/bin`. If it still fails:
  `sudo ln -s "$(which node)" /usr/local/bin/node`.
- **"studio3svg: ..."** — the CLI is missing or incomplete; re-clone it.
- **Contours only, no images** — numpy or Pillow missing in the Python that
  Inkscape uses. Install them.
- **`.studio3` not offered in the file dialog** — `studio3_input.inx` is not in
  `~/.config/inkscape/extensions/`, or Inkscape is older than 1.x.

Entries about `typst`, `scribus`, `optipng`, `pdflatex` in
`~/.config/inkscape/extension-errors.log` come from other extensions and are
unrelated.

## Usage

1. **File → Import** (or drag the file into Inkscape).
2. Choose a `.studio3` file.
3. The extension creates:
   - `Контури` — vector cut paths;
   - `Изображения (пълна резолюция)` — images, clipped by the contours.

The extension registers itself as:

```
Silhouette Studio (.studio3) Input
```

### Command line alternative

The same parser can produce an SVG directly:

```bash
node ~/.local/share/studio3svg/bin/studio3svg.js design.studio3 \
  -o design.svg --thumbnail
```

`--thumbnail` also saves the preview embedded in the file; `--fit content`
crops the SVG to the shapes.

---

## What was fixed

- **Rotated objects:** the image now follows the object's own matrix instead
  of the page axes.
- **White margins:** the image content bounding box offset is applied, so
  images with white/transparent borders no longer drift to the right.
- **`STUDIO3SVG`:** the CLI path can be set by environment variable.

Older files/imports may still show the previous placement until the
`.studio3` is imported again into a new document.

---

## Limitations

- `.studio3` is a proprietary format; parsing is best-effort.
- Some files use a full-page preview instead of per-object images.
- Very old Studio versions may not be supported by `studio3svg`.
- This extension does not cut, send jobs, or talk to a plotter.

For SkyCut D24 cutting from Inkscape, see the separate
[SkyCut D24 repository](https://github.com/trankata/inkscape-skycut-d24).

---

## Repository layout

```
studio3_input.py            Inkscape InputExtension
studio3_input.inx           Inkscape registration
install.sh / uninstall.sh   install into the user profile
CHANGELOG.md
THIRD_PARTY_NOTICES.md
```

---

## License

GPL-3.0 for this extension. See [LICENSE](LICENSE).

`studio3svg` is a separate MIT-licensed project; see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

**Author:** Anton Kutrubiev (Bulgaria)
