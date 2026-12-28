# LLM planner

The independent Core still accepts local design JSON without network access. The planner uses the Python standard library to call an operator-configured OpenAI-compatible `/chat/completions` endpoint. The dotenv parser is used for configuration; no SDK, GPU, model downloads, tool calls, shell or generated code. The API prefix (usually `/v1`) is part of the base URL.

## Configuration

Copy `.env.example` to `.env`, restrict permissions (`chmod 600 .env`), edit model and endpoint, and run the CLI directly. Each LLM CLI invocation and default `LLMConfig.from_env()` reads only the current directory’s `.env`, with defined project keys overriding inherited environment variables (missing keys fall back to the environment). Use `--env-file PATH` or `--no-env-file` on the CLI to select a different file or bypass it. Explicit `LLMConfig.from_env(mapping)` uses only that mapping. The service reads one snapshot at startup; restart after changes. Values are parsed as data without shell execution or interpolation. Never commit keys. Local services that do not require a key may leave it empty. Remote HTTP requires `GS_ART_LLM_ALLOW_HTTP=1` and is only for an isolated development network. HTTPS verifies certificates; a private CA may be specified with `GS_ART_LLM_CA_FILE`. No automatic redirects or environment proxy usage. No arbitrary endpoint supplied by a model.

| Environment variable | Default / behavior |
| --- | --- |
| GS_ART_LLM_BASE_URL | required, e.g. `http://127.0.0.1:8000/v1` |
| GS_ART_LLM_MODEL | required, actual gateway model ID |
| GS_ART_LLM_API_KEY | empty or Bearer token |
| GS_ART_LLM_RESPONSE_MODE | `json_object`, `prompt`, `json_schema` |
| GS_ART_LLM_REASONING_EFFORT | `auto` (omit), `none`, `low`, `medium`, `high` |
| GS_ART_LLM_TIMEOUT | 180 seconds, 1–900, socket timeout per request (not a wall-clock job deadline) |
| GS_ART_LLM_ATTEMPTS | 3, 1–4 total requests for design validation failures |
| GS_ART_LLM_ALLOW_HTTP | 0, 1 explicitly allows remote plain HTTP |
| GS_ART_LLM_CA_FILE | optional custom TLS CA file |
| GS_ART_LLM_MAX_TOKENS | unset, optionally 256–65536 |
| GS_ART_LLM_TOKEN_FIELD | `max_tokens` or `max_completion_tokens` |

`json_object` requests JSON mode; `prompt` omits response_format for gateways without structured output support. `json_schema` sends the existing draft-2020-12 schema with `strict:false` because its optional fields and oneOf are not the strict OpenAI subset; compatibility depends on provider. No automatic mode fallback. All modes validate locally, and no mode guarantees artistic quality. `reasoning_effort=auto` omits the field; other choices are forwarded only when explicitly set. Token-limit fields are omitted by default. HTTP/transport errors, refusals, truncated results and invalid response envelopes fail immediately; only rejected design content gets a bounded repair request, using original artistic request plus validation feedback. The response must contain a single JSON object, not Markdown fences or prose. Response envelope limited to 1 MiB, design 256 KiB, prompt 16 KiB. Invalid designs are never executed or silently reduced.

## Commands

```sh
gaussianart generate --prompt 'Create a luminous blue and golden spiral sculpture' --motion animated --output output/spiral.glb
gaussianart revise --design output/spiral.glb.design.json --prompt 'Make it more delicate and halve the spin speed' --output output/spiral2.glb
gaussianart generate --prompt 'A still abstract sculpture' --output output/sculpture.spz
```

`--prompt-file` accepts UTF-8 text instead of `--prompt`. `--motion auto` is default; `static` or `animated` forces the relevant constraint. SPZ always requires static and the separately installed encoder. A GLB may be static or animated. `--quality` sets a hard point limit; not an automatic detail reduction. The planner does not select existing examples. Revision sends the previous complete design and requests a new complete design; preservation of requested unchanged details is best effort, not a semantic guarantee. Saved designs can be edited/recompiled offline using `generate --design`.

For LLM generation `art.glb`, `art.glb.design.json` and `art.glb.report.json` are produced. Report includes the original prompt, model, response mode, attempt count, generation/validation/export time and file metadata, not the API key, URL or raw model reasoning. Prompts and generated designs can contain private data; only share them deliberately. All three files are staged before publication; individual file creation/replacement is atomic, not a multi-file transaction. Existing outputs are protected by default. Set `GS_ART_OVERWRITE=1` in `.env` for repeated generation, or use `--force` for a single invocation. `--no-overwrite` overrides the setting. Input files, directories and symlinks remain protected. Use a new output name when revising a design stored in the corresponding output sidecar. A process crash or failed forced replacement can leave a partial group of files. No automatic history database.

## Python API

```python
from gaussianart import LLMConfig, OpenAIPlanner, plan_design, write_glb
planner = OpenAIPlanner(LLMConfig.from_env())
result = plan_design('A rotating crown of stars', planner, motion='animated')
write_glb(result.scene, 'stars.glb')
```

`PlanResult` includes validated design, compiled scene, attempts, LLM seconds and validation/compile seconds. For revision pass `previous=load_design(...)`. The planner and CLI are independent of HTTP job management; the optional Generator API adapter calls this same planner. LLM response mode support, quality and latency must be evaluated with the actual configured model; mocked responses are not real LLM generation.

The planner advertises available font aliases and `text` geometry. See [text geometry](TEXT.md). The schema remains v1 and all existing shapes are unchanged. User-generated Japanese text GLBs have been reported; exhaustive literal-text fidelity is not verified.

## Staged planning (v0.1.1)

For models that struggle to emit a long valid design, choose the new planning mode:

Set these values in `.env` (or export them with `--no-env-file` on the CLI):

```dotenv
GS_ART_LLM_PLANNING_MODE=staged
GS_ART_LLM_TRACE=1   # optional stage/attempt/status on stderr
```

- `direct` (default): existing whole-design generation and repair.
- `staged`: first obtain a compact outline, then generate one layer at a time with a schema restricted to its selected geometry and motion. Each layer is compiled and accepted before continuing; only a rejected fragment is retried. Python assigns layer IDs, a common duration from the outline, the RNG seed and a weighted share of the Gaussian budget. Unused budget carries forward. No silent clipping, geometry substitution or incomplete output is allowed.
- `auto`: try direct with its configured repair budget first, then fall back to staged on exhausted content validation or a provider-reported output truncation. HTTP/transport errors, refusals and invalid response envelopes do not trigger fallback.

Staged mode supports 1–8 layers and procedural animation only (no explicit keyframes in fragments); its final design uses the unchanged v1 format. Each call receives the original request and compact shared outline, not the detailed accepted layers. `GS_ART_LLM_ATTEMPTS` is a per-stage limit (1–4); at most 9 × attempts calls for staged, or 10 × attempts for auto, so consider latency and the service deadline. `revise` continues to use direct whole-design revision, irrespective of the configured planning mode. Offline generation is unchanged. The same environment configuration applies to CLI and HTTP service; no wire-protocol change.

The CLI report includes `planning_mode` (actual successful mode), total `attempts` across stages (including a failed direct phase in auto), and `diagnostics` entries containing stage, attempt, result category and timing. Failure categories are coarse, not raw responses. Enable `GS_ART_LLM_TRACE=1` to see the safe progress even if generation fails and no output is published. No claim of higher success rate or lower latency on real LLMs until measured.

## SSE streaming (v0.1.1)

Set `GS_ART_LLM_STREAM=1` (default `0`). `GS_ART_LLM_STREAM_USAGE=1` optionally requests usage metadata via `stream_options.include_usage`. Both direct and staged planning support SSE; final JSON validation remains unchanged. See [streaming](STREAMING.md) for counters, cancellation and compatibility.
