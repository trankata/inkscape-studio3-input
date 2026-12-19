# Silhouette Studio `.studio3` input for Inkscape

An Inkscape input extension that opens **Silhouette Studio `.studio3`**
files on Linux (and other systems where Inkscape runs), without
Silhouette Studio.

It reads the file itself (the reader was ported from the open-source
[studio3svg](https://github.com/zaydmulani09/studio3svg), MIT), then adds:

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
| `python3-numpy` | image analysis | `python3 -c "import numpy"` |
| `python3-pil` (Pillow) | PNG/JPEG reading | `python3 -c "import PIL"` |

The extension contains its own `.studio3` reader (Python port of studio3svg,
MIT). **Node.js and an external studio3svg repository are no longer needed.**

Debian/Ubuntu: `sudo apt install inkscape python3-numpy python3-pil`
Fedora: `sudo dnf install inkscape python3-numpy python3-pillow`
Arch: `sudo pacman -S inkscape python-numpy python-pillow`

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

There is no separate command-line tool any more: the `.studio3` reader is
built into the extension (`studio3_input.py`). Use Inkscape to open the file.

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
- Very old Studio versions may not be supported by the reader.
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

The `.studio3` reader is a Python port of the MIT-licensed
[studio3svg](https://github.com/zaydmulani09/studio3svg) project; see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

**Author:** Anton Kutrubiev (Bulgaria)
