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
