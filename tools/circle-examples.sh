#!/usr/bin/env bash
# Run from a GaussianArt checkout with its environment activated.
set -eu
out=${1:-output/circle-examples}
quality=${2:-high}
mkdir -p "$out"
for style in lotus summoning celestial oriental cyber alchemy; do
  gaussianart circle --style "$style" --text '南無阿弥陀仏' --quality "$quality" --output "$out/$style.glb"
done
