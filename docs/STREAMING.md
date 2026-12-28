# LLM SSE streaming — v0.1.1

Works with whole-design generation and revision, and optional circle theme requests. The transport itself uses the standard library. CLI and service share the same transport. Generation API clients still submit/poll/download jobs; the Generation API itself does not emit SSE.

## Configuration

Set these values in `.env` (or export them with `--no-env-file` on the CLI):

```dotenv
GS_ART_LLM_STREAM=1
GS_ART_LLM_TRACE=1
# Optional: ask the provider to include token usage, only if supported.
# GS_ART_LLM_STREAM_USAGE=1
```

`GS_ART_LLM_STREAM=1` is the default. Set `0` for non-streaming providers. Both stream flags accept 0/1 or true/false. Stream mode sends `stream:true` and `Accept: text/event-stream`. Usage requests are opt-in (`stream_options: {include_usage:true}`); no automatic fallback or duplicate paid request if the provider rejects an option. Response modes, reasoning effort, TLS verification, token caps, and repair policy remain unchanged.

## Progress and reports

`TRACE=1` prints bounded metadata to stderr on the first reasoning/content delta, approximately every two seconds when events arrive, and on successful completion. No prompt, response text, reasoning text, API key, or URL is printed by the stream receiver. Stdout remains the CLI result JSON.

Per-attempt `diagnostics` in successful CLI reports can include:

- `stream`: actual request mode.
- `first_delta_seconds`: first nonempty text delta (content or supported reasoning field), including request/connection time. Null if absent.
- `ttft_seconds`: first nonempty **content** delta (time to first design text, not necessarily first model token). Null if absent.
- `content_bytes`: assembled UTF-8 content bytes; `sse_events`: parsed JSON events, not token counts.
- `prompt_tokens`, `completion_tokens`, `total_tokens`: only when provided by the provider. Also recorded for non-stream responses when present.
- `completion_tokens_per_second_estimate`: provider-reported completion tokens divided by elapsed time from first text delta to stream completion; approximate, can include reasoning and transfer overhead. No invented token count.

## Completion, limits and failures

Reads UTF-8 SSE with LF or CRLF, blank-line event boundaries, multiple data lines, comments/keepalives, one choice (index 0), content deltas and optional usage-only chunks. Recognized reasoning fields (`reasoning_content`, `reasoning`) are not appended to design JSON or saved. Requires a normal `finish_reason: stop` and a `[DONE]` event. Providers returning buffered JSON, omitting `[DONE]`, or using nonstandard framing can use non-streaming instead. No transparent fallback on transport errors. Compressed responses are rejected as before. SSE wire limit 16 MiB, individual event and assembled content limits 1 MiB; design validation retains its 256 KiB bound. Whole-design token truncation fails immediately; increase the token limit or simplify the request. Refusals, unexpected finishes/tool calls, malformed SSE or premature EOF fail without publishing partial artwork. JSON is validated only after complete receipt, not while still being generated.

Service cancellation/deadline checks happen before and after each SSE line read, and between requests and compilation/export as before. The HTTP response closes when the check detects cancellation. This is cooperative, not an unconditional interrupt of a silent connection or upstream inference; a blocked read may wait for the existing socket timeout (default 180 s). The service's public job status, single-worker design, and ephemeral retention are unchanged. The planner instance is intended for sequential use; do not share it between concurrent requests when reading `last_metrics`.

Native and Docker launches use the same environment configuration. Real gateway/model compatibility, latency improvement and cancellation at the actual inference backend must be tested locally. Streaming alone does not make JSON more accurate.
