# Text geometry

Text is sampled into ordinary Gaussian geometry on CPU using Pillow/FreeType and NumPy. The exported GLB contains positions, scales, rotation, color, opacity and ordinary node TRS tracks; it contains no font, texture, text extension or external reference. The existing SPZ static path can flatten it. No Viewer modification is required by the format; real rendering/visual acceptance is separate.

## Setup (Debian/Ubuntu/Linux Mint)

```sh
sudo apt install fonts-dejavu-core fonts-noto-cjk
python -m pip install -e '.[service,test]'
gaussianart fonts
```

Dockerfile installs these system fonts in its runtime image. Font files are not bundled with this source or outputs. `fonts` reports existence of the five known font files; compile checks font readability and individual cmap coverage. `sans`, `serif`, `mono` use DejaVu; `sans_jp` (default) and `serif_jp` use Japanese face 0 of the Debian Noto CJK TTC. Other operating systems need equivalent files at these paths or a local operator adaptation of `FONT_FILES`. No user-supplied path, URL or downloadable font is accepted. Custom font registration is deferred.

## Geometry fields

```json
{
  "type": "text", "text": "鷹合研究室", "font": "serif_jp",
  "size": 0.65, "depth": 0.10, "count": 6600,
  "layout": "line", "sampling": "fill", "plane": "xy"
}
```

| Field | Default | Meaning |
| --- | --- | --- |
| text | required | 1–64 Unicode code points, up to four lines for line layout |
| size | required | em height in world units, .02–3; NOT Gaussian sigma |
| count | required | base samples (before glow and repeats), 1–100000; at least one per visible glyph |
| font | sans_jp | registered alias |
| sampling | fill | fill ink or outline (one-pixel inner raster boundary, includes holes) |
| layout | line | line, vertical, circular |
| plane | xy | XY faces +Z; XZ faces +Y, text top toward -Z |
| depth | 0 | 0–1 world units, samples distributed through centered depth |
| tracking | .05 | extra spacing in em units |
| align | center | line only: left, center, right relative to advance origin |
| line_spacing | 1.25 | line only: baseline pitch in em units |
| radius | required for circular | baseline centre-strip radius, .02–5 |
| start_angle_degrees | 0 | circular only, start at +Y in XY or -Z in XZ, positive clockwise |
| clockwise | true | circular only; false reverses reading direction and glyph orientation, not mirror |

Circle layout follows a curved strip, not automatic full-circle justification. Text that does not fit or crosses the centre is rejected. In counterclockwise mode the glyph top points toward the centre. Vertical mode stacks upright characters, not professional Japanese vertical shaping. Line layout uses individual glyph advances, without kerning/ligatures/complex-script shaping. Combining marks, control characters except LF, and RTL text are rejected; use precomposed characters. Missing glyphs are explicit errors (including unsupported symbols). This is not a complete typography engine.

Each glyph uses a bounded 96 px/em raster, threshold 128; an outline is the inside boundary, including holes. Deterministic seeded stratified samples are distributed among glyphs according to ink area or boundary length, with a minimum of one per visible glyph. Depth is a volumetric particle approximation, not a mesh extrusion or solid surface reconstruction. Default sigma is inferred from sampling density; `style.size` optionally overrides the in-plane sigma. Increasing count or reducing text length generally improves legibility, but very small lettering, outline, thick depth and strong halos require visual tuning. All style, repeat, transform and animation rules remain the same. Each layer is a single node; there is no automatic per-character motion. To animate letters separately, create separate text layers. `count × repeats × (2 if glow > 0 else 1)` is charged to the existing quality budget. No silent budget reduction.

## Examples and LLM

```sh
make demo PYTHON=python
gaussianart generate --prompt '「鷹合研究室」の金色の立体文字と青い回転する円を作ってください．' --quality high --motion animated --output output/llm-text.glb
```

`luminous-kanji`, `circular-script`, `lab-logo` are examples, not templates chosen by the LLM. Planner schema includes the text primitive, font availability and guidance about preserving literal characters, placement and budget. HTTP contract is unchanged; the independent service uses the same compiler. Exact lettering adherence is not enforced semantically against arbitrary natural-language requests and must be checked in real model tests.
