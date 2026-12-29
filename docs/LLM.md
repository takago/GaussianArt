# LLM planner

The independent Core still accepts local design JSON without network access. The planner uses the Python standard library to call an operator-configured OpenAI-compatible `/chat/completions` endpoint. The dotenv parser is used for configuration; no SDK, GPU, model downloads, tool calls, shell or generated code. The API prefix (usually `/v1`) is part of the base URL.

## Configuration

Copy `.env.example` to `.env`, restrict permissions (`chmod 600 .env`), edit model and endpoint, and run the CLI directly. Each LLM CLI invocation and default `LLMConfig.from_env()` reads only the current directory’s `.env`, with defined project keys overriding inherited environment variables (missing keys fall back to the environment). Use `--env-file PATH` or `--no-env-file` on the CLI to select a different file or bypass it. Explicit `LLMConfig.from_env(mapping)` uses only that mapping. The service reads one snapshot at startup; restart after changes. Values are parsed as data without shell execution or interpolation. Never commit keys. Local services that do not require a key may leave it empty. Remote HTTP requires `GS_ART_LLM_ALLOW_HTTP=1` and is only for an isolated development network. HTTPS verifies certificates and hostnames using Python/OpenSSL system trust by default. Compose selects the read-only host CA bundle through `SSL_CERT_FILE` (host source defaults to `/etc/ssl/certs/ca-certificates.crt`; override with `GS_ART_HOST_CA_FILE`). An explicit `GS_ART_LLM_CA_FILE` takes precedence and must point to a readable file inside the runtime. Leave it unset/empty to use system trust. Recreate the container after host CA updates or Compose configuration changes. No automatic redirects or environment proxy usage. No arbitrary endpoint supplied by a model.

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
| GS_ART_LLM_VERIFY_TLS | `1` (default); `0` disables certificate and hostname verification for this LLM connection only |
| GS_ART_LLM_CA_FILE | unset/empty: system trust; optional explicit custom TLS CA file |
| GS_ART_HOST_CA_FILE | Compose only: host CA bundle path, defaults to `/etc/ssl/certs/ca-certificates.crt` |
| GS_ART_LLM_MAX_TOKENS | unset, optionally 256–65536 |
| GS_ART_LLM_TOKEN_FIELD | `max_tokens` or `max_completion_tokens` |

`json_object` requests JSON mode; `prompt` omits response_format for gateways without structured output support. `json_schema` sends the existing draft-2020-12 schema with `strict:false` because its optional fields and oneOf are not the strict OpenAI subset; compatibility depends on provider. No automatic mode fallback. All modes validate locally, and no mode guarantees artistic quality. `reasoning_effort=auto` omits the field; other choices are forwarded only when explicitly set. Token-limit fields are omitted by default. HTTP/transport errors, refusals, truncated results and invalid response envelopes fail immediately; only rejected design content gets a bounded repair request, using original artistic request plus validation feedback. The response must contain a single JSON object, not Markdown fences or prose. Response envelope limited to 1 MiB, design 256 KiB, prompt 16 KiB. Invalid designs are never executed or silently reduced.

## Development-only TLS opt-out

Prefer installing the provider CA or setting `GS_ART_LLM_CA_FILE`. For an isolated development network, explicitly set `GS_ART_LLM_VERIFY_TLS=0` in `.env` (or pass `verify_tls=False` to `LLMConfig`). This disables certificate **and hostname** verification only for the planner's HTTPS connection. TLS encryption remains, but the peer is unauthenticated; an attacker can intercept the API key or prompts. CA settings are unused while verification is disabled. There is no automatic insecure fallback. HTTP permission remains separate. The Generation Service reads the setting at startup; recreate the container after changes. Restore `1` when the CA is trusted.

## Commands

```sh
gaussianart generate --prompt 'Create a luminous blue and golden spiral sculpture' --motion animated --output output/spiral.glb
gaussianart revise --design output/spiral.glb.design.json --prompt 'Make it more delicate and halve the spin speed' --output output/spiral2.glb
gaussianart generate --prompt 'A still abstract sculpture' --output output/sculpture.spz
```

`--prompt-file` accepts UTF-8 text instead of `--prompt`. `--motion auto` is default; `static` or `animated` forces the relevant constraint. SPZ always requires static and the separately installed encoder. A GLB may be static or animated. `--quality` sets a hard point limit; not an automatic detail reduction. The planner does not select existing examples. Revision sends the previous complete design and requests a new complete design; preservation of requested unchanged details is best effort, not a semantic guarantee. Saved designs can be edited/recompiled offline using `generate --design`.

For LLM generation `art.glb`, `art.glb.design.json` and `art.glb.report.json` are produced. Report includes the original prompt, model, response mode, attempt count, generation/validation/export time and file metadata, not the API key, URL or raw model reasoning. Prompts and generated designs can contain private data; only share them deliberately. All three files are staged before publication; individual file creation/replacement is atomic, not a multi-file transaction. Existing regular outputs are replaced by default after successful generation. Set `GS_ART_OVERWRITE=0` in `.env` to protect them. `--force` and `--no-overwrite` override the setting. Input files, directories and symlinks remain protected. Use a new output name when revising a design stored in the corresponding output sidecar. A process crash or failed forced replacement can leave a partial group of files. No automatic history database.

## Python API

```python
from gaussianart import LLMConfig, OpenAIPlanner, plan_design, write_glb
planner = OpenAIPlanner(LLMConfig.from_env())
result = plan_design('A rotating crown of stars', planner, motion='animated')
write_glb(result.scene, 'stars.glb')
```

`PlanResult` includes validated design, compiled scene, attempts, LLM seconds and validation/compile seconds. For revision pass `previous=load_design(...)`. The planner and CLI are independent of HTTP job management; the optional Generation API adapter calls this same planner. LLM response mode support, quality and latency must be evaluated with the actual configured model; mocked responses are not real LLM generation.

The planner advertises available font aliases and `text` geometry. See [text geometry](TEXT.md). The schema remains v1 and all existing shapes are unchanged. User-generated Japanese text GLBs have been reported; exhaustive literal-text fidelity is not verified.

## Whole-design planning

Creation and revision use the same bounded whole-design planner. `GS_ART_LLM_ATTEMPTS` is the maximum number of requests (1–4) for content validation failures. There is no automatic fallback to layer-by-layer planning. As of v0.1.3, the old `GS_ART_LLM_PLANNING_MODE` setting is no longer necessary. Legacy `staged` and `auto` values are accepted with a warning and normalized to `direct`; invalid values are rejected. The Python `LLMConfig.planning_mode` argument is retained only for compatibility.

The CLI report retains `planning_mode` (`direct`), `attempts` and per-attempt `diagnostics` with result categories and timing. Enable `GS_ART_LLM_TRACE=1` for safe progress on stderr. Exact literal-text fidelity in freeform designs still requires checking; use the parametric `circle` command when fixed lettering and automatic full-circle layout are required.

## SSE streaming (v0.1.1)

SSE is enabled by default (`GS_ART_LLM_STREAM=1`); set `0` for providers without SSE support. `GS_ART_LLM_STREAM_USAGE=1` optionally requests usage metadata via `stream_options.include_usage`. Whole-design planning and circle theme requests support SSE; final JSON validation remains unchanged. See [streaming](STREAMING.md) for counters, cancellation and compatibility.

Configure `GS_ART_LLM_REASONING_EFFORT=auto|none|low|medium|high` in `.env` alongside the other LLM settings. CLI reads the file on each invocation; the Generation Service reads it at startup and requires restart for changes. `auto` omits the provider field. Neither CLI flags nor Generation API form fields override effort. Provider connection settings are not client parameters.
