# Changelog

## 2026-12-20 (robustness, diagnostics)

- A single odd object no longer stops the whole file (image planning is
  guarded per object).
- `STUDIO3_DEBUG=1` prints what the importer decided: page, shapes, refs
  placed/unmatched, fills, textures, images, cut paths, fallback.
- `selftest.py` loads a folder or list of .studio3 files and reports one line
  per file (or the error).

## 2026-12-20 (vector dot backgrounds)

- A near-white shape is a cut contour only when its sub-paths form one
  outline with holes: a single sub-path, or one sub-path that contains all
  the others.  A collection of scattered separate pieces (vector polka dots)
  is a printed pattern, not a cut line.  Fixes cut lines running around every
  dot in Сламки, Свирки and Кутия за лакомства.

## 2026-12-20 (object names)

- Each emitted element (fill, image, texture, cut path) now gets an id
  (`obj<serial>`, `img<serial>`, `cut<serial>`, `tex<serial>`) and an
  Inkscape label from the object name stored in the .studio3.

## 2026-12-20 (page size, degenerate frames)

- Page size: the two floats follow a marker float 2.0; its offset varies
  (41 / 44 bytes after the first block), so the header is scanned instead of
  read at a fixed offset.  Fixes garbage page sizes (Caixa Milk Masha).
- Removed the dead aspect-ratio division that crashed on 2-point image
  frames (ZeroDivisionError in load()).

## 2026-12-20 (open-path lines as cut lines)

- Filled shapes whose path is an open line (not closed / fewer than 3 points)
  are lines (folds/scores), not fills: they now go to the cut layer.  Fixes
  the fold lines inside the pink box parts in Quadrinhos MASHA.

## 2026-12-20 (reference skip)

- The reference-image skip (4-point frame, >= 0.5 page, >= 5 fills) now also
  requires the frame's centre to be on the page.  Fixes the polka-dot sheet
  (kit_papel_masha_24) in Quadrinhos MASHA being dropped; the real reference
  in the mask file is on the page and still skipped.

## 2026-12-20 (texture fills)

- Fill textures: when a shape's style block names an image (e.g.
  `pinkpolka.png_3696969...`) and the shape block carries a small-scale fill
  matrix, the shape is filled with that image (clipped) instead of the solid
  colour.  Fixes the polka-dot straws (Сламки).

## 2026-12-20 (cleanup)

- Removed dead code and old heuristics: preview_fit / preview block,
  mostly_off_page, white_bg, ok_box/ok_rect, unused imports.
- 18/18 test files load; placement is T x PM only (fallback kept for files
  where T or the pattern matrix is missing).

## 2026-12-20 (consolidation)

- Image placement is now ONE rule for every image object:
  `image -> page = T x PM` (T = affine fit of the local block-A outline onto
  the page outline, PM = fill pattern matrix).  The T==matrix and frame-size
  guards, the 2x-matrix heuristic and the identity-pattern exception were
  removed; T x PM covers every image object in the 18 test files (0 fallbacks).
- With T x PM the old straws file moves from 2.18 to 7.96 against the online
  converter reference, but improves against the file's own Studio preview
  (13.5 -> 8.5); the converter's placement for that file differs slightly.

## 2026-12-20

- Exact image placement for clipped sheet images: T (local block-A outline
  -> page outline) x fill pattern matrix; fixes toppers, stickers, straws and
  masks; frame/instance heuristics kept as fallback.
- Group instance matrices: shape matrices excluded; object's own
  rotation/flip honoured (fixes a flipped image in box templates).
- Fill pattern matrices: normalise pixel-unit matrices; fallback search for a
  different fill-block layout (fixes missing Barbie figure in a straws file).
- Identity-pattern images: use T when it equals the stored matrix and matches
  the frame (keeps an even white margin inside an offset cut line).
- Cut contours: image-frame outline used when a file has no separate cut
  shapes; near-white fills (#F0..) are cut candidates; clip-rule evenodd on
  image clips.
- Reference-image skip only for page-sized rectangle frames.
- Reverted the 2026-12-12 "alpha-aware ink bbox" change (it shifted images:
  straws 2.18 -> 7.78 vs the converter reference).
- Import fills and images in record order (text above images stays on top).
- Recognised image names like `tiff_<digits>` and empty-key images by name.
- Suppressed Pillow's palette-transparency warning.

## 2026-12-19 (later)

- Built-in `.studio3` reader (Python port of studio3svg, MIT).
  **Node.js and the external studio3svg repository are no longer required.**
- Installer and README updated: only Inkscape, Python 3, numpy and Pillow.

## 2026-12-19

- Find Node.js even when Inkscape is started from the desktop menu (nvm,
  volta, snap, /usr/local/bin, ...), with a clear error message.
- Find the `studio3svg` CLI in more locations; `STUDIO3SVG` (or
  `STUDIO3SVG_CLI`) selects a custom path.
- Installer now checks all dependencies (Node 22+, numpy, Pillow, Inkscape).
- README: dependency table and troubleshooting.

## 2026-12-12

- Fixed image placement for rotated objects: use the object's own matrix.
- Fixed images with white margins: apply the content bounding-box offset.
- Made the `studio3svg` CLI path configurable with `STUDIO3SVG`.
- Added installer, uninstaller, CI and README.

## Earlier

- Initial Inkscape input extension for Silhouette Studio `.studio3`, built
  around the `studio3svg` parser.
