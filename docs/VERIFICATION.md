# Verification — v0.1.0-dev1

## Executed in preparation environment

Python 3.13.5, NumPy 2.3.5, pytest 9.0.2, Linux x86_64. No GPU, .NET SDK or official SPZ binding available for testing. Direct GitHub DNS access from this environment failed; reference sources were retrieved through the GitHub connector.

- `make test PYTHON=python`: 31 passed, 1 skipped (native SPZ round trip).
- `make demo`: four GLBs generated. Actual `server/formats.py` from Server v0.2.0-preview1 was run separately after its Git blob SHA-1 was verified as `4f90ba514c5f9602681d07ddc4074d19f98697c5`; all four `inspect_glb()` calls passed. This is format acceptance only, not a full Server integration test. The Server source is not vendored in GaussianArt.

| Example | Count | Duration | GLB bytes |
| --- | ---: | ---: | ---: |
| burst-study | 3300 | 6 | 244364 |
| celestial-helix | 7440 | 12 | 546556 |
| luminous-rosette | 6316 | 12 | 467656 |
| prism-garden | 9858 | static | 715684 |

CPU synthetic torus, five repeats per fresh size-specific process, in-memory encoding (no filesystem write, no LLM, no rendering). Peak RSS includes interpreter, NumPy, and schema library. This is not Quest performance.

| Count | Compile median ms | Encode median ms | Peak RSS MiB |
| ---: | ---: | ---: | ---: |
| 5000 | 4.779 | 0.604 | 116.01 |
| 20000 | 19.168 | 2.561 | 120.64 |
| 50000 | 68.008 | 7.322 | 130.69 |
| 100000 | 107.785 | 15.067 | 146.84 |

## Reproduce locally

```sh
make test PYTHON=python
make demo PYTHON=python
make benchmark PYTHON=python
```

Install the pinned SPZ library (`python -m pip install -r requirements-spz.txt`), rerun the test suite and produce a static SPZ:

```sh
gaussianart generate --design examples/prism-garden.json --output output/prism-garden.spz
```

Run the actual Server validators using a separate clean checkout of v0.2.0-preview1; install its dependencies as appropriate. The check does not mutate the Server repository or launch a server.

```sh
python tools/check_server_compat.py --server-root /absolute/path/to/GaussianSplat-Server-v020 output/*.glb
python tools/check_server_compat.py --server-root /absolute/path/to/GaussianSplat-Server-v020 output/prism-garden.spz
```

Run the actual .NET loader and player (test harness provided, not run here). Use a checkout of v0.2.2 and .NET 10 SDK. The harness checks expected counts, duration, motion and loop endpoints, not rendered pixels.

```sh
dotnet run --project tools/ViewerSmoke/ViewerSmoke.csproj \
  -p:ViewerRoot=/absolute/path/to/GaussianSplat-DotNet-v022 -- "$PWD/output"
```

For visual acceptance, in the Viewer checkout use `./run.sh /absolute/path/to/output/luminous-rosette.glb --controls` and the other examples. Confirm XZ plane, colors, halo, perceived continuity, motion, scale and side views. Compare the static GLB and SPZ; use a non-symmetric tilted object to check orientation. Upload to Quest as Objects; check full playback, FPS, visibility in passthrough, resource limits. A full turn must not reverse due to shortest-path interpolation. Inspect burst expansion because model fitting uses initial geometry. Report observed quality before tuning.

## Not verified / not implemented

- Native SPZ encode/decode and independent SPZ validator on generated file; adapter numeric conversion is tested.
- Actual .NET loader/player, rendering, Linux or Quest graphics, full Server tests, Docker, network service and LLM. Existing repositories were not changed.
- No promise of visual quality or universal glTF tool compatibility. Generic mesh GLB viewers may not understand KHR_gaussian_splatting.
- LLM planner, HTTP API and Docker are future stages; text rendering, more complex composition and per-particle dynamics are deferred. Initial MIT license/attribution is a proposal.

## dev2 — LLM planner verification

- Python 3.13.5, Linux x86_64: `python -m pytest -q`: 57 passed, 1 skipped (official SPZ binding unavailable). Includes the original 31 successful dev1 tests and 26 new planner tests.
- Real loopback mock HTTP exercises `/v1/chat/completions`, Bearer auth, three response modes, optional reasoning and token parameters, previous design revision, budget/motion errors and bounded repair, malformed/oversized replies, refusal, truncation, redirect rejection, invalid endpoint configuration, CLI output/sidecars and no overwrite. The mock returns fixtures and is NOT an actual LLM or quality evaluation.
- `make demo PYTHON=python`: all four generated GLBs compare byte-for-byte equal to dev1 outputs (`cmp`). The exporter format/provenance label is unchanged from dev1 to preserve exact bytes. No core geometry/animation/schema or SPZ exporter changes. The user reported all four dev1 works displayed; no claim of new graphics or SPZ testing here.
- Actual LLM/Gateway interoperability, provider JSON mode support, visual quality of new designs, latency, native SPZ encode/decode and remote TLS deployments remain local acceptance tests. HTTP Generator API and Docker are deferred to dev3; Server and DotNet repositories are not changed.

## dev3 — independent HTTP service

- Python 3.13, Linux x86_64, FastAPI 0.128.2, Uvicorn 0.48.0: `python -m pytest -q` with service dependencies: 74 passed, 1 skipped (official SPZ binding absent). Includes 17 new successful service/seed tests.
- Tests cover authentication, model discovery, multipart and URL-encoded text submission, idempotence and conflict, bounded prompt/body, unknown/duplicate fields, file rejection, queued/running cancellation, queue limit, TTL, failed jobs, exact download length/hash, deletion, absent optional assets, static capability hidden without SPZ, seed override. Real Uvicorn loopback HTTP -> mock LLM HTTP -> GLB -> HTTP download passed. This is not real provider or catalogue end-to-end verification.
- The user reported dev2 real Gemma-4-26B generation and viewing. No real LLM request, Docker build/runtime, remote TLS, native SPZ encoding, Server integration or new rendering test was performed for dev3 here. Existing Server v0.2.0-preview1 does not implement text input/GLB result generation; the wire extension remains to be integrated separately.
- Geometry and export implementations unchanged. Text generation deferred in favor of service integration. No GitHub push or change to either existing repository.

- All four dev3 example GLBs are byte-for-byte equal to clean dev2 output; Python wheel build succeeded.

## dev4 — text geometry

- Linux x86_64, Pillow 12.3.0, fontTools 4.63.0, NumPy 2.3.5, system DejaVu and Noto CJK: `python -m pytest -q`: 104 passed, 1 skipped (official SPZ binding absent). Includes 30 new passing text-related cases. All five font aliases present.
- Text tests cover fill/inner outline and glyph holes, Japanese cmap, seed reproducibility, depth, static SPZ attributes (not native encoding), XY/XZ plane conversion, horizontal/multiline/vertical/circular placement, CCW non-mirroring, invalid fonts/characters/fields, circumference and count limits, budgets, repeats/halo/animation, GLB accessor count and CLI, real loopback mocked LLM HTTP, and service job result. No actual LLM output or rendering tested in this stage.
- `make demo PYTHON=python`: seven sample GLBs generated. Four old examples are byte-for-byte identical to dev3. New examples: luminous-kanji 7000, circular-script 16010, lab-logo 16800 Gaussians. Wheel build succeeded. Font files are not shipped.
- Docker runtime build, native SPZ encode, exact lettering fidelity with real models, visual quality and current Server/Viewer integration remain acceptance tests. Basic glyph placement, not full typography; custom fonts and automatic per-character motion deferred. No changes to other repositories and no GitHub push.

## v0.1.0 — release preparation

- Python 3.13, Linux x86_64: 105 passed, 1 skipped (native SPZ binding absent). Wheel `gaussianart-0.1.0-py3-none-any.whl` built successfully. CLI reports 0.1.0.
- All seven examples were compiled and compared using the dev4 and release GLB exporters; parsed JSON excluding `asset.generator` and binary chunks are identical. Core geometry, text, animation, planner and service source files are unchanged. Schema title and generator metadata are updated; schema constraints are unchanged.
- The user supplied two generated Japanese-lettering GLBs from dev4. No additional real provider requests or rendered-pixel verification performed here. Native SPZ, Docker runtime and end-to-end catalogue integration remain pending. No remote publication performed here.

## v0.1.1 — release preparation

- Python 3.13.5, Linux x86_64: 139 passed, 1 skipped (native SPZ binding unavailable). Wheel built successfully; CLI reports 0.1.1.
- Staged and SSE planner tests use simulated LLM responses, including loopback HTTP. Real provider interoperability, success-rate and latency improvements are not established by these tests.
- All seven offline example GLBs compared with v0.1.0: JSON excluding asset.generator and binary chunks are identical.
- Native SPZ, Docker runtime, real LLM SSE and end-to-end catalogue integration remain local acceptance tests. No remote publication performed here.

## v0.1.2-dev1 — automatic dotenv settings

- Python test suite: 147 passed, 1 skipped (native SPZ). Eight new tests cover fresh reads, file precedence, explicit environment, alternate files, scoped lookup, no shell execution/interpolation, CLI/service behavior and real loopback mock HTTP with changed model IDs. No real provider or Docker runtime tested.

## v0.1.2-dev2 — configurable CLI overwrite

Focused tests cover repeat generation, configuration reload and explicit CLI precedence, alternate environment files, input/symlink/directory protection, replacement of all three LLM outputs, and preservation of existing output when the mocked LLM fails before publication. No real LLM or Docker runtime testing was performed. Publication is atomic per file, not a multi-file transaction.


## v0.1.2 — release preparation

- Python 3.13.5, Linux: 151 passed, 1 skipped (native SPZ unavailable), 35.41 seconds. CLI reports 0.1.2.
- All seven offline examples were compared against v0.1.1: parsed GLB JSON except `asset.generator` and all remaining binary chunks match.
- Wheel build checked. Real LLM, Docker runtime, native SPZ and full catalogue integration were not retested. No remote publication performed here.

## v0.1.3-dev3 Generation API

- Full regression: 214 passed, 1 skipped (native SPZ), Python 3.13.5; root `.env` contained intentionally invalid operator LLM settings to verify test isolation.
- API/CLI/circle subset: 85 passed. Offline circle GLB is byte-identical between CLI and API with equivalent parameters. Mock HTTP provider verifies effort override, explicit auto omission and unchanged defaults between jobs.
- Actual Qwen/Gateway, native SPZ, Docker, GaussianSplat-Server integration and Quest rendering are not verified here.

## v0.1.3-dev4 — fixed LLM settings and offline samples

- Python 3.13.5: `216 passed, 1 skipped in 37.71s`, with an operator-like `.env` and inherited GaussianArt variables present; tests isolate both. Native SPZ encode remains skipped.
- Fixed service effort (low/auto), startup snapshot, CLI dotenv reread, rejection of request-level effort and provider credential overrides, and existing API behavior covered by tests.
- Seven standard-quality GLBs generated offline; rebuilding in the same environment reproduced all sample GLB, design JSON and manifest bytes. Sample SHA-256, GLB metadata, animation and actual Gaussian counts checked by tests.
- Actual LLM, Docker, external viewer rendering and Server integration were not retested.

## v0.1.3 — release preparation

- Python 3.13.5, Linux: 216 passed, 1 skipped in 38.14s with an intentionally invalid operator-like `.env` and inherited settings. Native SPZ binding unavailable. Wheel build and CLI version 0.1.3 verified.
- All seven shipped GLBs regenerated for the release; parsed GLB JSON excluding `asset.generator` and remaining binary chunks match dev4. Sample manifests updated and verified by the regression tests. No geometry or generation logic changed from dev4.
- Real provider requests, Docker runtime, native SPZ, external rendering and end-to-end Server integration were not retested. No remote publication performed here.
