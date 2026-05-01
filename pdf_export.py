from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.units import cm
from datetime import datetime
import io

def generate_report_pdf(incidents):
    """
    Generate a PDF report of all incidents for police/authority submission.
    Returns bytes of the PDF file.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            rightMargin=2*cm, leftMargin=2*cm,
                            topMargin=2*cm, bottomMargin=2*cm)

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('Title', parent=styles['Title'],
                                  fontSize=18, textColor=colors.HexColor('#1a1a2e'),
                                  spaceAfter=6)
    subtitle_style = ParagraphStyle('Subtitle', parent=styles['Normal'],
                                     fontSize=10, textColor=colors.grey, spaceAfter=20)
    header_style = ParagraphStyle('Header', parent=styles['Heading2'],
                                   fontSize=13, textColor=colors.HexColor('#e94560'),
                                   spaceAfter=10)

    elements = []

    # Title
    elements.append(Paragraph("Community Safety — Incident Report", title_style))
    elements.append(Paragraph(
        f"Generated on {datetime.utcnow().strftime('%d %B %Y, %H:%M')} UTC | "
        f"Total Incidents: {len(incidents)}",
        subtitle_style
    ))
    elements.append(Spacer(1, 0.5*cm))

    # Summary counts
    open_count = sum(1 for i in incidents if i.status == 'open')
    resolved_count = sum(1 for i in incidents if i.status == 'resolved')
    verified_count = sum(1 for i in incidents if i.status == 'verified')

    summary_data = [
        ['Open', 'Verified', 'Resolved', 'Total'],
        [str(open_count), str(verified_count), str(resolved_count), str(len(incidents))]
    ]
    summary_table = Table(summary_data, colWidths=[4*cm]*4)
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1a1a2e')),
        ('TEXTCOLOR', (0,0), (-1,0), colors.white),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.grey),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.HexColor('#f0f0f0'), colors.white]),
        ('FONTSIZE', (0,0), (-1,-1), 11),
        ('PADDING', (0,0), (-1,-1), 8),
    ]))
    elements.append(summary_table)
    elements.append(Spacer(1, 1*cm))

    # Incidents table
    elements.append(Paragraph("Incident Log", header_style))

    table_data = [['#', 'Date', 'Title', 'Category', 'Location', 'Priority', 'Status']]
    for inc in incidents:
        table_data.append([
            str(inc.id),
            inc.timestamp.strftime('%d/%m/%Y'),
            inc.title[:30] + ('...' if len(inc.title) > 30 else ''),
            inc.category.capitalize(),
            inc.location[:25] + ('...' if len(inc.location) > 25 else ''),
            inc.priority.capitalize(),
            inc.status.capitalize()
        ])

    col_widths = [1*cm, 2.2*cm, 4.5*cm, 2.5*cm, 3.5*cm, 2*cm, 2*cm]
    inc_table = Table(table_data, colWidths=col_widths, repeatRows=1)
    inc_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e94560')),
        ('TEXTCOLOR', (0,0), (-1,0), colors.white),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,-1), 8),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('GRID', (0,0), (-1,-1), 0.3, colors.lightgrey),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f9f9f9')]),
        ('PADDING', (0,0), (-1,-1), 5),
    ]))
    elements.append(inc_table)
    elements.append(Spacer(1, 1*cm))

    # Footer note
    elements.append(Paragraph(
        "This report was generated automatically by the Community Safety Alert System. "
        "For emergencies call Ghana Police: 191 | Fire: 192 | Ambulance: 193",
        styles['Normal']
    ))

    doc.build(elements)
    buffer.seek(0)
    return buffer