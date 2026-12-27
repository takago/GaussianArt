# Design v1

The normative structural schema is `gaussianart/design.schema.json`. The compiler adds semantic validation and budgets. No generated code, expressions, filesystem paths, external URLs or arbitrary extensions are accepted. LLMs can author this data. This is the schema shipped in v0.1.0.

## Coordinate and style conventions

- Right-handed numeric Y-up world, XZ default design plane, active rotations, xyzw quaternion. Sizes/positions are arbitrary world units, not meters guaranteed by the viewer.
- Hex colors are conventional sRGB input, converted to linear Rec.709 once; gradients interpolate in linear space along sample order. GLB uses SH0 `(linear_rgb - .5) / .2820947917738781` and consistent `COLOR_0`. Color gradients on particle shapes use sample order, not a spatial gradient field.
- Stroke width approximates FWHM; cross sigma = width/2.355, tangent sigma >= 0.7 actual step or 0.8 cross sigma. Equal transverse sigmas make rotation around tangent irrelevant. Halo is a second wider, lower-opacity Gaussian, not emissive light, HDR or bloom.
- Particle `size` is sigma, not diameter. Opacity is activated alpha. Default width .014, spacing .012, size .012, opacity .85, no glow.

## Geometry

Each layer contains one geometry, style, optional uniform transform, optional repeat and optional motion. Combine multiple independently authored layers to build works. There are no artwork-type switches.

| Type | Fields | Interpretation |
| --- | --- | --- |
| polyline | points, closed | 3D vertices; optional closure |
| bezier | points, closed | piecewise cubic 3k+1 controls; adaptive flattening |
| ellipse | radius, radius_z, start_degrees, sweep_degrees | XZ ellipse; 360-degree sweep closes |
| helix | radius, height, turns | vertical helix centered at Y=0 |
| sphere | radius, count, distribution | Fibonacci directions; surface or seeded volume radii |
| torus | radius, tube_radius, count | seeded surface-area distribution; tube < major radius |
| disk | radius, inner_radius, count | equal-area radial spiral in XZ |
| cloud | extent, count, distribution | box half-extents; uniform or clipped normal |
| text | text, size, count, font, layout, sampling, depth, plane, placement fields | font raster samples; see [text geometry](TEXT.md) |

`repeat`: radial (count, optional axis and sweep_degrees; endpoint excluded) or linear (count and step). All repeated geometry belongs to the same layer/node. No nested repeats, arbitrary groups, mirror, boolean, arbitrary formulas or mesh import in v0.1.0. Different layers may specify different transforms and motions. A single layer is one root GLB node; no nested node hierarchy is emitted yet.

`transform`: translation [x,y,z], rotation {axis:[x,y,z],degrees}, uniform scale. The local shape is repeated first, then transformed. Rotation about a zero axis is rejected. For static SPZ, transforms are flattened by rotating positions and quaternions and multiplying sigmas by the uniform scale. The encoder is told RDF, matching the numeric convention used by the Server's existing exporter: the official encoder converts to stored RUB, and the current DotNet default RDF decoder converts back to the same numeric world. Do not preflip these numbers a second time. Physical orientation and color on real viewers still need verification.

## Motion

Duration 0 denotes static; .25–60 seconds denotes a loop. Each animated layer uses either `animation` or `keyframes`.

- spin: integer turns, optional axis, local rotation after base orientation (q_base * q_spin).
- orbit: integer turns, optional axis and pivot, rotates the base translation around the pivot; does not rotate layer orientation.
- bob: amplitude, cycles, optional axis and phase_degrees; adds sinusoidal translation in world axes.
- pulse: amplitude, cycles, optional phase_degrees; multiplies the base scale by 1+amplitude*sin(...).
- keyframes: absolute translation, rotation axis/degrees and uniform scale, time; endpoints 0 and duration must describe the same transform. Use intermediate rotation keys for full turns; shortest-arc Slerp cannot infer multi-turn movement from equal orientations.

Composition order is orbit then bob for translation, base rotation then spin, and base scale times pulse. At most one of each motion type per layer. Procedural spins use >=8 intervals/turn; oscillations >=24 intervals/cycle. Quaternion signs are made continuous between adjacent keys. Animation channels are merged by TRS property. LINEAR only. Base node pose equals the first keyframe. No per-Gaussian animation, color/alpha animation, actual particle birth/death or physical simulation. `burst-study` is a scale/translation study, not a physical firework. DotNet may fit model size to the initial pose, not the entire clip; inspect large expansions.

## Limits and reproducibility

Draft / Standard / High / Ultra = 5k / 20k / 50k / 100k maximum Gaussians after repeats and halo. JSON up to 256 KiB (file/bytes parser), depth 20, max 64 layers, 64 repeats, 32,768 total track keys, bounded curve discretization, world bounding radius 100. Explicit Python objects must satisfy structural bounds; no promise of bit-identical bytes across NumPy/platform versions. Seeded PCG64 via NumPy SeedSequence. Gaussian budgets are checked before allocating expanded geometry. Curves use bounded planning arrays. Invalid designs fail; no silent reduction of artistic detail.

## Compatibility references

- [DotNet v0.2.1 StrokeBuilder](https://github.com/takago/GaussianSplat-DotNet/blob/v0.2.1/samples/GaussianArt.Core/StrokeBuilder.cs) and [GlbWriter](https://github.com/takago/GaussianSplat-DotNet/blob/v0.2.1/samples/GaussianArt.Core/GlbWriter.cs): reference, not copied code.
- [DotNet v0.2.2 GltfLoader](https://github.com/takago/GaussianSplat-DotNet/blob/v0.2.2/src/GaussianSplat.Core/GltfLoader.cs) and [SpzLoader](https://github.com/takago/GaussianSplat-DotNet/blob/v0.2.2/src/GaussianSplat.Core/SpzLoader.cs).
- [Server v0.2.0-preview1 validators](https://github.com/takago/GaussianSplat-Server/blob/v0.2.0-preview1/server/formats.py) and [official SPZ adapter](https://github.com/takago/GaussianSplat-Server/blob/v0.2.0-preview1/generators/idol/export_spz.py).
- [SPZ pinned source](https://github.com/nianticlabs/spz/tree/467602e5fb483717f1b83a7cc3b63a11d1f1b6ab). No SPZ source is vendored. Use the pinned requirements file, not an arbitrary PyPI version.
