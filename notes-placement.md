# Image-fill placement in Silhouette Studio `.studio3`

Notes written while fixing the Inkscape importer's image placement for the
"sheet" images (`toperi`, `barba`, `s22`, `slamki`).

**Result:** an image-bearing shape stores its outline **twice**: a local copy in
block A and the current page copy in block P.  The image fill's 3x3 pattern
matrix `PM` maps image pixels to the *local* frame, so the image's page
transform is

```
image -> page = T · PM
T = affine(local block-A outline -> page block-P outline)
```

`T` is **not** the 65-byte transform matrix `M`, and the group/instance matrix
is not needed.  This rule reproduces the Studio previews; for the
"sheet" images it shows one character per topper, zoomed and clipped.

---

## 1. What is stored where

A shape record is

```
[00][01 u32 size][block A ...][65-byte transform][01 u32 size][block P ...][styles]
```

`parse_studio3()` already returns the block-P path and the 65-byte transform.

### 1.1 Block A contains a second, local copy of the outline

The end of block A holds the same point list in local coordinates.  Each point
record is

```
01 <type> 00 00 00   anchor x,y (2 f32)   flag_in [handle x,y]   flag_out [handle x,y]   3 trailer bytes
```

`<type>` is `0x11`, `0x19` or `0x21`; `<type>+1` is the whole record length
(checksum).  The last record ends exactly at the end of block A.  For every
image-bearing shape in all eight test files, the local anchor count equals the
block-P point count (72/72 objects).

| file | image objects | local points = page points | max affine residual (mm) |
|---|---:|---:|---:|
| tri/toperi.studio3 | 19 | 19/19 | 4.2e-5 |
| barba/barba.studio3 | 17 | 17/17 | 2.6e-5 |
| tri/s22.studio3 | 7 | 7/7 | 3.4e-5 |
| tri/slamki.studio3 | 6 | 6/6 | 1.5e-5 |
| more2/kutiya2.studio3 | 2 | 2/2 | 1.4e-5 |
| mask/mask.studio3 | 5 | 5/5 | 1.8e-5 |
| s2/hat.studio3 | 2 | 2/2 | 1.9e-5 |
| s2/slamki_old.studio3 | 14 | 14/14 | 2.5e-5 |

The local outline can have several subpaths; the point records are interleaved
with subpath headers, but scanning all strictly-valid point records gives the
points in the same order as block P.  A least-squares affine fit between the
two point lists is exact to < 5e-5 mm on all 72 objects, which proves the
correspondence.

### 1.2 The 3x3 pattern matrix

After the image reference (hex key or name, length-prefixed) there are 12 zero
bytes, then the fill block:

```
08 00 04 00 00 80 3f 00 00 80 3f 00 00 00 00 00 01 00 01 00 00 80 3f ...
... 3x3 matrix at offset +56 (9 f32, row major) ...
```

For sheet images this matrix is the normalisation of the whole image:

```
toperi image 0 (1400x974):  PM = [2/1400, 0, -1;  0, 2/974, -1;  0,0,1]
toperi image 1 (1600x1200): PM = [2/1600, 0, -1;  0, 2/1200,-1;  0,0,1]
s22/slamki    (2500x2500):  PM = [2/2500, 0, -1;  0, 2/2500,-1;  0,0,1]
```

It maps image pixel `(u,v)` into local `[-1,1]^2`.  For plain image objects the
matrix is often the identity (`PM = I`; `kutiya`, `hat`'s second image, the old
straws).

I did not find a second placement matrix, a tile count, or a "fit mode" flag:
the fill block prefix and all bytes after the matrix are identical in the
crop-style files (`toperi`, `s22`, `mask`) and the old straws.  Any tiling is a
property of the renderer repeating the same 3x3 tile; the files tested here are
explained by one copy plus the clip outline.  A general `PM` (rotation, scale,
translation, repeat period) is handled by the formula.

### 1.3 What the 65-byte transform really is

The 65 bytes at the end of block A are `M` (9 f32), `centre` (2 f32), `extents`
(4 f32), u32 2, u8 0.  `M` maps the **local** outline to the stored rectangle
`centre ± extents`; it is a cached/reference transform, not the live page
placement.

Example `toperi` object 4290:

```
M      = [132.0638, 0, 86.0436;  0, 91.8784, 201.6831]
centre = (79.8969, 158.0497), extents = (18.0252, 27.2549)
local anchor bbox = [-0.1768,-0.7713, 0.0899,-0.1784]
M(local bbox)     = [62.69,130.81, 97.92,185.30]  == centre ± extents
block-P page bbox = [90.99,196.16,139.81,271.97]  (different place and size!)
```

`T` fitted from the same local points to the **block-P** points is

```
T = [183.0268, 0, 123.3548;  0, 127.8453, 294.7688]
```

`T` is 1.39× larger than `M` and at a different origin: the object was scaled
and moved after the stored reference were written.  This is exactly why the old
code (which used `M`, or centred the `2*M`-sized image on the frame) showed the
wrong character.

For `s22` the object was not moved: `T`'s scale is 78.811 vs `M`'s 78.819, but
its translation is (52.116, 57.245) while the frame bbox centre is
(57.677, 54.139) — 6.3 mm apart.  The old "centre on the frame bbox, rotate by
the group matrix G" rule only approximates `T`; the group matrix's rotation does
equal `T`'s rotation (60.1°), but its translation must not be used as the image
centre.

The instance/group matrices found by `instance_matrices()` are therefore not
needed for image placement: `T` already contains the copy's rotation, scale and
translation.  For `toperi`/`barba` they are near-identity translations or
absent; for `s22` they are the copy rotations.

---

## 2. The placement formula

Coordinates are page mm, origin top-left, y down.  Let

* `P` = the block-P point list `(x,y)` (page mm),
* `Q` = the local block-A point list `(x,y)` (same order, same count),
* `PM` = the 3x3 pattern matrix, row major,
* `T` = least-squares affine `Q -> P`:

```
    [a  b  tx]        X = a*x + b*y + tx
T = [c  d  ty]        Y = c*x + d*y + ty
```

Then with `PM = [[p0,p1,p2],[p3,p4,p5],[0,0,1]]`:

```
T3 = [[a,b,tx],[c,d,ty],[0,0,1]]
F  = T3 · PM                 # image pixel -> page
SVG matrix(a,b,c,d,e,f) =
    ( F00, F10, F01, F11, F02, F12 )
```

The image element keeps `width = image pixel width`, `height = image pixel
height`, `preserveAspectRatio="none"`; the clip path is the block-P outline
(with its holes, `clip-rule:evenodd`).  No ink-bbox subtraction, no 0.5–4×
guard, no frame-centring and no group matrix.

For the sheet pattern this expands to:

```
image displayed width  = 2 * T_scale_x
image displayed height = 2 * T_scale_y
```

which is the old `2*|M0| x 2*|M4|` rule with `M` replaced by the live `T`.

### Crop check (toperi object 4290)

```
F = [0.2614669, 0, -59.672057;  0, 0.2625160, 166.923511]
image displayed size = 366.05 x 255.69 mm
frame bbox page      = (90.993,196.156) .. (139.813,271.967)
frame bbox in image pixels (via F^-1)
                     = (576.23,111.36) .. (762.95,400.14)
yellow character ink bbox in the 1400x974 sheet
                     = (577,117) .. (758,394)
```

The frame lands exactly on the yellow "Barbabum" cell, which is what the
preview shows.  The old `M`-based placement landed on the blue "Barbarico"
cell (and was rejected by the old 0.5–4× guard because `2*M0/frame_width` is
5.4).

### Pattern/tiling case

For a general pattern fill, `PM` is the tile period in local coordinates and
`T` maps local to page; repeating the tile is repeating `F` by its linear part.
In the files here the tile is the whole sheet and the shape clips one copy.  In
the converter's SVG (`slamki_ref/theirs.svg`) the tile is an
`<pattern>` with inner image 2000x2000 (80% of the stored 2500x2500) and

```
patternTransform linear norm = sqrt(0.03929142^2 + 0.06832845^2) = 0.078819
2000 * 0.078819 = 157.64 mm = 2 * M0        (M0 = 78.8193)
```

so `0.078819 = M0/1000 = 2*M0/2000`: the converter resampled the image to 80%
and kept the displayed size `2*M0`.  That number is the *stored* object scale
`m0`, not the live `T` (they agree for s22 only because that object was not
moved).  The converter also uses the stored rectangle/frame-bbox centre and
the `0.990724` calibration from the earlier notes; those are converter
properties, not file fields.  The file/preview uses `T·PM` without any
calibration constant.

---

## 3. Evidence against the previews

The harness `s2/regress.py` (run with `--dev`) renders the SVG with Inkscape
and compares it with the embedded Studio previews (aligned by content, 512px
thumbnails).  Mean absolute RGB difference after uniform scaling to the
preview content box (lower is better):

| file | preview diff, old code (page / drawing) | preview diff, new code (page / drawing) |
|---|---:|---:|
| tri/s22.studio3 | 14.25 / 14.41 | **4.44 / 4.59** |
| tri/slamki.studio3 | 13.59 / 13.98 | **4.88 / 5.38** |
| tri/toperi.studio3 | 31.9 / 21.5 | 41.42 / **4.58** |
| barba/barba.studio3 | 34.77 / 35.1 | **4.59 / 6.63** |
| more2/kutiya2.studio3 | 3.84 / 3.03 | 3.84 / 3.03 (unchanged: identity pattern) |
| mask/mask.studio3 | 3.4 / 3.24 | 3.4 / 3.24 (unchanged) |

`toperi`'s page export is 41.4 because 18 shapes are outside the 210x297 page;
the drawing-bounds render (what the preview shows) is 4.58 and matches.  The
report's hard-coded "WRONG images" verdict for toperi/barba is stale; the
generated side-by-sides `s2/regress_dev/B03_toperi_preview_vs.png` and
`B04_barba_preview_vs.png` show the individual characters.

For `s22` object 2156 I also compared the predicted placements against the
preview by classifying its blue-green background inside the outer badge
subpath: `T·PM` agrees on 89.0% of 9045 pixels, while the old frame-centred
placement agrees on 79.0%.  (This avoids the vector text overlays that confuse
a pixel MAD near the badge edge.)

### Known-good converter references

The reference PNGs are **another converter's** output, not the Studio preview.
The old code was tuned to them.  With the final patch:

| reference | old | new | known-good |
|---|---:|---:|---:|
| ref/slam-theirs.png (old straws, 700) | 2.181 | **2.181** | 2.18 |
| ref/theirs.png (hat, 420) | 1.721 | **1.653** | 1.72 |
| mask/theirs.png (mask, 600) | 3.660 | **3.651** | 3.66 |
| ref/stickers-theirs.png (stickers, 500) | 8.168 | **7.622** | n/a |
| slamki_ref/theirs.png (new straws, 500) | 58.249 | 58.898 | n/a (not like-for-like) |

The new-straws converter reference is not like-for-like: the harness's visual
verdict records it as 7 straws plus registration marks with the artwork rotated
inside the contours, while the Studio preview (which our output now matches)
has 6 straws.  That reference was already 58.2 with the old code.

---

## 4. Why identity-pattern objects keep the old path

The exact rule is `T·PM` for every pattern.  For `PM = I` (the old straws,
`kutiya`, and `hat`'s second image) the current code already produced an image
that fits the converter's stored rectangle; switching those to `T` changed the
old-straws reference diff from 2.18 to 7.95 (the difference is a ~0.4%
anisotropy: the converter/stored rect is anisotropic, `T` is a similarity).
Because the old-straws reference threshold must stay ~2.18, the patch applies
the exact `T·PM` path only when `PM` is not the identity, and falls back to the
existing fit logic for identity patterns.  The fallback also preserves
`kutiya` and `hat`'s second image.

If matching the app preview for identity-pattern files is ever preferred over
the converter reference, remove the identity guard in `fill_placement()`; the
preview diff for old straws changed only from 46.75 (old) to 44.17 (new) in my
own page-grid check (the harness's official drawing-bounds diff was not
measured for old vs new on that file because the reference threshold was
already met).

The `npts <= 4 and n_filled >= 5` rule (rectangle frame + vector illustration →
reference image) is kept in the new path too; without it mask's 570x570 JPEG
rectangle is drawn and the mask reference diff jumps to 19.9.

---

## 5. Code patch

The dev copy `studio3-input/studio3_input.py` is patched.  The original is
saved as `s2/studio3_input.orig.py`; the unified diff is
[`s2/studio3_input.patch`](studio3_input.patch).  The installed copy under
`~/.config/inkscape/extensions/` was **not** touched.

New helpers:

* `_point_records(block)` — extracts the local outline anchors from block A,
  validating the record type/length and the 3-byte trailer.
* `_fit_affine(src, dst)` — least-squares 2x3 affine with a 0.5 mm residual
  sanity check (all tested objects fit to < 5e-5 mm).
* `pattern_matrix(d, record_offset, ref_name)` — locates the image reference
  string in block A, skips its 12 zero bytes, and reads the 3x3 matrix at
  fill-block + 56; falls back to the `08 00 04 00 00 80 3f` signature.
* `fill_placement(d, record_offset, shape, ref_name)` — fits `T`, composes
  `T·PM`, returns the SVG six-float matrix.

`load()` now tries `fill_placement()` for every image object before the old
`Gm` / `image_transform` / `use_rect` code, draws the image with the full pixel
dimensions and the new matrix, clips with the block-P path, and falls back to
the old code when `fill_placement` returns `None`.

---

## 6. Reproduce

```
cd /home/tony/Documents/deepseek-harness/default-workspace
# full regression on the dev copy (A + B, page and drawing-bounds renders):
python3 s2/regress.py --dev --out-dir s2/regress_dev --report s2/regress_dev_report.md

# individual reference checks:
#   s2/regress_dev/A1_slam_old_w700.png  vs ref/slam-theirs.png
#   s2/regress_dev/A2_hat_w420.png       vs ref/theirs.png
#   s2/regress_dev/A3_mask_w600.png      vs mask/theirs.png
# preview side-by-sides:
#   s2/regress_dev/B03_toperi_preview_vs.png
#   s2/regress_dev/B04_barba_preview_vs.png
#   s2/regress_dev/B01_s22_preview_vs.png
#   s2/regress_dev/B02_slamki_preview_vs.png
```

The harness uses `HOME=/home/tony`, Inkscape with `--export-area-drawing` for
the preview comparison, and the "drop alpha" RGB mean-absolute-difference metric
that produced the original 2.18 / 1.72 / 3.66 numbers.

Useful diagnostics from this investigation:

* `s2/scan_all.txt` — per-image-object dump of `M`, `c`, `extents`, `PM`, `T`
  and the resulting full image bbox for toperi/barba/s22/kutiya/mask/hat/old
  straws; every object showed matching local/page point counts and affine fits.
* `s2/regress_dev/` — new renders, side-by-sides, and the full report.
* `s2/regress/` — old-code renders/report used for the comparison.

## 7. Caveats / open items

* The local-point record format is decoded from examples; types outside
  `{0x11,0x19,0x21}` were not observed for image objects.  If a future file has
  other point types, `_point_records` would fail to find the matching count and
  `fill_placement` returns `None` (safe fallback to the old logic).
* `pattern_matrix` relies on the image reference string occurring in block A
  followed 12 bytes later by `08 00...`.  The signature fallback covers a
  changed prefix; a file with several fill blocks could pick the wrong one,
  but the affine fit plus the `T` residual check rejects nonsense.
* The `T` fit assumes the local and page point lists have the same length and
  order.  All 72 image objects tested satisfy this; if counts differ the
  function tries the last `n` local records and otherwise falls back.
* The image fill is clipped by the block-P path; for images that are reference
  objects with 4-point rectangles the existing skip rule is still applied.
* The off-page page-size issue (toperi's right cluster, etc.) is separate from
  image placement and is not changed here; the drawing-bounds render matches
  the preview.
* The exact rule for identity-pattern objects is also `T·PM`; the patch keeps
  the old fit path there solely to preserve the converter-reference thresholds.
