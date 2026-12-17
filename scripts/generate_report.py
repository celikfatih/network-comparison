#!/usr/bin/env python3
"""
Academic Report Generator (DOCX + LibreOffice PDF).
Produces a plain black-and-white technical report using Times New Roman exclusively,
populated directly from multi-seed NS-3.45 CSV results, 300 DPI charts,
metadata from config/project_meta.json, and localization strings from config/locales/<lang>.json.
"""

import argparse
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
LOCALES_DIR = WORKSPACE / "config" / "locales"
DATA_DIR = WORKSPACE / "results" / "data"
CHARTS_DIR = WORKSPACE / "results" / "charts"
REPORT_DIR = WORKSPACE / "deliverables" / "report"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

FONT_NAME = "Times New Roman"
BLACK = RGBColor(0, 0, 0)


def load_project_meta() -> dict:
    """Load user metadata from config/project_meta.json when present, falling back to template defaults."""
    meta = json.loads(META_TEMPLATE_PATH.read_text(encoding="utf-8"))
    if META_CUSTOM_PATH.exists():
        custom = json.loads(META_CUSTOM_PATH.read_text(encoding="utf-8"))
        field_aliases = {
            "organization": ("organization", "university"),
            "department": ("department", "institute_department"),
            "project_code": ("project_code", "course_code"),
            "course_or_group": ("course_or_group", "course_name"),
            "advisor": ("advisor", "instructor"),
            "advisor_email": ("advisor_email", "instructor_email"),
            "project_title": ("project_title",),
            "short_title": ("short_title",),
            "repository_url": ("repository_url",),
            "date": ("date", "submission_date"),
            "language": ("language",),
        }
        for target_key, candidates in field_aliases.items():
            for cand in candidates:
                if custom.get(cand):
                    meta[target_key] = custom[cand]
                    break
        if custom.get("authors"):
            meta["authors"] = custom["authors"]
        elif custom.get("students"):
            meta["authors"] = [
                {
                    "id": s.get("id") or s.get("student_no", ""),
                    "full_name": s.get("full_name", ""),
                    "email": s.get("email", ""),
                }
                for s in custom["students"]
            ]
    return meta


def resolve_language(meta: dict, cli_lang: str | None = None) -> str:
    if cli_lang:
        return cli_lang.lower()
    if os.environ.get("DOC_LANG"):
        return os.environ["DOC_LANG"].lower()
    return str(meta.get("language", "en")).lower()


def load_locale(lang: str) -> dict:
    locale_path = LOCALES_DIR / f"{lang}.json"
    if not locale_path.exists():
        locale_path = LOCALES_DIR / "en.json"
    return json.loads(locale_path.read_text(encoding="utf-8"))


def locale_upper(text: str, lang: str) -> str:
    """Locale-aware uppercase conversion preserving dotted and dotless I in Turkish."""
    if lang == "tr":
        return text.replace("i", "\u0130").replace("\u0131", "I").upper()
    return text.upper()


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


def add_figure(doc: Document, filename: str, caption: str, missing_tmpl: str, width_in: float = 6.1):
    img_path = CHARTS_DIR / filename
    if not img_path.exists():
        add_body_p(doc, missing_tmpl.format(filename=filename))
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
    parser = argparse.ArgumentParser(description="Generate NS-3.45 academic report (DOCX + PDF).")
    parser.add_argument("--lang", choices=["en", "tr"], default=None, help="Output language override.")
    args = parser.parse_args()

    meta = load_project_meta()
    lang = resolve_language(meta, args.lang)
    loc = load_locale(lang)
    rp = loc["report"]
    tech_display = loc["tech_display"]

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
        f"{locale_upper(meta['organization'], lang)}\n"
        f"{locale_upper(meta['department'], lang)}"
    )
    force_run_font(r_org, size_pt=14.0, bold=True)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_before = Pt(42)
    p_sub.paragraph_format.line_spacing = 1.3
    r_sub = p_sub.add_run(
        f"{meta['project_code']} - {meta['course_or_group']}\n"
        f"{rp['cover_subtitle']}"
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
        rp["author_headers"],
        author_rows,
        align_right_from=99,
    )

    p_meta = doc.add_paragraph()
    p_meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_meta.paragraph_format.space_before = Pt(54)
    p_meta.paragraph_format.line_spacing = 1.35
    repo_line = f"\n{rp['repo_label']}: {meta['repository_url']}" if meta.get("repository_url") else ""
    r_meta = p_meta.add_run(
        f"{rp['advisor_label']}: {meta['advisor']} ({meta['advisor_email']})\n"
        f"{rp['env_label']}: {rp['env_value']}{repo_line}\n"
        f"{rp['date_label']}: {meta['date']}"
    )
    force_run_font(r_meta, size_pt=12.0, bold=False)

    doc.add_page_break()

    # --- ABSTRACT ---
    add_section_heading(doc, rp["abstract_heading"], level=1)
    add_body_p(doc, rp["abstract_p1"])
    add_body_p(doc, rp["abstract_p2"])

    # --- 1. INTRODUCTION ---
    add_section_heading(doc, rp["s1_heading"], level=1)
    add_body_p(doc, rp["s1_p1"])
    add_body_p(doc, rp["s1_p2"])

    # --- 2. METHODOLOGY AND SIMULATION ARCHITECTURE ---
    add_section_heading(doc, rp["s2_heading"], level=1)
    add_section_heading(doc, rp["s2_1_heading"], level=2)
    add_body_p(doc, rp["s2_1_intro"])
    add_body_p(doc, rp["s2_1_b1"])
    add_body_p(doc, rp["s2_1_b2"])
    add_body_p(doc, rp["s2_1_b3"])

    add_section_heading(doc, rp["s2_2_heading"], level=2)
    add_body_p(doc, rp["s2_2_p1"])
    add_bw_table(
        doc,
        rp["t1_caption"],
        rp["t1_headers"],
        rp["t1_rows"],
        align_right_from=99,
    )
    add_body_p(doc, rp["s2_2_p2"])

    # --- 3. BROADBAND ACCESS NETWORKS RESULTS ---
    add_section_heading(doc, rp["s3_heading"], level=1)

    add_section_heading(doc, rp["s3_1_heading"], level=2)
    a1_16 = bb[(bb["experiment"] == "A1_density_20mhz") & (bb["nNodes"] == 16)]
    a1_24_nr = get_row(bb, experiment="A1_density_20mhz", tech="nr5g", nNodes=24)
    a1_24_w6 = get_row(bb, experiment="A1_density_20mhz", tech="wifi6", nNodes=24)
    a1_24_w5 = get_row(bb, experiment="A1_density_20mhz", tech="wifi5", nNodes=24)
    a1_24_lte = get_row(bb, experiment="A1_density_20mhz", tech="lte", nNodes=24)

    add_body_p(
        doc,
        rp["s3_1_p1"].format(
            nr_thr=a1_24_nr["throughputMbps"],
            nr_eff=a1_24_nr["spectralEfficiencyBpsHz"],
            nr_j=a1_24_nr["jainsFairnessIndex"],
            w6_thr=a1_24_w6["throughputMbps"],
            w6_j=a1_24_w6["jainsFairnessIndex"],
            w5_thr=a1_24_w5["throughputMbps"],
            w5_j=a1_24_w5["jainsFairnessIndex"],
            lte_thr=a1_24_lte["throughputMbps"],
            lte_del=a1_24_lte["meanDelayMs"],
        ),
    )

    if not a1_16.empty:
        rows_a1 = []
        for t in ("wifi5", "wifi6", "wifi7", "lte", "nr5g"):
            r = get_row(a1_16, tech=t)
            if r is None:
                continue
            rows_a1.append([
                tech_display[t],
                f"{r['throughputMbps']:.2f}",
                f"{r['meanDelayMs']:.2f}",
                f"{r['meanJitterMs']:.3f}",
                f"{r['pdrPct']:.2f}",
                f"{r['jainsFairnessIndex']:.3f}",
                f"{r['spectralEfficiencyBpsHz']:.2f}",
            ])
        add_bw_table(
            doc,
            rp["t2_caption"],
            rp["t2_headers"],
            rows_a1,
            align_right_from=1,
        )
        add_body_p(doc, rp["s3_1_p2"])

    add_figure(doc, "fig1_broadband_density_throughput.png", rp["fig1_cap"], rp["missing_chart"])
    add_figure(doc, "fig2_broadband_delay_jitter.png", rp["fig2_cap"], rp["missing_chart"])

    add_section_heading(doc, rp["s3_2_heading"], level=2)
    a2_100_nr = get_row(bb, experiment="A2_distance_20mhz", tech="nr5g", distance=100.0)
    a2_100_lte = get_row(bb, experiment="A2_distance_20mhz", tech="lte", distance=100.0)
    a2_60_w6 = get_row(bb, experiment="A2_distance_20mhz", tech="wifi6", distance=60.0)
    a2_60_lte = get_row(bb, experiment="A2_distance_20mhz", tech="lte", distance=60.0)
    a2_10_lte = get_row(bb, experiment="A2_distance_20mhz", tech="lte", distance=10.0)

    add_body_p(
        doc,
        rp["s3_2_p1"].format(
            w6_60_thr=a2_60_w6["throughputMbps"],
            lte_10_thr=a2_10_lte["throughputMbps"],
            lte_10_pdr=a2_10_lte["pdrPct"],
            lte_60_thr=a2_60_lte["throughputMbps"],
            lte_100_thr=a2_100_lte["throughputMbps"],
            lte_100_pdr=a2_100_lte["pdrPct"],
            nr_100_thr=a2_100_nr["throughputMbps"],
            nr_100_pdr=a2_100_nr["pdrPct"],
        ),
    )

    add_figure(doc, "fig3_broadband_distance_pathloss.png", rp["fig3_cap"], rp["missing_chart"])

    add_section_heading(doc, rp["s3_3_heading"], level=2)
    a3_max_load = float(bb[bb["experiment"] == "A3_load_natural_bw"]["offeredLoadMbps"].max())
    a3_hi_nr = get_row(bb, experiment="A3_load_natural_bw", tech="nr5g", offeredLoadMbps=a3_max_load)
    a3_hi_w7 = get_row(bb, experiment="A3_load_natural_bw", tech="wifi7", offeredLoadMbps=a3_max_load)
    a3_hi_w6 = get_row(bb, experiment="A3_load_natural_bw", tech="wifi6", offeredLoadMbps=a3_max_load)
    a3_hi_w5 = get_row(bb, experiment="A3_load_natural_bw", tech="wifi5", offeredLoadMbps=a3_max_load)
    a3_hi_lte = get_row(bb, experiment="A3_load_natural_bw", tech="lte", offeredLoadMbps=a3_max_load)

    add_body_p(
        doc,
        rp["s3_3_p1"].format(
            max_load=int(a3_max_load),
            lte_thr=a3_hi_lte["throughputMbps"],
            w5_thr=a3_hi_w5["throughputMbps"],
            w7_thr=a3_hi_w7["throughputMbps"],
            w6_thr=a3_hi_w6["throughputMbps"],
            nr_thr=a3_hi_nr["throughputMbps"],
            lte_j=a3_hi_lte["jainsFairnessIndex"],
        ),
    )

    add_figure(doc, "fig4_broadband_load_saturation_fairness.png", rp["fig4_cap"], rp["missing_chart"])

    # --- 4. INDUSTRIAL IOT AND SENSOR NETWORKS RESULTS ---
    add_section_heading(doc, rp["s4_heading"], level=1)

    b1_30_zb = get_row(iiot, experiment="B1_density", tech="zigbee", nNodes=30)
    b1_30_6l = get_row(iiot, experiment="B1_density", tech="sixlowpan", nNodes=30)
    b1_30_wh = get_row(iiot, experiment="B1_density", tech="wirelesshart", nNodes=30)
    b2_6_zb = get_row(iiot, experiment="B2_packet_rate", tech="zigbee", pktRate=6.0)
    b2_6_6l = get_row(iiot, experiment="B2_packet_rate", tech="sixlowpan", pktRate=6.0)
    b2_6_wh = get_row(iiot, experiment="B2_packet_rate", tech="wirelesshart", pktRate=6.0)
    b2_10_zb = get_row(iiot, experiment="B2_packet_rate", tech="zigbee", pktRate=10.0)
    b2_10_6l = get_row(iiot, experiment="B2_packet_rate", tech="sixlowpan", pktRate=10.0)
    b2_10_wh = get_row(iiot, experiment="B2_packet_rate", tech="wirelesshart", pktRate=10.0)

    add_section_heading(doc, rp["s4_1_heading"], level=2)
    add_body_p(
        doc,
        rp["s4_1_p1"].format(
            b1_zb_pdr=b1_30_zb["pdrPct"],
            b1_6l_pdr=b1_30_6l["pdrPct"],
            b1_wh_pdr=b1_30_wh["pdrPct"],
            b2_6_zb_pdr=b2_6_zb["pdrPct"],
            b2_6_zb_jit=b2_6_zb["meanJitterMs"],
            b2_6_6l_pdr=b2_6_6l["pdrPct"],
            b2_6_6l_jit=b2_6_6l["meanJitterMs"],
            b2_6_wh_pdr=b2_6_wh["pdrPct"],
            b2_6_wh_jit=b2_6_wh["meanJitterMs"],
        ),
    )
    add_body_p(
        doc,
        rp["s4_1_p2"].format(
            b2_10_6l_pdr=b2_10_6l["pdrPct"],
            b2_10_6l_p99=b2_10_6l["p99DelayMs"],
            b2_10_6l_jit=b2_10_6l["meanJitterMs"],
            b2_10_zb_pdr=b2_10_zb["pdrPct"],
            b2_10_zb_p99=b2_10_zb["p99DelayMs"],
            b2_10_wh_pdr=b2_10_wh["pdrPct"],
            b2_10_wh_jit=b2_10_wh["meanJitterMs"],
        ),
    )

    add_figure(doc, "fig5_iiot_density_rate_pdr.png", rp["fig5_cap"], rp["missing_chart"])
    add_figure(doc, "fig6_iiot_p99_delay_jitter.png", rp["fig6_cap"], rp["missing_chart"])

    add_section_heading(doc, rp["s4_2_heading"], level=2)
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
            rp["s4_2_pre"].format(zb_pdr=b3_67_zb["pdrPct"], sl_pdr=b3_67_6l["pdrPct"]),
            False,
            False,
        ),
        ("E", True, False),
        ("b", False, True),
        (" = ", False, False),
        ("E", True, False),
        (rp["s4_2_sub_total"], False, True),
        (" / ", False, False),
        ("N", True, False),
        (rp["s4_2_sub_bits"], False, True),
        (
            rp["s4_2_post"].format(wh_pdr=b3_67_wh["pdrPct"], wh_e=b3_67_wh["energyPerBitUj"]),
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
                tech_display[t],
                f"{r['pdrPct']:.2f}",
                f"{r['meanDelayMs']:.2f}",
                f"{r['p99DelayMs']:.2f}",
                f"{r['meanJitterMs']:.2f}",
                f"{r['goodputKbps']:.2f}",
                f"{r['energyPerBitUj']:.2f}",
            ])
        add_bw_table(
            doc,
            rp["t3_caption"],
            rp["t3_headers"],
            rows_b3,
            align_right_from=1,
        )

    add_figure(doc, "fig7_iiot_24ghz_coexistence_energy.png", rp["fig7_cap"], rp["missing_chart"])

    # --- 5. CROSS-CLASS SYNTHESIS AND MODELING LIMITATIONS ---
    add_section_heading(doc, rp["s5_heading"], level=1)
    add_body_p(doc, rp["s5_p1"])
    add_figure(doc, "fig8_synthesis_spectral_energy_pareto.png", rp["fig8_cap"], rp["missing_chart"])

    add_section_heading(doc, rp["s5_1_heading"], level=2)
    add_body_p(doc, rp["s5_1_p1"])

    # --- 6. CONCLUSION ---
    add_section_heading(doc, rp["s6_heading"], level=1)
    add_body_p(doc, rp["s6_p1"])
    add_body_p(doc, rp["s6_p2"])

    # --- REFERENCES ---
    add_section_heading(doc, rp["refs_heading"], level=1)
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

    for old_doc in REPORT_DIR.glob("*.docx"):
        old_doc.unlink(missing_ok=True)
    for old_pdf in REPORT_DIR.glob("*.pdf"):
        old_pdf.unlink(missing_ok=True)

    stem = rp["filename_stem"]
    docx_path = REPORT_DIR / f"{stem}.docx"
    doc.save(str(docx_path))
    print(f"Generated DOCX report (lang={lang}): {docx_path}")

    subprocess.run(
        ["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(REPORT_DIR), str(docx_path)],
        check=True,
    )
    print(f"Generated PDF report (lang={lang}): {REPORT_DIR / f'{stem}.pdf'}")


if __name__ == "__main__":
    main()
