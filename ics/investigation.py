"""Export PDF d'un incident et de ses preuves conservées par le SOC."""

from datetime import datetime, timezone
from html import escape
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NAVY = colors.HexColor("#142A40")
PALE = colors.HexColor("#EDF4F6")
STYLES = getSampleStyleSheet()
CELL = ParagraphStyle("Cell", parent=STYLES["Normal"], fontSize=8.5, leading=11)
HEADER = ParagraphStyle("Header", parent=CELL, fontName="Helvetica-Bold", textColor=colors.white)
LABELS = {"network": "Réseau", "physical": "Procédé"}


def utc(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def paragraph(value, style="BodyText"):
    return Paragraph(escape(str(value)), STYLES[style])


def table(headers, rows, widths):
    content = [[Paragraph(escape(str(value)), HEADER) for value in headers]]
    content.extend([value if isinstance(value, Paragraph) else Paragraph(escape(str(value)), CELL) for value in row]
                   for row in rows)
    result = Table(content, colWidths=widths, repeatRows=1, hAlign="LEFT")
    result.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return result


def describe(event):
    if event["branch"] == "network":
        summary = f'{event["kind"]} {event["function"]} | {event["src"]} vers {event["dst"]}'
        if event.get("exception"):
            summary += f' | exception {event["exception"]}'
        if event.get("uid"):
            summary += f' | UID Zeek {event["uid"]}'
        return summary
    values = []
    for key, label, unit in (("level", "Niveau", "%"), ("pressure", "Pression", "bar"), ("flow", "Débit", "L/s")):
        value = event.get(key)
        values.append(f"{label} {value:g} {unit}" if value is not None else f"{label} indisponible")
    states = (("pompe", "marche" if event["pump"] else "arrêt"),
              ("vanne", "ouverte" if event["valve"] else "fermée"),
              ("alarme", "active" if event.get("alarm") else "inactive"))
    return " | ".join(values + [f"{label} {value}" for label, value in states])


def investigation_pdf(incident):
    output = BytesIO()
    document = SimpleDocTemplate(output, pagesize=A4, title="Rapport d’investigation ICS",
                                 author="ICS SOC", leftMargin=44, rightMargin=44, topMargin=42, bottomMargin=42)
    timeline = incident["timeline"]
    sources = sorted({event["source"] for event in timeline})
    story = [paragraph("Rapport d’investigation ICS", "Title"), paragraph(incident["id"]),
             table(("Champ", "Détail"), (
                 ("Actif", incident["asset"]),
                 ("Gravité et statut", f'{incident["severity"]} / {incident["status"]}'),
                 ("Score hybride", f'{incident["score"]:.3f}'),
                 ("Fenêtres (UTC)", f'{utc(incident["first_seen"])} à {utc(incident["last_seen"])}'),
                 ("Preuves et sources", f'{len(timeline)} observations · {", ".join(sources)}'),
             ), [126, 373]), Spacer(1, 8), paragraph(incident["explanation"]),
             paragraph("Le statut suspect signale un incident à qualifier par un analyste.")]
    if {"fixture", "simulation"}.intersection(sources):
        story.append(paragraph("Ce dossier contient des observations synthétiques issues du rejeu de validation."))
    story.append(paragraph("Détections et facteurs observés", "Heading2"))
    for row in incident["detections"]:
        story.append(paragraph(f'{LABELS[row["branch"]]} · {row["version"]} · score {row["score"]:.3f} '
                               f'· seuil {row["threshold"]:.3f}', "Heading3"))
        story.append(table(("Caractéristique", "Valeur", "Référence", "Distance"), (
            (item["feature"], f'{item["observed"]:.4g}', f'{item["baseline"]:.4g}', f'{item["distance"]:.3f}')
            for item in row["explanations"]
        ), [205, 98, 98, 98]))
    story.extend([paragraph("Chronologie des preuves", "Heading2"), table(
        ("Horodatage UTC", "Branche / source", "Observation et référence"),
        ((utc(event["ts"]), f'{LABELS[event["branch"]]} / {event["source"]}',
          Paragraph(f'{escape(describe(event))}<br/><font name="Courier" size="6.2">Réf. {escape(event["id"])}</font>',
                    CELL)) for event in timeline), [124, 94, 281],
    )])

    def footer(canvas, doc):
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(NAVY)
        canvas.drawString(44, 22, "ICS SOC · Investigation")
        canvas.drawRightString(A4[0] - 44, 22, str(doc.page))

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()
