#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "$ROOT_DIR"

if [ "${1:-}" != "--inside-docker" ]; then
    if [ "${1:-}" != "--skip-docs" ]; then
        echo "[package] Generating charts, DOCX/PDF report, and PPTX presentation..."
        docker compose --profile docs run --rm docs-gen
    fi
    echo "[package] Building ZIP archive inside Docker container..."
    docker compose --profile package run --rm packager
    exit 0
fi

META_PATH="config/project_meta.example.json"
if [ -f "config/project_meta.json" ]; then
    META_PATH="config/project_meta.json"
fi

ARCHIVE_STEM="$(python3 - "$META_PATH" << 'EOF'
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
prefix = (data.get("archive_prefix") or "WirelessBench").strip()
slug = (data.get("archive_slug") or "NS3_Performance_Suite").strip()
if slug.lower().startswith(prefix.lower()) or "_" in slug:
    print(slug)
else:
    print(f"{prefix}_{slug}")
EOF
)"

ARCHIVE_NAME="${ARCHIVE_STEM}.zip"
OUT_PATH="deliverables/${ARCHIVE_NAME}"

STAGING_ROOT="/tmp/release_staging"
STAGING="${STAGING_ROOT}/${ARCHIVE_STEM}"
rm -rf "$STAGING_ROOT"
mkdir -p "$STAGING"

# Copy clean project tree for archive packaging
cp README.md "$STAGING/"
cp LICENSE "$STAGING/" 2>/dev/null || true
cp DESIGN.md "$STAGING/" 2>/dev/null || true
cp docker-compose.yml "$STAGING/"
mkdir -p "$STAGING/config"
cp config/project_meta.example.json "$STAGING/config/"
cp -r config/locales "$STAGING/config/" 2>/dev/null || true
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

mkdir -p deliverables
rm -f "$OUT_PATH"
(
    cd "$STAGING_ROOT"
    zip -rq "/workspace/${OUT_PATH}" "${ARCHIVE_STEM}"
)

echo "[package] Verifying ZIP integrity..."
unzip -tq "/workspace/${OUT_PATH}"
echo "[package] Archive contents summary:"
unzip -l "/workspace/${OUT_PATH}" | head -n 45 || true
echo "[package] Created ${OUT_PATH} successfully."
