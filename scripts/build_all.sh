#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "$ROOT_DIR"

echo "=== [1/5] Building Docker images ==="
docker compose build dashboard
docker compose --profile package build packager

echo "=== [2/5] Running multi-seed NS-3.45 & 5G-LENA benchmarks ==="
docker compose --profile bench run --rm ns3-bench

echo "=== [3/5] Generating 300 DPI charts, DOCX/PDF report, and PPTX presentation ==="
docker compose --profile docs run --rm docs-gen

echo "=== [4/5] Creating and verifying release RAR archive ==="
docker compose --profile package run --rm packager

echo "=== [5/5] Starting live web dashboard (http://localhost:8050) ==="
docker compose up -d dashboard

echo "Done! Open http://localhost:8050 in your browser."
