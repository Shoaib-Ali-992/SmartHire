"""Paginated recruiter reports generated from an authorized candidate list."""
from datetime import datetime, timezone
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

INK = colors.HexColor('#18182e')
PURPLE = colors.HexColor('#5135ad')
MUTED = colors.HexColor('#53546b')


def candidate_report(rows):
    output = BytesIO()
    doc = SimpleDocTemplate(
        output, pagesize=A4, title='SmartHire Candidate Report', author='SmartHire',
        leftMargin=36, rightMargin=36, topMargin=43, bottomMargin=42,
    )
    brand = ParagraphStyle('Brand', fontName='Helvetica-Bold', fontSize=11, leading=14, textColor=PURPLE)
    title = ParagraphStyle('Title', fontName='Helvetica-Bold', fontSize=24, leading=29, textColor=INK)
    note = ParagraphStyle('Meta', fontName='Helvetica', fontSize=9, leading=13, textColor=MUTED)
    cell = ParagraphStyle('Cell', fontName='Helvetica', fontSize=9, leading=12, textColor=INK, splitLongWords=True)
    header = ParagraphStyle('Header', parent=cell, fontName='Helvetica-Bold', textColor=colors.white)

    def paragraph(value, style=cell):
        return Paragraph(escape(str(value) if value is not None else '—'), style)

    def page_number(canvas, layout):
        canvas.setFillColor(MUTED)
        canvas.setFont('Helvetica', 8)
        canvas.drawString(layout.leftMargin, 25, 'SMART HIRE  /  RECRUITER REPORT')
        canvas.drawRightString(A4[0] - layout.rightMargin, 25, f'Page {layout.page}')

    generated = datetime.now(timezone.utc).strftime('%d %b %Y · %H:%M UTC')
    story = [
        paragraph('SmartHire', brand), Spacer(1, 6),
        paragraph('Ranked candidate report', title), Spacer(1, 6),
        paragraph(f"Generated {generated} · {len(rows)} application{'s' if len(rows) != 1 else ''}", note),
        Spacer(1, 16),
    ]
    grid = [[paragraph(name, header) for name in ('Candidate / role', 'Match', 'Status', 'Applied', 'Evidence')]]
    for row in rows:
        score = f"{row['score']}%" if row['score'] is not None else row['processing']
        candidate = f"<b>{escape(row['name'])}</b><br/>{escape(row['jobTitle'])}"
        matched = ', '.join(row['skills']) or '—'
        missing = ', '.join(row['missing']) or '—'
        evidence = f"<b>Matched</b> {escape(matched[:500])}<br/><b>Verify</b> {escape(missing[:500])}"
        grid.append([
            Paragraph(candidate, cell), paragraph(score), paragraph(row['status']),
            paragraph(row['applied'][:10]), Paragraph(evidence, cell),
        ])
    table = LongTable(grid, colWidths=(135, 65, 75, 68, doc.width - 343), repeatRows=1)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), PURPLE), ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 8), ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LINEBELOW', (0, 1), (-1, -1), .4, colors.HexColor('#e3e0ef')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), (colors.white, colors.HexColor('#f8f6ff'))),
    ]))
    story.append(table)
    doc.build(story, onFirstPage=page_number, onLaterPages=page_number)
    output.seek(0)
    return output
