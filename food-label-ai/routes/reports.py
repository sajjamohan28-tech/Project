import os
from datetime import datetime, timezone
from flask import Blueprint, send_file, abort, current_app, render_template
from flask_login import login_required, current_user
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

from models.entities import FoodProduct

reports_bp = Blueprint("reports", __name__)


def generate_pdf_report(product: FoodProduct, output_path: str) -> str:
    """Generate a clean, structured PDF report for an analyzed food product."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        rightMargin=36,
        leftMargin=36,
        topMargin=36,
        bottomMargin=36,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        textColor=colors.HexColor("#14532d"),
        fontSize=18,
        spaceAfter=8,
    )
    heading_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        textColor=colors.HexColor("#166534"),
        fontSize=13,
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "BodyTextCustom",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13,
        spaceAfter=4,
    )

    story = []
    story.append(
        Paragraph("Food Label AI — Allergen & Inconsistency Analysis Report", title_style)
    )
    analysis_dt = product.analysis_date.strftime("%Y-%m-%d %H:%M:%S UTC")
    generated_dt = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    story.append(
        Paragraph(
            f"<b>Product:</b> {product.product_name or 'Scanned Food Product'}<br/>"
            f"<b>Analysis Date:</b> {analysis_dt}<br/>"
            f"<b>Report Generated:</b> {generated_dt}<br/>"
            f"<b>OCR Engine / Confidence:</b> {product.ocr_engine_used} ({product.ocr_confidence:.0%})",
            body_style,
        )
    )
    story.append(Spacer(1, 8))

    # Summary
    story.append(Paragraph("1. Analysis Summary", heading_style))
    story.append(Paragraph(product.overall_summary or "No summary available.", body_style))

    # Personalized Alerts
    story.append(Paragraph("2. Personalized Allergen Alerts", heading_style))
    if product.personalized_alerts:
        alert_rows = [["Level", "Allergen", "Alert & Explanation"]]
        for al in product.personalized_alerts:
            alert_rows.append(
                [
                    Paragraph(f"<b>{al.alert_level}</b>", body_style),
                    Paragraph(al.allergen_name, body_style),
                    Paragraph(f"{al.alert_message}<br/><i>{al.explanation or ''}</i>", body_style),
                ]
            )
        t_alerts = Table(alert_rows, colWidths=[70, 85, 365])
        t_alerts.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#14532d")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(t_alerts)
    else:
        story.append(Paragraph("No personalized alerts recorded.", body_style))

    # Extracted Ingredients
    story.append(Paragraph("3. Extracted Ingredients", heading_style))
    if product.ingredients:
        ing_rows = [["#", "Ingredient", "Category"]]
        for idx, ing in enumerate(product.ingredients, start=1):
            ing_rows.append([str(idx), ing.ingredient_name, ing.category])
        t_ing = Table(ing_rows, colWidths=[30, 310, 180])
        t_ing.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#166534")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(t_ing)
    else:
        story.append(Paragraph("No structured ingredients extracted.", body_style))

    # Allergen Detection Results
    story.append(Paragraph("4. Allergen Detection Results", heading_style))
    if product.allergen_results:
        al_rows = [["Allergen", "Source", "Matched Term", "Confidence"]]
        for ar in product.allergen_results:
            al_rows.append(
                [
                    ar.allergen_name,
                    ar.detection_source,
                    ar.matched_term or "-",
                    f"{ar.confidence:.0%}",
                ]
            )
        t_al = Table(al_rows, colWidths=[95, 135, 210, 80])
        t_al.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#166534")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(t_al)
    else:
        story.append(Paragraph("No major allergens detected in extracted text.", body_style))

    # Inconsistencies & Evidence References
    story.append(Paragraph("5. Inconsistency Findings & Evidence References", heading_style))
    if product.inconsistencies:
        for idx, inc in enumerate(product.inconsistencies, start=1):
            story.append(
                Paragraph(
                    f"<b>Issue {idx} [{inc.severity} | {inc.verification_status}]:</b> {inc.description}",
                    body_style,
                )
            )
            for ev in inc.evidence_sources:
                url_txt = f" ({ev.source_url})" if ev.source_url else ""
                story.append(
                    Paragraph(
                        f"&nbsp;&nbsp;&bull; <b>{ev.source_name}</b>{url_txt}: {ev.supporting_information}",
                        body_style,
                    )
                )
    else:
        story.append(Paragraph("No label inconsistencies detected.", body_style))

    story.append(Spacer(1, 10))
    story.append(
        Paragraph(
            "<i>Disclaimer: This report is generated by an automated AI/OCR system for educational and "
            "informational purposes. Always inspect the physical food label before making dietary or medical decisions.</i>",
            body_style,
        )
    )

    doc.build(story)
    return output_path


@reports_bp.route("/reports")
@login_required
def reports_index():
    products = (
        FoodProduct.query.filter_by(user_id=current_user.id)
        .order_by(FoodProduct.analysis_date.desc())
        .all()
    )
    return render_template("reports.html", products=products)


@reports_bp.route("/reports/<int:product_id>/download")
@login_required
def download_report(product_id: int):
    product = FoodProduct.query.filter_by(id=product_id, user_id=current_user.id).first()
    if product is None:
        abort(404)

    filename = f"food_label_report_{product.id}.pdf"
    output_path = os.path.join(current_app.config["REPORTS_FOLDER"], filename)
    generate_pdf_report(product, output_path)
    return send_file(output_path, as_attachment=True, download_name=filename)
