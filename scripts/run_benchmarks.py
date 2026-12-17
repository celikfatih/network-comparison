#!/usr/bin/env python3
"""
NS-3.45 + CTTC 5G-LENA Parametric Benchmark Orchestrator.
Runs multi-seed Broadband Access and Industrial IoT (IEEE 802.15.4 WPAN/IIoT)
experiments, aggregates mean/std summaries to CSV and JSON, and generates
representative NetAnim XML trace files.
"""

import csv
import json
import math
import os
import statistics
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

WORKSPACE = Path(os.environ.get("WORKSPACE_DIR", "/workspace"))
NS3_DIR = Path(os.environ.get("NS3_DIR", "/opt/ns-3-dev"))
BROADBAND_BIN = NS3_DIR / "build" / "scratch" / "ns3.45-broadband-benchmark"
IIOT_BIN = NS3_DIR / "build" / "scratch" / "ns3.45-iiot-wpan-benchmark"

DATA_DIR = WORKSPACE / "results" / "data"
NETANIM_DIR = WORKSPACE / "results" / "netanim"
DATA_DIR.mkdir(parents=True, exist_ok=True)
NETANIM_DIR.mkdir(parents=True, exist_ok=True)

SEEDS = [1, 2, 3, 4, 5]
MAX_WORKERS = min(6, max(1, (os.cpu_count() or 2) // 2))


def run_cmd_json(cmd: list[str]) -> dict:
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
        json_path = tf.name
    try:
        full_cmd = cmd + [f"--jsonOut={json_path}"]
        proc = subprocess.run(full_cmd, capture_output=True, text=True, timeout=300)
        if proc.returncode != 0:
            raise RuntimeError(f"Command failed: {' '.join(full_cmd)}\nSTDERR: {proc.stderr}")
        return json.loads(Path(json_path).read_text(encoding="utf-8"))
    finally:
        if os.path.exists(json_path):
            os.remove(json_path)


def aggregate_runs(runs: list[dict], meta: dict) -> dict:
    out = dict(meta)
    numeric_keys = [
        k for k, v in runs[0].items()
        if isinstance(v, (int, float)) and k not in ("seed",)
    ]
    for k in numeric_keys:
        vals = [float(r[k]) for r in runs]
        mean_v = statistics.mean(vals)
        std_v = statistics.stdev(vals) if len(vals) > 1 else 0.0
        out[k] = round(mean_v, 4)
        out[f"{k}_std"] = round(std_v, 4)
    out["nSeeds"] = len(runs)
    return out


def build_broadband_jobs() -> list[tuple[dict, list[str]]]:
    jobs = []
    techs = ["wifi5", "wifi6", "wifi7", "lte", "nr5g"]

    # Experiment A1: Client density scaling (equal 20 MHz total RF spectrum)
    for tech in techs:
        for n_nodes in [4, 8, 16, 24]:
            for seed in SEEDS:
                meta = {
                    "experiment": "A1_density_20mhz",
                    "tech": tech,
                    "nNodes": n_nodes,
                    "distance": 25.0,
                    "offeredLoadMbps": 80.0,
                    "channelBwMhz": 20,
                    "protocol": "udp",
                    "seed": seed,
                }
                cmd = [
                    str(BROADBAND_BIN),
                    f"--tech={tech}",
                    f"--nNodes={n_nodes}",
                    "--distance=25.0",
                    "--offeredLoadMbps=80.0",
                    "--channelBwMhz=20",
                    "--protocol=udp",
                    "--simTime=2.5",
                    f"--seed={seed}",
                ]
                jobs.append((meta, cmd))

    # Experiment A2: Distance / path-loss resilience (equal 20 MHz total RF spectrum)
    for tech in techs:
        for dist in [10.0, 30.0, 60.0, 100.0]:
            if dist == 25.0:
                continue
            for seed in SEEDS:
                meta = {
                    "experiment": "A2_distance_20mhz",
                    "tech": tech,
                    "nNodes": 8,
                    "distance": dist,
                    "offeredLoadMbps": 60.0,
                    "channelBwMhz": 20,
                    "protocol": "udp",
                    "seed": seed,
                }
                cmd = [
                    str(BROADBAND_BIN),
                    f"--tech={tech}",
                    "--nNodes=8",
                    f"--distance={dist}",
                    "--offeredLoadMbps=60.0",
                    "--channelBwMhz=20",
                    "--protocol=udp",
                    "--simTime=2.5",
                    f"--seed={seed}",
                ]
                jobs.append((meta, cmd))

    # Experiment A3: Offered load saturation & natural carrier bandwidth capacity
    natural_bw = {"wifi5": 80, "wifi6": 80, "wifi7": 80, "lte": 40, "nr5g": 100}
    for tech in techs:
        bw = natural_bw[tech]
        for load in [40.0, 120.0, 220.0, 360.0, 500.0]:
            for seed in SEEDS:
                meta = {
                    "experiment": "A3_load_natural_bw",
                    "tech": tech,
                    "nNodes": 10,
                    "distance": 20.0,
                    "offeredLoadMbps": load,
                    "channelBwMhz": bw,
                    "protocol": "udp",
                    "seed": seed,
                }
                cmd = [
                    str(BROADBAND_BIN),
                    f"--tech={tech}",
                    "--nNodes=10",
                    "--distance=20.0",
                    f"--offeredLoadMbps={load}",
                    f"--channelBwMhz={bw}",
                    "--protocol=udp",
                    "--simTime=2.5",
                    f"--seed={seed}",
                ]
                jobs.append((meta, cmd))

    return jobs


def build_iiot_jobs() -> list[tuple[dict, list[str]]]:
    jobs = []
    techs = ["zigbee", "sixlowpan", "wirelesshart"]

    # Experiment B1: Sensor node density scaling (clean 2.4 GHz channel)
    for tech in techs:
        for n_nodes in [5, 10, 20, 30]:
            for seed in SEEDS:
                meta = {
                    "experiment": "B1_density",
                    "tech": tech,
                    "nNodes": n_nodes,
                    "distance": 25.0,
                    "pktRate": 2.0,
                    "payloadBytes": 40,
                    "interferenceDbm": -999.0,
                    "seed": seed,
                }
                cmd = [
                    str(IIOT_BIN),
                    f"--tech={tech}",
                    f"--nNodes={n_nodes}",
                    "--distance=25.0",
                    "--pktRate=2.0",
                    "--payloadBytes=40",
                    "--interferenceDbm=-999.0",
                    "--simTime=28.0",
                    f"--seed={seed}",
                ]
                jobs.append((meta, cmd))

    # Experiment B2: Packet generation rate & timing determinism
    for tech in techs:
        for rate in [1.0, 3.0, 6.0, 10.0]:
            for seed in SEEDS:
                meta = {
                    "experiment": "B2_packet_rate",
                    "tech": tech,
                    "nNodes": 15,
                    "distance": 25.0,
                    "pktRate": rate,
                    "payloadBytes": 40,
                    "interferenceDbm": -999.0,
                    "seed": seed,
                }
                cmd = [
                    str(IIOT_BIN),
                    f"--tech={tech}",
                    "--nNodes=15",
                    "--distance=25.0",
                    f"--pktRate={rate}",
                    "--payloadBytes=40",
                    "--interferenceDbm=-999.0",
                    "--simTime=28.0",
                    f"--seed={seed}",
                ]
                jobs.append((meta, cmd))

    # Experiment B3: 2.4 GHz Wi-Fi Channel 1 interference (overlapping IEEE 802.15.4 Ch. 11-14)
    for tech in techs:
        for intf in [-999.0, -82.0, -77.0, -72.0, -67.0]:
            for seed in SEEDS:
                meta = {
                    "experiment": "B3_interference_24ghz",
                    "tech": tech,
                    "nNodes": 15,
                    "distance": 25.0,
                    "pktRate": 2.0,
                    "payloadBytes": 40,
                    "interferenceDbm": intf,
                    "seed": seed,
                }
                cmd = [
                    str(IIOT_BIN),
                    f"--tech={tech}",
                    "--nNodes=15",
                    "--distance=25.0",
                    "--pktRate=2.0",
                    "--payloadBytes=40",
                    f"--interferenceDbm={intf}",
                    "--simTime=28.0",
                    f"--seed={seed}",
                ]
                jobs.append((meta, cmd))

    return jobs


def execute_batch(jobs: list[tuple[dict, list[str]]], label: str) -> list[dict]:
    grouped: dict[tuple, list[dict]] = {}
    group_meta: dict[tuple, dict] = {}
    total = len(jobs)
    done = 0
    t0 = time.time()

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        future_map = {pool.submit(run_cmd_json, cmd): meta for meta, cmd in jobs}
        for fut in as_completed(future_map):
            meta = future_map[fut]
            res = fut.result()
            done += 1
            if done % 15 == 0 or done == total:
                print(f"[{label}] {done}/{total} runs completed ({time.time() - t0:.1f}s)", flush=True)

            key = tuple((k, v) for k, v in sorted(meta.items()) if k != "seed")
            grouped.setdefault(key, []).append(res)
            if key not in group_meta:
                group_meta[key] = {k: v for k, v in meta.items() if k != "seed"}

    aggregated = []
    for key, runs in grouped.items():
        aggregated.append(aggregate_runs(runs, group_meta[key]))
    return aggregated


def generate_netanim_samples():
    print("[NetAnim] Generating representative XML topology and packet trace files...", flush=True)
    samples = [
        (
            [str(BROADBAND_BIN), "--tech=wifi6", "--nNodes=8", "--distance=25", "--offeredLoadMbps=60", "--channelBwMhz=20", "--simTime=1.5", "--seed=1", f"--animOut={NETANIM_DIR / 'broadband_wifi6_8node.xml'}"],
        ),
        (
            [str(BROADBAND_BIN), "--tech=nr5g", "--nNodes=8", "--distance=25", "--offeredLoadMbps=60", "--channelBwMhz=20", "--simTime=1.5", "--seed=1", f"--animOut={NETANIM_DIR / 'broadband_5gnr_8node.xml'}"],
        ),
        (
            [str(IIOT_BIN), "--tech=zigbee", "--nNodes=12", "--distance=25", "--pktRate=2.0", "--interferenceDbm=-999", "--simTime=15.0", "--seed=1", f"--animOut={NETANIM_DIR / 'iiot_zigbee_12node.xml'}"],
        ),
        (
            [str(IIOT_BIN), "--tech=wirelesshart", "--nNodes=12", "--distance=25", "--pktRate=2.0", "--interferenceDbm=-72", "--simTime=15.0", "--seed=1", f"--animOut={NETANIM_DIR / 'iiot_wirelesshart_12node.xml'}"],
        ),
    ]
    for (cmd,) in samples:
        res = run_cmd_json(cmd)
        print(f"  -> NetAnim trace generated: {cmd[-1]} (tech={res.get('tech')})", flush=True)


def write_csv(path: Path, rows: list[dict]):
    if not rows:
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    import sys
    only = sys.argv[1] if len(sys.argv) > 1 else "all"
    t_start = time.time()
    print(f"=== NS-3.45 + 5G-LENA Parametric Benchmark Suite Starting (mode={only}) ===", flush=True)

    bb_rows = []
    if only in ("all", "broadband"):
        bb_jobs = build_broadband_jobs()
        bb_rows = execute_batch(bb_jobs, "Broadband Access")
        write_csv(DATA_DIR / "broadband_results.csv", bb_rows)

    iiot_rows = []
    if only in ("all", "iiot"):
        iiot_jobs = build_iiot_jobs()
        iiot_rows = execute_batch(iiot_jobs, "Industrial IoT")
        write_csv(DATA_DIR / "iiot_results.csv", iiot_rows)

    if only == "all":
        generate_netanim_samples()

    summary_path = DATA_DIR / "summary.json"
    prev = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
    summary = {
        "generatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "broadbandRows": len(bb_rows) if bb_rows else prev.get("broadbandRows", 0),
        "iiotRows": len(iiot_rows) if iiot_rows else prev.get("iiotRows", 0),
        "seeds": SEEDS,
        "elapsedSec": round(time.time() - t_start, 2),
    }
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"=== All benchmarks completed successfully in {summary['elapsedSec']}s ===", flush=True)


if __name__ == "__main__":
    main()
