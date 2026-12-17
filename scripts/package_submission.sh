#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "$ROOT_DIR"

if [ "${1:-}" != "--inside-docker" ]; then
    echo "[package] Running RAR packager inside Docker container..."
    docker compose --profile package run --rm packager
    exit 0
fi

META_PATH="config/project_meta.example.json"
if [ -f "config/project_meta.json" ]; then
    HAS_EN_SCHEMA="$(python3 -c 'import json; d=json.load(open("config/project_meta.json")); print("yes" if "archive_prefix" in d else "no")')"
    if [ "$HAS_EN_SCHEMA" = "yes" ]; then
        META_PATH="config/project_meta.json"
    fi
fi

PREFIX="$(python3 -c "import json; d=json.load(open('${META_PATH}')); print(d.get('archive_prefix','WirelessBench'))")"
SLUG="$(python3 -c "import json; d=json.load(open('${META_PATH}')); print(d.get('archive_slug','NS3_Performance_Suite'))")"
ARCHIVE_NAME="${PREFIX}_${SLUG}.rar"
OUT_PATH="deliverables/${ARCHIVE_NAME}"

STAGING="/tmp/release_staging/${PREFIX}_${SLUG}"
rm -rf "/tmp/release_staging"
mkdir -p "$STAGING"

# Copy clean project tree for archive packaging
cp README.md "$STAGING/"
cp LICENSE "$STAGING/" 2>/dev/null || true
cp DESIGN.md "$STAGING/" 2>/dev/null || true
cp docker-compose.yml "$STAGING/"
mkdir -p "$STAGING/config"
cp config/project_meta.example.json "$STAGING/config/"
cp -r docker "$STAGING/"
cp -r ns3-sim "$STAGING/"
cp -r scripts "$STAGING/"
cp -r dashboard "$STAGING/"
cp -r results "$STAGING/"
mkdir -p "$STAGING/deliverables"
cp -r deliverables/report "$STAGING/deliverables/" 2>/dev/null || true
cp -r deliverables/presentation "$STAGING/deliverables/" 2>/dev/null || true

# Clean Python caches and OS metadata files
find "$STAGING" -name "__pycache__" -type d -exec rm -rf {} +
find "$STAGING" -name ".DS_Store" -type f -delete

rm -f "$OUT_PATH"
(
    cd /tmp/release_staging
    rar a -r "/workspace/${OUT_PATH}" "${PREFIX}_${SLUG}"
)

echo "[package] Verifying RAR integrity..."
unrar t "/workspace/${OUT_PATH}"
echo "[package] Archive contents summary:"
unrar l "/workspace/${OUT_PATH}" | head -n 40 || true
echo "[package] Created ${OUT_PATH} successfully."
