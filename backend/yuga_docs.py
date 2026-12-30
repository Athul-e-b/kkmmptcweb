"""YUGA registration PDFs and Excel reports generated from database records."""
import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, PageBreak

ORANGE = colors.HexColor("#FF3B14")
PURPLE = colors.HexColor("#26155C")
VIOLET = colors.HexColor("#6548DC")
CREAM = colors.HexColor("#FFF1ED")
MUTED = colors.HexColor("#4B4568")


def _styles():
    base = getSampleStyleSheet()
    return {
        "kicker": ParagraphStyle("kicker", parent=base["Normal"], fontName="Times-Bold", fontSize=9, textColor=ORANGE, alignment=TA_CENTER, tracking=1),
        "college": ParagraphStyle("college", parent=base["Normal"], fontName="Times-Bold", fontSize=11, textColor=PURPLE, alignment=TA_CENTER, leading=14),
        "title": ParagraphStyle("title", parent=base["Normal"], fontName="Times-Bold", fontSize=14, textColor=PURPLE, alignment=TA_CENTER, spaceBefore=6, spaceAfter=4),
        "tag": ParagraphStyle("tag", parent=base["Normal"], fontName="Times-Bold", fontSize=9, textColor=VIOLET, alignment=TA_CENTER, spaceAfter=10),
        "h": ParagraphStyle("h", parent=base["Normal"], fontName="Times-Bold", fontSize=11, textColor=PURPLE, spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("body", parent=base["Normal"], fontName="Times-Roman", fontSize=9, textColor=MUTED, leading=12),
        "cell": ParagraphStyle("cell", parent=base["Normal"], fontName="Times-Roman", fontSize=8, leading=11),
        "cellb": ParagraphStyle("cellb", parent=base["Normal"], fontName="Times-Bold", fontSize=8, leading=11, textColor=PURPLE),
        "foot": ParagraphStyle("foot", parent=base["Normal"], fontName="Times-Roman", fontSize=8, textColor=MUTED, alignment=TA_CENTER),
    }


def _header_table(styles):
    data = [
        [Paragraph("K. KARUNAKARAN MEMORIAL MODEL POLYTECHNIC COLLEGE, KALLETTUMKARA", styles["college"])],
        [Paragraph("YUGA'27", styles["title"])],
        [Paragraph("WHERE SKILL MEETS TECHNOLOGY", styles["tag"])],
    ]
    table = Table(data, colWidths=[180 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CREAM),
        ("BOX", (0, 0), (-1, -1), 1, ORANGE),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, 0), 8),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 8),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ]))
    return table


def _kv_table(rows, styles):
    data = [[Paragraph(str(label), styles["cellb"]), Paragraph(str(value if value not in (None, "") else "—"), styles["cell"])] for label, value in rows]
    table = Table(data, colWidths=[55 * mm, 125 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), CREAM),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E4D9FF")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def _page_number(canvas, doc):
    canvas.saveState()
    canvas.setFont("Times-Roman", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 10 * mm, "YUGA'27 registration record")
    canvas.drawRightString(192 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def fee_label(amount) -> str:
    if amount is None:
        return "To be announced"
    if int(amount) == 0:
        return "FREE"
    return f"Rs. {int(amount)}"


def registration_pdf(payload: dict) -> bytes:
    styles = _styles()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm, bottomMargin=16 * mm)
    story = [
        _header_table(styles),
        Spacer(1, 8),
        Paragraph("YUGA'27 – STUDENT REGISTRATION CONFIRMATION", styles["title"]),
        Paragraph("This confirmation records a submitted registration. It is not a payment receipt.", styles["body"]),
        Paragraph("Student information", styles["h"]),
        _kv_table([
            ("Registration ID", payload.get("public_id")),
            ("Student name", payload.get("student_name")),
            ("Education type", payload.get("education")),
            ("School / college", payload.get("institution_name")),
            ("Standard / branch", payload.get("standard_or_branch")),
            ("Email", payload.get("email")),
            ("Phone number", payload.get("phone")),
            ("Registration date", payload.get("created_at")),
        ], styles),
        Paragraph("Event information", styles["h"]),
    ]
    event_rows = [[
        Paragraph("Event", styles["cellb"]),
        Paragraph("Fee category", styles["cellb"]),
        Paragraph("Registration fee", styles["cellb"]),
    ]]
    for item in payload.get("events") or []:
        event_rows.append([
            Paragraph(item.get("event_title") or "", styles["cell"]),
            Paragraph(item.get("fee_category") or "", styles["cell"]),
            Paragraph(fee_label(item.get("fee_amount")), styles["cell"]),
        ])
    events = Table(event_rows, colWidths=[80 * mm, 50 * mm, 50 * mm])
    events.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), PURPLE),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E4D9FF")),
        ("BACKGROUND", (0, 1), (-1, -1), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    # header paragraphs were purple-styled; force white header text
    event_rows[0] = [
        Paragraph("<font color='white'><b>Event</b></font>", styles["cell"]),
        Paragraph("<font color='white'><b>Fee category</b></font>", styles["cell"]),
        Paragraph("<font color='white'><b>Registration fee</b></font>", styles["cell"]),
    ]
    events = Table(event_rows, colWidths=[80 * mm, 50 * mm, 50 * mm])
    events.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), PURPLE),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E4D9FF")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.extend([
        events,
        Paragraph("Payment information", styles["h"]),
        _kv_table([
            ("Total payable amount", fee_label(payload.get("total_fee"))),
            ("UTR / reference", payload.get("utr") or "Not submitted"),
            ("Payment status", payload.get("payment_status")),
            ("Registration status", payload.get("registration_status")),
        ], styles),
        Paragraph("Important notices", styles["h"]),
        Paragraph("• Registration submission does not automatically prove payment.", styles["body"]),
        Paragraph("• Paid registrations remain pending until a coordinator verifies the credit in the receiving account.", styles["body"]),
        Paragraph("• Free registrations do not require payment.", styles["body"]),
        Paragraph("• Keep this Registration ID for event-day verification.", styles["body"]),
    ])
    if payload.get("rejection_reason"):
        story.append(Paragraph("Rejection reason: " + str(payload.get("rejection_reason")), styles["body"]))
    doc.build(story, onFirstPage=_page_number, onLaterPages=_page_number)
    return buffer.getvalue()


def report_pdf(title: str, headers: list, rows: list, summary_lines: list) -> bytes:
    styles = _styles()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=16 * mm)
    story = [
        _header_table(styles),
        Spacer(1, 8),
        Paragraph(title, styles["title"]),
        Paragraph("Generated on " + datetime.now().strftime("%d %B %Y, %I:%M %p"), styles["tag"]),
    ]
    for line in summary_lines or []:
        story.append(Paragraph(str(line), styles["body"]))
    story.append(Spacer(1, 6))
    usable = 186 * mm
    col_w = usable / max(len(headers), 1)
    table_data = [[Paragraph(f"<font color='white'><b>{h}</b></font>", styles["cell"]) for h in headers]]
    for row in rows:
        table_data.append([Paragraph(str(cell if cell not in (None, "") else "—"), styles["cell"]) for cell in row])
    table = Table(table_data, colWidths=[col_w] * len(headers), repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), PURPLE),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E4D9FF")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, CREAM]),
    ]))
    story.append(table)
    doc.build(story, onFirstPage=_page_number, onLaterPages=_page_number)
    return buffer.getvalue()


def workbook_bytes(sheets: list) -> bytes:
    wb = Workbook()
    first = True
    header_fill = PatternFill("solid", fgColor="26155C")
    header_font = Font(color="FFFFFF", bold=True)
    thin = Border(
        left=Side(style="thin", color="D9D0F5"),
        right=Side(style="thin", color="D9D0F5"),
        top=Side(style="thin", color="D9D0F5"),
        bottom=Side(style="thin", color="D9D0F5"),
    )
    for sheet in sheets:
        ws = wb.active if first else wb.create_sheet()
        first = False
        ws.title = (sheet.get("title") or "Sheet")[:31]
        headers = sheet.get("headers") or []
        ws.append(headers)
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = thin
        for row in sheet.get("rows") or []:
            ws.append(list(row))
        for row in ws.iter_rows(min_row=2, max_row=ws.max_row, max_col=max(len(headers), 1)):
            for cell in row:
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                cell.border = thin
        ws.auto_filter.ref = ws.dimensions
        ws.freeze_panes = "A2"
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        for index, header in enumerate(headers, start=1):
            width = max(14, min(42, len(str(header)) + 6))
            for row in sheet.get("rows") or []:
                if index - 1 < len(row):
                    width = max(width, min(42, len(str(row[index - 1] or "")) + 2))
            ws.column_dimensions[get_column_letter(index)].width = width
        ws.oddHeader.left.text = "YUGA'27"
        ws.oddFooter.right.text = "Page &P of &N"
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
