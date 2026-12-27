# Staged planner — v0.1.1

Goal: reduce the size and complexity of each LLM output, and avoid regenerating already valid layers after a later layer fails. This is an optional planner; it does not change the Gaussian format, renderer, compiler geometry or Generator API wire protocol.

## Try it (Japanese example)

Use the existing v0.1.0 LLM configuration. After exporting `.env`:

```sh
export GS_ART_LLM_PLANNING_MODE=staged
export GS_ART_LLM_RESPONSE_MODE=prompt
export GS_ART_LLM_TRACE=1

gaussianart generate --prompt '「鷹合研究室」の金色の立体文字を中心に青白い幾何学模様が回転する作品' --quality high --motion animated --output output/staged-logo.glb
```

For a controlled comparison, use identical prompt, quality, model, response mode and token limits in `direct` and `staged`, with distinct output filenames. Repeat each at least several times. Compare success rate, request count, elapsed time, error categories, artistic coherence and exact lettering. A successful staged plan needs at least one outline request and one request per layer; increased request count can outweigh lower repair cost. Keep the direct default until actual measurements justify a change.

See [LLM guide](LLM.md) for modes, limits, reports and automatic fallback. Native SPZ, real LLM quality and Docker runtime require local verification.

Optional SSE streaming is available in v0.1.1 (`GS_ART_LLM_STREAM=1`); see [streaming](STREAMING.md).
