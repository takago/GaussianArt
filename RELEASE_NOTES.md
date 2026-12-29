# GaussianArt v0.1.6

- Add `GS_ART_LLM_VERIFY_TLS=0` for explicit, development-only opt-out of certificate and hostname verification in the external LLM client. The default remains secure (`1`); no automatic fallback or process-wide TLS change.
- Applies to the CLI and Generation Service, including streamed responses. Keep existing settings, and recreate the service after configuration changes. Prefer system/custom CA trust; CA paths are unused during opt-out.
- No Generation API, geometry, or sample data changes. Shipped sample files retain v0.1.5 provenance and checksums.
- GaussianSplat-Hub integration must be upgraded separately to synchronize the option.

# GaussianArt v0.1.5

- Docker Compose uses the Linux host system CA bundle through a read-only bind mount and `SSL_CERT_FILE`. TLS certificate and hostname verification remain enabled.
- Default host bundle: `/etc/ssl/certs/ca-certificates.crt`; override with `GS_ART_HOST_CA_FILE` if required. Explicit `GS_ART_LLM_CA_FILE` still takes precedence and must be readable inside the container.
- Keep the existing `.env`; rebuild and recreate the container when upgrading. Existing in-memory jobs are lost on recreation. No Generation API or geometry changes.
- Update the packaged sample generator metadata and checksums; sample geometry and design JSON are unchanged.

See [service configuration](docs/SERVICE.md) and [LLM configuration](docs/LLM.md).

# GaussianArt v0.1.4

- Generation API: service-issued UUIDv4 job IDs; optional Idempotency-Key for bounded retry deduplication.
- Retain `/v1` endpoints and `gaussiansplat.generator.v1`; remove client-supplied `job_id`. Breaking submission contract change from v0.1.3. Update the catalogue integration before deployment.
- Enable LLM streaming and CLI output replacement by default. Explicit `GS_ART_LLM_STREAM=0`, `GS_ART_OVERWRITE=0`, and `--no-overwrite` remain supported. Geometry and output protection checks are unchanged.

## Upgrade from v0.1.3

- Update Generation API clients before deployment. Discover `job_id_policy: "server"` in `/v1/info`; submit without `job_id` and store the returned `id`. A retained `Idempotency-Key` deduplicates identical requests, but is not durable across deletion, expiration or service restart.
- Keep existing `.env` and restart the service. Explicit values override the new defaults; remove old `0` settings or change them to `1` if desired. The LLM response mode and other settings are unchanged.
- GaussianSplat-Server and other Generation Services are not updated by this release. Update their integrations separately.

See [Generation API](docs/GENERATOR-API.md), [LLM configuration](docs/LLM.md), and [samples](samples/README.md).

# GaussianArt v0.1.3

## Highlights

- Six parametric magic circle styles: lotus, summoning, celestial, oriental, cyber and alchemy. Fit exact circular inscriptions automatically; optional center text and bounded LLM themes. Offline generation needs no LLM.
- Simplify freeform generation and revision to one whole-design planner. Remove staged and auto fallback; preserve bounded validation/retries, SSE and cancellation. Legacy planning mode values normalize to direct with a warning.
- Extend the GaussianArt Generation API with circle SPZ/GLB models and discoverable parameter descriptions. Existing freeform model IDs, paths, protocol identifier, authentication and result hashing are retained. An offline circle-only service is supported.
- LLM connection, model, credentials and reasoning effort are configured only by the operator; no job-level overrides. CLI rereads `.env`, service uses a startup snapshot.
- Seven ready-to-view standard-quality animated GLBs with design JSON and SHA-256 inventory in the source checkout/archive and separate sample ZIP. Offline rebuild tool included; fonts are not bundled. Samples are not part of the wheel or service container.

## Upgrade from v0.1.2

Install the updated package, retain `.env` and remove obsolete `GS_ART_LLM_PLANNING_MODE` (legacy values still accepted). Restart the Generation Service. New circle model IDs and parameter metadata need corresponding GaussianSplat-Server support; this release does not change that repository. No WebUI, catalogue or distribution API is added to GaussianArt.

```bash
gaussianart circle --style lotus --text '南無阿弥陀仏' --quality high --output output/amida.glb
```

See [README](README.md), [日本語 README](README.ja.md), [circle documentation](docs/CIRCLE.md), [Generation API](docs/GENERATOR-API.md) and [sample collection](samples/README.md).
