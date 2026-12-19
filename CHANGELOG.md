# Changelog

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
