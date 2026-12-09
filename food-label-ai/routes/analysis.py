from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify, abort
from flask_login import login_required, current_user
from models.entities import FoodProduct
from ai_engine.pipeline import run_text_analysis_pipeline, persist_product_analysis

analysis_bp = Blueprint("analysis", __name__)


def _get_user_product_or_404(product_id: int) -> FoodProduct:
    product = FoodProduct.query.filter_by(id=product_id, user_id=current_user.id).first()
    if product is None:
        abort(404)
    return product


@analysis_bp.route("/results/<int:product_id>")
@login_required
def view_results(product_id: int):
    product = _get_user_product_or_404(product_id)

    ingredient_allergens = [
        a for a in product.allergen_results if a.detection_source in ("ingredient_list", "semantic_nlp")
    ]
    declared_allergens = [
        a for a in product.allergen_results if a.detection_source == "allergen_declaration"
    ]
    precautionary_allergens = [
        a for a in product.allergen_results if a.detection_source == "precautionary_statement"
    ]

    return render_template(
        "results.html",
        product=product,
        ingredient_allergens=ingredient_allergens,
        declared_allergens=declared_allergens,
        precautionary_allergens=precautionary_allergens,
    )


@analysis_bp.route("/results/<int:product_id>/reanalyze", methods=["POST"])
@login_required
def reanalyze_manual_text(product_id: int):
    """Allow the user to manually correct OCR text and re-run the entire AI/evidence pipeline."""
    product = _get_user_product_or_404(product_id)
    corrected_text = (request.form.get("corrected_text") or "").strip()

    if not corrected_text:
        flash("Corrected label text cannot be empty.", "danger")
        return redirect(url_for("analysis.view_results", product_id=product.id))

    ocr_result = {
        "extracted_text": corrected_text,
        "ocr_confidence": 1.0,
        "engine_used": f"{product.ocr_engine_used} (Manual Edit)",
    }

    analysis_result = run_text_analysis_pipeline(
        raw_text=corrected_text,
        user_allergies=current_user.get_allergy_names(),
        ocr_confidence=1.0,
        is_low_quality_image=False,
    )

    persist_product_analysis(
        user=current_user,
        image_rel_path=product.image_path,
        ocr_result=ocr_result,
        analysis_result=analysis_result,
        product=product,
        manually_corrected=True,
    )

    flash("Label text updated and re-analyzed successfully.", "success")
    return redirect(url_for("analysis.view_results", product_id=product.id))


@analysis_bp.route("/api/products/<int:product_id>")
@login_required
def api_product_details(product_id: int):
    product = _get_user_product_or_404(product_id)
    return jsonify(
        {
            "id": product.id,
            "product_name": product.product_name,
            "ocr_confidence": product.ocr_confidence,
            "manually_corrected": product.manually_corrected,
            "extracted_text": product.extracted_text,
            "ingredients": [
                {"name": i.ingredient_name, "category": i.category}
                for i in product.ingredients
            ],
            "allergens": [
                {
                    "allergen_name": a.allergen_name,
                    "detection_source": a.detection_source,
                    "confidence": a.confidence,
                    "matched_term": a.matched_term,
                }
                for a in product.allergen_results
            ],
            "inconsistencies": [
                {
                    "description": inc.description,
                    "severity": inc.severity,
                    "verification_status": inc.verification_status,
                    "evidence_sources": [
                        {
                            "source_name": ev.source_name,
                            "source_url": ev.source_url,
                            "supporting_information": ev.supporting_information,
                        }
                        for ev in inc.evidence_sources
                    ],
                }
                for inc in product.inconsistencies
            ],
            "personalized_alerts": [
                {
                    "allergen_name": al.allergen_name,
                    "alert_level": al.alert_level,
                    "alert_message": al.alert_message,
                    "explanation": al.explanation,
                }
                for al in product.personalized_alerts
            ],
        }
    )
