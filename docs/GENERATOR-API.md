# GaussianArt Generation API (v0.1.4)

The `/v1` endpoints and protocol identifier `gaussiansplat.generator.v1` are retained during development. The submission contract is intentionally incompatible with v0.1.3 and earlier: the service issues job IDs and rejects client-supplied `job_id`. Existing GaussianSplat-Server integrations need an update. During migration, existing image generators retain their previous submission contract; the protocol identifier alone cannot distinguish the contracts. See the [Server contract](https://github.com/takago/GaussianSplat-Server/blob/main/docs/GENERATOR-API.md). GaussianArt Generation Service is a standalone generation backend, not a catalogue or WebUI.

## Discovery

`GET /health` public returns `{"status":"ok"}`; all other endpoints use `Authorization: Bearer <generator-key>` (24–512 printable ASCII non-space characters). `GET /v1/info` returns `api: "gaussiansplat.generator.v1"`, `job_id_policy: "server"`, `result_ttl_seconds` (default 3600), `max_pending: 16`, `models`. `GET /v1/models` returns `{"items":[...]}`.

| Model ID | Format | LLM |
| --- | --- | --- |
| `gaussianart-static` | SPZ v4 | required |
| `gaussianart-animated` | GLB | required |
| `gaussianart-circle-static` | SPZ v4 | optional |
| `gaussianart-circle-animated` | GLB | optional |

All entries retain `kind: object`, `input: text`, `mock: false`, `noncommercial: false`; only SPZ entries have `spz_version: 4`. Static entries are omitted without the official `spz` package. If both LLM base URL and model are unset/empty, only circle entries are advertised, with no `prompt` parameter. A partially configured LLM fails startup. Discovery is not a readiness guarantee.

Each descriptor adds `parameters`, a map of permitted form fields to descriptive metadata (`type`, optional `enum`, `default`, `required`, `minLength`, `maxLength`, `maxBytes`, `minimum`, `maximum`). This is a restricted UI description, not executable JSON Schema. Missing `default` for repeat means automatic. Clients must allowlist model IDs and fields; metadata does not authorize arbitrary endpoints or code. No LLM provider name, URL or credentials are exposed.

## Submit

`POST /v1/jobs`: multipart form without uploaded files (also accepts application/x-www-form-urlencoded); explicit Content-Length required; total encoded body <=64 KiB. Strictly allowed fields:

| field | free generation | circle generation |
| --- | --- | --- |
| `model` | advertised ID | same |
| `prompt` | required nonblank UTF-8, <=8192 bytes | optional theme request; empty/omitted means no LLM |
| `quality` | draft / standard / high / ultra, default standard | same, default high |
| `seed` | optional decimal integer 0..2^63-1 | same, default 42 |
| `style` | forbidden | lotus / summoning / celestial / oriental / cyber / alchemy, default lotus |
| `text` | forbidden | required visible inscription, 1..64 characters |
| `center_text` | forbidden | optional 1..64 characters, empty means absent |
| `repeat` | forbidden | optional decimal integer 1..64, default automatic |

Quality budgets remain 5000 / 20000 / 50000 / 100000 Gaussians. Seed controls design RNG, not LLM sampling. Glyph support and actual layout fit are validated during generation; a structurally valid request can still fail. A theme controls presentation only, not literal text or basic geometry. All LLM configuration, including `GS_ART_LLM_REASONING_EFFORT`, is fixed at service startup. `auto` omits the provider field. No per-job provider/model/key/base URL/profile/effort overrides; these form fields return 422.

Return HTTP 202 with a state object containing a server-generated UUIDv4 `id`. Client-supplied `job_id` is rejected (422). Optional `Idempotency-Key` request header: a single 1–128 printable ASCII non-space string, excluding commas; a random UUID is recommended. No key means every accepted POST creates a new job, even for identical parameters. With the same key, identical normalized model, prompt, quality, seed, style, text, center_text and repeat return the existing state and original server ID; differing parameters return 409. The key is scoped to the single service trust boundary and is never returned in job state. Key lookup and submission are atomic under the queue lock, including when capacity is full. Omission and explicit defaults are equivalent for circle quality/style/seed. The key is retained only with the job; deletion, expiry or restart removes it. Reusing it afterward creates a new job. Persist the key before first submission and retry uncertain delivery with the same key; do not retry a known accepted job that disappears after restart. This is bounded in-memory deduplication, not durable exactly-once execution. Unknown, duplicate or uploaded-file fields are rejected. No prompt echo in job state. Static enforces no motion; animated requires actual motion. No callbacks, arbitrary result paths or URLs.

## Lifecycle

| Method | Path | Response |
| --- | --- | --- |
| GET | `/v1/jobs/{id}` | state |
| POST | `/v1/jobs/{id}/cancel` | state; send JSON `{}` |
| GET | `/v1/jobs/{id}/result` | exact content bytes, application/octet-stream |
| GET | `/v1/jobs/{id}/thumbnail` | 404 (not supplied) |
| GET | `/v1/jobs/{id}/camera` | 404 (not supplied) |
| DELETE | `/v1/jobs/{id}` | `{"deleted":"uuid"}` after terminal and worker exit |

State fields: `id`, `model`, `status` (queued/running/completed/failed/cancelled), `phase` (queued/preparing/generating/encoding or terminal status), `created_at`, `updated_at` (Unix seconds), `error` (null or bounded code), `result` (null except completed). `result` example:

```json
{"kind":"object","format":"glb","gaussian_count":4400,"files":{"content":{"bytes":321624,"sha256":"<64 lowercase hex digits>"}}}
```

For static output `format` is `spz`. Result hash describes the exact downloaded bytes. No compressed HTTP transport or external references. Catalogue must independently verify length, hash, extension-free SPZ v4 or compatible GLB, actual count, and animated/static properties, then publish and sign using its own identity. No service signature or catalogue credentials required. Suggested Server integration: persist a local job UUID and a separate nullable remote job UUID. Persist the local UUID as the Idempotency-Key before dispatch; submit without job_id, record the returned remote ID, then use that ID for polling, cancellation, result and cleanup. On uncertain submission retry the same key and normalized fields while retention is assured. Validate the returned ID as a UUID and never treat it as a local catalogue identifier. Dispatch text form fields, choose validation and content filename from the allowlisted model capability, not untrusted response metadata; preserve existing image jobs and SPZ branches. Make the image field optional only for text model jobs. Keep existing database migration/dispatch/cancellation/cleanup behavior; do not silently regenerate accepted jobs lost after restart.

HTTP 401 missing/wrong key, 404 unknown/expired job or optional asset, 409 conflicting Idempotency-Key/not ready/not deletable, 411 missing or malformed Content-Length, 413 body limit, 422 invalid form/model/fields, 429 queue/retention count limit. Error codes for failed generation: `llm_failed`, `invalid_design_or_output`, `generation_failed`, `timeout`, `result_capacity`. Details are deliberately redacted. Max result 16 MiB, aggregate retained data 128 MiB, 100 retained jobs. Cooperative cancellation and timeout; in-flight provider calls are not forcibly interrupted. Restart loses ephemeral jobs. See [SERVICE.md](SERVICE.md) for deployment and manual test. The new circle model IDs and descriptive parameter map require Server-side integration and compatibility testing; free-generation fields other than job_id and state shape are unchanged. Use the advertised `job_id_policy: "server"` in `/v1/info` to select the server-issued job ID contract; older image services require their existing adapter until migrated. Discovery uses the Generation Service URL, not the LLM upstream URL.
