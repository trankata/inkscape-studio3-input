# Third-party notices

## studio3svg

- Project: https://github.com/zaydmulani09/studio3svg
- License: MIT
- Role: the `.studio3` reader inside `studio3_input.py`
  (`parse_studio3` and the shape/point decoding) is a Python port of
  studio3svg's parser. Everything the extension adds on top (fills,
  embedded images, textures, placement, cut classification, page size
  scan) is its own.
- studio3svg itself is not bundled, not called, and not needed at run
  time; Node.js is not required.

## Inkscape / inkex

- Inkscape is GPL-2.0-or-later; `inkex` is used from the user's Inkscape
  installation.
