# GaussianArt v0.1.0 — Initial release

Independent CPU-based 3D Gaussian art generator with natural-language design and revision via OpenAI-compatible LLM endpoints.

- Bounded JSON design schema, procedural shapes, color and glow, repeat and loop animations.
- Japanese and Latin lettering: filled/outline, linear, vertical and circular placement, volumetric depth.
- Self-contained Gaussian GLB export, optional native SPZ v4 export for static scenes.
- CLI, Python API, standalone authenticated HTTP Generator API, CPU Docker recipe.
- Seven reproducible sample designs; no fonts or model weights bundled.

## Status and limitations

The user verified natural-language generation with Gemma-4-26B and submitted Japanese lettering GLBs from dev4. Qwen comparison, comprehensive rendering/typography checks, native SPZ encoding, actual Docker runtime, and end-to-end GaussianSplat-Server integration remain pending. The text/GLB Generator API extension requires corresponding Server support. See docs/VERIFICATION.md and docs/GENERATOR-API.md.

This release freezes dev4 geometry and animation behavior; only release metadata and documentation are updated. Fine lettering layout, advanced typography and individual glyph animation are deferred.

MIT license; see LICENSE.
