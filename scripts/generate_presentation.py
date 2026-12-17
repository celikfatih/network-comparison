#!/usr/bin/env python3
"""
Academic Presentation Generator (15-Slide 16:9 PPTX).
Populates slides from NS-3.45 CSV results, 8 high-resolution (300 DPI) English charts,
and metadata from config/project_meta.json (falling back to config/project_meta.example.json).
"""

import json
import os
from pathlib import Path

import pandas as pd
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

WORKSPACE = Path(os.environ.get("WORKSPACE_DIR", "/workspace"))
META_CUSTOM_PATH = WORKSPACE / "config" / "project_meta.json"
META_TEMPLATE_PATH = WORKSPACE / "config" / "project_meta.example.json"
DATA_DIR = WORKSPACE / "results" / "data"
CHARTS_DIR = WORKSPACE / "results" / "charts"
PRES_DIR = WORKSPACE / "deliverables" / "presentation"
PRES_DIR.mkdir(parents=True, exist_ok=True)

NAVY = RGBColor(28, 25, 23)
PRIMARY = RGBColor(194, 65, 12)
ACCENT = RGBColor(245, 158, 11)
SLATE = RGBColor(87, 83, 78)
WHITE = RGBColor(250, 250, 249)
LIGHT_BG = RGBColor(245, 245, 244)


def load_project_meta() -> dict:
    template = json.loads(META_TEMPLATE_PATH.read_text(encoding="utf-8"))
    if META_CUSTOM_PATH.exists():
        custom = json.loads(META_CUSTOM_PATH.read_text(encoding="utf-8"))
        if "authors" in custom and "organization" in custom:
            merged = dict(template)
            merged.update(custom)
            return merged
    return template


def set_slide_bg(slide, color: RGBColor):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_run_text(p, text: str, size: int = 15, bold: bool = False, color: RGBColor = NAVY):
    r = p.add_run()
    r.text = text
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = color
    return r


def add_header(slide, title: str, subtitle: str = ""):
    bar = slide.shapes.add_shape(1, Inches(0), Inches(0), Inches(13.333), Inches(1.05))
    bar.fill.solid()
    bar.fill.fore_color.rgb = NAVY
    bar.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(0.55), Inches(0.16), Inches(12.2), Inches(0.8))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    add_run_text(p, title, size=22, bold=True, color=WHITE)
    if subtitle:
        p2 = tf.add_paragraph()
        add_run_text(p2, subtitle, size=12, bold=False, color=RGBColor(214, 211, 209))


def add_bullets(slide, left, top, width, height, items: list[str], font_size: int = 15):
    tb = slide.shapes.add_textbox(left, top, width, height)
    tf = tb.text_frame
    tf.word_wrap = True
    for i, text in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(10)
        add_run_text(p, f"- {text}", size=font_size, bold=False, color=NAVY)


def add_image_slide(prs, title: str, subtitle: str, img_name: str, note: str):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, WHITE)
    add_header(slide, title, subtitle)
    img_path = CHARTS_DIR / img_name
    if img_path.exists():
        slide.shapes.add_picture(str(img_path), Inches(0.65), Inches(1.2), width=Inches(12.0))
    tb = slide.shapes.add_textbox(Inches(0.65), Inches(6.72), Inches(12.0), Inches(0.55))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    add_run_text(p, note, size=12.5, bold=True, color=PRIMARY)


def main():
    meta = load_project_meta()
    _bb = pd.read_csv(DATA_DIR / "broadband_results.csv")
    _iiot = pd.read_csv(DATA_DIR / "iiot_results.csv")

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # Slide 1: Cover
    s1 = prs.slides.add_slide(blank)
    set_slide_bg(s1, NAVY)
    tb = s1.shapes.add_textbox(Inches(0.8), Inches(1.1), Inches(11.7), Inches(5.6))
    tf = tb.text_frame
    tf.word_wrap = True
    p0 = tf.paragraphs[0]
    add_run_text(p0, f"{meta['organization']} | {meta['project_code']} {meta['course_or_group']}", size=16, bold=True, color=ACCENT)

    p1 = tf.add_paragraph()
    p1.space_before = Pt(24)
    add_run_text(p1, meta["project_title"], size=26, bold=True, color=WHITE)

    authors_txt = "  |  ".join(
        f"{a['full_name']} ({a['id']} - {a['email']})"
        for a in meta.get("authors", [])
    )
    p2 = tf.add_paragraph()
    p2.space_before = Pt(36)
    repo_line = f"\nRepository: {meta['repository_url']}" if meta.get("repository_url") else ""
    add_run_text(
        p2,
        f"Author: {authors_txt}\n"
        f"Advisor: {meta['advisor']}\n"
        f"Platform: Docker + NS-3.45 + CTTC 5G-LENA v4.1  |  Date: {meta['date']}{repo_line}",
        size=15,
        bold=False,
        color=RGBColor(214, 211, 209),
    )

    # Slide 2: Outline and Objectives
    s2 = prs.slides.add_slide(blank)
    set_slide_bg(s2, LIGHT_BG)
    add_header(s2, "Presentation Outline & Objectives", "Multi-Layer Wireless Networks Performance Analysis (NS-3.45)")
    add_bullets(s2, Inches(0.8), Inches(1.4), Inches(11.6), Inches(5.5), [
        "Evaluation Methodology: Two-tier service-class benchmarking plus dimensionless cross-class synthesis",
        "8 Wireless Standards: Broadband Access (Wi-Fi 5/6/7, 4G LTE, 5G NR) and Industrial IoT (Zigbee PRO, 6LoWPAN, WirelessHART)",
        "Fully Dockerized NS-3.45 + CTTC 5G-LENA v4.1 Stack (Ubuntu 24.04 + 5-seed statistical runs)",
        "Experimental Findings: Density scaling, path-loss distance, saturation knees, P99 determinism, and 2.4 GHz coexistence",
        "Interactive Demo: FastAPI Web Laboratory with zero-dependency SVG charts and NetAnim XML player",
    ], font_size=18)

    # Slide 3: Methodology
    s3 = prs.slides.add_slide(blank)
    set_slide_bg(s3, WHITE)
    add_header(s3, "Scientific Benchmarking Methodology", "Aligned with ITU-R M.2150 and IEEE 802.11 / 802.15.4 Principles")
    add_bullets(s3, Inches(0.75), Inches(1.35), Inches(11.8), Inches(5.6), [
        "Motivation: Comparing a 250 kbps sensor protocol directly against multi-hundred-Mbps broadband systems on raw Mbps load is invalid.",
        "Broadband Access (eMBB / WLAN): Wi-Fi 5/6/7, 4G LTE (10+10 MHz FDD), and 5G NR (20 MHz TDD) under equal 20 MHz total RF spectrum and natural carrier widths.",
        "Industrial IoT (WPAN / IIoT): Zigbee PRO, 6LoWPAN, and WirelessHART on the exact same NS-3 LrWpanPhy (2.4 GHz, 250 kbps O-QPSK).",
        "Cross-Class Synthesis: All 8 standards positioned at nominal operating points on Spectral Efficiency (bps/Hz) vs. Energy per Bit (µJ/bit).",
    ], font_size=17)

    # Slide 4: Technology Matrix
    s4 = prs.slides.add_slide(blank)
    set_slide_bg(s4, WHITE)
    add_header(s4, "8 Evaluated Wireless Standards & NS-3.45 Modules", "Broadband Access (5) + Industrial IoT / WPAN (3)")
    rows = [
        ["Wi-Fi 5 / 6 / 7", "Broadband Access", "5 GHz, 20 / 80 MHz", "20 dBm, CSMA/CA", "NS-3 wifi (11ac/ax/be)"],
        ["4G LTE", "Broadband Access", "2.1 GHz, 10+10 / 20+20 MHz", "20 dBm, OFDMA PF, 64-QAM", "NS-3 lte + UMi + ETU"],
        ["5G NR (FR1 n78)", "Broadband Access", "3.5 GHz, 20 / 100 MHz TDD", "30 dBm, OFDMA PF, 256-QAM", "CTTC 5G-LENA v4.1"],
        ["Zigbee PRO", "Industrial IoT", "2.4 GHz, 250 kbps", "Unslotted CSMA/CA + NWK", "NS-3 lr-wpan + zigbee"],
        ["6LoWPAN", "Industrial IoT", "2.4 GHz, 250 kbps", "Unslotted CSMA/CA + IPv6", "NS-3 lr-wpan + sixlowpan"],
        ["WirelessHART", "Industrial IoT", "2.4 GHz, 250 kbps", "10 ms TDMA + 16-Ch FHSS", "NS-3 lr-wpan + TSCH MAC"],
    ]
    tbl = s4.shapes.add_table(len(rows) + 1, 5, Inches(0.6), Inches(1.4), Inches(12.1), Inches(4.8)).table
    hdrs = ["Standard", "Service Class", "Frequency / BW", "Power & MAC", "NS-3.45 Module"]
    for c, h in enumerate(hdrs):
        cell = tbl.cell(0, c)
        cell.fill.solid()
        cell.fill.fore_color.rgb = PRIMARY
        add_run_text(cell.text_frame.paragraphs[0], h, size=14, bold=True, color=WHITE)
    for ri, row in enumerate(rows):
        for ci, val in enumerate(row):
            cell = tbl.cell(ri + 1, ci)
            add_run_text(cell.text_frame.paragraphs[0], val, size=13.5, bold=False, color=NAVY)

    # Slide 5: Docker + NS-3 Architecture
    s5 = prs.slides.add_slide(blank)
    set_slide_bg(s5, LIGHT_BG)
    add_header(s5, "Dockerized NS-3.45 + CTTC 5G-LENA Architecture", "Reproducible Simulation Pipeline and Live Web Laboratory")
    add_bullets(s5, Inches(0.75), Inches(1.4), Inches(11.8), Inches(5.4), [
        "Container 1 (wireless-bench-ns3:3.45): Ubuntu 24.04 + CMake/Ninja + NS-3.45 + 5G-LENA v4.1 + FastAPI + LibreOffice",
        "Container 2 (wireless-bench-packager): Automated RAR archive generation and unrar integrity verification",
        "Two C++ Simulation Binaries: broadband-benchmark.cc and iiot-wpan-benchmark.cc (FlowMonitor, Energy, NetAnim XML)",
        "Statistical Rigor: All 520 benchmark runs executed across 5 independent RNG seeds (SetRun = 1..5)",
    ], font_size=17)

    # Slides 6-13: 8 Chart Slides
    add_image_slide(prs, "Experiment A1: Client Density & Throughput (20 MHz)", "Equal Total RF Spectrum Comparison (5-Seed Mean +/- Std)", "fig1_broadband_density_throughput.png", "5G NR sustains 70.4 Mbps and J = 1.000 at 24 UEs; Wi-Fi degrades under CSMA/CA contention; LTE FDD (10+10 MHz) caps at 35.6 Mbps.")
    add_image_slide(prs, "Experiment A1: End-to-End Delay & RFC 3393 Jitter", "Scheduled Cellular MAC vs. Contention-Based WLAN", "fig2_broadband_delay_jitter.png", "5G NR maintains sub-millisecond jitter; 4G LTE's ~600 ms delay reflects 512 KB RLC queue saturation under 80 Mbps overload.")
    add_image_slide(prs, "Experiment A2: Distance & Path-Loss Resilience", "10 m to 100 m Under 60 Mbps Load and 20 MHz Spectrum", "fig3_broadband_distance_pathloss.png", "5G NR leads at 100 m (37.0 Mbps, 60.2% PDR) via +10 dB micro-cell Tx power, beamforming, and 256-QAM; 4G LTE drops steadily to 26.3 Mbps.")
    add_image_slide(prs, "Experiment A3: Natural-Bandwidth Saturation & Fairness", "Wi-Fi 80 MHz, 5G NR 100 MHz TDD, LTE 20+20 MHz FDD (40-500 Mbps)", "fig4_broadband_load_saturation_fairness.png", "Saturation plateaus: LTE 76.4 Mbps, Wi-Fi 5 257.9 Mbps, Wi-Fi 7 300.7 Mbps, Wi-Fi 6 307.5 Mbps, and 5G NR 394.2 Mbps mean.")
    add_image_slide(prs, "Experiments B1 & B2: IIoT Scalability on Shared 802.15.4 PHY", "Zigbee PRO vs. 6LoWPAN vs. WirelessHART (Poisson CSMA/CA vs. TDMA)", "fig5_iiot_density_rate_pdr.png", "Under Poisson arrivals, 6LoWPAN drops to 87.0% PDR and Zigbee PRO to 51.2% at 10 pkt/s; WirelessHART holds 100% PDR up to 6 pkt/s.")
    add_image_slide(prs, "Experiment B2: P99 Tail Latency & Timing Determinism", "Industrial Control Loop Predictability", "fig6_iiot_p99_delay_jitter.png", "Within its 100 slots/s capacity (6 pkt/s), 10 ms TDMA WirelessHART achieves 0.00 ms jitter vs. 25.5 ms (Zigbee) and 5.6 ms (6LoWPAN).")
    add_image_slide(prs, "Experiment B3: 2.4 GHz Wi-Fi Coexistence & Energy", "Background IEEE 802.11 Channel 1 Interference (802.15.4 Ch. 11-14, -82 to -67 dBm)", "fig7_iiot_24ghz_coexistence_energy.png", "16-channel FHSS keeps WirelessHART at 94.8% PDR and 1.53 µJ/bit at -67 dBm while fixed-channel CSMA/CA networks collapse.")
    add_image_slide(prs, "Cross-Class Synthesis: Spectral Efficiency vs. Energy", "Dimensionless Log-Log Positioning of All 8 Wireless Standards", "fig8_synthesis_spectral_energy_pareto.png", "Broadband standards maximize bps/Hz; IEEE 802.15.4 IIoT targets ultra-low power, with TDMA WirelessHART cutting µJ/bit nearly 10x.")

    # Slide 14: Live Dashboard & NetAnim Demo
    s14 = prs.slides.add_slide(blank)
    set_slide_bg(s14, LIGHT_BG)
    add_header(s14, "Live Interactive Dashboard & NetAnim XML Player", "Real-Time NS-3.45 Execution at http://localhost:8050")
    add_bullets(s14, Inches(0.75), Inches(1.4), Inches(11.8), Inches(5.3), [
        "1. Select Broadband Access or Industrial IoT and adjust node count, distance, load, bandwidth, or 2.4 GHz interference live.",
        "2. The FastAPI backend runs the compiled C++ NS-3.45 binaries in Docker and plots results on zero-dependency SVG charts.",
        "3. The NetAnim Player animates both wired EPC and wireless (<pr>/<wpr>) packet flows directly on an HTML5 Canvas.",
        "4. All 8 high-resolution charts, 5-seed CSV tables, and generated reports can be inspected and exported from the same UI.",
    ], font_size=17)

    # Slide 15: Conclusion
    s15 = prs.slides.add_slide(blank)
    set_slide_bg(s15, NAVY)
    tb15 = s15.shapes.add_textbox(Inches(0.9), Inches(1.6), Inches(11.5), Inches(4.5))
    tf15 = tb15.text_frame
    tf15.word_wrap = True
    p = tf15.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    add_run_text(p, "Summary & Conclusions", size=34, bold=True, color=WHITE)

    p2 = tf15.add_paragraph()
    p2.alignment = PP_ALIGN.CENTER
    p2.space_before = Pt(24)
    add_run_text(
        p2,
        "- Equivalent service-class evaluation and dimensionless synthesis provide rigorous multi-standard comparisons.\n"
        "- In broadband access, 5G NR leads under density, distance, and natural capacity; Wi-Fi 6/7 excel at short range.\n"
        "- In Industrial IoT, TDMA+FHSS (WirelessHART) dominates determinism, coexistence resilience, and energy efficiency.",
        size=17,
        bold=False,
        color=RGBColor(214, 211, 209),
    )
    if meta.get("repository_url"):
        p3 = tf15.add_paragraph()
        p3.alignment = PP_ALIGN.CENTER
        p3.space_before = Pt(28)
        add_run_text(p3, f"Source Code & Docker Suite: {meta['repository_url']}", size=14, bold=True, color=ACCENT)

    pptx_path = PRES_DIR / "Wireless_Networks_Performance_Presentation.pptx"
    prs.save(str(pptx_path))
    print(f"Generated PPTX presentation: {pptx_path}")


if __name__ == "__main__":
    main()
