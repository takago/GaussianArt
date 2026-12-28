# GaussianArt v0.1.2

## Highlights

- Automatically read the current working directory's `.env` on every CLI invocation that generates artwork, and on service startup. Defined GaussianArt keys in the file take precedence over inherited environment variables; absent keys fall back to the environment.
- Select a different configuration with `--env-file PATH`, or use inherited environment variables only with `--no-env-file`. Dotenv data is parsed without shell execution or interpolation.
- Set `GS_ART_OVERWRITE=1` in `.env` to replace existing regular output files, including the design and report sidecars for LLM-generated artwork. No overwrite by default; `--force` and `--no-overwrite` explicitly override the configuration.
- Stage outputs before publication. Failed generation before publication preserves the previous artwork. Input files, directories and symlinks remain protected. Replacement is atomic per file, not a multi-file transaction.
- Updated bilingual README, configuration example and service/LLM documentation. Existing direct/staged/auto planning, SSE streaming, geometry, animation and Generator API remain unchanged.

## Upgrade

Install the updated package (`python -m pip install -e '.[service,test]'` from a checkout). The new python-dotenv dependency is installed automatically. Keep your existing `.env`; no `source .env` is needed for the CLI or native service. To enable repeated generation using the same output name, add `GS_ART_OVERWRITE=1`.

Restart a running service after changing its configuration. External tools such as curl still require their own environment variables. See docs/LLM.md and docs/SERVICE.md.

## Verification and limitations

- Python 3.13.5 on Linux: 151 passed, 1 skipped (native SPZ encoder unavailable).
- All seven offline example GLBs match v0.1.1 in parsed JSON apart from `asset.generator`, and in binary chunks.
- Wheel build and release metadata checked. Real LLM, native SPZ encoding, Docker runtime and full catalogue integration were not retested.
