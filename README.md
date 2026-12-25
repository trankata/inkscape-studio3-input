# Silhouette Studio `.studio3` input for Inkscape

An Inkscape input extension that opens **Silhouette Studio `.studio3`**
files on Linux (and other systems where Inkscape runs), without
Silhouette Studio.

It reads the file itself (the reader was ported from the open-source
[studio3svg](https://github.com/zaydmulani09/studio3svg), MIT), then adds:

- a **`Съдържание`** layer with the filled shapes and the embedded images
  (full resolution, clipped by their frame outlines), drawn in file order;
- a **`Контури`** layer with the cut paths (red, 0.1 mm). When a file has no
  separate cut shapes, the image-frame outlines are used instead;
- texture fills (a pattern image with a fill matrix) drawn as clipped images;
- open paths (fold/score lines) drawn as lines in the cut layer, not as fills;
- ids and Inkscape labels from the object names stored in the file.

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

## Diagnostics

```sh
STUDIO3_DEBUG=1 inkscape --export-type=svg file.studio3   # stderr summary
selftest.py ~/some/folder                                  # load every .studio3
```

The summary shows page size, objects, image references placed/unmatched,
fills, textures, images, cut paths and whether the image-frame fallback was
used.  Useful when a file opens wrong.

## Usage

1. **File → Import** (or drag the file into Inkscape).
2. Choose a `.studio3` file.
3. The extension creates:
   - `Съдържание` — coloured shapes and images, in file order;
   - `Контури` — cut paths.

The extension registers itself as:

```
Silhouette Studio (.studio3) Input
```

### Command line alternative

There is no separate command-line tool any more: the `.studio3` reader is
built into the extension (`studio3_input.py`). Use Inkscape to open the file.

---

## How image placement works

Each image-bearing shape stores its outline twice: a local copy in block A
and the page outline in block P.  The image's placement is

```
page = T · PM
```

where **T** is the affine fit local outline -> page outline, and **PM** is the
fill pattern matrix (for most files `[2/W, 0, -1; 0, 2/H, -1]`; sometimes
given in pixel units or with a different block layout, which the code
normalises/searches for).  The image is then clipped by the page outline.
When the pattern matrix is the identity and the object was not moved since
creation (T equals the stored matrix), T is used directly - this keeps, for
example, an even white margin inside an offset cut line.

The same rule is used for every image object - rotated copies and flipped
objects included (T carries the rotation/flip).  The old frame / instance /
2x-matrix heuristics remain only as a fallback when T or PM is missing.

## What is handled (and how it was checked)

- **Image placement** `T · PM` for every image object (see below).  Checked
  against Silhouette Studio exports: cut contours match 24/24 and 17/17
  within 0.000 mm and 0.099 mm.
- **Rotated copies** (group matrices) and **flipped objects** (object
  matrix).
- **Cut contours** from image frames when a file has no separate cut
  shapes.  A near-white fill (`#F0..`) is a cut candidate only when its
  sub-paths form one outline with holes; a collection of scattered separate
  pieces (vector polka dots on the background) is a printed pattern, not a
  cut line.
- **Fold/score lines**: an open path is drawn as a line, not as a fill.
- **Texture fills** (pattern sheets such as polka dots).
- **Page size** read from the page marker (portrait or landscape).
- **Object names** as ids and labels, so objects can be found in Inkscape.
- One odd object no longer stops the whole file.

Older files/imports may still show the previous placement until the
`.studio3` is imported again into a new document.

---

## Limitations

- `.studio3` is a proprietary format; parsing is best-effort.
- The file has no explicit cut/no-cut flag that we could find (every object
  carries the same cut style); the cut contours are inferred from geometry
  (shapes without fill, white contours with holes, open lines, or the image
  frames).  Unusual files may therefore differ.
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
notes-placement.md          .studio3 placement derivation and evidence
studio3-format-notes.md     what is known about the .studio3 format
selftest.py                 load a folder of .studio3 files and report errors
find-studio-exports.py      find Studio-exported SVG/PDF files
compare-studio3-export.py   compare an import with a Studio export
pair-lib.py                 helpers for the comparison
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
