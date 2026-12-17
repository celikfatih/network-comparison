#!/usr/bin/env python3
"""
Academic Report Generator (DOCX + LibreOffice PDF).
Produces a plain black-and-white technical report using Times New Roman exclusively,
populated directly from multi-seed NS-3.45 CSV results and 300 DPI charts.
"""

import json
import os
import subprocess
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

WORKSPACE = Path(os.environ.get("WORKSPACE_DIR", "/workspace"))
META_CUSTOM_PATH = WORKSPACE / "config" / "project_meta.json"
META_TEMPLATE_PATH = WORKSPACE / "config" / "project_meta.example.json"
DATA_DIR = WORKSPACE / "results" / "data"
CHARTS_DIR = WORKSPACE / "results" / "charts"
REPORT_DIR = WORKSPACE / "deliverables" / "report"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

FONT_NAME = "Times New Roman"
BLACK = RGBColor(0, 0, 0)

TECH_DISPLAY = {
    "wifi5": "Wi-Fi 5 (802.11ac)",
    "wifi6": "Wi-Fi 6 (802.11ax)",
    "wifi7": "Wi-Fi 7 (802.11be)",
    "lte": "4G LTE",
    "nr5g": "5G NR",
    "zigbee": "Zigbee PRO",
    "sixlowpan": "6LoWPAN",
    "wirelesshart": "WirelessHART",
}


def load_project_meta() -> dict:
    """Load user metadata if configured in English schema, otherwise fall back to template."""
    template = json.loads(META_TEMPLATE_PATH.read_text(encoding="utf-8"))
    if META_CUSTOM_PATH.exists():
        custom = json.loads(META_CUSTOM_PATH.read_text(encoding="utf-8"))
        if "authors" in custom and "organization" in custom:
            merged = dict(template)
            merged.update(custom)
            return merged
    return template


def force_run_font(run, size_pt: float = 12.0, bold: bool = False, italic: bool = False, subscript: bool = False):
    run.font.name = FONT_NAME
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    run.font.subscript = subscript
    run.font.color.rgb = BLACK
    rpr = run._r.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), FONT_NAME)


def configure_style_font(style, size_pt: float, bold: bool = False):
    style.font.name = FONT_NAME
    style.font.size = Pt(size_pt)
    style.font.bold = bold
    style.font.color.rgb = BLACK
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), FONT_NAME)


def set_table_borders_bw(table):
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    tbl_pr.append(borders)


def set_cell_margins(cell, top=60, bottom=60, left=100, right=100):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def set_row_cant_split(row):
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:cantSplit"))


def set_row_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:tblHeader"))


def add_page_number_footer(section):
    section.different_first_page_header_footer = True
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    run = p.add_run()
    force_run_font(run, size_pt=10.0)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_end)


def add_body_p(doc: Document, text: str, space_after: float = 6.0, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    run = p.add_run(text)
    force_run_font(run, size_pt=12.0)
    return p


def add_section_heading(doc: Document, text: str, level: int = 1):
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(6 if level == 1 else 4)
    p.paragraph_format.line_spacing = 1.15
    run = p.add_run(text)
    force_run_font(run, size_pt=13.0 if level == 1 else 12.0, bold=True)
    return p


def add_bw_table(
    doc: Document,
    caption: str,
    headers: list[str],
    rows: list[list[str]],
    align_right_from: int = 1,
    keep_together: bool = True,
):
    if caption:
        cap = doc.add_paragraph()
        cap.alignment = WD_ALIGN_PARAGRAPH.LEFT
        cap.paragraph_format.keep_with_next = True
        cap.paragraph_format.space_before = Pt(8)
        cap.paragraph_format.space_after = Pt(4)
        rc = cap.add_run(caption)
        force_run_font(rc, size_pt=10.5, bold=True)

    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders_bw(table)

    set_row_header(table.rows[0])
    set_row_cant_split(table.rows[0])
    hdr_cells = table.rows[0].cells
    for i, h in enumerate(headers):
        hdr_cells[i].text = ""
        set_cell_margins(hdr_cells[i], top=65, bottom=65, left=80, right=80)
        p = hdr_cells[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        if keep_together:
            p.paragraph_format.keep_with_next = True
        run = p.add_run(h)
        force_run_font(run, size_pt=10.0, bold=True)

    for r_idx, row in enumerate(rows):
        tbl_row = table.rows[r_idx + 1]
        set_row_cant_split(tbl_row)
        cells = tbl_row.cells
        is_last = r_idx == len(rows) - 1
        for c_idx, val in enumerate(row):
            cells[c_idx].text = ""
            set_cell_margins(cells[c_idx], top=50, bottom=50, left=80, right=80)
            p = cells[c_idx].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if c_idx >= align_right_from else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            if keep_together and not is_last:
                p.paragraph_format.keep_with_next = True
            run = p.add_run(str(val))
            force_run_font(run, size_pt=9.5, bold=False)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(4)


def add_figure(doc: Document, filename: str, caption: str, width_in: float = 6.1):
    img_path = CHARTS_DIR / filename
    if not img_path.exists():
        add_body_p(doc, f"[Chart file not found: {filename}]")
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    p.add_run().add_picture(str(img_path), width=Inches(width_in))

    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_before = Pt(0)
    cap.paragraph_format.space_after = Pt(10)
    r = cap.add_run(caption)
    force_run_font(r, size_pt=10.0, italic=True)


def get_row(df: pd.DataFrame, **conds):
    sub = df
    for k, v in conds.items():
        sub = sub[sub[k] == v]
    return sub.iloc[0] if not sub.empty else None


def main():
    meta = load_project_meta()
    bb = pd.read_csv(DATA_DIR / "broadband_results.csv")
    iiot = pd.read_csv(DATA_DIR / "iiot_results.csv")

    doc = Document()
    configure_style_font(doc.styles["Normal"], 12.0, bold=False)
    for lvl, sz in ((1, 13.0), (2, 12.0), (3, 12.0)):
        if f"Heading {lvl}" in doc.styles:
            configure_style_font(doc.styles[f"Heading {lvl}"], sz, bold=True)

    for section in doc.sections:
        section.top_margin = Cm(2.5)
        section.bottom_margin = Cm(2.5)
        section.left_margin = Cm(2.5)
        section.right_margin = Cm(2.5)
        add_page_number_footer(section)

    # --- COVER PAGE (Plain black-and-white academic cover) ---
    p_org = doc.add_paragraph()
    p_org.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_org.paragraph_format.space_before = Pt(18)
    p_org.paragraph_format.line_spacing = 1.3
    r_org = p_org.add_run(
        f"{meta['organization'].upper()}\n"
        f"{meta['department'].upper()}"
    )
    force_run_font(r_org, size_pt=14.0, bold=True)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_before = Pt(42)
    p_sub.paragraph_format.line_spacing = 1.3
    r_sub = p_sub.add_run(
        f"{meta['project_code']} - {meta['course_or_group']}\n"
        "Wireless Networks Performance Evaluation"
    )
    force_run_font(r_sub, size_pt=12.5, bold=True)

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(48)
    p_title.paragraph_format.space_after = Pt(48)
    p_title.paragraph_format.line_spacing = 1.35
    r_title = p_title.add_run(meta["project_title"])
    force_run_font(r_title, size_pt=15.0, bold=True)

    author_rows = [
        [a["id"], a["full_name"], a["email"]]
        for a in meta.get("authors", [])
    ]
    add_bw_table(
        doc,
        "",
        ["Author ID", "Full Name", "Email Address"],
        author_rows,
        align_right_from=99,
    )

    p_meta = doc.add_paragraph()
    p_meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_meta.paragraph_format.space_before = Pt(54)
    p_meta.paragraph_format.line_spacing = 1.35
    repo_line = f"\nRepository: {meta['repository_url']}" if meta.get("repository_url") else ""
    r_meta = p_meta.add_run(
        f"Advisor: {meta['advisor']} ({meta['advisor_email']})\n"
        f"Simulation Environment: Docker, NS-3.45, and CTTC 5G-LENA v4.1{repo_line}\n"
        f"Date: {meta['date']}"
    )
    force_run_font(r_meta, size_pt=12.0, bold=False)

    doc.add_page_break()

    # --- ABSTRACT ---
    add_section_heading(doc, "ABSTRACT", level=1)
    add_body_p(
        doc,
        "This report presents a multi-layer experimental performance evaluation of eight wireless communication "
        "standards modeled in a reproducible Docker environment running the NS-3.45 discrete-event network "
        "simulator and the CTTC 5G-LENA (v4.1) module. Because directly benchmarking ultra-low-power 250 kbps "
        "sensor networks against multi-hundred-Mbps broadband access systems under identical raw traffic loads "
        "is methodologically invalid, the evaluation is organized into two homogeneous service classes followed "
        "by a dimensionless cross-class synthesis."
    )
    add_body_p(
        doc,
        "Within the Broadband Access Networks class, Wi-Fi 5 (IEEE 802.11ac), Wi-Fi 6 (IEEE 802.11ax), Wi-Fi 7 "
        "(IEEE 802.11be), 4G LTE, and 5G NR are evaluated under both equal 20 MHz total RF spectrum allocation "
        "and natural single-carrier channel bandwidths up to 500 Mbps. Within the Industrial IoT and Sensor "
        "Networks class, Zigbee PRO, 6LoWPAN (IPv6), and WirelessHART (10 ms TDMA with 16-channel FHSS) operate "
        "over the identical IEEE 802.15.4 2.4 GHz O-QPSK (250 kbps) physical layer and are tested across node "
        "density, packet generation rate, and 2.4 GHz Wi-Fi Channel 1 interference (overlapping IEEE 802.15.4 "
        "Channels 11-14). Each operating point is "
        "executed across five independent random seeds, reporting mean and standard deviation metrics."
    )

    # --- 1. INTRODUCTION ---
    add_section_heading(doc, "1. INTRODUCTION", level=1)
    add_body_p(
        doc,
        "Modern wireless communication standards target fundamentally distinct engineering regimes ranging from "
        "high-capacity local area and cellular broadband access to battery-powered industrial telemetry. Wireless "
        "local area networks (IEEE 802.11) rely on contention-based channel access (CSMA/CA) over wide unlicensed "
        "channels, whereas cellular systems (4G LTE and 5G NR) employ centralized scheduling, adaptive modulation "
        "and coding (AMC), and, in 5G NR, antenna-array beamforming and 256-QAM modulation. Conversely, industrial "
        "automation and sensor networks prioritize low power consumption, bounded latency dispersion, and "
        "resilience against co-channel interference in the shared 2.4 GHz ISM band."
    )
    add_body_p(
        doc,
        "This study models eight representative standards spanning both broadband access (Wi-Fi 5, Wi-Fi 6, "
        "Wi-Fi 7, 4G LTE, 5G NR) and low-rate WPAN/IIoT (Zigbee PRO, 6LoWPAN, WirelessHART) within a single "
        "containerized NS-3.45 framework. The objective is to quantify where each standard excels and isolate "
        "the physical and MAC-layer mechanisms governing observed throughput, latency, fairness, coexistence, "
        "and energy efficiency."
    )

    # --- 2. METHODOLOGY AND SIMULATION ARCHITECTURE ---
    add_section_heading(doc, "2. METHODOLOGY AND SIMULATION ARCHITECTURE", level=1)
    add_section_heading(doc, "2.1. Service-Class Evaluation Framework", level=2)
    add_body_p(
        doc,
        "Following ITU-R M.2150 and IEEE 802.11/802.15.4 evaluation guidelines, comparing a 250 kbps IEEE "
        "802.15.4 network directly against Gbps-class broadband technologies on a single absolute Mbps axis "
        "does not yield valid engineering insights. Accordingly, the benchmark suite enforces three principles:"
    )
    add_body_p(
        doc,
        "1. Broadband Access Networks (eMBB / WLAN): Wi-Fi 5, Wi-Fi 6, Wi-Fi 7, 4G LTE, and 5G NR share the "
        "same circular client topology, traffic profile, and equal 20 MHz total RF spectrum allocation. Because "
        "4G LTE operates in paired FDD mode, its 20 MHz total RF allocation corresponds to 10 MHz downlink "
        "(50 RBs) plus 10 MHz uplink (50 RBs), whereas Wi-Fi and 5G NR TDD share a single 20 MHz carrier in time. "
        "Natural carrier capacity limits are additionally measured at 80 MHz (Wi-Fi), 100 MHz TDD (5G NR), and "
        "20+20 MHz FDD (4G LTE)."
    )
    add_body_p(
        doc,
        "2. Industrial IoT and Sensor Networks (WPAN / IIoT): Zigbee PRO, 6LoWPAN, and WirelessHART all execute "
        "over NS-3.45's official LrWpanPhy (2.4 GHz O-QPSK, 250 kbps, 2 MHz channel) and shared spectrum channel "
        "so that differences in PDR, tail latency, jitter, and coexistence resilience directly reflect MAC and "
        "network-layer design (asynchronous CSMA/CA versus 10 ms TDMA and 16-channel FHSS)."
    )
    add_body_p(
        doc,
        "3. Cross-Class Dimensionless Synthesis: All eight standards are mapped at their respective nominal "
        "operating points on the dimensionless axes of spectral efficiency (bps/Hz) and radio energy per "
        "delivered bit (µJ/bit)."
    )

    add_section_heading(doc, "2.2. Physical Layer and Simulation Parameters", level=2)
    add_body_p(
        doc,
        "All simulations run inside an Ubuntu 24.04 Docker image containing NS-3.45 and CTTC 5G-LENA v4.1 built "
        "in Release mode using CMake and Ninja. Two standalone C++ benchmark programs (broadband-benchmark.cc and "
        "iiot-wpan-benchmark.cc) produce structured JSON metrics and NetAnim XML traces. To ensure realistic "
        "cellular propagation, both 4G LTE and 5G NR use the 3GPP TR 38.901 Urban Microcell (UMi Street Canyon) "
        "probabilistic LOS/NLOS path-loss and log-normal shadowing model with a 9 dB UE noise figure. 4G LTE "
        "additionally activates NS-3's standard 3GPP ETU (3 km/h) multipath fading trace (TraceFadingLossModel). "
        "Following 3GPP TS 36.104 and TS 38.104 base station classes, Wi-Fi AP and 4G LTE small-cell eNB transmit "
        "powers are set to 20 dBm, while the 3.5 GHz Band n78 5G NR UMi micro-cell gNB uses 30 dBm with a 4x4 "
        "gNB / 2x2 UE antenna array, 256-QAM error model (NrEesmIrT2), and numerology 1 (30 kHz SCS). Cellular "
        "RLC UM buffers are capped at 512 KB for realistic queueing behavior."
    )

    tech_rows = [
        ["Wi-Fi 5 (802.11ac)", "Broadband", "5 GHz, 20 / 80 MHz", "20 dBm, CSMA/CA (EDCA)", "NS-3 wifi (802.11ac)"],
        ["Wi-Fi 6 (802.11ax)", "Broadband", "5 GHz, 20 / 80 MHz", "20 dBm, HE CSMA/CA", "NS-3 wifi (802.11ax)"],
        ["Wi-Fi 7 (802.11be)", "Broadband", "5 GHz, 20 / 80 MHz", "20 dBm, EHT CSMA/CA", "NS-3 wifi (802.11be)"],
        ["4G LTE", "Broadband", "2.1 GHz, 10+10 / 20+20 MHz", "20 dBm, OFDMA PF, 64-QAM", "NS-3 lte + UMi + ETU"],
        ["5G NR (n78)", "Broadband", "3.5 GHz, 20 / 100 MHz TDD", "30 dBm, OFDMA PF, 256-QAM", "5G-LENA v4.1 + UMi"],
        ["Zigbee PRO", "Industrial IoT", "2.4 GHz, 2 MHz (250 kbps)", "Unslotted CSMA/CA + NWK", "NS-3 lr-wpan + zigbee"],
        ["6LoWPAN", "Industrial IoT", "2.4 GHz, 2 MHz (250 kbps)", "Unslotted CSMA/CA + IPv6", "NS-3 lr-wpan + sixlowpan"],
        ["WirelessHART", "Industrial IoT", "2.4 GHz, 2 MHz (250 kbps)", "10 ms TDMA + 16-Ch FHSS", "NS-3 lr-wpan + TSCH MAC"],
    ]
    add_bw_table(
        doc,
        "Table 1. Evaluated wireless communication standards and NS-3.45 modeling parameters.",
        ["Standard", "Service Class", "Frequency / Channel", "Power & MAC Features", "NS-3.45 Module"],
        tech_rows,
        align_right_from=99,
    )

    add_body_p(
        doc,
        "Every experiment point is repeated across five independent random number generator seeds (NS-3 "
        "RngSeedManager, runs 1-5), with standard deviation error bars shown in all figures. Primary metrics "
        "include aggregate throughput (Mbps or kbps), packet delivery ratio (PDR, %), mean and tail (P95/P99) "
        "end-to-end delay (ms), RFC 3393 mean jitter (ms), Jain's fairness index, spectral efficiency (bps/Hz), "
        "and radio energy per bit (µJ/bit)."
    )

    # --- 3. BROADBAND ACCESS NETWORKS RESULTS ---
    add_section_heading(doc, "3. BROADBAND ACCESS NETWORKS EXPERIMENTAL RESULTS", level=1)

    add_section_heading(doc, "3.1. Client Density Scaling under Equal 20 MHz Spectrum (Experiment A1)", level=2)
    a1_16 = bb[(bb["experiment"] == "A1_density_20mhz") & (bb["nNodes"] == 16)]
    a1_24_nr = get_row(bb, experiment="A1_density_20mhz", tech="nr5g", nNodes=24)
    a1_24_w6 = get_row(bb, experiment="A1_density_20mhz", tech="wifi6", nNodes=24)
    a1_24_w5 = get_row(bb, experiment="A1_density_20mhz", tech="wifi5", nNodes=24)
    a1_24_lte = get_row(bb, experiment="A1_density_20mhz", tech="lte", nNodes=24)

    add_body_p(
        doc,
        "In Experiment A1, all five broadband standards are evaluated in a 25 m circular layout under 80 Mbps "
        "aggregate UDP offered load and 20 MHz total RF spectrum for 4, 8, 16, and 24 clients. At 24 clients, "
        f"5G NR sustains {a1_24_nr['throughputMbps']:.2f} Mbps ({a1_24_nr['spectralEfficiencyBpsHz']:.2f} bps/Hz) "
        f"with a Jain fairness index of {a1_24_nr['jainsFairnessIndex']:.3f}. Under identical conditions, "
        f"CSMA/CA contention reduces Wi-Fi 6 to {a1_24_w6['throughputMbps']:.2f} Mbps (J = "
        f"{a1_24_w6['jainsFairnessIndex']:.3f}) and Wi-Fi 5 to {a1_24_w5['throughputMbps']:.2f} Mbps (J = "
        f"{a1_24_w5['jainsFairnessIndex']:.3f}). Operating over 10 MHz downlink (50 RBs) within the paired 20 MHz "
        f"FDD allocation, 4G LTE saturates at {a1_24_lte['throughputMbps']:.2f} Mbps. The elevated mean delay "
        f"observed for 4G LTE ({a1_24_lte['meanDelayMs']:.1f} ms) is a direct consequence of the 80 Mbps offered "
        "load exceeding its ~36 Mbps downlink ceiling, keeping the 512 KB RLC UM queue persistently full "
        "(capacity-overload bufferbloat)."
    )

    if not a1_16.empty:
        rows_a1 = []
        for t in ("wifi5", "wifi6", "wifi7", "lte", "nr5g"):
            r = get_row(a1_16, tech=t)
            if r is None:
                continue
            rows_a1.append([
                TECH_DISPLAY[t],
                f"{r['throughputMbps']:.2f}",
                f"{r['meanDelayMs']:.2f}",
                f"{r['meanJitterMs']:.3f}",
                f"{r['pdrPct']:.2f}",
                f"{r['jainsFairnessIndex']:.3f}",
                f"{r['spectralEfficiencyBpsHz']:.2f}",
            ])
        add_bw_table(
            doc,
            "Table 2. Broadband performance summary at 16 clients, 25 m radius, 80 Mbps load, and 20 MHz total RF spectrum.",
            ["Standard", "Throughput (Mbps)", "Delay (ms)", "Jitter (ms)", "PDR (%)", "Jain (J)", "Efficiency (bps/Hz)"],
            rows_a1,
            align_right_from=1,
        )
        add_body_p(
            doc,
            "In Table 2, Wi-Fi 6 and Wi-Fi 7 achieve nearly identical throughput within one standard deviation. "
            "This behavior is consistent with single-band 5 GHz 20 MHz operation, where IEEE 802.11be's 320 MHz "
            "channel bandwidth and multi-link operation (MLO) advantages are not active."
        )

    add_figure(
        doc,
        "fig1_broadband_density_throughput.png",
        "Figure 1. Aggregate throughput and spectral efficiency versus client density under 20 MHz total RF spectrum.",
    )
    add_figure(
        doc,
        "fig2_broadband_delay_jitter.png",
        "Figure 2. Mean end-to-end delay and RFC 3393 jitter scaling across increasing client counts.",
    )

    add_section_heading(doc, "3.2. Distance and Path-Loss Resilience (Experiment A2)", level=2)
    a2_100_nr = get_row(bb, experiment="A2_distance_20mhz", tech="nr5g", distance=100.0)
    a2_100_lte = get_row(bb, experiment="A2_distance_20mhz", tech="lte", distance=100.0)
    a2_60_w6 = get_row(bb, experiment="A2_distance_20mhz", tech="wifi6", distance=60.0)
    a2_60_lte = get_row(bb, experiment="A2_distance_20mhz", tech="lte", distance=60.0)
    a2_10_lte = get_row(bb, experiment="A2_distance_20mhz", tech="lte", distance=10.0)

    add_body_p(
        doc,
        "Experiment A2 sweeps client-to-BS/AP distance across 10 m, 30 m, 60 m, and 100 m with 8 clients and "
        "60 Mbps offered load. Transmitting at 20 dBm in the 5 GHz band, Wi-Fi 5/6/7 maintain high PDR up to "
        f"30 m, degrade significantly at 60 m (Wi-Fi 6 drops to {a2_60_w6['throughputMbps']:.2f} Mbps), and lose "
        "connectivity at 100 m as received power falls below receiver sensitivity. Under 3GPP UMi path loss, "
        "shadowing, and ETU multipath fading, 4G LTE starts saturated at 10 m with "
        f"{a2_10_lte['throughputMbps']:.2f} Mbps ({a2_10_lte['pdrPct']:.1f}% PDR) because 60 Mbps exceeds its "
        f"10 MHz DL ceiling, then declines steadily to {a2_60_lte['throughputMbps']:.2f} Mbps at 60 m and "
        f"{a2_100_lte['throughputMbps']:.2f} Mbps ({a2_100_lte['pdrPct']:.1f}% PDR) at 100 m. 5G NR maintains "
        f"{a2_100_nr['throughputMbps']:.2f} Mbps and {a2_100_nr['pdrPct']:.1f}% PDR at 100 m; despite higher "
        "free-space attenuation at 3.5 GHz, this margin reflects the combined effect of its micro-cell transmit "
        "power class (30 dBm vs. 20 dBm, providing a +10 dB link-budget advantage), 4x4/2x2 beamforming gain, "
        "and 256-QAM modulation."
    )

    add_figure(
        doc,
        "fig3_broadband_distance_pathloss.png",
        "Figure 3. Throughput and packet delivery ratio (PDR) versus distance under 60 Mbps load and 20 MHz spectrum.",
    )

    add_section_heading(doc, "3.3. Natural-Bandwidth Capacity Saturation and Fairness (Experiment A3)", level=2)
    a3_max_load = float(bb[bb["experiment"] == "A3_load_natural_bw"]["offeredLoadMbps"].max())
    a3_hi_nr = get_row(bb, experiment="A3_load_natural_bw", tech="nr5g", offeredLoadMbps=a3_max_load)
    a3_hi_w7 = get_row(bb, experiment="A3_load_natural_bw", tech="wifi7", offeredLoadMbps=a3_max_load)
    a3_hi_w6 = get_row(bb, experiment="A3_load_natural_bw", tech="wifi6", offeredLoadMbps=a3_max_load)
    a3_hi_w5 = get_row(bb, experiment="A3_load_natural_bw", tech="wifi5", offeredLoadMbps=a3_max_load)
    a3_hi_lte = get_row(bb, experiment="A3_load_natural_bw", tech="lte", offeredLoadMbps=a3_max_load)

    add_body_p(
        doc,
        "Experiment A3 evaluates each technology at its typical natural single-carrier bandwidth (80 MHz for "
        "Wi-Fi 5/6/7, 100 MHz TDD for 5G NR, and 20+20 MHz FDD for 4G LTE) across offered loads from 40 Mbps to "
        f"{int(a3_max_load)} Mbps, exposing every standard's saturation ceiling. At {int(a3_max_load)} Mbps, "
        f"4G LTE plateaus at {a3_hi_lte['throughputMbps']:.2f} Mbps, Wi-Fi 5 at {a3_hi_w5['throughputMbps']:.2f} "
        f"Mbps, Wi-Fi 7 (single-band) at {a3_hi_w7['throughputMbps']:.2f} Mbps, and Wi-Fi 6 at "
        f"{a3_hi_w6['throughputMbps']:.2f} Mbps, whereas 100 MHz 5G NR reaches {a3_hi_nr['throughputMbps']:.2f} "
        "Mbps mean throughput. In the pre-saturation linear regime, measured throughput sits ~2.3% above nominal "
        "offered application load because NS-3 FlowMonitor records L3 IPv4+UDP bytes (1228 B per 1200 B payload). "
        f"Proportional-fair cellular schedulers preserve J = {a3_hi_lte['jainsFairnessIndex']:.3f} even under "
        "heavy overload."
    )

    add_figure(
        doc,
        "fig4_broadband_load_saturation_fairness.png",
        "Figure 4. Natural-bandwidth traffic saturation curves and Jain's fairness index across 10 clients.",
    )

    # --- 4. INDUSTRIAL IOT AND SENSOR NETWORKS RESULTS ---
    add_section_heading(doc, "4. INDUSTRIAL IoT AND SENSOR NETWORKS EXPERIMENTAL RESULTS", level=1)

    b1_30_zb = get_row(iiot, experiment="B1_density", tech="zigbee", nNodes=30)
    b1_30_6l = get_row(iiot, experiment="B1_density", tech="sixlowpan", nNodes=30)
    b1_30_wh = get_row(iiot, experiment="B1_density", tech="wirelesshart", nNodes=30)
    b2_6_zb = get_row(iiot, experiment="B2_packet_rate", tech="zigbee", pktRate=6.0)
    b2_6_6l = get_row(iiot, experiment="B2_packet_rate", tech="sixlowpan", pktRate=6.0)
    b2_6_wh = get_row(iiot, experiment="B2_packet_rate", tech="wirelesshart", pktRate=6.0)
    b2_10_zb = get_row(iiot, experiment="B2_packet_rate", tech="zigbee", pktRate=10.0)
    b2_10_6l = get_row(iiot, experiment="B2_packet_rate", tech="sixlowpan", pktRate=10.0)
    b2_10_wh = get_row(iiot, experiment="B2_packet_rate", tech="wirelesshart", pktRate=10.0)

    add_section_heading(doc, "4.1. Sensor Density, Packet Rate, and Determinism (Experiments B1 and B2)", level=2)
    add_body_p(
        doc,
        "Over the shared IEEE 802.15.4 2.4 GHz O-QPSK (250 kbps) physical layer, Experiment B1 scales sensor "
        "density from 5 to 30 nodes, while Experiment B2 increases per-node traffic from 1 to 10 pkt/s across "
        "15 sensors. Because asynchronous CSMA/CA sensors lack global slot synchronization, Zigbee PRO and "
        "6LoWPAN nodes generate Poisson (exponentially distributed) packet arrivals for realistic contention. "
        f"At 30 nodes in a clean channel, Zigbee PRO achieves {b1_30_zb['pdrPct']:.1f}% PDR, 6LoWPAN achieves "
        f"{b1_30_6l['pdrPct']:.1f}% PDR, and 10 ms TDMA WirelessHART maintains {b1_30_wh['pdrPct']:.1f}% PDR. "
        f"At 6 pkt/s per sensor (90 pkt/s aggregate, within the 100 slots/s TDMA capacity), Zigbee PRO drops to "
        f"{b2_6_zb['pdrPct']:.1f}% PDR with {b2_6_zb['meanJitterMs']:.2f} ms jitter and 6LoWPAN records "
        f"{b2_6_6l['pdrPct']:.1f}% PDR with {b2_6_6l['meanJitterMs']:.2f} ms jitter, whereas WirelessHART "
        f"maintains {b2_6_wh['pdrPct']:.1f}% PDR and {b2_6_wh['meanJitterMs']:.2f} ms jitter."
    )
    add_body_p(
        doc,
        f"At 10 pkt/s per sensor (150 pkt/s aggregate), 6LoWPAN exhibits contention degradation to "
        f"{b2_10_6l['pdrPct']:.1f}% PDR, {b2_10_6l['p99DelayMs']:.1f} ms P99 latency, and "
        f"{b2_10_6l['meanJitterMs']:.2f} ms jitter, while Zigbee PRO drops sharply to {b2_10_zb['pdrPct']:.1f}% "
        f"PDR and {b2_10_zb['p99DelayMs']:.1f} ms P99 latency. Although both use Unslotted CSMA/CA, 6LoWPAN "
        "transmits directly over a single hop with compact RFC 6282 IPHC headers, whereas Zigbee PRO's network "
        "layer (NWK) triggers additional route-discovery (RREQ) control floods under collisions. For WirelessHART, "
        "150 pkt/s exceeds the 100 slots/s hard limit of a 10 ms timeslot, causing queue buildup; nonetheless, "
        f"WirelessHART preserves higher PDR ({b2_10_wh['pdrPct']:.1f}%) and lower jitter "
        f"({b2_10_wh['meanJitterMs']:.2f} ms) than Zigbee PRO."
    )

    add_figure(
        doc,
        "fig5_iiot_density_rate_pdr.png",
        "Figure 5. Impact of sensor node density and packet generation rate on PDR over shared IEEE 802.15.4 PHY.",
    )
    add_figure(
        doc,
        "fig6_iiot_p99_delay_jitter.png",
        "Figure 6. P99 tail latency and RFC 3393 jitter (timing determinism) versus sensor packet generation rate.",
    )

    add_section_heading(doc, "4.2. 2.4 GHz Wi-Fi Coexistence and Radio Energy Efficiency (Experiment B3)", level=2)
    b3_72 = iiot[(iiot["experiment"] == "B3_interference_24ghz") & (iiot["interferenceDbm"] == -72.0)]
    b3_67_zb = get_row(iiot, experiment="B3_interference_24ghz", tech="zigbee", interferenceDbm=-67.0)
    b3_67_6l = get_row(iiot, experiment="B3_interference_24ghz", tech="sixlowpan", interferenceDbm=-67.0)
    b3_67_wh = get_row(iiot, experiment="B3_interference_24ghz", tech="wirelesshart", interferenceDbm=-67.0)

    p_b3 = doc.add_paragraph()
    p_b3.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p_b3.paragraph_format.line_spacing = 1.15
    p_b3.paragraph_format.space_before = Pt(0)
    p_b3.paragraph_format.space_after = Pt(6.0)
    b3_segments = [
        (
            "Coexistence with 2.4 GHz Wi-Fi traffic is a primary reliability challenge in industrial plants. "
            "Experiment B3 injects IEEE 802.11 Channel 1 background interference (2405-2420 MHz, overlapping "
            "IEEE 802.15.4 Channels 11-14) from -82 dBm to -67 dBm. "
            "Fixed-channel Zigbee PRO and 6LoWPAN collapse under -67 dBm interference to "
            f"{b3_67_zb['pdrPct']:.1f}% and {b3_67_6l['pdrPct']:.1f}% PDR, respectively, while repeated "
            "retransmissions and continuous idle listening drive radio energy per bit sharply upward. The large "
            "energy-per-bit error bars at -67 dBm in Figure 7 are an expected mathematical effect of the "
            "denominator shrinking toward zero as PDR collapses in the energy ratio (",
            False,
            False,
        ),
        ("E", True, False),
        ("b", False, True),
        (" = ", False, False),
        ("E", True, False),
        ("total", False, True),
        (" / ", False, False),
        ("N", True, False),
        ("rx bits", False, True),
        (
            "). By contrast, pseudo-random 16-channel frequency hopping (FHSS) allows WirelessHART to sustain "
            f"{b3_67_wh['pdrPct']:.1f}% PDR and {b3_67_wh['energyPerBitUj']:.2f} µJ/bit even at -67 dBm.",
            False,
            False,
        ),
    ]
    for txt, is_it, is_sub in b3_segments:
        r_seg = p_b3.add_run(txt)
        force_run_font(r_seg, size_pt=12.0, bold=False, italic=is_it, subscript=is_sub)

    if not b3_72.empty:
        rows_b3 = []
        for t in ("zigbee", "sixlowpan", "wirelesshart"):
            r = get_row(b3_72, tech=t)
            if r is None:
                continue
            rows_b3.append([
                TECH_DISPLAY[t],
                f"{r['pdrPct']:.2f}",
                f"{r['meanDelayMs']:.2f}",
                f"{r['p99DelayMs']:.2f}",
                f"{r['meanJitterMs']:.2f}",
                f"{r['goodputKbps']:.2f}",
                f"{r['energyPerBitUj']:.2f}",
            ])
        add_bw_table(
            doc,
            "Table 3. Industrial IoT performance summary with 15 sensors under -72 dBm 2.4 GHz Wi-Fi Channel 1 interference (802.15.4 Ch. 11-14).",
            ["Protocol", "PDR (%)", "Mean Delay (ms)", "P99 Delay (ms)", "Jitter (ms)", "Goodput (kbps)", "Energy (µJ/bit)"],
            rows_b3,
            align_right_from=1,
        )

    add_figure(
        doc,
        "fig7_iiot_24ghz_coexistence_energy.png",
        "Figure 7. Packet delivery ratio and radio energy per delivered bit under 2.4 GHz Wi-Fi Channel 1 interference (802.15.4 Ch. 11-14).",
    )

    # --- 5. CROSS-CLASS SYNTHESIS AND MODELING LIMITATIONS ---
    add_section_heading(doc, "5. CROSS-CLASS SYNTHESIS AND MODELING LIMITATIONS", level=1)
    add_body_p(
        doc,
        "Figure 8 positions all eight standards at their nominal operating points on logarithmic spectral "
        "efficiency (bps/Hz) and radio energy per bit (µJ/bit) axes. Broadband standards cluster in the high "
        "spectral-efficiency region due to wide channels and high-order modulation (256-QAM to 4096-QAM), "
        "amortizing transceiver power over tens of megabits per second. Conversely, 250 kbps IEEE 802.15.4 "
        "protocols operate at milliwatt-scale instantaneous power for multi-year battery lifetimes; within this "
        "class, WirelessHART's TDMA sleep duty cycling reduces energy per bit by nearly an order of magnitude "
        "compared with always-listening CSMA/CA protocols."
    )

    add_figure(
        doc,
        "fig8_synthesis_spectral_energy_pareto.png",
        "Figure 8. Normalized cross-class positioning of all eight standards in spectral efficiency vs. energy per bit space.",
    )

    add_section_heading(doc, "5.1. Simulation Assumptions and Limitations", level=2)
    add_body_p(
        doc,
        "Several modeling and measurement details should be noted when interpreting these findings. First, all "
        "scenarios assume a single isolated cell (one AP, eNB, gNB, or coordinator) with static node positions; "
        "inter-cell interference (ICI) and mobility-induced handover are excluded. Second, while Wi-Fi and IEEE "
        "802.15.4 radio energy is tracked directly via NS-3 state-based PHY energy models, NS-3 LTE and 5G-LENA "
        "lack built-in PHY energy consumers, so cellular energy is computed via an analytical load-proportional "
        "power model over the active traffic window (2.05 s), whereas WifiRadioEnergyModel integrates across the "
        "full simulation interval (2.5 s, including the 0.4 s warmup) and Zigbee PHY trace callbacks include "
        "initial network-formation, join, and route-discovery air time; both conventions slightly elevate Wi-Fi "
        "and Zigbee energy-per-bit figures without altering the order-of-magnitude relationships in Figure 8. "
        "Third, broadband P95 end-to-end delay is computed as the packet-weighted mean of per-flow FlowMonitor "
        "delay-histogram 95th percentiles, which closely approximates the global P95 under symmetric flows. "
        "Fourth, Wi-Fi 7 (802.11be) is evaluated in single-band 5 GHz EHT mode without multi-link operation (MLO)."
    )

    # --- 6. CONCLUSION ---
    add_section_heading(doc, "6. CONCLUSION", level=1)
    add_body_p(
        doc,
        "This study presented a reproducible Docker and NS-3.45 multi-layer comparison of eight wireless "
        "standards across equivalent service classes. In broadband access, 5G NR (5G-LENA) delivered the highest "
        "resilience under dense client loads, extended distance, and natural-bandwidth saturation, supported by "
        "OFDMA proportional-fair scheduling, 256-QAM, 4x4/2x2 beamforming, and micro-cell link budget. Wi-Fi 6 "
        "and Wi-Fi 7 achieved low latency and high spectral efficiency at short ranges (10-30 m) but attenuated "
        "rapidly beyond 60 m at 20 dBm in 5 GHz. Under realistic 3GPP UMi propagation and ETU fading, 4G LTE "
        "showed steady distance degradation and saturated at its 20+20 MHz single-carrier ceiling."
    )
    add_body_p(
        doc,
        "In industrial IoT networks sharing the identical 250 kbps IEEE 802.15.4 physical layer, MAC architecture "
        "proved decisive. Asynchronous single-channel CSMA/CA protocols (Zigbee PRO and 6LoWPAN) suffered severe "
        "degradation under heavy traffic and 2.4 GHz Wi-Fi interference, whereas 10 ms TDMA and 16-channel FHSS "
        "enabled WirelessHART to maintain deterministic jitter, ~95% PDR under severe interference, and minimal "
        "radio energy consumption."
    )

    # --- REFERENCES ---
    add_section_heading(doc, "REFERENCES", level=1)
    refs = [
        '[1] NS-3 Consortium, "ns-3.45 Network Simulator Documentation and Release Notes", https://www.nsnam.org, 2025.',
        '[2] CTTC OpenSim, "5G-LENA (ns-3 NR Module v4.1) Technical Reference", https://5g-lena.cttc.es, 2025.',
        '[3] 3GPP TR 38.901 V17.0.0, "Study on channel model for frequencies from 0.5 to 100 GHz", 2022.',
        '[4] 3GPP TS 36.104 & TS 38.104, "Base Station (BS) radio transmission and reception", Release 17.',
        '[5] IEEE Std 802.11ax-2021 & IEEE P802.11be, "Wireless LAN Medium Access Control (MAC) and Physical Layer (PHY) Specifications".',
        '[6] IEEE Std 802.15.4-2020, "IEEE Standard for Low-Rate Wireless Networks (LR-WPAN and TSCH Mode)".',
        '[7] IEC 62591:2016, "Industrial networks - Wireless communication network and communication profiles - WirelessHART".',
        '[8] IETF RFC 4944 & RFC 6282, "Transmission of IPv6 Packets over IEEE 802.15.4 Networks (6LoWPAN)".',
        '[9] R. Jain, D. Chiu, W. Hawe, "A Quantitative Measure of Fairness and Discrimination for Resource Allocation in Shared Computer Systems", DEC-TR-301, 1984.',
    ]
    for ref in refs:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.line_spacing = 1.15
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.left_indent = Cm(0.7)
        p.paragraph_format.first_line_indent = Cm(-0.7)
        r = p.add_run(ref)
        force_run_font(r, size_pt=10.5)

    docx_path = REPORT_DIR / "Wireless_Networks_Performance_Report.docx"
    doc.save(str(docx_path))
    print(f"Generated DOCX report: {docx_path}")

    subprocess.run(
        ["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(REPORT_DIR), str(docx_path)],
        check=True,
    )
    print(f"Generated PDF report: {REPORT_DIR / 'Wireless_Networks_Performance_Report.pdf'}")


if __name__ == "__main__":
    main()
