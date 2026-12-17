#!/usr/bin/env python3
"""
Generates 8 publication-quality (300 DPI) Matplotlib charts from NS-3.45 CSV results.
Supports English and Turkish localization via config/locales/<lang>.json and uses
shared external top legends so legend boxes never collide with data curves or slide notes.
"""

import argparse
import json
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

WORKSPACE = Path(os.environ.get("WORKSPACE_DIR", "/workspace"))
META_CUSTOM_PATH = WORKSPACE / "config" / "project_meta.json"
META_TEMPLATE_PATH = WORKSPACE / "config" / "project_meta.example.json"
LOCALES_DIR = WORKSPACE / "config" / "locales"
DATA_DIR = WORKSPACE / "results" / "data"
CHARTS_DIR = WORKSPACE / "results" / "charts"
CHARTS_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Liberation Serif", "DejaVu Serif"],
    "font.size": 10,
    "axes.titlesize": 11.0,
    "axes.titleweight": "bold",
    "axes.labelsize": 10,
    "legend.fontsize": 8.5,
    "axes.grid": True,
    "grid.alpha": 0.3,
    "figure.dpi": 300,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.08,
})

TECH_STYLE = {
    "wifi5": ("#64748b", "o", "-"),
    "wifi6": ("#2563eb", "s", "-"),
    "wifi7": ("#7c3aed", "^", "-"),
    "lte": ("#d97706", "D", "--"),
    "nr5g": ("#059669", "P", "-"),
    "zigbee": ("#dc2626", "o", "--"),
    "sixlowpan": ("#ea580c", "s", "-."),
    "wirelesshart": ("#0d9488", "^", "-"),
}


def resolve_language(cli_lang: str | None = None) -> str:
    if cli_lang:
        return cli_lang.lower()
    env_lang = os.environ.get("DOC_LANG")
    if env_lang:
        return env_lang.lower()
    for path in (META_CUSTOM_PATH, META_TEMPLATE_PATH):
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("language"):
                return str(data["language"]).lower()
    return "en"


def load_locale(lang: str) -> dict:
    locale_path = LOCALES_DIR / f"{lang}.json"
    if not locale_path.exists():
        locale_path = LOCALES_DIR / "en.json"
    return json.loads(locale_path.read_text(encoding="utf-8"))


def plot_series(ax, df_sub, x_col, y_col, err_col, techs, labels_map, non_negative=False):
    for tech in techs:
        sub = df_sub[df_sub["tech"] == tech].sort_values(x_col)
        if sub.empty:
            continue
        color, marker, ls = TECH_STYLE[tech]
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
            label=labels_map[tech],
            color=color,
            marker=marker,
            linestyle=ls,
            linewidth=2.0,
            markersize=6,
            capsize=3,
        )


def finalize_dual_figure(fig, axes, suptitle: str, ncol: int, top: float = 0.78, legend_y: float = 0.925):
    handles, labels = axes[0].get_legend_handles_labels()
    fig.suptitle(suptitle, y=0.99, fontsize=12.5, fontweight="bold")
    fig.legend(
        handles,
        labels,
        loc="upper center",
        bbox_to_anchor=(0.5, legend_y),
        ncol=ncol,
        frameon=True,
        fancybox=True,
        framealpha=0.96,
        edgecolor="#d6d3d1",
        columnspacing=1.1,
        handletextpad=0.45,
        borderpad=0.4,
    )
    fig.subplots_adjust(top=top, bottom=0.12, left=0.065, right=0.985, wspace=0.20)


def main():
    parser = argparse.ArgumentParser(description="Generate NS-3.45 benchmark charts.")
    parser.add_argument("--lang", choices=["en", "tr"], default=None, help="Output chart language override.")
    args = parser.parse_args()

    lang = resolve_language(args.lang)
    loc = load_locale(lang)
    ch = loc["charts"]
    labels_map = loc["tech_chart_labels"]

    bb = pd.read_csv(DATA_DIR / "broadband_results.csv")
    iiot = pd.read_csv(DATA_DIR / "iiot_results.csv")

    bb_techs = ["wifi5", "wifi6", "wifi7", "lte", "nr5g"]
    iiot_techs = ["zigbee", "sixlowpan", "wirelesshart"]

    # 1. Experiment A1: Aggregate Throughput & Spectral Efficiency vs. Client Density
    a1 = bb[bb["experiment"] == "A1_density_20mhz"]
    fig, axes = plt.subplots(1, 2, figsize=(12.6, 5.1))
    plot_series(axes[0], a1, "nNodes", "throughputMbps", "throughputMbps_std", bb_techs, labels_map, non_negative=True)
    axes[0].set_title(ch["fig1_t0"], pad=8)
    axes[0].set_xlabel(ch["fig1_x"])
    axes[0].set_ylabel(ch["fig1_y0"])

    plot_series(axes[1], a1, "nNodes", "spectralEfficiencyBpsHz", "spectralEfficiencyBpsHz_std", bb_techs, labels_map, non_negative=True)
    axes[1].set_title(ch["fig1_t1"], pad=8)
    axes[1].set_xlabel(ch["fig1_x"])
    axes[1].set_ylabel(ch["fig1_y1"])
    finalize_dual_figure(fig, axes, ch["fig1_sup"], ncol=5)
    fig.savefig(CHARTS_DIR / "fig1_broadband_density_throughput.png")
    plt.close(fig)

    # 2. Experiment A1: Mean End-to-End Delay & RFC 3393 Jitter
    fig, axes = plt.subplots(1, 2, figsize=(12.6, 5.1))
    plot_series(axes[0], a1, "nNodes", "meanDelayMs", "meanDelayMs_std", bb_techs, labels_map, non_negative=True)
    axes[0].set_title(ch["fig2_t0"], pad=8)
    axes[0].set_xlabel(ch["fig1_x"])
    axes[0].set_ylabel(ch["fig2_y0"])
    axes[0].set_ylim(bottom=0)

    plot_series(axes[1], a1, "nNodes", "meanJitterMs", "meanJitterMs_std", bb_techs, labels_map, non_negative=True)
    axes[1].set_title(ch["fig2_t1"], pad=8)
    axes[1].set_xlabel(ch["fig1_x"])
    axes[1].set_ylabel(ch["fig2_y1"])
    axes[1].set_ylim(bottom=0)
    finalize_dual_figure(fig, axes, ch["fig2_sup"], ncol=5)
    fig.savefig(CHARTS_DIR / "fig2_broadband_delay_jitter.png")
    plt.close(fig)

    # 3. Experiment A2: Distance & Path-Loss Resilience
    a2 = bb[bb["experiment"] == "A2_distance_20mhz"]
    fig, axes = plt.subplots(1, 2, figsize=(12.6, 5.1))
    plot_series(axes[0], a2, "distance", "throughputMbps", "throughputMbps_std", bb_techs, labels_map, non_negative=True)
    axes[0].set_title(ch["fig3_t0"], pad=8)
    axes[0].set_xlabel(ch["fig3_x"])
    axes[0].set_ylabel(ch["fig3_y0"])

    plot_series(axes[1], a2, "distance", "pdrPct", "pdrPct_std", bb_techs, labels_map, non_negative=True)
    axes[1].set_title(ch["fig3_t1"], pad=8)
    axes[1].set_xlabel(ch["fig3_x"])
    axes[1].set_ylabel(ch["fig3_y1"])
    axes[1].set_ylim(0, 105)
    finalize_dual_figure(fig, axes, ch["fig3_sup"], ncol=5)
    fig.savefig(CHARTS_DIR / "fig3_broadband_distance_pathloss.png")
    plt.close(fig)

    # 4. Experiment A3: Natural-Bandwidth Saturation & Jain's Fairness Index
    a3 = bb[bb["experiment"] == "A3_load_natural_bw"]
    fig, axes = plt.subplots(1, 2, figsize=(12.6, 5.25))
    plot_series(axes[0], a3, "offeredLoadMbps", "throughputMbps", "throughputMbps_std", bb_techs, labels_map, non_negative=True)
    axes[0].plot([40, 500], [40, 500], "k:", alpha=0.55, linewidth=1.6, label=ch["fig4_ideal"])
    axes[0].set_title(ch["fig4_t0"], pad=8, fontsize=10.2)
    axes[0].set_xlabel(ch["fig4_x"])
    axes[0].set_ylabel(ch["fig4_y0"])

    plot_series(axes[1], a3, "offeredLoadMbps", "jainsFairnessIndex", "jainsFairnessIndex_std", bb_techs, labels_map)
    axes[1].set_title(ch["fig4_t1"], pad=8, fontsize=10.5)
    axes[1].set_xlabel(ch["fig4_x"])
    axes[1].set_ylabel(ch["fig4_y1"])
    axes[1].set_ylim(0.5, 1.03)
    finalize_dual_figure(fig, axes, ch["fig4_sup"], ncol=3, top=0.73, legend_y=0.93)
    fig.savefig(CHARTS_DIR / "fig4_broadband_load_saturation_fairness.png")
    plt.close(fig)

    # 5. Experiments B1 & B2: IIoT Node Density & Packet Rate PDR
    b1 = iiot[iiot["experiment"] == "B1_density"]
    b2 = iiot[iiot["experiment"] == "B2_packet_rate"]
    fig, axes = plt.subplots(1, 2, figsize=(12.6, 5.1))
    plot_series(axes[0], b1, "nNodes", "pdrPct", "pdrPct_std", iiot_techs, labels_map, non_negative=True)
    axes[0].set_title(ch["fig5_t0"], pad=8)
    axes[0].set_xlabel(ch["fig5_x0"])
    axes[0].set_ylabel(ch["fig5_y"])
    axes[0].set_ylim(0, 105)

    plot_series(axes[1], b2, "pktRate", "pdrPct", "pdrPct_std", iiot_techs, labels_map, non_negative=True)
    axes[1].set_title(ch["fig5_t1"], pad=8)
    axes[1].set_xlabel(ch["fig5_x1"])
    axes[1].set_ylabel(ch["fig5_y"])
    axes[1].set_ylim(0, 105)
    finalize_dual_figure(fig, axes, ch["fig5_sup"], ncol=3)
    fig.savefig(CHARTS_DIR / "fig5_iiot_density_rate_pdr.png")
    plt.close(fig)

    # 6. Experiment B2: P99 End-to-End Delay & RFC 3393 Jitter (Determinism)
    fig, axes = plt.subplots(1, 2, figsize=(12.6, 5.1))
    plot_series(axes[0], b2, "pktRate", "p99DelayMs", "p99DelayMs_std", iiot_techs, labels_map, non_negative=True)
    axes[0].set_title(ch["fig6_t0"], pad=8)
    axes[0].set_xlabel(ch["fig6_x"])
    axes[0].set_ylabel(ch["fig6_y0"])
    axes[0].set_ylim(bottom=0)

    plot_series(axes[1], b2, "pktRate", "meanJitterMs", "meanJitterMs_std", iiot_techs, labels_map, non_negative=True)
    axes[1].set_title(ch["fig6_t1"], pad=8)
    axes[1].set_xlabel(ch["fig6_x"])
    axes[1].set_ylabel(ch["fig6_y1"])
    axes[1].set_ylim(bottom=0)
    finalize_dual_figure(fig, axes, ch["fig6_sup"], ncol=3)
    fig.savefig(CHARTS_DIR / "fig6_iiot_p99_delay_jitter.png")
    plt.close(fig)

    # 7. Experiment B3: 2.4 GHz Wi-Fi Coexistence Resilience & Radio Energy
    b3 = iiot[iiot["experiment"] == "B3_interference_24ghz"].copy()
    order_vals = [-999.0, -82.0, -77.0, -72.0, -67.0]

    fig, axes = plt.subplots(1, 2, figsize=(12.6, 5.1))
    x_pos = np.arange(len(order_vals))
    width = 0.25
    for idx, tech in enumerate(iiot_techs):
        sub = b3[b3["tech"] == tech].set_index("interferenceDbm").reindex(order_vals)
        color, _, _ = TECH_STYLE[tech]
        label = labels_map[tech]
        y_p = sub["pdrPct"].to_numpy()
        p_std = sub["pdrPct_std"].to_numpy()
        yerr_p = [np.minimum(y_p, p_std), p_std]
        axes[0].bar(x_pos + (idx - 1) * width, y_p, width=width, yerr=yerr_p, label=label, color=color, capsize=3)
        y_e = sub["energyPerBitUj"].to_numpy()
        e_std = sub["energyPerBitUj_std"].to_numpy()
        yerr_e = [np.minimum(y_e, e_std), e_std]
        axes[1].bar(x_pos + (idx - 1) * width, y_e, width=width, yerr=yerr_e, label=label, color=color, capsize=3)

    x_labels = [ch["fig7_none"], "-82 dBm", "-77 dBm", "-72 dBm", "-67 dBm"]
    axes[0].set_xticks(x_pos)
    axes[0].set_xticklabels(x_labels)
    axes[0].set_title(ch["fig7_t0"], pad=8)
    axes[0].set_xlabel(ch["fig7_x"])
    axes[0].set_ylabel(ch["fig7_y0"])
    axes[0].set_ylim(0, 108)

    axes[1].set_xticks(x_pos)
    axes[1].set_xticklabels(x_labels)
    axes[1].set_title(ch["fig7_t1"], pad=8)
    axes[1].set_xlabel(ch["fig7_x"])
    axes[1].set_ylabel(ch["fig7_y1"])
    axes[1].set_ylim(bottom=0)
    finalize_dual_figure(fig, axes, ch["fig7_sup"], ncol=3)
    fig.savefig(CHARTS_DIR / "fig7_iiot_24ghz_coexistence_energy.png")
    plt.close(fig)

    # 8. Cross-Class Dimensionless Synthesis: Spectral Efficiency vs. Energy per Bit
    fig, ax = plt.subplots(figsize=(11.6, 5.15))
    a1_nom = a1[a1["nNodes"] == 8]
    b1_nom = b1[b1["nNodes"] == 10]

    points = []
    for tech in bb_techs:
        row = a1_nom[a1_nom["tech"] == tech].iloc[0]
        points.append((tech, float(row["spectralEfficiencyBpsHz"]), float(row["energyPerBitUj"]), ch["class_broadband"]))
    for tech in iiot_techs:
        row = b1_nom[b1_nom["tech"] == tech].iloc[0]
        points.append((tech, float(row["spectralEfficiencyBpsHz"]), float(row["energyPerBitUj"]), ch["class_iiot"]))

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
        color, marker, _ = TECH_STYLE[tech]
        label = labels_map[tech]
        short_lbl = label.split(" (")[0]
        ax.scatter(
            max(spec_eff, 1e-4),
            max(e_uj, 1e-4),
            s=145,
            color=color,
            marker=marker,
            edgecolors="black",
            linewidth=0.9,
            label=f"{short_lbl} ({fam})",
            zorder=4,
        )
        ax.annotate(
            short_lbl,
            (max(spec_eff, 1e-4), max(e_uj, 1e-4)),
            textcoords="offset points",
            xytext=offsets.get(tech, (8, 6)),
            fontsize=8.8,
            fontweight="bold",
        )

    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_ylim(0.04, 30.0)
    ax.set_xlim(0.002, 13.0)
    ax.set_xlabel(ch["fig8_x"])
    ax.set_ylabel(ch["fig8_y"])
    fig.suptitle(ch["fig8_title"], y=0.99, fontsize=12.5, fontweight="bold")
    fig.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, 0.925),
        ncol=4,
        markerscale=0.58,
        frameon=True,
        fancybox=True,
        framealpha=0.96,
        edgecolor="#d6d3d1",
        columnspacing=1.2,
        handletextpad=0.45,
        labelspacing=0.55,
        fontsize=8.5,
    )
    fig.subplots_adjust(top=0.76, bottom=0.13, left=0.08, right=0.98)
    fig.savefig(CHARTS_DIR / "fig8_synthesis_spectral_energy_pareto.png")
    plt.close(fig)

    print(f"Generated 8 publication-quality (300 DPI, lang={lang}) charts in {CHARTS_DIR}.")


if __name__ == "__main__":
    main()
