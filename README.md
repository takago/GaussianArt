# GaussianArt v0.1.0

CPU procedural 3D Gaussian art compiler. An independent project; no runtime dependency on GaussianSplat-Server or GaussianSplat-DotNet. Supports bounded JSON designs and natural-language design/revision via an optional OpenAI-compatible LLM endpoint. Includes an optional standalone Generator API service and a Docker build recipe. The current Server catalogue requires the text/GLB protocol extension before integration.

[日本語ガイド](README.ja.md) · [Design format](docs/DESIGN.md) · [Server contract](docs/GENERATOR-API.md)

```sh
sudo apt install fonts-dejavu-core fonts-noto-cjk
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
make test PYTHON=python
make demo PYTHON=python
gaussianart generate --design examples/celestial-helix.json --output output/custom.glb
```

Static GLB is available for testing. For the preferred static SPZ output, separately install the official encoder pinned to the Server's baseline (requires native build dependencies, see Japanese guide):

```sh
python -m pip install -r requirements-spz.txt
gaussianart generate --design examples/prism-garden.json --output output/prism-garden.spz
```

Features: 9 shape primitives including text, arc-length anisotropic strokes, adaptive cubic Bezier flattening, seeded particles, repeat, color gradient, alpha-blended glow, uniform TRS, procedural spin/orbit/bob/pulse and explicit loop keyframes. Standard self-contained float32 SH0 Gaussian GLB. The seven examples are data files, not selected generator templates.

The included Python tests verify generated GLB structure, numeric data and mocked LLM HTTP interactions. The dev1 Server validator passed all four sample GLBs; the user reported all four examples displayed. Real LLM generation has been reported by the user for earlier builds, including Japanese text GLBs. Native SPZ, Docker runtime and integrated catalogue operation remain unverified here. See [verification](docs/VERIFICATION.md). No arbitrary code execution, external asset references, GPU or model downloads in the core.

Licensed under MIT; see [LICENSE](LICENSE).

## Natural language

Copy `.env.example` to `.env`, edit, then export the environment (`set -a; source .env; set +a`). See [LLM configuration and limitations](docs/LLM.md).

```sh
gaussianart generate --prompt "A rotating crown of stars" --motion animated --output output/stars.glb
gaussianart revise --design output/stars.glb.design.json --prompt "Make the stars gold" --output output/stars2.glb
```

## Independent Generator API / 独立生成サービス

See [service guide](docs/SERVICE.md) and [API contract](docs/GENERATOR-API.md). Install with `pip install -e '.[service,test]'`, set a distinct `GS_GENERATOR_KEY` and the LLM configuration, then `gaussianart-serve`. Docker build, real service-to-catalogue integration and native SPZ remain local acceptance tests. The user verified dev2 real Gemma generation and viewing; no new real provider calls were made here. Text geometry is included.

## Text / lettering

```sh
sudo apt install fonts-dejavu-core fonts-noto-cjk
gaussianart fonts
gaussianart generate --design examples/lab-logo.json --output output/lab-logo.glb
```

Japanese/Latin supported glyphs, fill/outline, line/vertical/circular layout and volumetric depth. See [text geometry](docs/TEXT.md) for fields, limitations and examples. Install fonts before `make demo`. No font files are bundled.
