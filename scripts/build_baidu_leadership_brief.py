from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "百度实时路况截图开发情况及资源申请.docx"

BLUE = "2E74B5"
DARK_BLUE = "1F4D78"
LIGHT_BLUE = "EAF3F8"
LIGHT_GRAY = "F2F4F7"
MID_GRAY = "667085"
GREEN = "0F766E"
LIGHT_GREEN = "E8F5F2"
ORANGE = "B54708"
LIGHT_ORANGE = "FFF3E8"
WHITE = "FFFFFF"
BLACK = "1D2939"


def set_cell_fill(cell, color: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), color)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for name, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{name}"))
        if node is None:
            node = OxmlElement(f"w:{name}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_table_borders(table, color="D0D5DD", size="5"):
    tbl_pr = table._tbl.tblPr
    borders = tbl_pr.find(qn("w:tblBorders"))
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = borders.find(qn(f"w:{edge}"))
        if tag is None:
            tag = OxmlElement(f"w:{edge}")
            borders.append(tag)
        tag.set(qn("w:val"), "single")
        tag.set(qn("w:sz"), size)
        tag.set(qn("w:space"), "0")
        tag.set(qn("w:color"), color)


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def keep_row_together(row):
    tr_pr = row._tr.get_or_add_trPr()
    cant_split = OxmlElement("w:cantSplit")
    tr_pr.append(cant_split)


def set_repeat_table_widths(table, widths):
    table.autofit = False
    for row in table.rows:
        for cell, width in zip(row.cells, widths):
            cell.width = width
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(int(width.inches * 1440)))
            tc_w.set(qn("w:type"), "dxa")


def set_paragraph_border(paragraph, side: str, color: str, size="8", space="4"):
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = p_pr.find(qn("w:pBdr"))
    if p_bdr is None:
        p_bdr = OxmlElement("w:pBdr")
        p_pr.append(p_bdr)
    border = OxmlElement(f"w:{side}")
    border.set(qn("w:val"), "single")
    border.set(qn("w:sz"), size)
    border.set(qn("w:space"), space)
    border.set(qn("w:color"), color)
    p_bdr.append(border)


def set_keep(paragraph, keep_next=False):
    paragraph.paragraph_format.keep_together = True
    paragraph.paragraph_format.widow_control = True
    if keep_next:
        paragraph.paragraph_format.keep_with_next = True


def add_hyperlink(paragraph, text: str, url: str):
    part = paragraph.part
    relationship = part.relate_to(
        url,
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    )
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), relationship)
    run = OxmlElement("w:r")
    run_pr = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), BLUE)
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    run_pr.extend([color, underline])
    run.append(run_pr)
    text_node = OxmlElement("w:t")
    text_node.text = text
    run.append(text_node)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def style_run(run, size=None, bold=None, color=None, font="微软雅黑"):
    run.font.name = font
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def add_cell_text(cell, text, *, bold=False, color=BLACK, size=9.5, align=None):
    cell.text = ""
    p = cell.paragraphs[0]
    if align is not None:
        p.alignment = align
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.05
    run = p.add_run(text)
    style_run(run, size=size, bold=bold, color=color)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    set_cell_margins(cell)


def add_bullet(doc, text, bold_prefix=None):
    p = doc.add_paragraph(style="List Bullet")
    if bold_prefix and text.startswith(bold_prefix):
        a = p.add_run(bold_prefix)
        style_run(a, bold=True, color=BLACK)
        b = p.add_run(text[len(bold_prefix):])
        style_run(b, color=BLACK)
    else:
        r = p.add_run(text)
        style_run(r, color=BLACK)
    set_keep(p)
    return p


def build_document():
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(0.62)
    section.bottom_margin = Inches(0.58)
    section.left_margin = Inches(0.72)
    section.right_margin = Inches(0.72)
    section.header_distance = Inches(0.28)
    section.footer_distance = Inches(0.28)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "微软雅黑"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    normal.font.size = Pt(10)
    normal.font.color.rgb = RGBColor.from_string(BLACK)
    normal.paragraph_format.space_after = Pt(4)
    normal.paragraph_format.line_spacing = 1.08

    for style_name, size, color, before, after in (
        ("Title", 22, BLACK, 0, 4),
        ("Subtitle", 10.5, MID_GRAY, 0, 10),
        ("Heading 1", 14, BLUE, 9, 4),
        ("Heading 2", 11.5, DARK_BLUE, 6, 3),
    ):
        style = styles[style_name]
        style.font.name = "微软雅黑"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string(color)
        style.font.bold = style_name != "Subtitle"
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True

    bullet = styles["List Bullet"]
    bullet.font.name = "微软雅黑"
    bullet._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    bullet.font.size = Pt(9.8)
    bullet.paragraph_format.left_indent = Inches(0.26)
    bullet.paragraph_format.first_line_indent = Inches(-0.16)
    bullet.paragraph_format.space_after = Pt(3)
    bullet.paragraph_format.line_spacing = 1.05

    header = section.header
    p = header.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = p.add_run("枢纽区实时路况图片采集系统｜内部汇报材料")
    style_run(r, size=8, color=MID_GRAY)
    set_paragraph_border(p, "bottom", "D0D5DD", size="4", space="2")

    footer = section.footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fr = fp.add_run("内部工作材料｜2026年8月5日")
    style_run(fr, size=8, color=MID_GRAY)

    title = doc.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.LEFT
    tr = title.add_run("百度实时路况截图开发情况及资源申请")
    style_run(tr, size=22, bold=True, color=BLACK)
    set_keep(title, keep_next=True)

    subtitle = doc.add_paragraph(style="Subtitle")
    sr = subtitle.add_run("阶段性进展、技术困难与 ChatGPT Pro 使用额度申请")
    style_run(sr, size=10.5, color=MID_GRAY)
    set_keep(subtitle, keep_next=True)

    meta = doc.add_table(rows=2, cols=4)
    meta.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_repeat_table_widths(meta, [Inches(0.82), Inches(2.45), Inches(0.82), Inches(2.5)])
    meta_data = [
        ("当前状态", "核心技术路线已验证", "剩余阶段", "10个枢纽全量校准与稳定性验收"),
        ("汇报日期", "2026年8月5日", "申请事项", "ChatGPT Pro 100美元档，1个月"),
    ]
    for row, data in zip(meta.rows, meta_data):
        keep_row_together(row)
        for idx, (cell, text) in enumerate(zip(row.cells, data)):
            set_cell_fill(cell, LIGHT_GRAY if idx % 2 == 0 else WHITE)
            add_cell_text(cell, text, bold=idx % 2 == 0, color=DARK_BLUE if idx % 2 == 0 else BLACK, size=9)
    set_table_borders(meta, color="D0D5DD", size="4")

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(7)
    p.paragraph_format.space_after = Pt(7)
    p.paragraph_format.left_indent = Inches(0.08)
    p.paragraph_format.right_indent = Inches(0.08)
    p.paragraph_format.line_spacing = 1.08
    p_pr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), LIGHT_GREEN)
    p_pr.append(shd)
    set_paragraph_border(p, "left", GREEN, size="16", space="5")
    lead = p.add_run("结论：")
    style_run(lead, bold=True, size=10.5, color=GREEN)
    lead2 = p.add_run(
        "百度彩色实时路况截图方案已用真实接口跑通，技术上可行。剩余工作集中在10个枢纽逐站校准、长时间定时任务验证和交付收尾。为避免现有AI开发工具额度中断影响进度，建议审批1个月的 ChatGPT Pro 100美元档，含税预算约800元。"
    )
    style_run(lead2, size=10.2, color=BLACK)
    set_keep(p)

    h1 = doc.add_paragraph("一、当前进展", style="Heading 1")
    set_keep(h1, keep_next=True)
    add_bullet(doc, "双平台并存：原高德静态地图 API 采集链路保持不变，百度作为独立采集平台接入。", "双平台并存：")
    add_bullet(doc, "核心功能完成：支持实时浏览、矩形范围选择、1:1/4:3/16:9图幅、逐站确认、15分钟定时采集、监控与ZIP导出。", "核心功能完成：")
    add_bullet(doc, "真实接口验证：已对铁路站与机场场景生成1024×1024彩色路况图，并通过同范围像素差异检查确认交通图层可见。", "真实接口验证：")

    h1 = doc.add_paragraph("二、百度截图的主要困难", style="Heading 1")
    set_keep(h1, keep_next=True)
    table = doc.add_table(rows=1, cols=3)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    widths = [Inches(1.45), Inches(2.25), Inches(3.0)]
    set_repeat_table_widths(table, widths)
    headers = ["困难点", "实际影响", "当前解决方式"]
    for cell, text in zip(table.rows[0].cells, headers):
        set_cell_fill(cell, BLUE)
        add_cell_text(cell, text, bold=True, color=WHITE, size=9.3, align=WD_ALIGN_PARAGRAPH.CENTER)
    set_repeat_table_header(table.rows[0])
    rows = [
        (
            "静态图接口无路况参数",
            "百度官方静态地图 API 不能像高德一样直接返回“底图+彩色路况”。",
            "改用百度官方 JS API 4.0 的 TrafficLayer 渲染，再由受控浏览器截取 PNG。",
        ),
        (
            "图层加载存在时序差异",
            "底图已出现不代表交通瓦片已加载，过早截图会得到“无路况图”。",
            "设置加载等待、超时和重试；同会话生成对照图并做像素差异校验，无差异即判失败重试。",
        ),
        (
            "自动化环境要求高",
            "依赖浏览器、网络、AK白名单、地图瓦片及脚本加载，任一异常都可能影响定时采集。",
            "使用 Playwright 调用本机 Edge，增加启动检查、任务日志、Worker监督与失败留痕。",
        ),
        (
            "双平台坐标与范围需复核",
            "百度与高德的投影、缩放和可视范围不能简单照搬，10站均需人工确认。",
            "按平台分别保存校准快照和默认范围，任务发布前继续执行逐站确认门禁。",
        ),
    ]
    for ridx, row_data in enumerate(rows):
        row = table.add_row()
        keep_row_together(row)
        for idx, (cell, text) in enumerate(zip(row.cells, row_data)):
            set_cell_fill(cell, WHITE if ridx % 2 == 0 else "F8FAFC")
            add_cell_text(cell, text, bold=idx == 0, color=DARK_BLUE if idx == 0 else BLACK, size=8.8)
    set_table_borders(table, color="CBD5E1", size="4")

    h1 = doc.add_paragraph("三、剩余工作与额度需求", style="Heading 1")
    set_keep(h1, keep_next=True)
    add_bullet(doc, "完成10个枢纽的百度范围校准、逐站确认及异常路段复测。")
    add_bullet(doc, "开展连续定时采集压力测试，完善网络波动、浏览器异常和图层缺失时的自动恢复。")
    add_bullet(doc, "完成新电脑部署、操作说明、验收记录及领导要求的交付材料。")

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.left_indent = Inches(0.08)
    p.paragraph_format.right_indent = Inches(0.08)
    p_pr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), LIGHT_ORANGE)
    p_pr.append(shd)
    set_paragraph_border(p, "left", ORANGE, size="16", space="5")
    r1 = p.add_run("额度说明：")
    style_run(r1, bold=True, size=10.2, color=ORANGE)
    r2 = p.add_run(
        "本阶段需要持续分析代码、联调真实接口、定位截图异常并进行多轮自动化验证，现有 Codex/ChatGPT 使用额度容易在连续开发中提前耗尽。OpenAI 官方当前提供 ChatGPT Pro 100美元档，其使用额度约为 Plus 的5倍，可显著降低任务被限额中断的风险。"
    )
    style_run(r2, size=9.8, color=BLACK)
    set_keep(p)

    h1 = doc.add_paragraph("四、申请事项", style="Heading 1")
    set_keep(h1, keep_next=True)
    request = doc.add_table(rows=3, cols=2)
    request.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_repeat_table_widths(request, [Inches(1.55), Inches(5.15)])
    request_data = [
        ("申请内容", "开通 ChatGPT Pro 100美元档，暂按1个月申请。"),
        ("预算控制", "订阅费约100美元；考虑汇率及税费，人民币预算按约800元控制，最终以购买页面和发票金额为准。"),
        ("预期产出", "完成百度版10站全量校准、定时采集稳定性验收、部署交付与操作文档。"),
    ]
    for row, data in zip(request.rows, request_data):
        keep_row_together(row)
        set_cell_fill(row.cells[0], LIGHT_BLUE)
        set_cell_fill(row.cells[1], WHITE)
        add_cell_text(row.cells[0], data[0], bold=True, color=DARK_BLUE, size=9.3)
        add_cell_text(row.cells[1], data[1], color=BLACK, size=9.3)
    set_table_borders(request, color="CBD5E1", size="4")

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(7)
    p.paragraph_format.space_after = Pt(2)
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = p.add_run("请审议。")
    style_run(r, size=10.5, bold=True, color=DARK_BLUE)

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(5)
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run("参考依据：")
    style_run(r, size=8, bold=True, color=MID_GRAY)
    r = p.add_run("OpenAI 官方《About ChatGPT Pro tiers》（2026-08-05 查询）：100美元档约为 Plus 的5倍使用额度；")
    style_run(r, size=8, color=MID_GRAY)
    add_hyperlink(p, "官方说明", "https://help.openai.com/en/articles/9793128-about-chatgpt-pro-plans")
    r = p.add_run("。百度技术结论依据百度地图开放平台静态图与 JS API 4.0 实时路况官方文档。")
    style_run(r, size=8, color=MID_GRAY)
    set_keep(p)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    build_document()
