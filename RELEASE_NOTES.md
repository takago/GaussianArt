# GaussianArt v0.1.1

## Highlights

- Optional staged LLM planning: compact outline, per-layer restricted schemas, independent validation and targeted repair, with Python-managed IDs and Gaussian budgets.
- Direct planning remains the default. Auto mode falls back to staged planning after exhausted design validation or output truncation.
- Optional OpenAI-compatible SSE streaming for planning and revision; separates reasoning from design text, rejects incomplete streams and reports bounded progress and timing metrics.
- Optional provider token usage and approximate throughput; cooperative cancellation during SSE reception.
- Existing CLI, JSON design format, geometry, GLB/SPZ export and HTTP Generator API remain compatible. Bilingual README retains its expanded quick start and adds the new settings.

## Try the new mode

```sh
export GS_ART_LLM_PLANNING_MODE=staged
export GS_ART_LLM_STREAM=1
export GS_ART_LLM_TRACE=1
```

Keep the existing LLM configuration. Non-streaming and direct planning remain defaults. See docs/STAGED-PLANNING.md and docs/STREAMING.md.

## Limitations

Staged planning supports new artwork with up to eight layers; revisions use direct planning. Actual model success rate and latency improvements are not established. SSE needs a compatible endpoint and normal termination. Cancellation is cooperative and may wait for a socket timeout. Native SPZ, Docker runtime and integrated Server deployment remain local acceptance tests.

## Verification

139 tests passed; one native SPZ test skipped. Python wheel built successfully. All seven offline example GLBs match v0.1.0 except the generator version label. See docs/VERIFICATION.md.
