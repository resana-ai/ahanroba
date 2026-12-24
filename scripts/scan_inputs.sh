#!/usr/bin/env sh
# Writes dependency lists that Trivy reads in full. In a uv workspace Trivy only
# sees the root of uv.lock, and pnpm lockfiles open with a document pinning pnpm
# itself that Trivy does not parse, so neither lockfile is scanned on its own.
set -eu
out=${1:-.scan}
mkdir -p "$out"
uv export --locked --all-packages --no-dev --no-hashes --no-emit-workspace \
  --format requirements-txt --output-file "$out/requirements.txt" > /dev/null
awk '/^---$/ { doc = ""; next } { doc = doc $0 "\n" } END { printf "%s", doc }' \
  pnpm-lock.yaml > "$out/pnpm-lock.yaml"
