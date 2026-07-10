from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "deliverables"
ASSET_DIR = ROOT / "artifacts" / "leadership-brief-assets"
OUTPUT_PATH = OUTPUT_DIR / "枢纽区实时路况图片采集系统_技术路径与开发路线.docx"
TRAFFIC_IMAGE = ROOT / "backend" / "storage" / "real-check" / "武汉站" / "traffic.png"
FLOW_IMAGE = ASSET_DIR / "technical-route.png"

NAVY = "0B2545"
BLUE = "2E74B5"
DARK_BLUE = "1F4D78"
TEAL = "187C78"
LIGHT_BLUE = "E8EEF5"
LIGHT_GRAY = "F2F4F7"
CALLOUT = "F4F6F9"
MUTED = "66788A"
WHITE = "FFFFFF"
GREEN = "1D7A59"
GOLD = "8A6200"
RED = "9B1C1C"


def rgb(hex_value: str) -> RGBColor:
    return RGBColor.from_string(hex_value)


def set_run_font(run, *, size=None, bold=None, color=None, italic=None):
    run.font.name = "Calibri"
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), "Calibri")
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), "Calibri")
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = rgb(color)
    if italic is not None:
        run.italic = italic


def set_cell_shading(cell, fill: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{margin}"))
        if node is None:
            node = OxmlElement(f"w:{margin}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_table_geometry(table, widths_dxa: list[int], indent_dxa=120):
    total = sum(widths_dxa)
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.autofit = False
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(total))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), str(indent_dxa))
    tbl_ind.set(qn("w:type"), "dxa")

    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths_dxa:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(width))
        grid.append(col)

    for row in table.rows:
        for index, cell in enumerate(row.cells):
            width = widths_dxa[index]
            cell.width = Inches(width / 1440)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(width))
            tc_w.set(qn("w:type"), "dxa")
            set_cell_margins(cell)


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def set_paragraph_border_bottom(paragraph, color="2E74B5", size=12, space=6):
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = p_pr.find(qn("w:pBdr"))
    if p_bdr is None:
        p_bdr = OxmlElement("w:pBdr")
        p_pr.append(p_bdr)
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(size))
    bottom.set(qn("w:space"), str(space))
    bottom.set(qn("w:color"), color)
    p_bdr.append(bottom)


def add_page_number(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run("第 ")
    set_run_font(run, size=9, color=MUTED)
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instr)
    run._r.append(end)
    tail = paragraph.add_run(" 页")
    set_run_font(tail, size=9, color=MUTED)


def setup_styles(doc: Document):
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(11)
    normal.font.color.rgb = rgb(NAVY)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.10

    heading_tokens = {
        "Heading 1": (16, BLUE, 16, 8),
        "Heading 2": (13, BLUE, 12, 6),
        "Heading 3": (12, DARK_BLUE, 8, 4),
    }
    for name, (size, color, before, after) in heading_tokens.items():
        style = doc.styles[name]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
        style._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = rgb(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True

    for list_style in ("List Bullet", "List Number"):
        style = doc.styles[list_style]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(11)
        style.paragraph_format.left_indent = Inches(0.5)
        style.paragraph_format.first_line_indent = Inches(-0.25)
        style.paragraph_format.space_after = Pt(8)
        style.paragraph_format.line_spacing = 1.167


def setup_page(doc: Document):
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(1)
    section.right_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)

    header = section.header
    table = header.add_table(1, 2, Inches(6.5))
    set_table_geometry(table, [5600, 3760], indent_dxa=0)
    set_repeat_table_header(table.rows[0])
    table.cell(0, 0).paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT
    table.cell(0, 1).paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    left = table.cell(0, 0).paragraphs[0].add_run("枢纽区实时路况图片采集系统")
    right = table.cell(0, 1).paragraphs[0].add_run("项目技术路径与开发路线 | 内部汇报")
    set_run_font(left, size=8.5, bold=True, color=MUTED)
    set_run_font(right, size=8.5, color=MUTED)
    add_page_number(section.footer.paragraphs[0])


def add_heading(doc, text, level=1):
    return doc.add_paragraph(text, style=f"Heading {level}")


def add_bullet(doc, text):
    p = doc.add_paragraph(style="List Bullet")
    p.add_run(text)
    return p


def add_number(doc, title, detail):
    p = doc.add_paragraph(style="List Number")
    r = p.add_run(title)
    r.bold = True
    p.add_run(detail)
    return p


def add_callout(doc, label, text, fill=CALLOUT, accent=BLUE):
    table = doc.add_table(rows=1, cols=1)
    set_table_geometry(table, [9360])
    set_repeat_table_header(table.rows[0])
    cell = table.cell(0, 0)
    set_cell_shading(cell, fill)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    label_run = p.add_run(f"{label}  ")
    set_run_font(label_run, size=11, bold=True, color=accent)
    body_run = p.add_run(text)
    set_run_font(body_run, size=11, color=NAVY)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return table


def add_table(doc, headers, rows, widths, status_column=None):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    set_table_geometry(table, widths)
    header = table.rows[0]
    set_repeat_table_header(header)
    for index, text in enumerate(headers):
        cell = header.cells[index]
        set_cell_shading(cell, LIGHT_GRAY)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(text)
        set_run_font(run, size=9.5, bold=True, color=NAVY)
    for row_values in rows:
        cells = table.add_row().cells
        for index, value in enumerate(row_values):
            p = cells[index].paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if index == status_column else WD_ALIGN_PARAGRAPH.LEFT
            run = p.add_run(str(value))
            color = NAVY
            if index == status_column:
                color = GREEN if "已" in str(value) else GOLD if "待" in str(value) else BLUE
            set_run_font(run, size=9.3, bold=index == status_column, color=color)
    set_table_geometry(table, widths)
    return table


def create_flow_diagram():
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    canvas = Image.new("RGB", (1800, 520), "white")
    draw = ImageDraw.Draw(canvas)
    font_path = Path("C:/Windows/Fonts/msyh.ttc")
    bold_path = Path("C:/Windows/Fonts/msyhbd.ttc")
    font = ImageFont.truetype(str(font_path), 31)
    small = ImageFont.truetype(str(font_path), 23)
    bold = ImageFont.truetype(str(bold_path if bold_path.exists() else font_path), 34)
    boxes = [
        ("1", "实时展示", "JS API + 路况图层"),
        ("2", "范围确认", "地图框选矩形"),
        ("3", "图片校准", "traffic=0 / 1 对照"),
        ("4", "定时采集", "15分钟 + 重试"),
        ("5", "归档导出", "PNG + CSV + ZIP"),
    ]
    colors = ["#E8F2FC", "#E8F2FC", "#E6F5F2", "#E6F5F2", "#EEF1F5"]
    x_positions = [40, 390, 740, 1090, 1440]
    for index, ((number, title, detail), x, fill) in enumerate(zip(boxes, x_positions, colors)):
        draw.rounded_rectangle((x, 90, x + 300, 410), radius=26, fill=fill, outline="#B7C9D9", width=3)
        draw.ellipse((x + 112, 42, x + 188, 118), fill="#2E74B5")
        num_box = draw.textbbox((0, 0), number, font=bold)
        draw.text((x + 150 - (num_box[2] - num_box[0]) / 2, 54), number, font=bold, fill="white")
        title_box = draw.textbbox((0, 0), title, font=bold)
        draw.text((x + 150 - (title_box[2] - title_box[0]) / 2, 175), title, font=bold, fill="#0B2545")
        detail_box = draw.textbbox((0, 0), detail, font=small)
        draw.text((x + 150 - (detail_box[2] - detail_box[0]) / 2, 275), detail, font=small, fill="#52697D")
        if index < len(boxes) - 1:
            draw.line((x + 305, 250, x + 375, 250), fill="#2E74B5", width=8)
            draw.polygon([(x + 375, 250), (x + 350, 232), (x + 350, 268)], fill="#2E74B5")
    caption = "高德实时路况 -> 研究范围 -> 有效性校准 -> 可靠采集 -> 可追溯归档"
    caption_box = draw.textbbox((0, 0), caption, font=font)
    draw.text((900 - (caption_box[2] - caption_box[0]) / 2, 455), caption, font=font, fill="#2E74B5")
    canvas.save(FLOW_IMAGE)


def set_image_alt(inline_shape, description: str, title: str):
    doc_pr = inline_shape._inline.docPr
    doc_pr.set("descr", description)
    doc_pr.set("title", title)


def add_metadata(doc):
    rows = [
        ("汇报主题", "项目技术路径与后续开发路线"),
        ("当前阶段", "核心 MVP 已完成本机验收，可进入典型日试运行"),
        ("数据用途", "个人及课题组内部研究，不对外公开"),
        ("更新时间", "2026 年 7 月 10 日"),
    ]
    for label, value in rows:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        label_run = p.add_run(f"{label}：")
        set_run_font(label_run, size=10.5, bold=True, color=NAVY)
        value_run = p.add_run(value)
        set_run_font(value_run, size=10.5, color=NAVY)


def build_document():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    create_flow_diagram()
    doc = Document()
    setup_styles(doc)
    setup_page(doc)
    doc.core_properties.title = "枢纽区实时路况图片采集系统 - 项目技术路径与开发路线"
    doc.core_properties.subject = "内部管理层项目简报"
    doc.core_properties.author = "项目组"

    # Page 1 - executive summary
    kicker = doc.add_paragraph()
    kicker.paragraph_format.space_after = Pt(2)
    set_run_font(kicker.add_run("INTERNAL PROJECT BRIEF"), size=9.5, bold=True, color=TEAL)
    title = doc.add_paragraph()
    title.paragraph_format.space_after = Pt(5)
    set_run_font(title.add_run("枢纽区实时路况图片采集系统"), size=23, bold=True, color=NAVY)
    subtitle = doc.add_paragraph()
    subtitle.paragraph_format.space_after = Pt(14)
    set_run_font(subtitle.add_run("项目技术路径与后续开发路线"), size=14, color=DARK_BLUE)
    add_metadata(doc)
    rule = doc.add_paragraph()
    rule.paragraph_format.space_after = Pt(14)
    set_paragraph_border_bottom(rule, color=BLUE, size=14, space=5)

    add_callout(
        doc,
        "一句话结论",
        "核心链路已打通，10 个枢纽真实高德 API 与初始范围校准均已验证；下一步集中完成典型日试采和正式部署。",
        fill="E7F2FF",
        accent=BLUE,
    )
    add_heading(doc, "项目要解决的问题", 1)
    add_bullet(doc, "在 Web 页面实时查看 10 个重点铁路站和机场航站楼周边路况。")
    add_bullet(doc, "用户可保存每个枢纽约 2km x 2km 的研究范围，并在典型日按 15 分钟间隔采集。")
    add_bullet(doc, "自动记录时间、范围、重试、失败和校验值，最终导出图片、CSV、JSON 和 ZIP。")

    add_heading(doc, "核心指标", 1)
    metrics = doc.add_table(rows=2, cols=5)
    metric_widths = [1872] * 5
    set_table_geometry(metrics, metric_widths)
    set_repeat_table_header(metrics.rows[0])
    values = ["10 个", "15 分钟", "1024 x 1024", "96 张/枢纽日", "960 张/完整日"]
    labels = ["首批枢纽", "采集颗粒度", "图片规格", "单枢纽日", "10 枢纽日"]
    for index in range(5):
        set_cell_shading(metrics.cell(0, index), LIGHT_BLUE)
        p1 = metrics.cell(0, index).paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p1.paragraph_format.space_after = Pt(0)
        set_run_font(p1.add_run(values[index]), size=13, bold=True, color=BLUE)
        p2 = metrics.cell(1, index).paragraphs[0]
        p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p2.paragraph_format.space_after = Pt(0)
        set_run_font(p2.add_run(labels[index]), size=8.7, color=MUTED)
    set_table_geometry(metrics, metric_widths)

    # Page 2 - technical route and real proof
    doc.add_page_break()
    add_heading(doc, "技术路径：从实时路况到可追溯归档", 1)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(8)
    p.add_run("系统不采用网页自动截图，而是使用高德官方 JS API 与静态地图 API，降低登录验证和浏览器自动化风险。")
    flow_shape = doc.add_picture(str(FLOW_IMAGE), width=Inches(6.5))
    set_image_alt(
        flow_shape,
        "高德实时路况经范围确认、图片校准、定时采集后形成可追溯归档的五步技术路径",
        "核心技术链路",
    )
    caption = doc.add_paragraph("图 1  核心技术链路")
    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_after = Pt(10)
    set_run_font(caption.runs[0], size=9, color=MUTED)

    if TRAFFIC_IMAGE.exists():
        traffic_shape = doc.add_picture(str(TRAFFIC_IMAGE), width=Inches(3.4))
        set_image_alt(
            traffic_shape,
            "武汉站周边真实高德静态地图，路网以绿色、黄色、橙色和红色展示实时交通状态",
            "武汉站真实 API 路况验证图",
        )
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        caption = doc.add_paragraph("图 2  武汉站真实 API 验证图（绿色、黄色、橙色、红色为实时路况）")
        caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
        caption.paragraph_format.space_after = Pt(6)
        set_run_font(caption.runs[0], size=9, color=MUTED)
    add_callout(
        doc,
        "验证结果",
        "10 个枢纽均成功返回 1024 x 1024 PNG，并通过 traffic=0 / traffic=1 差异检测；彩色实时路况已目视检查。",
        fill="E6F5F2",
        accent=GREEN,
    )

    # Page 3 - current status and roadmap
    doc.add_page_break()
    add_heading(doc, "当前成果与后续开发路线", 1)
    add_table(
        doc,
        ["模块", "当前成果", "状态"],
        [
            ("高德接入", "三项凭证已配置；10 个枢纽真实彩色路况图验证成功", "已验证"),
            ("Web 系统", "实时地图、范围校准、任务监控、图片库与下载", "已实现"),
            ("采集引擎", "15 分钟调度、QPS 限流、重试、缺失标记与恢复", "已实现"),
            ("数据归档", "PNG、CSV、JSON、失败清单、SHA-256 与 ZIP", "已实现"),
            ("初始范围", "10 个默认范围已保存并校准，可按研究需要微调", "已完成"),
            ("正式运行", "短时试采、全天试采与服务器部署", "待完成"),
        ],
        [1800, 5760, 1800],
        status_column=2,
    )

    add_heading(doc, "下一阶段安排", 1)
    add_number(doc, "完成业务复核。", " 在地图上复核 10 个初始范围，按实际研究需要微调并重新校准。")
    add_number(doc, "完成典型日试运行。", " 选择一个完整 24 小时窗口，核对 960 个采集项及导出包。")
    add_number(doc, "正式部署与稳定运行。", " 上线全天在线服务器，完善 Docker、迁移、备份、日志和 Worker 监控。")
    add_number(doc, "进入研究使用。", " 支持更多典型日期预约、完整率统计和面向 Python/R/Excel 的稳定清单。")

    add_heading(doc, "远期候选（不纳入当前承诺）", 2)
    add_bullet(doc, "采集颗粒度由 15 分钟提升至 5 分钟。")
    add_bullet(doc, "在获得相应授权和接口条件后，重新评估矢量路况数据。")
    add_bullet(doc, "增加多用户角色、对象存储和图像拥堵识别。")

    # Page 4 - risks and decision
    doc.add_page_break()
    add_heading(doc, "风险控制、资源需求与建议决策", 1)
    add_table(
        doc,
        ["主要风险", "控制措施"],
        [
            ("API 或网络瞬时失败", "3 分钟窗口内最多重试 3 次；失败明确标记，不用晚到图片补位。"),
            ("图片不含有效路况", "正式任务前强制执行 traffic=0 / 1 对照校准并人工确认。"),
            ("电脑休眠导致漏采", "部署到全天在线后端；采集不依赖浏览器持续开启。"),
            ("Key 泄露", "Key 仅保存在环境变量；日志、前端和导出包均不回显敏感信息。"),
        ],
        [3000, 6360],
    )

    add_heading(doc, "需要的配合与资源", 1)
    add_bullet(doc, "一台典型日采集期间全天在线、网络稳定的服务器或实验室工作站。")
    add_bullet(doc, "业务人员确认 10 个枢纽的最终研究范围和首个典型日。")
    add_bullet(doc, "持续关注高德控制台配额和服务状态，继续限定为内部研究使用。")

    add_heading(doc, "建议决策", 1)
    add_callout(
        doc,
        "建议",
        "同意项目进入典型日试运行与正式部署阶段；近期资源优先投入最终范围复核、全天典型日试采和服务器运维条件，不在本阶段扩展矢量数据或 5 分钟颗粒度。",
        fill="E7F2FF",
        accent=BLUE,
    )

    add_heading(doc, "官方接口依据", 2)
    source = doc.add_paragraph()
    source.paragraph_format.space_before = Pt(4)
    source.paragraph_format.space_after = Pt(4)
    source.add_run("高德静态地图 API：").bold = True
    source.add_run("https://lbs.amap.com/api/webservice/guide/api/staticmaps")
    source2 = doc.add_paragraph()
    source2.paragraph_format.space_after = Pt(4)
    source2.add_run("高德 JS API 实时交通图层：").bold = True
    source2.add_run("https://lbs.amap.com/api/javascript-api-v2/tutorails/display-a-layer")

    doc.save(OUTPUT_PATH)
    print(OUTPUT_PATH)


if __name__ == "__main__":
    build_document()
