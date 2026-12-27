# GaussianArt Generator API extension (v0.1.0; integration pending)

Implemented in GaussianArt only; **not yet integrated with GaussianSplat-Server**. Baseline: [Generator API v1 at Server v0.2.0-preview1](https://github.com/takago/GaussianSplat-Server/blob/v0.2.0-preview1/docs/GENERATOR-API.md). The baseline catalogue is image/SPZ-only. Confirm this additive extension with the independent Server project before freezing interoperability. No change to existing image services is requested.

## Discovery

`GET /health` public returns `{"status":"ok"}`; all other endpoints use `Authorization: Bearer <generator-key>` (24–512 printable ASCII non-space characters). `GET /v1/info` returns `api: "gaussiansplat.generator.v1"`, `result_ttl_seconds` (default 3600), `max_pending: 16`, `models`. `GET /v1/models` returns `{"items":[...]}`.

```json
[
  {"id":"gaussianart-static","kind":"object","input":"text","format":"spz","spz_version":4,"mock":false,"noncommercial":false},
  {"id":"gaussianart-animated","kind":"object","input":"text","format":"glb","mock":false,"noncommercial":false}
]
```

Static discovery entry is omitted when the official `spz` package is absent; discovery is capability information, not a readiness guarantee. GLB entry deliberately omits `spz_version`. No arbitrary model IDs or user-specified provider URL/keys. Native and Docker use the same wire protocol.

## Submit

`POST /v1/jobs`: multipart form **without image or uploaded files** (also accepts application/x-www-form-urlencoded); explicit Content-Length required; total encoded body <=64 KiB. Strictly allowed fields:

| field | requirement |
| --- | --- |
| `job_id` | client UUID; normalized string |
| `model` | advertised ID |
| `prompt` | required nonblank UTF-8 text, <=8192 encoded bytes |
| `quality` | draft / standard / high / ultra; default standard (5000 / 20000 / 50000 / 100000 maximum Gaussians) |
| `seed` | optional decimal integer 0..2^63-1; overrides design RNG seed before compilation, does **not** seed LLM inference |

Return HTTP 202 with state object. Idempotence: same UUID + same model, exact prompt, normalized quality/seed returns retained existing state; differing request returns 409. After deletion/expiry/restart, idempotence no longer guaranteed. Unknown, duplicate or uploaded-file fields are rejected. No prompt echo in job state. Static enforces no motion; animated requires actual motion. LLM configuration is local to the service. No callbacks, arbitrary result paths or URLs.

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

For static output `format` is `spz`. Result hash describes the exact downloaded bytes. No compressed HTTP transport or external references. Catalogue must independently verify length, hash, extension-free SPZ v4 or compatible GLB, actual count, and animated/static properties, then publish and sign using its own identity. No service signature or catalogue credentials required. Suggested Server integration: dispatch text form fields, choose validation and content filename from the allowlisted model capability, not untrusted response metadata; preserve existing image jobs and SPZ branches. Make the image field optional only for text model jobs. Keep existing database migration/dispatch/cancellation/cleanup behavior; do not silently regenerate accepted jobs lost after restart.

HTTP 401 missing/wrong key, 404 unknown/expired job or optional asset, 409 conflicting UUID/not ready/not deletable, 411 missing or malformed Content-Length, 413 body limit, 422 invalid form/model/fields, 429 queue/retention count limit. Error codes for failed generation: `llm_failed`, `invalid_design_or_output`, `generation_failed`, `timeout`, `result_capacity`. Details are deliberately redacted. Max result 16 MiB, aggregate retained data 128 MiB, 100 retained jobs. Cooperative cancellation and timeout; in-flight provider calls are not forcibly interrupted. Restart loses ephemeral jobs. See [SERVICE.md](SERVICE.md) for deployment and manual test. Current Server v1 clients need an additive extension to recognize text/GLB; this is not a claim of compatibility with the unmodified catalogue.
