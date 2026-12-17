#!/usr/bin/env python3
"""
Academic Presentation Generator (15-Slide 16:9 PPTX).
Populates slides from NS-3.45 CSV results, 8 high-resolution (300 DPI) charts,
metadata from config/project_meta.json (falling back to config/project_meta.example.json),
and localization strings from config/locales/<lang>.json.
"""

import argparse
import json
import os
import struct
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

WORKSPACE = Path(os.environ.get("WORKSPACE_DIR", "/workspace"))
META_CUSTOM_PATH = WORKSPACE / "config" / "project_meta.json"
META_TEMPLATE_PATH = WORKSPACE / "config" / "project_meta.example.json"
LOCALES_DIR = WORKSPACE / "config" / "locales"
CHARTS_DIR = WORKSPACE / "results" / "charts"
PRES_DIR = WORKSPACE / "deliverables" / "presentation"
PRES_DIR.mkdir(parents=True, exist_ok=True)

NAVY = RGBColor(28, 25, 23)
PRIMARY = RGBColor(194, 65, 12)
ACCENT = RGBColor(245, 158, 11)
SLATE = RGBColor(87, 83, 78)
WHITE = RGBColor(250, 250, 249)
LIGHT_BG = RGBColor(245, 245, 244)
BORDER_GRAY = RGBColor(214, 211, 209)


def load_project_meta() -> dict:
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


def png_dimensions(img_path: Path) -> tuple[int, int]:
    header = img_path.read_bytes()[:24]
    return struct.unpack(">II", header[16:24])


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
    bar = slide.shapes.add_shape(1, Inches(0), Inches(0), Inches(13.333), Inches(1.0))
    bar.fill.solid()
    bar.fill.fore_color.rgb = NAVY
    bar.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(0.5), Inches(0.12), Inches(12.3), Inches(0.82))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0)
    tf.margin_top = Inches(0)
    p = tf.paragraphs[0]
    add_run_text(p, title, size=21, bold=True, color=WHITE)
    if subtitle:
        p2 = tf.add_paragraph()
        p2.space_before = Pt(2)
        add_run_text(p2, subtitle, size=11.5, bold=False, color=BORDER_GRAY)


def add_bullets(slide, left, top, width, height, items: list[str], font_size: int = 16):
    tb = slide.shapes.add_textbox(left, top, width, height)
    tf = tb.text_frame
    tf.word_wrap = True
    for i, text in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(12)
        add_run_text(p, f"- {text}", size=font_size, bold=False, color=NAVY)


def add_image_slide(prs, title: str, subtitle: str, img_name: str, note: str):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, WHITE)
    add_header(slide, title, subtitle)

    # Fit chart proportionally inside the safe bounding box above the takeaway callout
    box_left = 0.45
    box_top = 1.12
    box_max_w = 12.43
    box_max_h = 5.12

    img_path = CHARTS_DIR / img_name
    if img_path.exists():
        w_px, h_px = png_dimensions(img_path)
        scale = min(box_max_w / w_px, box_max_h / h_px)
        draw_w = w_px * scale
        draw_h = h_px * scale
        left = box_left + (box_max_w - draw_w) / 2.0
        top = box_top + (box_max_h - draw_h) / 2.0
        slide.shapes.add_picture(
            str(img_path),
            Inches(left),
            Inches(top),
            width=Inches(draw_w),
            height=Inches(draw_h),
        )

    # Bottom takeaway callout strip with clear separation from the chart area
    strip = slide.shapes.add_shape(1, Inches(0.45), Inches(6.38), Inches(12.43), Inches(0.86))
    strip.fill.solid()
    strip.fill.fore_color.rgb = LIGHT_BG
    strip.line.color.rgb = BORDER_GRAY
    strip.line.width = Pt(0.75)

    accent = slide.shapes.add_shape(1, Inches(0.45), Inches(6.38), Inches(0.09), Inches(0.86))
    accent.fill.solid()
    accent.fill.fore_color.rgb = PRIMARY
    accent.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(0.68), Inches(6.42), Inches(12.05), Inches(0.78))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    add_run_text(p, note, size=12.5, bold=True, color=PRIMARY)


def main():
    parser = argparse.ArgumentParser(description="Generate NS-3.45 academic PPTX presentation.")
    parser.add_argument("--lang", choices=["en", "tr"], default=None, help="Output language override.")
    args = parser.parse_args()

    meta = load_project_meta()
    lang = resolve_language(meta, args.lang)
    loc = load_locale(lang)
    pr = loc["presentation"]

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # Slide 1: Cover
    s1 = prs.slides.add_slide(blank)
    set_slide_bg(s1, NAVY)
    tb = s1.shapes.add_textbox(Inches(0.8), Inches(0.95), Inches(11.7), Inches(5.8))
    tf = tb.text_frame
    tf.word_wrap = True
    p0 = tf.paragraphs[0]
    add_run_text(p0, f"{meta['organization']} | {meta['project_code']} {meta['course_or_group']}", size=16, bold=True, color=ACCENT)

    p1 = tf.add_paragraph()
    p1.space_before = Pt(22)
    add_run_text(p1, meta["project_title"], size=25, bold=True, color=WHITE)

    authors_txt = "  |  ".join(
        f"{a['full_name']} ({a['id']} - {a['email']})"
        for a in meta.get("authors", [])
    )
    p2 = tf.add_paragraph()
    p2.space_before = Pt(34)
    repo_line = f"\n{pr['repo_label']}: {meta['repository_url']}" if meta.get("repository_url") else ""
    add_run_text(
        p2,
        f"{pr['author_label']}: {authors_txt}\n"
        f"{pr['advisor_label']}: {meta['advisor']}\n"
        f"{pr['platform_label']}: {pr['platform_value']}  |  {pr['date_label']}: {meta['date']}{repo_line}",
        size=15,
        bold=False,
        color=BORDER_GRAY,
    )

    # Slide 2: Outline and Objectives
    s2 = prs.slides.add_slide(blank)
    set_slide_bg(s2, LIGHT_BG)
    add_header(s2, pr["s2_title"], pr["s2_sub"])
    add_bullets(s2, Inches(0.8), Inches(1.38), Inches(11.7), Inches(5.5), pr["s2_bullets"], font_size=17)

    # Slide 3: Methodology
    s3 = prs.slides.add_slide(blank)
    set_slide_bg(s3, WHITE)
    add_header(s3, pr["s3_title"], pr["s3_sub"])
    add_bullets(s3, Inches(0.75), Inches(1.35), Inches(11.8), Inches(5.6), pr["s3_bullets"], font_size=16.5)

    # Slide 4: Technology Matrix
    s4 = prs.slides.add_slide(blank)
    set_slide_bg(s4, WHITE)
    add_header(s4, pr["s4_title"], pr["s4_sub"])
    rows = pr["s4_rows"]
    tbl = s4.shapes.add_table(len(rows) + 1, 5, Inches(0.55), Inches(1.38), Inches(12.23), Inches(5.0)).table
    for c, h in enumerate(pr["s4_headers"]):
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
    add_header(s5, pr["s5_title"], pr["s5_sub"])
    add_bullets(s5, Inches(0.75), Inches(1.38), Inches(11.8), Inches(5.4), pr["s5_bullets"], font_size=17)

    # Slides 6-13: 8 Chart Slides
    for cs in pr["chart_slides"]:
        add_image_slide(prs, cs["title"], cs["subtitle"], cs["img"], cs["note"])

    # Slide 14: Live Dashboard & NetAnim Demo
    s14 = prs.slides.add_slide(blank)
    set_slide_bg(s14, LIGHT_BG)
    add_header(s14, pr["s14_title"], pr["s14_sub"])
    add_bullets(s14, Inches(0.75), Inches(1.38), Inches(11.8), Inches(5.3), pr["s14_bullets"], font_size=16.5)

    # Slide 15: Conclusion
    s15 = prs.slides.add_slide(blank)
    set_slide_bg(s15, NAVY)
    tb15 = s15.shapes.add_textbox(Inches(0.9), Inches(1.45), Inches(11.5), Inches(4.8))
    tf15 = tb15.text_frame
    tf15.word_wrap = True
    p = tf15.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    add_run_text(p, pr["s15_title"], size=34, bold=True, color=WHITE)

    p2 = tf15.add_paragraph()
    p2.alignment = PP_ALIGN.CENTER
    p2.space_before = Pt(24)
    add_run_text(p2, pr["s15_body"], size=17, bold=False, color=BORDER_GRAY)

    if meta.get("repository_url"):
        p3 = tf15.add_paragraph()
        p3.alignment = PP_ALIGN.CENTER
        p3.space_before = Pt(28)
        add_run_text(p3, f"{pr['s15_repo_prefix']}: {meta['repository_url']}", size=14, bold=True, color=ACCENT)

    for old_pptx in PRES_DIR.glob("*.pptx"):
        old_pptx.unlink(missing_ok=True)
    pptx_path = PRES_DIR / f"{pr['filename_stem']}.pptx"
    prs.save(str(pptx_path))
    print(f"Generated PPTX presentation (lang={lang}): {pptx_path}")


if __name__ == "__main__":
    main()
