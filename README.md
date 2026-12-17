# Wireless Network Performance Comparison Suite (NS-3.45 + 5G-LENA)

A fully Dockerized **NS-3.45** and **CTTC 5G-LENA (v4.1)** multi-layer simulation, benchmarking, and interactive web visualization suite comparing **8 modern wireless communication standards** across equivalent service classes.

## Overview & Methodology

Comparing ultra-low-power 250 kbps sensor networks directly against multi-hundred-Mbps broadband systems under identical raw traffic loads is methodologically invalid. Following ITU-R M.2150 and IEEE 802.11 / 802.15.4 evaluation principles, this suite structures experiments into **two homogeneous service classes** plus a **dimensionless cross-class synthesis**:

### 1. Broadband Access Networks (eMBB / WLAN — 5 Standards)
All five broadband standards are evaluated under identical topologies, UDP/TCP traffic profiles, and **equal 20 MHz total RF spectrum allocation** (with 4G LTE FDD accounting for paired `10 MHz DL + 10 MHz UL = 50 RB`), as well as at their **natural single-carrier bandwidths** (`80 MHz` Wi-Fi, `100 MHz` 5G NR TDD, `20+20 MHz` 4G LTE FDD) up to `500 Mbps` saturation:

| Standard | Band / Bandwidth | Tx Power & MAC | NS-3.45 Implementation |
| :--- | :--- | :--- | :--- |
| **Wi-Fi 5 (IEEE 802.11ac)** | 5 GHz, 20 / 80 MHz | 20 dBm, CSMA/CA (EDCA) | `ns3::wifi` (`WIFI_STANDARD_80211ac`) |
| **Wi-Fi 6 (IEEE 802.11ax)** | 5 GHz, 20 / 80 MHz | 20 dBm, HE CSMA/CA | `ns3::wifi` (`WIFI_STANDARD_80211ax`) |
| **Wi-Fi 7 (IEEE 802.11be)** | 5 GHz, 20 / 80 MHz | 20 dBm, EHT CSMA/CA (single-band) | `ns3::wifi` (`WIFI_STANDARD_80211be`) |
| **4G LTE** | 2.1 GHz, 10+10 / 20+20 MHz FDD | 20 dBm (Small Cell), OFDMA PF, 64-QAM | `ns3::lte` + EPC + 3GPP UMi + ETU Fading |
| **5G NR (FR1 n78)** | 3.5 GHz, 20 / 100 MHz TDD | 30 dBm (UMi Micro), OFDMA PF, 256-QAM (`NrEesmIrT2`) | CTTC `5G-LENA v4.1` + 3GPP UMi + 4×4/2×2 Beamforming |

- **Metrics:** Throughput (Mbps, FlowMonitor L3), Mean & P95 End-to-End Delay (ms), RFC 3393 Jitter (ms), Packet Delivery Ratio (PDR, %), Jain's Fairness Index ($J$), Spectral Efficiency (`bps/Hz`), and Radio Energy per Bit (`µJ/bit`).

### 2. Industrial IoT & Sensor Networks (WPAN / IIoT — 3 Standards)
All three protocols share the exact same **NS-3.45 `LrWpanPhy` (IEEE 802.15.4, 2.4 GHz O-QPSK, 250 kbps, 2 MHz channel)** and `SingleModelSpectrumChannel` so observed differences isolate MAC and network-layer behavior:

| Protocol | Band / PHY | MAC & Network Layer | NS-3.45 Implementation |
| :--- | :--- | :--- | :--- |
| **Zigbee PRO** | 2.4 GHz, 250 kbps | Unslotted CSMA/CA + NWK Routing (Poisson arrivals) | `ns3::lr-wpan` + official `ns3::zigbee` |
| **6LoWPAN** | 2.4 GHz, 250 kbps | Unslotted CSMA/CA + IPv6/UDP + RFC 6282 IPHC (Poisson arrivals) | `ns3::lr-wpan` + `ns3::sixlowpan` |
| **WirelessHART** | 2.4 GHz, 250 kbps | IEC 62591 / IEEE 802.15.4e 10 ms TDMA + 16-Channel FHSS | `ns3::lr-wpan` Spectrum PHY + TSCH Scheduler |

- **Experiments & Metrics:** Node density scaling (`5–30` sensors), packet generation rate & determinism (`1–10 pkt/s`, Mean/P99 delay & jitter), **2.4 GHz Wi-Fi Channel 1 coexistence interference (overlapping IEEE 802.15.4 Ch. 11–14)** (`-82` to `-67 dBm` background waveform generator), PDR (%), Goodput (`kbps`), and Radio Energy per Bit (`µJ/bit`).

### 3. Cross-Class Dimensionless Synthesis
All 8 technologies are plotted at their nominal operating points in the dimensionless **Spectral Efficiency (`bps/Hz`) vs. Energy per Bit (`µJ/bit`)** log-log design space.

---

## Features

- **100% Reproducible Docker Environment:** Ubuntu 24.04 container with Release-built NS-3.45, CTTC 5G-LENA v4.1, Python 3, FastAPI, Pandas, and Matplotlib (no local NS-3 compilation needed).
- **Multi-Seed Statistical Rigor:** All parametric sweeps execute across 5 independent RNG seeds (`SetRun = 1..5`, 520 total NS-3 runs) outputting aggregated CSVs (`mean` and `std`).
- **Interactive Web Dashboard (`http://localhost:8050`):**
  - Run single-technology or full-class live NS-3 simulations directly from the browser.
  - Zero-dependency interactive SVG charts (with live session comparison history) + 300 DPI publication chart gallery.
  - Built-in HTML5 Canvas **NetAnim XML Topology & Packet Flow Player** supporting both wired (`<p>`) and wireless (`<pr>`/`<wpr>`) NS-3 animation traces.

---

## Quick Start (Docker)

### Prerequisites
- [Docker](https://docs.docker.com/get-docker/) and Docker Compose v2

### 1. Build the NS-3.45 + 5G-LENA Container & Launch the Dashboard
```bash
docker compose build dashboard
docker compose up -d dashboard
```
Open **[http://localhost:8050](http://localhost:8050)** in your browser to run live NS-3 simulations, inspect benchmark charts, browse CSV data, and play NetAnim XML traces.

### 2. Generate Charts, Reports, Slides, or Re-run Benchmarks
Pre-computed 5-seed CSV datasets (`results/data/`) are included in the repository so you can immediately render all 8 publication charts, reports, and slides in seconds without re-running NS-3. Generated binary artifacts (`results/charts/*.png`, `results/netanim/*.xml`, `deliverables/`) are excluded from Git history and can be regenerated on demand (or downloaded from GitHub Releases).

To customize report/slide cover metadata, copy the template first:

```bash
cp config/project_meta.example.json config/project_meta.json
# Edit config/project_meta.json with your organization, author(s), and archive name
```

Then run individual Docker Compose profiles (or `./scripts/build_all.sh` to execute the full end-to-end pipeline):

```bash
# Generate all 8 publication-quality (300 DPI) Matplotlib charts from results/data/ (~3s)
docker compose --profile charts run --rm charts-gen

# Generate charts + black-and-white Times New Roman DOCX/PDF report + 15-slide PPTX deck (~15s)
docker compose --profile docs run --rm docs-gen

# Re-run all 520 NS-3.45 simulations (325 broadband + 195 IIoT) + NetAnim XML traces
docker compose --profile bench run --rm ns3-bench

# Generate charts + report + slides and package everything into a verified ZIP archive
./scripts/package_submission.sh
```

### 3. Run Individual NS-3 Binaries Manually
```bash
# Example: 5G NR broadband simulation (16 UEs, 25 m, 80 Mbps, 20 MHz)
docker exec wireless-bench-dashboard /opt/ns-3-dev/build/scratch/ns3.45-broadband-benchmark \
  --tech=nr5g --nNodes=16 --distance=25 --offeredLoadMbps=80 --channelBwMhz=20 --simTime=2.5 --seed=1

# Example: WirelessHART under -72 dBm 2.4 GHz Wi-Fi Channel 1 interference (IEEE 802.15.4 Ch. 11-14)
docker exec wireless-bench-dashboard /opt/ns-3-dev/build/scratch/ns3.45-iiot-wpan-benchmark \
  --tech=wirelesshart --nNodes=15 --distance=25 --pktRate=2.0 --interferenceDbm=-72 --simTime=28 --seed=1
```

---

## Repository Structure

```text
.
├── config/
│   └── project_meta.example.json # Metadata template for report, slides, and archive naming
├── docker/
│   ├── Dockerfile.ns3            # Ubuntu 24.04 + NS-3.45 + CTTC 5G-LENA v4.1 + FastAPI + LibreOffice
│   ├── Dockerfile.packager       # Native cross-platform ZIP/unzip packager container
│   └── entrypoint.sh             # Auto-builds scratch C++ binaries on container startup
├── docker-compose.yml            # Services for dashboard, benchmarks, charts/docs, and packaging
├── ns3-sim/
│   ├── broadband-benchmark.cc    # Wi-Fi 5/6/7, 4G LTE (3GPP UMi + ETU), and 5G NR (5G-LENA)
│   └── iiot-wpan-benchmark.cc    # Zigbee PRO, 6LoWPAN (IPv6), and WirelessHART (TDMA + FHSS)
├── scripts/
│   ├── build_all.sh              # End-to-end Docker build, benchmark, docs, package, and launch script
│   ├── run_benchmarks.py         # Multi-worker, 5-seed parametric benchmark orchestrator
│   ├── generate_charts.py        # 300 DPI Matplotlib chart generator (8 figures)
│   ├── generate_report.py        # Plain black-and-white Times New Roman DOCX + PDF report generator
│   ├── generate_presentation.py  # 15-slide 16:9 PPTX presentation generator
│   └── package_submission.sh     # End-to-end docs generator + ZIP archive packager and verifier
├── dashboard/
│   ├── app.py                    # FastAPI backend + live NS-3 runner + NetAnim XML parser
│   └── static/                   # Web UI (Ember Studio theme, custom SVG charts, NetAnim canvas)
├── results/
│   ├── data/                     # Committed 5-seed CSV datasets & summary.json (plain text)
│   ├── charts/                   # Generated locally via `charts-gen` / `docs-gen` (gitignored)
│   └── netanim/                  # Generated locally via `ns3-bench` (gitignored)
├── DESIGN.md                     # Dashboard visual design system specification
├── LICENSE                       # MIT License
└── README.md
```

---

## Key Experimental Highlights

- **Broadband Equal-Spectrum Scaling (20 MHz total RF, 24 clients, 80 Mbps):** 5G NR (`70.43 Mbps`, `J = 1.000`, `< 1 ms` jitter) sustains the highest capacity and fairness under dense load; Wi-Fi 6 (`67.26 Mbps`) and Wi-Fi 5 (`61.58 Mbps`) experience CSMA/CA contention degradation; 4G LTE FDD (`10+10 MHz`, 50 RB) saturates at `35.61 Mbps`.
- **Broadband Natural-Bandwidth Saturation (40–500 Mbps):** Clear physical capacity ceilings emerge for 4G LTE (`76.4 Mbps`), Wi-Fi 5 (`257.9 Mbps`), Wi-Fi 7 single-band (`300.7 Mbps`), Wi-Fi 6 (`307.5 Mbps`), and 5G NR 100 MHz (`394.2 Mbps` mean).
- **2.4 GHz Industrial Coexistence (`-67 dBm` Wi-Fi Ch. 1 interference, 802.15.4 Ch. 11–14):** Fixed-channel CSMA/CA networks collapse (`Zigbee PRO: 2.1% PDR`, `6LoWPAN: 6.0% PDR`), whereas 16-channel frequency-hopping **WirelessHART** maintains **`94.8% PDR`** at **`1.53 µJ/bit`**.

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
