import csv
import json
import os
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

WORKSPACE = Path(os.environ.get("WORKSPACE_DIR", "/workspace"))
NS3_DIR = Path(os.environ.get("NS3_DIR", "/opt/ns-3-dev"))
BROADBAND_BIN = NS3_DIR / "build" / "scratch" / "ns3.45-broadband-benchmark"
IIOT_BIN = NS3_DIR / "build" / "scratch" / "ns3.45-iiot-wpan-benchmark"

app = FastAPI(title="Wireless Network Performance Comparison (NS-3.45 + 5G-LENA)")

static_dir = WORKSPACE / "dashboard" / "static"
results_dir = WORKSPACE / "results"
results_dir.mkdir(parents=True, exist_ok=True)
(results_dir / "charts").mkdir(parents=True, exist_ok=True)
(results_dir / "netanim").mkdir(parents=True, exist_ok=True)

app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
app.mount("/results", StaticFiles(directory=str(results_dir)), name="results")


class SimRequest(BaseModel):
    family: Literal["broadband", "iiot"]
    compare_all: bool = False
    tech: str = "wifi6"
    n_nodes: int = Field(default=8, ge=2, le=40)
    distance: float = Field(default=25.0, ge=5.0, le=150.0)
    offered_load_mbps: float = Field(default=80.0, ge=5.0, le=500.0)
    channel_bw_mhz: int = Field(default=20)
    protocol: Literal["udp", "tcp"] = "udp"
    pkt_rate: float = Field(default=2.0, ge=0.2, le=20.0)
    payload_bytes: int = Field(default=40, ge=12, le=80)
    interference_dbm: float = Field(default=-999.0)


@app.get("/")
def root():
    return FileResponse(static_dir / "index.html")


@app.get("/favicon.ico")
def favicon():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
        '<rect width="32" height="32" rx="8" fill="#C2410C"/>'
        '<circle cx="16" cy="16" r="4" fill="#FAFAF9"/>'
        '<circle cx="16" cy="16" r="9" fill="none" stroke="#F59E0B" stroke-width="2" stroke-dasharray="3 2"/>'
        "</svg>"
    )
    return Response(content=svg, media_type="image/svg+xml")


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "ns3_broadband_ready": BROADBAND_BIN.exists(),
        "ns3_iiot_ready": IIOT_BIN.exists(),
    }


@app.get("/api/meta")
def get_meta():
    summary_path = WORKSPACE / "results" / "data" / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
    repo_url = ""
    for candidate in (WORKSPACE / "config" / "project_meta.json", WORKSPACE / "config" / "project_meta.example.json"):
        if candidate.exists():
            data = json.loads(candidate.read_text(encoding="utf-8"))
            if data.get("repository_url"):
                repo_url = data["repository_url"]
                break
    return {
        "project_name": "Wireless Network Performance Comparison Suite",
        "simulator": "NS-3.45 + CTTC 5G-LENA v4.1 (Dockerized)",
        "standards_count": 8,
        "license": "MIT",
        "repository_url": repo_url,
        "summary": summary,
    }


def run_single_binary(family: str, tech: str, req: SimRequest) -> tuple[dict, str]:
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
        json_out = tf.name

    try:
        if family == "broadband":
            if not BROADBAND_BIN.exists():
                raise HTTPException(status_code=500, detail=f"NS-3 binary not found: {BROADBAND_BIN}")
            bw = req.channel_bw_mhz
            if tech == "lte" and bw > 40:
                bw = 40
            elif tech in ("wifi5", "wifi6", "wifi7") and bw == 100:
                bw = 80
            cmd = [
                str(BROADBAND_BIN),
                f"--tech={tech}",
                f"--nNodes={req.n_nodes}",
                f"--distance={req.distance}",
                f"--offeredLoadMbps={req.offered_load_mbps}",
                f"--channelBwMhz={bw}",
                f"--protocol={req.protocol}",
                "--simTime=2.5",
                "--seed=1",
                f"--jsonOut={json_out}",
            ]
        else:
            if not IIOT_BIN.exists():
                raise HTTPException(status_code=500, detail=f"NS-3 binary not found: {IIOT_BIN}")
            cmd = [
                str(IIOT_BIN),
                f"--tech={tech}",
                f"--nNodes={req.n_nodes}",
                f"--distance={req.distance}",
                f"--pktRate={req.pkt_rate}",
                f"--payloadBytes={req.payload_bytes}",
                f"--interferenceDbm={req.interference_dbm}",
                "--simTime=20.0",
                "--seed=1",
                f"--jsonOut={json_out}",
            ]

        t0 = time.time()
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        elapsed = time.time() - t0
        if proc.returncode != 0:
            raise HTTPException(status_code=500, detail=f"NS-3 execution error ({tech}): {proc.stderr[-600:]}")
        parsed = json.loads(Path(json_out).read_text(encoding="utf-8"))
        parsed["wallTimeSec"] = round(elapsed, 2)
        log = f"$ {' '.join(cmd)}\n[completed in {elapsed:.2f} s]\n{proc.stdout.strip()}"
        return parsed, log
    finally:
        if os.path.exists(json_out):
            os.remove(json_out)


@app.post("/api/simulate")
def simulate(req: SimRequest):
    if req.family == "broadband":
        techs = ["wifi5", "wifi6", "wifi7", "lte", "nr5g"] if req.compare_all else [req.tech]
    else:
        techs = ["zigbee", "sixlowpan", "wirelesshart"] if req.compare_all else [req.tech]

    results = []
    logs = []
    for t in techs:
        parsed, log = run_single_binary(req.family, t, req)
        results.append(parsed)
        logs.append(log)

    return {
        "family": req.family,
        "results": results,
        "console_log": "\n\n".join(logs),
    }


@app.get("/api/results")
def get_results():
    charts_dir = WORKSPACE / "results" / "charts"
    charts = sorted([p.name for p in charts_dir.glob("*.png")]) if charts_dir.exists() else []
    summary_path = WORKSPACE / "results" / "data" / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
    return {"charts": charts, "summary": summary}


@app.get("/api/csv/{family}")
def get_csv(family: Literal["broadband", "iiot"]):
    fname = "broadband_results.csv" if family == "broadband" else "iiot_results.csv"
    fpath = WORKSPACE / "results" / "data" / fname
    if not fpath.exists():
        return {"rows": []}
    with fpath.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return {"rows": rows}


@app.get("/api/netanim/list")
def list_netanim():
    anim_dir = WORKSPACE / "results" / "netanim"
    files = sorted([p.name for p in anim_dir.glob("*.xml")]) if anim_dir.exists() else []
    return {"files": files}


@app.get("/api/netanim/parse/{filename}")
def parse_netanim(filename: str):
    anim_path = WORKSPACE / "results" / "netanim" / Path(filename).name
    if not anim_path.exists():
        raise HTTPException(status_code=404, detail="NetAnim XML trace file not found")

    nodes: dict[int, dict] = {}
    packets: list[dict] = []
    wireless_tx: dict[str, tuple[int, float]] = {}
    min_t = None
    max_t = 0.0
    max_packets = 1400

    for _, elem in ET.iterparse(str(anim_path), events=("end",)):
        tag = elem.tag
        if tag == "node":
            nid = int(elem.attrib.get("id", "0"))
            nodes[nid] = {
                "id": nid,
                "x": float(elem.attrib.get("locX", "0")),
                "y": float(elem.attrib.get("locY", "0")),
                "desc": f"Node {nid}" if nid > 0 else "Coordinator / AP",
            }
        elif tag == "nu" and elem.attrib.get("p") == "d":
            nid = int(elem.attrib.get("id", "0"))
            if nid in nodes and elem.attrib.get("descr"):
                nodes[nid]["desc"] = elem.attrib["descr"]
        elif tag == "p" and len(packets) < max_packets:
            fb_tx = float(elem.attrib.get("fbTx", "0"))
            lb_rx_raw = float(elem.attrib.get("lbRx", "0"))
            lb_rx = lb_rx_raw if lb_rx_raw > fb_tx else fb_tx + 0.012
            from_id = int(elem.attrib.get("fId", "0"))
            to_id = int(elem.attrib.get("tId", "0"))
            if min_t is None or fb_tx < min_t:
                min_t = fb_tx
            if lb_rx > max_t:
                max_t = lb_rx
            packets.append({"from": from_id, "to": to_id, "fbTx": fb_tx, "lbRx": lb_rx})
        elif tag == "pr":
            uid = elem.attrib.get("uId", "")
            from_id = int(elem.attrib.get("fId", "0"))
            fb_tx = float(elem.attrib.get("fbTx", "0"))
            if uid:
                wireless_tx[uid] = (from_id, fb_tx)
        elif tag == "wpr" and len(packets) < max_packets:
            uid = elem.attrib.get("uId", "")
            if uid in wireless_tx:
                from_id, fb_tx = wireless_tx[uid]
                to_id = int(elem.attrib.get("tId", "0"))
                if from_id != to_id:
                    fb_rx = float(elem.attrib.get("fbRx", "0"))
                    lb_rx_raw = float(elem.attrib.get("lbRx", "0"))
                    # Ensure smooth visual packet travel across wireless frames
                    end_t = lb_rx_raw if lb_rx_raw > fb_tx else max(fb_rx, fb_tx + 0.015)
                    if min_t is None or fb_tx < min_t:
                        min_t = fb_tx
                    if end_t > max_t:
                        max_t = end_t
                    packets.append({"from": from_id, "to": to_id, "fbTx": fb_tx, "lbRx": end_t})
        elem.clear()

    return {
        "nodes": list(nodes.values()),
        "packets": packets,
        "minTime": min_t if min_t is not None else 0.0,
        "maxTime": max_t if max_t > 0 else 1.0,
    }


def _first_match(directory: Path, pattern: str) -> Path | None:
    matches = sorted(directory.glob(pattern))
    return matches[0] if matches else None


@app.get("/api/download/{kind}")
def download_file(kind: str):
    mapping = {
        "report-pdf": _first_match(WORKSPACE / "deliverables" / "report", "*.pdf"),
        "report-docx": _first_match(WORKSPACE / "deliverables" / "report", "*.docx"),
        "pptx": _first_match(WORKSPACE / "deliverables" / "presentation", "*.pptx"),
        "csv-broadband": WORKSPACE / "results" / "data" / "broadband_results.csv",
        "csv-iiot": WORKSPACE / "results" / "data" / "iiot_results.csv",
        "summary-json": WORKSPACE / "results" / "data" / "summary.json",
    }
    target = mapping.get(kind)
    if not target or not target.exists():
        raise HTTPException(status_code=404, detail=f"Requested file not generated yet: {kind}")
    return FileResponse(path=str(target), filename=target.name)
