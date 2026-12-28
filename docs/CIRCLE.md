# Parametric circle design

This CLI and Generation API feature uses the unchanged v1 design schema. The inscription is a text
layer with radial repeats, measured from actual glyph advances and ink extents.
The phrase pitch includes a small seam margin. Automatic repetition aims for
an em of 0.32 world units within the annulus; incompatible explicit repetition
counts are rejected instead of clipping the text. The default plane is XZ.

The six built-in compositions are deterministic. Geometry and literal text
are not provided by the LLM. An optional theme request accepts only three
hex colors, bounded static glow, loop duration, spin direction and scale pulse.
No new output formats, shader requirements, or dynamic opacity channels are
introduced. Design and report sidecars preserve the resolved settings.

The exact engine count, including radial copies and halo samples, determines
quality scaling. Draft omits minor decoration and may sacrifice readability.
The optional center text is intended for short inscriptions. Noto CJK fonts
must be installed. The service endpoints are unchanged.
