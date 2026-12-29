# GaussianArt

**Turn imagination into animated 3D Gaussian art.**

[日本語](README.ja.md) · [Releases](https://github.com/takago/GaussianArt/releases) · [Design specification](docs/DESIGN.md) · [Generation API](docs/GENERATOR-API.md)

![MIT License](https://img.shields.io/badge/license-MIT-blue) ![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue) ![CPU](https://img.shields.io/badge/generation-CPU-green) ![GLB and SPZ](https://img.shields.io/badge/output-GLB%20%7C%20SPZ-blue)

GaussianArt is an open-source **LLM-driven procedural 3D Gaussian Splatting engine** that turns natural-language descriptions into animated spatial artwork, luminous typography, magical circles and abstract sculptures.

Instead of reconstructing a scene from images or optimizing a neural 3D representation, GaussianArt lets an LLM design an artwork as structured JSON and compiles that design into Gaussian geometry and animation on the CPU. No diffusion model, training or 3D optimization is required. An external LLM is optional for manual design and may have its own compute requirements.

**Docker:** Compose uses the Linux host CA bundle by default, with TLS and hostname verification enabled. For isolated development only, `GS_ART_LLM_VERIFY_TLS=0` explicitly disables both checks for the LLM connection. See [service configuration](docs/SERVICE.md).

**Generation API (v0.1.4):** server-issued job IDs and optional `Idempotency-Key`. The `/v1` paths and protocol identifier are retained, but the submission contract is incompatible with v0.1.3; update clients before upgrading.

**New in v0.1.3:** six parametric magic circles with fitted text and optional LLM themes, seven ready-to-view samples, a simplified direct planner and an extended Generation API.

**Also available since v0.1.2:** automatic `.env` loading and optional output replacement with `GS_ART_OVERWRITE=1`. No shell sourcing is needed for CLI generation.

## What can you create?

| Example | Artwork | Design |
| --- | --- | --- |
| Celestial Helix | Luminous spiral sculpture | [JSON](examples/celestial-helix.json) |
| Luminous Rosette | Decorative geometric rosette | [JSON](examples/luminous-rosette.json) |
| Prism Garden | Static abstract sculpture | [JSON](examples/prism-garden.json) |
| Burst Study | Animated expansion and motion | [JSON](examples/burst-study.json) |
| Luminous Kanji | Luminous Japanese character with depth | [JSON](examples/luminous-kanji.json) |
| Circular Script | Circular lettering and geometric ornament | [JSON](examples/circular-script.json) |
| Lab Logo | Japanese and Latin spatial lettering | [JSON](examples/lab-logo.json) |

All seven sample designs are included. They are editable data, not templates selected by the LLM. Generate their GLB files offline with `make demo`.

## Ready-to-view sample collection

Seven animated standard-quality Gaussian GLBs are included in [samples/](samples/README.md) in the repository and source archive. No Python, LLM or font installation is required to view them in a compatible viewer. Six magic-circle styles and the laboratory logo include editable design JSON and a SHA-256 manifest. Higher-quality versions can be generated locally.

## Highlights

- **Natural language to 3D:** create and revise designs using local or hosted LLMs through an OpenAI-compatible chat completion endpoint.
- **Procedural geometry:** nine primitives, including curves, helices, spheres, rings, particle clouds and text; radial and linear repetition.
- **Spatial typography:** Japanese and Latin lettering, supported symbols, filled or outlined glyphs, horizontal, vertical and circular placement, and volumetric depth.
- **Color and motion:** gradients, translucent halos, rotation, orbit, oscillation, pulsing and explicit loop keyframes.
- **Editable designs:** save JSON, change parameters and regenerate offline with seeded sampling.
- **Bounded compilation:** validate designs and Gaussian budgets without executing arbitrary LLM-generated code.
- **Flexible integration:** CLI, Python API, optional standalone Generation API and Docker build recipe.

## How it works

```mermaid
flowchart TD
    P["Natural-language prompt"] --> L["OpenAI-compatible LLM"]
    L --> J["Structured design JSON"]
    M["Manual JSON design"] --> J
    J --> V["Schema, geometry and budget validation"]
    V --> C["GaussianArt CPU compiler"]
    C --> G["Gaussian GLB: static or animated"]
    C --> S["SPZ: static, optional encoder"]
    G --> W["Compatible Gaussian viewer"]
    S --> W
```

The LLM designs geometry, lettering, colors, placement and motion; GaussianArt handles mathematical construction and export. The core requires neither an LLM nor the other GaussianSplat projects.

## Quick start — generate artwork offline

The following commands target Debian, Ubuntu and Linux Mint. Python 3.11+ is required (3.12–3.13 recommended).

```bash
sudo apt install git make python3-venv fonts-dejavu-core fonts-noto-cjk
git clone https://github.com/takago/GaussianArt.git
cd GaussianArt
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .

gaussianart --version
gaussianart fonts
mkdir -p output
gaussianart generate --design examples/luminous-rosette.json --output output/rosette.glb
```

Generate all seven examples:

```bash
make demo PYTHON=python
```

The files are placed in `output/`. The demo target overwrites its own example outputs.

### View your artwork

Use a viewer supporting `KHR_gaussian_splatting` and node animation, such as [GaussianSplat-DotNet](https://github.com/takago/GaussianSplat-DotNet). Ordinary mesh-only GLB viewers may not display Gaussian geometry.

From the viewer checkout, after following its setup instructions:

```bash
./run.sh /absolute/path/to/GaussianArt/output/luminous-rosette.glb --controls
```

For a configured Quest viewer, the object-transfer command can also be used:

```bash
make quest-push-object MODEL=/absolute/path/to/GaussianArt/output/luminous-rosette.glb
```

## Create with natural language

### 1. Configure an LLM

```bash
cp -n .env.example .env
chmod 600 .env
```

Edit `.env` with your actual endpoint, model ID and API key:

```dotenv
GS_ART_LLM_BASE_URL=https://your-gateway.example/v1
GS_ART_LLM_MODEL=your-model-id
GS_ART_LLM_API_KEY='your-api-key'
GS_ART_LLM_RESPONSE_MODE=json_object
GS_ART_LLM_REASONING_EFFORT=auto
```

Each CLI invocation reads `.env` from the current directory. File values override inherited environment variables for defined project keys. Use `--env-file PATH` to select another file or `--no-env-file` to use only the environment.

The base URL includes the API prefix (usually `/v1`), not `/chat/completions`. For providers without JSON mode, set `GS_ART_LLM_RESPONSE_MODE=prompt`. The optional `json_schema` mode is provider-dependent. `auto` omits the reasoning effort parameter. Never commit keys. See [LLM configuration](docs/LLM.md) for TLS, timeout and provider options.

### 2. Generate an animated sculpture

```bash
gaussianart generate \
  --prompt 'Create a luminous blue-white triple helix surrounded by orbiting golden stars.' \
  --quality standard --motion animated \
  --output output/stars.glb
```

LLM generation saves the GLB, `stars.glb.design.json` (editable design) and `stars.glb.report.json` (generation metadata and original prompt).

### 3. Revise or edit the design

```bash
gaussianart revise \
  --design output/stars.glb.design.json \
  --prompt 'Make it more delicate, add violet accents, and slow down the rotation.' \
  --output output/stars-v2.glb
```

Alternatively edit the design JSON yourself and regenerate without an LLM:

```bash
gaussianart generate --design output/stars.glb.design.json --output output/stars-offline.glb
```

By default successful CLI generation replaces existing regular output files (including design and report sidecars). Set `GS_ART_OVERWRITE=0` in `.env` or pass `--no-overwrite` to protect existing outputs. `--force` overrides the setting. Input files and symlinks remain protected. Review prompts and sidecars before sharing them.

## Whole-design planning and streaming

The planner generates and validates a complete design in one request per attempt. Rejected design content gets a bounded repair request; no per-layer generation or fallback. SSE is enabled by default; set `GS_ART_LLM_STREAM=0` if the provider does not support it. Enable trace for progress and timing diagnostics:

```dotenv
GS_ART_LLM_STREAM=1
GS_ART_LLM_TRACE=1
# If JSON mode is unsupported:
GS_ART_LLM_RESPONSE_MODE=prompt
```

Since v0.1.3, direct is the only planning strategy. Remove `GS_ART_LLM_PLANNING_MODE` from existing configurations; legacy `staged` and `auto` values are accepted with a warning and use direct instead. The report retains `planning_mode: direct` for compatibility. See [LLM configuration](docs/LLM.md) and [streaming](docs/STREAMING.md).

## Typography and magical circles

```bash
gaussianart generate \
  --prompt 'Create a blue and gold rotating magic circle with the Japanese lettering "天地創造・星光月影" along its circumference.' \
  --quality high --motion animated --output output/magic-circle.glb

gaussianart generate --design examples/lab-logo.json --output output/logo.glb
```

Text is converted into ordinary Gaussians using system fonts, without embedding fonts or textures. Available aliases: `sans`, `serif`, `mono`, `sans_jp`, `serif_jp`. Check availability with `gaussianart fonts`. Exact wording in an LLM-designed artwork should be checked visually; circular layout does not automatically justify text around a full circle. See [text geometry](docs/TEXT.md).

## Design and quality controls

| Quality | Maximum Gaussians |
| --- | ---: |
| `draft` | 5,000 |
| `standard` | 20,000 |
| `high` | 50,000 |
| `ultra` | 100,000 |

Limits include repeated and halo Gaussians. These are hard budgets, not automatic decimation settings. Invalid or over-budget designs are rejected.

```bash
gaussianart schema > schema.json
gaussianart validate --design examples/celestial-helix.json
```

See [design specification](docs/DESIGN.md) for geometry, style, transforms, motion and numerical conventions.

## Output formats

| Format | Motion | Notes |
| --- | --- | --- |
| GLB | Static or animated | Self-contained float32 SH0 Gaussian data and node TRS animation |
| SPZ v4 | Static only | Requires the separately installed official encoder |

To try SPZ, install the pinned encoder (native build dependencies such as a C++ toolchain, CMake and Python headers may be needed):

```bash
python -m pip install -r requirements-spz.txt
gaussianart generate --design examples/prism-garden.json --output output/prism-garden.spz
```

## Python API

Compile a design directly:

```python
from gaussianart import load_design, compile_design, write_glb

scene = compile_design(load_design("examples/celestial-helix.json"))
write_glb(scene, "art.glb")
```

Or use the configured LLM:

```python
from gaussianart import LLMConfig, OpenAIPlanner, plan_design, write_glb

planner = OpenAIPlanner(LLMConfig.from_env())
result = plan_design("A rotating crown of stars", planner, motion="animated")
write_glb(result.scene, "stars.glb")
```

## GaussianArt Generation Service

Run GaussianArt as an independent service with Bearer authentication, a job queue, cancellation, result retrieval and SHA-256 metadata. The same compiler powers the CLI and service.

```bash
python -m pip install -e '.[service]'
# Configure the LLM in .env as described above.
# If GS_GENERATOR_KEY is empty, generate a separate strong key once:
printf '\nGS_GENERATOR_KEY=%s\n' "$(python -c 'import secrets; print(secrets.token_urlsafe(32))')" >> .env
gaussianart-serve --host 127.0.0.1 --port 8103
```

The service reads settings at startup; restart after editing. The curl example below still requires shell variables.

From another terminal, in the same checkout with the virtual environment active:

```bash
set -a; source .env; set +a
BASE=http://127.0.0.1:8103
curl -fsS "$BASE/health"
curl -fsS "$BASE/v1/models" -H "Authorization: Bearer $GS_GENERATOR_KEY"
JOB=$(curl -fsS "$BASE/v1/jobs" -H "Authorization: Bearer $GS_GENERATOR_KEY" \
  --form-string 'model=gaussianart-animated' \
  --form-string 'prompt=A luminous rotating sculpture' --form-string 'quality=standard' | python -c 'import json,sys; print(json.load(sys.stdin)["id"])')
curl -fsS "$BASE/v1/jobs/$JOB" -H "Authorization: Bearer $GS_GENERATOR_KEY"
# Repeat the status request until completed. Do not download failed/cancelled jobs.
mkdir -p output
curl -fsS "$BASE/v1/jobs/$JOB/result" -H "Authorization: Bearer $GS_GENERATOR_KEY" -o output/service-art.glb
```

The animated model returns GLB. The static model (`gaussianart-static`) is advertised only if the SPZ binding is installed. Verify the downloaded length and SHA-256 against the job metadata. Jobs are ephemeral, with one generation worker; the service is intended for trusted networks, not direct public Internet exposure.

The service also exposes `gaussianart-circle-animated` and, with SPZ installed, `gaussianart-circle-static`. Submit `style`, `text`, optional `center_text` and `repeat`; omit `prompt` for offline generation. With both LLM URL and model unset/empty, only circle models are advertised. All LLM settings, including `GS_ART_LLM_REASONING_EFFORT`, are controlled by `.env`; no job-level override. Restart the service after changing settings. See [Generation API](docs/GENERATOR-API.md) and [service guide](docs/SERVICE.md). WebUI, catalogue and delivery belong to GaussianSplat-Server; new model integration is pending.

### Docker

A CPU Dockerfile and Compose recipe are included. Configure the same `.env`, using an LLM address reachable from inside the container (not the host's loopback address). Compose mounts the Linux host's system CA bundle read-only by default (Debian/Ubuntu/Mint: `/etc/ssl/certs/ca-certificates.crt`), and selects it using `SSL_CERT_FILE`. No extra `.env` setting is needed. Leave `GS_ART_LLM_CA_FILE` unset/empty to use this trust; an explicit custom CA file still takes precedence. Set `GS_ART_HOST_CA_FILE` only if the host bundle is elsewhere. TLS certificate and hostname checks remain enabled by default; prefer trusted CAs over the development-only `GS_ART_LLM_VERIFY_TLS=0` override. Recreate the container after changing the host bundle or configuration: `docker compose up -d --force-recreate` (in-memory jobs are lost).

```bash
docker compose config --quiet
docker compose up -d --build
docker compose logs -f gaussianart
```

Default host binding: `127.0.0.1:8103`. See [service guide](docs/SERVICE.md) and [API contract](docs/GENERATOR-API.md) for deployment, limits and lifecycle. Docker runtime validation is pending.

## Related projects

| Project | Role |
| --- | --- |
| [GaussianSplat-DotNet](https://github.com/takago/GaussianSplat-DotNet) | Gaussian rendering and viewing on Linux and Quest |
| [GaussianSplat-Server](https://github.com/takago/GaussianSplat-Server) | Content management and distribution; intended integration through the text/GLB Generation API extension |

Neither project is required by the compiler. Full catalogue integration requires compatible Server support and has not been verified end to end.

## Development and limitations

```bash
python -m pip install -e '.[service,test]'
make test PYTHON=python
make benchmark PYTHON=python
```

See the verification record for release test results. Real LLM-generated artwork, including Japanese lettering, has been produced during development. Native SPZ encoding, Docker runtime and full catalogue integration remain acceptance tests; see [verification](docs/VERIFICATION.md).

GaussianArt targets procedural abstract art and spatial lettering, not photorealistic reconstruction. Motion uses node-level TRS rather than per-Gaussian deformation or physics. Glow is an alpha-blended halo, not true emission or bloom. Text uses basic glyph placement rather than full professional typesetting.

## Documentation

- [Design specification](docs/DESIGN.md)
- [LLM planner](docs/LLM.md)
- [Text geometry](docs/TEXT.md)
- [Service guide](docs/SERVICE.md)
- [Generation API contract](docs/GENERATOR-API.md)
- [Verification](docs/VERIFICATION.md)

## License

[MIT](LICENSE).

## Parametric magic circles

`circle` is a deterministic alternative to freeform `generate`. No LLM is needed:

```bash
gaussianart circle --style lotus --text '南無阿弥陀仏' --quality high --output output/amida.glb
gaussianart circle --style celestial --text 'TAKAGO LABORATORY' --center-text '鷹合研究室' --output output/lab.glb
```

Six styles: `lotus`, `summoning`, `celestial`, `oriental`, `cyber`, `alchemy`. Font advances determine the automatic phrase repetition and font size. Optional `--repeat N` (1–64) must fit the band. Literal text is preserved; short center inscriptions are optional. Default seed is 42.

```bash
gaussianart circle --style lotus --text '南無阿弥陀仏' --prompt 'gold and ice-blue, slow rotation' --output output/amida-theme.glb
```

Only `--prompt` invokes the configured LLM, which selects a bounded three-color palette, static halo strength, loop duration, spin direction and scale pulse. It cannot change lettering or geometry. Invalid responses are retried; failed generation preserves previous outputs. Halo strength itself is not animated. Output includes a regular GLB, design JSON and report JSON. Default loop is 16 seconds; use `--motion static` for SPZ. High (default) or ultra is recommended; draft omits minor details. Run `bash tools/circle-examples.sh` for all six. Existing dotenv and overwrite options apply. The same circle generation is available through the Generation API.
