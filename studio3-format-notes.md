# .studio3 — notes from reading the format

Collected while building the Inkscape input extension (2026-12). Everything here
is read from real files; the format is undocumented and this is not complete.

## Container

```
0x00   "silhouette05;"  (13 bytes)
0x10   123 x u64: sizes of the sections (section k starts at 0x400 + sum sizes < k)
0x400  section 0: document (blocks, objects, layers)
       section 1: image store: PNG/JPEG blobs with a key and a name
       section 2: preview: one PNG (512x512 thumbnail of the whole drawing)
```

Section 2 is what file-manager thumbnailers should use (the first PNG in the
file can be an image of the store instead).

## Document (section 0)

- A tree of blocks: `0x01` + u32 size + body. The first block holds the whole
  document content (after the 13-byte magic).
- The page size sits near the start: it is the two floats after a marker
  float `2.0` (the offset after the first block varies: 41 or 44 bytes in the
  files seen). Values are mm (210x297, 297x210, 209.9x297.0 ...).
- Layers are records with a name (`Слой 0`/`Слой 1`, `Camada 0`/`Camada 1`),
  a 32-hex id and a default style (`cut`/`Cut` or `cutunion`/`Cut Union`).
  Objects do NOT reference the layer id, their serials do not appear in the
  layer record, and the blocks holding the layer records also hold a mix of
  objects — the object -> layer link is still unknown.
- "cut" / "Cut" is a style on every object (fills and image frames alike);
  there is no `No Cut` string in the files seen.  `cutunion` / `Cut Union` is
  another cut style (default one).
- Every object: `0x00`, block A (`0x01` + size): properties (`cut`, `corner`,
  `rounded`, fill RGBA, image reference as 32-hex key or `name_<digits>`,
  pattern matrix), then 65 bytes:
  `9xf32` matrix, `2xf32` centre, `4xf32` half extents, `u32` (2 in all seen),
  `u8`; then block P (`0x01` + size) with the page outline; then `0x01` + u64
  serial; then a name string.
- Fill texture: a style block just before the object names an image
  (`pinkpolka.png_3696924690`) and the object block carries a small-scale
  fill matrix (`|det| < 0.01`).  Rendered as a clipped image.
- Lines (folds/scores): a filled object whose path is open (fewer than 3
  points or `closed = 0`) — draw it as a stroke, not as a fill.

## Image placement

The object stores its outline twice: local (block A) and page (block P).
`image -> page = T · PM`, where T is the affine fit local -> page and PM the
fill pattern matrix (normally `[2/W, 0, -1; 0, 2/H, -1]`, sometimes given in
pixel units or in a different block layout — normalise/search).  This holds
for 72/72 objects measured (residual < 5e-5 mm).

## Export from Silhouette Studio (reference)

SVG exported by Studio: comment
`<!-- exported from Silhouette Studio® Business Edition V... -->`,
layers `inkscape:label` named `Cut`, `Print`, `Картинка`, `Mark`, `Regmarks`,
`Clip`, `Офсет` etc.  Cut paths have `stroke:#ff0000`.  Studio also adds
registration marks (`Mark` layer) that are not in the .studio3.

Where an export of the same design exists, our import was checked against it:

| design | cuts ours/export | worst centre distance |
|---|---|---|
| СтикериРозови | 24/24 | 0.000 mm |
| СтикерБАРБА | 17/17 | 0.099 mm |

## Tools

- `tools/find-studio-exports.py` — find Studio-exported SVG/PDF files, copy
  them to `exports/`.
- `tools/compare-studio3-export.py` — compare a .studio3 import with an export
  (page, images, cut paths, per-cut matching).
- `tools/pair-lib.py` — helpers used above.

## Layers (checked 2026-12-20)

- Every object's block A carries the *name* of its layer as a string
  ("Слой по подразбиране" / "Camada Padrão" = default layer, in the files
  seen all objects are in the default layer).
- The document also has layer records ("Слой 0", "Слой 1", "Camada 0"...) with
  a 32-hex id and a default style (cut / cutunion); those layers are empty in
  the files seen.
- `cutunion` / `Cut Union` is a cut style, not a "cut vs no cut" flag: it is
  present on all objects in some files (barba), on none in others (stickers
  and masha), mixed in masha.
- No `No Cut` string anywhere.  The "Cut" layer of a Studio export therefore
  matches our outline rule (white shapes, open lines), not a stored flag.
