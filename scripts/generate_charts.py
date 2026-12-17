#!/usr/bin/env python3
"""
Generates 8 publication-quality (300 DPI) Matplotlib charts from NS-3.45 CSV results.
"""

import os
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

WORKSPACE = Path(os.environ.get("WORKSPACE_DIR", "/workspace"))
DATA_DIR = WORKSPACE / "results" / "data"
CHARTS_DIR = WORKSPACE / "results" / "charts"
CHARTS_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Liberation Serif", "DejaVu Serif"],
    "font.size": 10,
    "axes.titlesize": 11.5,
    "axes.titleweight": "bold",
    "axes.labelsize": 10,
    "legend.fontsize": 8.5,
    "axes.grid": True,
    "grid.alpha": 0.3,
    "figure.dpi": 300,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
})

TECH_META = {
    "wifi5": ("Wi-Fi 5 (802.11ac)", "#64748b", "o", "-"),
    "wifi6": ("Wi-Fi 6 (802.11ax)", "#2563eb", "s", "-"),
    "wifi7": ("Wi-Fi 7 (802.11be)", "#7c3aed", "^", "-"),
    "lte": ("4G LTE", "#d97706", "D", "--"),
    "nr5g": ("5G NR (5G-LENA)", "#059669", "P", "-"),
    "zigbee": ("Zigbee PRO (CSMA/CA)", "#dc2626", "o", "--"),
    "sixlowpan": ("6LoWPAN (IPv6 CSMA/CA)", "#ea580c", "s", "-."),
    "wirelesshart": ("WirelessHART (TDMA+FHSS)", "#0d9488", "^", "-"),
}


def plot_series(ax, df_sub, x_col, y_col, err_col, techs, non_negative=False):
    for tech in techs:
        sub = df_sub[df_sub["tech"] == tech].sort_values(x_col)
        if sub.empty:
            continue
        label, color, marker, ls = TECH_META[tech]
        y_vals = sub[y_col].to_numpy(dtype=float)
        if err_col in sub.columns:
            e_vals = sub[err_col].to_numpy(dtype=float)
            yerr = [np.minimum(y_vals, e_vals), e_vals] if non_negative else e_vals
        else:
            yerr = None
        ax.errorbar(
            sub[x_col],
            y_vals,
            yerr=yerr,
            label=label,
            color=color,
            marker=marker,
            linestyle=ls,
            linewidth=2.0,
            markersize=6,
            capsize=3,
        )


def main():
    bb = pd.read_csv(DATA_DIR / "broadband_results.csv")
    iiot = pd.read_csv(DATA_DIR / "iiot_results.csv")

    bb_techs = ["wifi5", "wifi6", "wifi7", "lte", "nr5g"]
    iiot_techs = ["zigbee", "sixlowpan", "wirelesshart"]

    # 1. Experiment A1: Aggregate Throughput & Spectral Efficiency vs. Client Density
    a1 = bb[bb["experiment"] == "A1_density_20mhz"]
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.8))
    plot_series(axes[0], a1, "nNodes", "throughputMbps", "throughputMbps_std", bb_techs, non_negative=True)
    axes[0].set_title("Aggregate Throughput vs. Client Density (20 MHz)")
    axes[0].set_xlabel("Number of Clients / UEs")
    axes[0].set_ylabel("Aggregate Throughput (Mbps)")
    axes[0].legend(loc="best")

    plot_series(axes[1], a1, "nNodes", "spectralEfficiencyBpsHz", "spectralEfficiencyBpsHz_std", bb_techs, non_negative=True)
    axes[1].set_title("Equal-Spectrum (20 MHz) Spectral Efficiency")
    axes[1].set_xlabel("Number of Clients / UEs")
    axes[1].set_ylabel("Spectral Efficiency (bps/Hz)")
    axes[1].legend(loc="best")
    fig.suptitle("Broadband Access Networks: Client Density Scaling (NS-3.45 + 5G-LENA)", y=1.02, fontweight="bold")
    fig.savefig(CHARTS_DIR / "fig1_broadband_density_throughput.png")
    plt.close(fig)

    # 2. Experiment A1: Mean End-to-End Delay & RFC 3393 Jitter
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.8))
    plot_series(axes[0], a1, "nNodes", "meanDelayMs", "meanDelayMs_std", bb_techs, non_negative=True)
    axes[0].set_title("Mean End-to-End Delay vs. Client Density")
    axes[0].set_xlabel("Number of Clients / UEs")
    axes[0].set_ylabel("Mean Delay (ms)")
    axes[0].set_ylim(bottom=0)
    axes[0].legend(loc="best")

    plot_series(axes[1], a1, "nNodes", "meanJitterMs", "meanJitterMs_std", bb_techs, non_negative=True)
    axes[1].set_title("Mean Jitter vs. Client Density (RFC 3393)")
    axes[1].set_xlabel("Number of Clients / UEs")
    axes[1].set_ylabel("Mean Jitter (ms)")
    axes[1].set_ylim(bottom=0)
    axes[1].legend(loc="best")
    fig.suptitle("Broadband Access Networks: Delay and Jitter Performance", y=1.02, fontweight="bold")
    fig.savefig(CHARTS_DIR / "fig2_broadband_delay_jitter.png")
    plt.close(fig)

    # 3. Experiment A2: Distance & Path-Loss Resilience
    a2 = bb[bb["experiment"] == "A2_distance_20mhz"]
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.8))
    plot_series(axes[0], a2, "distance", "throughputMbps", "throughputMbps_std", bb_techs, non_negative=True)
    axes[0].set_title("Throughput vs. Distance (60 Mbps Load, 20 MHz)")
    axes[0].set_xlabel("AP / Base Station Distance (m)")
    axes[0].set_ylabel("Throughput (Mbps)")
    axes[0].legend(loc="best")

    plot_series(axes[1], a2, "distance", "pdrPct", "pdrPct_std", bb_techs, non_negative=True)
    axes[1].set_title("Packet Delivery Ratio (PDR) vs. Distance")
    axes[1].set_xlabel("AP / Base Station Distance (m)")
    axes[1].set_ylabel("Packet Delivery Ratio (%)")
    axes[1].set_ylim(0, 105)
    axes[1].legend(loc="best")
    fig.suptitle("Broadband Access Networks: Distance and Path-Loss Resilience", y=1.02, fontweight="bold")
    fig.savefig(CHARTS_DIR / "fig3_broadband_distance_pathloss.png")
    plt.close(fig)

    # 4. Experiment A3: Natural-Bandwidth Saturation & Jain's Fairness Index
    a3 = bb[bb["experiment"] == "A3_load_natural_bw"]
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.8))
    plot_series(axes[0], a3, "offeredLoadMbps", "throughputMbps", "throughputMbps_std", bb_techs, non_negative=True)
    axes[0].plot([40, 500], [40, 500], "k:", alpha=0.5, label="Ideal Offered Load (y=x)")
    axes[0].set_title("Natural-Bandwidth Traffic Saturation\n(Wi-Fi 80 MHz, 5G NR 100 MHz, LTE 20+20 MHz FDD)")
    axes[0].set_xlabel("Offered Application Load (Mbps)")
    axes[0].set_ylabel("Achieved Throughput (Mbps)")
    axes[0].legend(loc="best")

    plot_series(axes[1], a3, "offeredLoadMbps", "jainsFairnessIndex", "jainsFairnessIndex_std", bb_techs)
    axes[1].set_title("Jain's Fairness Index vs. Offered Load (10 Clients)")
    axes[1].set_xlabel("Offered Application Load (Mbps)")
    axes[1].set_ylabel("Jain's Fairness Index (J)")
    axes[1].set_ylim(0.5, 1.03)
    axes[1].legend(loc="best")
    fig.suptitle("Broadband Access Networks: Natural Capacity Limits and Resource Fairness", y=1.02, fontweight="bold")
    fig.savefig(CHARTS_DIR / "fig4_broadband_load_saturation_fairness.png")
    plt.close(fig)

    # 5. Experiments B1 & B2: IIoT Node Density & Packet Rate PDR
    b1 = iiot[iiot["experiment"] == "B1_density"]
    b2 = iiot[iiot["experiment"] == "B2_packet_rate"]
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.8))
    plot_series(axes[0], b1, "nNodes", "pdrPct", "pdrPct_std", iiot_techs, non_negative=True)
    axes[0].set_title("PDR vs. Sensor Node Density (2 pkt/s)")
    axes[0].set_xlabel("Number of Sensor Nodes")
    axes[0].set_ylabel("Packet Delivery Ratio (%)")
    axes[0].set_ylim(0, 105)
    axes[0].legend(loc="best")

    plot_series(axes[1], b2, "pktRate", "pdrPct", "pdrPct_std", iiot_techs, non_negative=True)
    axes[1].set_title("PDR vs. Packet Generation Rate (15 Sensors)")
    axes[1].set_xlabel("Traffic Rate per Sensor (pkt/s)")
    axes[1].set_ylabel("Packet Delivery Ratio (%)")
    axes[1].set_ylim(0, 105)
    axes[1].legend(loc="best")
    fig.suptitle("Industrial IoT & Sensor Networks: Scalability over Shared IEEE 802.15.4 PHY", y=1.02, fontweight="bold")
    fig.savefig(CHARTS_DIR / "fig5_iiot_density_rate_pdr.png")
    plt.close(fig)

    # 6. Experiment B2: P99 End-to-End Delay & RFC 3393 Jitter (Determinism)
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.8))
    plot_series(axes[0], b2, "pktRate", "p99DelayMs", "p99DelayMs_std", iiot_techs, non_negative=True)
    axes[0].set_title("Tail Latency under Contention: P99 Delay (ms)")
    axes[0].set_xlabel("Traffic Rate per Sensor (pkt/s)")
    axes[0].set_ylabel("P99 End-to-End Delay (ms)")
    axes[0].set_ylim(bottom=0)
    axes[0].legend(loc="best")

    plot_series(axes[1], b2, "pktRate", "meanJitterMs", "meanJitterMs_std", iiot_techs, non_negative=True)
    axes[1].set_title("Determinism Metric: RFC 3393 Jitter (ms)")
    axes[1].set_xlabel("Traffic Rate per Sensor (pkt/s)")
    axes[1].set_ylabel("Mean Jitter (ms)")
    axes[1].set_ylim(bottom=0)
    axes[1].legend(loc="best")
    fig.suptitle("Industrial IoT & Sensor Networks: CSMA/CA vs. TDMA+FHSS Timing Stability", y=1.02, fontweight="bold")
    fig.savefig(CHARTS_DIR / "fig6_iiot_p99_delay_jitter.png")
    plt.close(fig)

    # 7. Experiment B3: 2.4 GHz Wi-Fi Coexistence Resilience & Radio Energy
    b3 = iiot[iiot["experiment"] == "B3_interference_24ghz"].copy()
    order_vals = [-999.0, -82.0, -77.0, -72.0, -67.0]

    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.8))
    x_pos = np.arange(len(order_vals))
    width = 0.25
    for idx, tech in enumerate(iiot_techs):
        sub = b3[b3["tech"] == tech].set_index("interferenceDbm").reindex(order_vals)
        label, color, _, _ = TECH_META[tech]
        y_p = sub["pdrPct"].to_numpy()
        p_std = sub["pdrPct_std"].to_numpy()
        yerr_p = [np.minimum(y_p, p_std), p_std]
        axes[0].bar(x_pos + (idx - 1) * width, y_p, width=width, yerr=yerr_p, label=label, color=color, capsize=3)
        y_e = sub["energyPerBitUj"].to_numpy()
        e_std = sub["energyPerBitUj_std"].to_numpy()
        yerr_e = [np.minimum(y_e, e_std), e_std]
        axes[1].bar(x_pos + (idx - 1) * width, y_e, width=width, yerr=yerr_e, label=label, color=color, capsize=3)

    x_labels = ["None", "-82 dBm", "-77 dBm", "-72 dBm", "-67 dBm"]
    axes[0].set_xticks(x_pos)
    axes[0].set_xticklabels(x_labels)
    axes[0].set_title("PDR under 2.4 GHz Wi-Fi Channel 1 (802.15.4 Ch. 11–14)")
    axes[0].set_xlabel("Wi-Fi Background Interference Power")
    axes[0].set_ylabel("Packet Delivery Ratio (%)")
    axes[0].set_ylim(0, 108)
    axes[0].legend(loc="best")

    axes[1].set_xticks(x_pos)
    axes[1].set_xticklabels(x_labels)
    axes[1].set_title("Radio Energy per Delivered Bit (µJ/bit)")
    axes[1].set_xlabel("Wi-Fi Background Interference Power")
    axes[1].set_ylabel("Energy per Bit (µJ/bit)")
    axes[1].set_ylim(bottom=0)
    axes[1].legend(loc="best")
    fig.suptitle("Industrial IoT & Sensor Networks: 2.4 GHz Coexistence and Energy Efficiency", y=1.02, fontweight="bold")
    fig.savefig(CHARTS_DIR / "fig7_iiot_24ghz_coexistence_energy.png")
    plt.close(fig)

    # 8. Cross-Class Dimensionless Synthesis: Spectral Efficiency vs. Energy per Bit
    fig, ax = plt.subplots(figsize=(9.6, 5.6))
    a1_nom = a1[a1["nNodes"] == 8]
    b1_nom = b1[b1["nNodes"] == 10]

    points = []
    for tech in bb_techs:
        row = a1_nom[a1_nom["tech"] == tech].iloc[0]
        points.append((tech, float(row["spectralEfficiencyBpsHz"]), float(row["energyPerBitUj"]), "Broadband Access"))
    for tech in iiot_techs:
        row = b1_nom[b1_nom["tech"] == tech].iloc[0]
        points.append((tech, float(row["spectralEfficiencyBpsHz"]), float(row["energyPerBitUj"]), "Industrial IoT"))

    offsets = {
        "wifi5": (10, 14),
        "wifi6": (10, 2),
        "wifi7": (10, -10),
        "nr5g": (10, -22),
        "lte": (-52, 0),
        "zigbee": (10, 4),
        "sixlowpan": (10, -4),
        "wirelesshart": (10, 4),
    }
    for tech, spec_eff, e_uj, fam in points:
        label, color, marker, _ = TECH_META[tech]
        ax.scatter(max(spec_eff, 1e-4), max(e_uj, 1e-4), s=160, color=color, marker=marker, edgecolors="black", linewidth=0.9, label=f"{label} ({fam})", zorder=4)
        ax.annotate(label.split(" (")[0], (max(spec_eff, 1e-4), max(e_uj, 1e-4)), textcoords="offset points", xytext=offsets.get(tech, (8, 6)), fontsize=8.5, fontweight="bold")

    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_ylim(0.04, 30.0)
    ax.set_xlim(0.002, 13.0)
    ax.set_title("Cross-Class Normalized Positioning: Spectral Efficiency vs. Energy per Bit")
    ax.set_xlabel("Spectral Efficiency η = Goodput / Channel Bandwidth (bps/Hz, log scale)")
    ax.set_ylabel("Radio Energy per Bit $E_b$ (µJ/bit, log scale)")
    ax.legend(loc="best", ncol=2, fontsize=8)
    fig.savefig(CHARTS_DIR / "fig8_synthesis_spectral_energy_pareto.png")
    plt.close(fig)

    print(f"Generated 8 publication-quality (300 DPI) charts in {CHARTS_DIR}.")


if __name__ == "__main__":
    main()
