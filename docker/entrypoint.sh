#!/usr/bin/env bash
set -euo pipefail

NS3_DIR="${NS3_DIR:-/opt/ns-3-dev}"

# Sync C++ simulation files into NS-3 scratch and compile if present/updated
if [ -d "/workspace/ns3-sim" ] && compgen -G "/workspace/ns3-sim/*.cc" > /dev/null; then
    mkdir -p "${NS3_DIR}/scratch"
    changed=0
    for f in /workspace/ns3-sim/*.cc; do
        base="$(basename "$f")"
        target="${NS3_DIR}/scratch/${base}"
        if [ ! -f "$target" ] || ! cmp -s "$f" "$target"; then
            cp "$f" "$target"
            changed=1
        fi
    done

    # Check if binaries are missing or sources changed
    if [ "$changed" -eq 1 ] || [ ! -x "${NS3_DIR}/build/scratch/ns3.45-broadband-benchmark" ] || [ ! -x "${NS3_DIR}/build/scratch/ns3.45-iiot-wpan-benchmark" ]; then
        echo "[entrypoint] Building NS-3 scratch simulation binaries..."
        cmake -S "${NS3_DIR}" -B "${NS3_DIR}/build" -G Ninja >/dev/null
        cmake --build "${NS3_DIR}/build" --target scratch_broadband-benchmark scratch_iiot-wpan-benchmark -j "$(nproc)"
    fi
fi

exec "$@"
