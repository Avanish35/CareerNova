from html import escape
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from .rag.schemas import Report


def render_report(report: Report) -> bytes:
    stream = BytesIO()
    styles = getSampleStyleSheet()
    styles["Title"].textColor = colors.HexColor("#134E4A")
    styles["Heading2"].textColor = colors.HexColor("#134E4A")
    story = []

    def line(text: str, style: str = "BodyText") -> None:
        story.append(Paragraph(escape(text), styles[style]))

    line("CareerNova exploration report", "Title")
    line(f"Generated {report.created_at:%Y-%m-%d} (UTC) | {report.catalogue_version}")
    line("Compatibility reflects demonstration career targets. Confirm education and admission details with the official provider.")
    for career in report.careers:
        story.append(Spacer(1, 12))
        line(f"{career.rank}. {career.title}", "Heading2")
        line(f"{career.compatibility:.1%} compatibility | {career.coverage:.1%} evidence coverage")
        if career.school_class:
            line(f"Planning for Class {career.school_class}")
        if career.suitability:
            line(career.suitability)
        if career.match_factors:
            line("Compatibility breakdown", "Heading3")
            for factor in career.match_factors:
                dimension = factor.dimension.replace("_", " ").capitalize()
                line(f"{dimension}: {factor.contribution * 100:.1f} percentage points")
        for heading, observations in (("Strengths", career.strengths), ("Practice gaps", career.skill_gaps)):
            if observations:
                line(heading, "Heading3")
                for item in observations:
                    line(f"{item.feature.replace('_', ' ').capitalize()}: {item.student_value:.0%} profile / "
                         f"{item.demonstration_target:.0%} example target")
        if career.roadmap:
            line("Learning roadmap", "Heading3")
            for step in career.roadmap:
                reference = f" [{step.citation_id}]" if step.citation_id else ""
                line(f"{step.stage.replace('_', ' ').capitalize()}: {step.description}{reference}")
        if career.citations:
            line("Sources", "Heading3")
            for citation in career.citations:
                source = citation.evidence
                line(f"[{citation.citation_id}] {source.title} - {source.publisher} (reviewed {source.verified_on})")
                url = escape(str(source.source_url), quote=True)
                story.append(Paragraph(f'<link href="{url}" color="#0F766E">Open source</link>', styles["BodyText"]))
                line(source.text)
        for note in career.uncertainties:
            line(note)

    def footer(canvas, document):
        canvas.setFillColor(colors.HexColor("#475569"))
        canvas.setFont("Helvetica", 9)
        canvas.drawString(46, 30, "CareerNova | Private student report")
        canvas.drawRightString(A4[0] - 46, 30, str(document.page))

    SimpleDocTemplate(stream, pagesize=A4, title="CareerNova exploration report",
                      leftMargin=46, rightMargin=46, topMargin=44, bottomMargin=52).build(
        story, onFirstPage=footer, onLaterPages=footer,
    )
    return stream.getvalue()
