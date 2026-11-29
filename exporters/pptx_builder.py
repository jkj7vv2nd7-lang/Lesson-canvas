"""
「板書用スライド構成」のMarkdown表、またはv2の8点セットMarkdownから
実際のpptxファイルを生成する。
"""

from __future__ import annotations

import io
import re

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

from core.md_parse import extract_code_blocks, extract_tables, split_into_sections

TITLE_COLOR = RGBColor(0x2B, 0x58, 0x76)
TEXT_COLOR = RGBColor(0x22, 0x22, 0x22)
BG_COLOR = RGBColor(0xFF, 0xFF, 0xFF)


def _split_bullets(text: str) -> list[str]:
    if not text:
        return []
    parts = re.split(r"[・]|(?<=[。])\s*", text)
    return [p.strip() for p in parts if p.strip()]


def _set_background_white(slide) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = BG_COLOR


def _add_content_slide(prs: Presentation, blank_layout, heading_text: str, bullets: list[str], notes_text: str = "") -> None:
    slide = prs.slides.add_slide(blank_layout)
    _set_background_white(slide)

    head_box = slide.shapes.add_textbox(Inches(0.7), Inches(0.5), Inches(11.9), Inches(1.1))
    htf = head_box.text_frame
    htf.word_wrap = True
    hp = htf.paragraphs[0]
    hrun = hp.add_run()
    hrun.text = heading_text or "（見出し未設定）"
    hrun.font.size = Pt(32)
    hrun.font.bold = True
    hrun.font.color.rgb = TITLE_COLOR

    body_box = slide.shapes.add_textbox(Inches(0.9), Inches(1.8), Inches(11.5), Inches(5.0))
    btf = body_box.text_frame
    btf.word_wrap = True
    for i, bullet in enumerate(bullets[:8]):
        bp = btf.paragraphs[0] if i == 0 else btf.add_paragraph()
        bp.level = 0
        brun = bp.add_run()
        brun.text = bullet if bullet.startswith(("・", "-", "1.", "2.", "3.", "4.", "5.")) else f"・{bullet}"
        brun.font.size = Pt(20)
        brun.font.color.rgb = TEXT_COLOR
        bp.space_after = Pt(12)

    if notes_text:
        slide.notes_slide.notes_text_frame.text = notes_text


def build_slide_outline_pptx(
    *,
    deck_title: str,
    content_text: str,
    footer_note: str = "",
) -> io.BytesIO:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    # ---- 表紙 ----
    cover = prs.slides.add_slide(blank_layout)
    _set_background_white(cover)
    title_box = cover.shapes.add_textbox(Inches(1), Inches(2.8), Inches(11.3), Inches(1.8))
    tf = title_box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    run = p.add_run()
    run.text = deck_title
    run.font.size = Pt(40)
    run.font.bold = True
    run.font.color.rgb = TITLE_COLOR

    # ---- 1) スライド構成表（見出し|本文|話者ノート）があれば優先 ----
    sections = split_into_sections(content_text)
    slide_rows: list[list[str]] = []
    for sec in sections:
        for tbl in extract_tables(sec.body_lines):
            if tbl and any("見出し" in h or "タイトル" in h for h in tbl[0]):
                slide_rows = tbl
                break
        if slide_rows:
            break

    if len(slide_rows) >= 2:
        header = [h.strip() for h in slide_rows[0]]

        def col_index(*keywords: str) -> int | None:
            for i, h in enumerate(header):
                if any(k in h for k in keywords):
                    return i
            return None

        idx_heading = col_index("見出し", "タイトル")
        idx_body = col_index("本文", "要点")
        idx_notes = col_index("話者", "ノート", "発問")

        for row in slide_rows[1:]:
            heading_text = row[idx_heading] if idx_heading is not None and idx_heading < len(row) else ""
            body_text = row[idx_body] if idx_body is not None and idx_body < len(row) else ""
            notes_text = row[idx_notes] if idx_notes is not None and idx_notes < len(row) else ""
            bullets = _split_bullets(body_text) or ([body_text] if body_text else [])
            _add_content_slide(prs, blank_layout, heading_text, bullets, notes_text)
    else:
        # ---- 2) v2 8点セット向けフォールバック: 各セクションを授業投影スライド化 ----
        for sec in sections:
            if any(k in sec.heading for k in ("評価規準", "単元の位置づけ")):
                continue
            code_blocks = extract_code_blocks(sec.body_lines)
            tables = extract_tables(sec.body_lines)
            if code_blocks:
                lines = [ln.strip() for ln in code_blocks[0].split("\n") if ln.strip()]
                _add_content_slide(prs, blank_layout, sec.heading, lines)
            elif tables and len(tables[0]) >= 2:
                header = tables[0][0]
                bullets = ["｜".join(r[:3]) for r in tables[0][1:]]
                notes = " / ".join(header)
                _add_content_slide(prs, blank_layout, sec.heading, bullets, notes)
            else:
                lines = [ln.strip().lstrip("- ") for ln in sec.body_lines if ln.strip()]
                if lines:
                    _add_content_slide(prs, blank_layout, sec.heading, lines)

    # ---- 注記スライド ----
    if footer_note:
        note_slide = prs.slides.add_slide(blank_layout)
        _set_background_white(note_slide)
        note_box = note_slide.shapes.add_textbox(Inches(1), Inches(3.2), Inches(11.3), Inches(1.5))
        ntf = note_box.text_frame
        ntf.word_wrap = True
        np_ = ntf.paragraphs[0]
        nrun = np_.add_run()
        nrun.text = footer_note
        nrun.font.size = Pt(14)
        nrun.font.color.rgb = RGBColor(0x70, 0x70, 0x70)
        nrun.font.italic = True

    buf = io.BytesIO()
    prs.save(buf)
    buf.seek(0)
    return buf
