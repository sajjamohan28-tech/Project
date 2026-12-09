from typing import Dict, Any, List
from models.database import db
from models.entities import (
    FoodProduct,
    Ingredient,
    AllergenResult,
    Inconsistency,
    EvidenceSource,
    PersonalizedAlert,
    User,
)
from ai_engine.ocr_engine import extract_text_from_image
from ai_engine.text_preprocessing import split_label_sections
from ai_engine.ingredient_extraction import extract_ingredients
from ai_engine.allergen_detection import detect_allergens
from ai_engine.inconsistency_detection import detect_inconsistencies
from ai_engine.evidence_retrieval import verify_all_inconsistencies
from ai_engine.personalized_alerts import generate_personalized_alerts


def run_text_analysis_pipeline(
    raw_text: str,
    user_allergies: List[str],
    ocr_confidence: float = 1.0,
    is_low_quality_image: bool = False,
    use_transformer: bool = True,
) -> Dict[str, Any]:
    """Run NLP preprocessing, ingredient extraction, allergen detection, inconsistency detection,
    evidence verification, and personalized alert generation on extracted label text."""
    sections = split_label_sections(raw_text)
    ingredients = extract_ingredients(sections.get("ingredients_text", ""))
    allergen_analysis = detect_allergens(
        sections, ingredients, use_transformer=use_transformer
    )
    raw_inconsistencies = detect_inconsistencies(
        sections,
        allergen_analysis,
        ocr_confidence=ocr_confidence,
        is_low_quality_image=is_low_quality_image,
    )
    verified_inconsistencies = verify_all_inconsistencies(raw_inconsistencies)
    alerts = generate_personalized_alerts(
        user_allergies=user_allergies,
        allergen_analysis=allergen_analysis,
        inconsistencies=verified_inconsistencies,
        ocr_confidence=ocr_confidence,
    )

    # Build concise, accurate overall summary without claiming regulatory compliance or safety
    ing_count = len(ingredients)
    allergen_count = len({f["allergen_name"] for f in allergen_analysis["all_findings"]})
    inc_count = len(verified_inconsistencies)
    critical_or_high = sum(1 for a in alerts if a["alert_level"] in ("CRITICAL", "HIGH"))

    summary = (
        f"Extracted {ing_count} ingredient(s) and identified {allergen_count} distinct allergen category signal(s). "
        f"Detected {inc_count} potential labeling inconsistency/uncertainty item(s) and generated "
        f"{critical_or_high} high/critical personalized alert(s). "
        "Note: This automated analysis is for informational assistance only and does not certify regulatory compliance or product safety."
    )

    return {
        "sections": sections,
        "ingredients": ingredients,
        "allergen_analysis": allergen_analysis,
        "inconsistencies": verified_inconsistencies,
        "alerts": alerts,
        "overall_summary": summary,
    }


def persist_product_analysis(
    user: User,
    image_rel_path: str,
    ocr_result: Dict[str, Any],
    analysis_result: Dict[str, Any],
    product: FoodProduct | None = None,
    manually_corrected: bool = False,
) -> FoodProduct:
    """Save or update a FoodProduct and all derived entities in SQLite."""
    sections = analysis_result["sections"]

    if product is None:
        product = FoodProduct(
            user_id=user.id,
            image_path=image_rel_path,
        )
        db.session.add(product)
    else:
        # Clear previous derived records on re-analysis
        Ingredient.query.filter_by(product_id=product.id).delete()
        AllergenResult.query.filter_by(product_id=product.id).delete()
        for inc in Inconsistency.query.filter_by(product_id=product.id).all():
            db.session.delete(inc)
        PersonalizedAlert.query.filter_by(product_id=product.id).delete()
        db.session.flush()

    product.product_name = sections.get("product_name") or "Scanned Food Product"
    product.extracted_text = ocr_result.get("extracted_text", "")
    product.ingredients_text = sections.get("ingredients_text", "")
    product.allergen_declaration_text = sections.get("allergen_declaration_text", "")
    product.precautionary_text = sections.get("precautionary_text", "")
    product.nutrition_text = sections.get("nutrition_text", "")
    product.ocr_confidence = float(ocr_result.get("ocr_confidence", 0.0))
    product.ocr_engine_used = ocr_result.get("engine_used", "EasyOCR")
    product.manually_corrected = manually_corrected
    product.overall_summary = analysis_result.get("overall_summary", "")

    db.session.flush()

    for ing in analysis_result["ingredients"]:
        db.session.add(
            Ingredient(
                product_id=product.id,
                ingredient_name=ing["ingredient_name"][:200],
                category=ing["category"][:120],
            )
        )

    for finding in analysis_result["allergen_analysis"]["all_findings"]:
        db.session.add(
            AllergenResult(
                product_id=product.id,
                allergen_name=finding["allergen_name"],
                detection_source=finding["detection_source"],
                confidence=float(finding["confidence"]),
                matched_term=(finding.get("matched_term") or "")[:200],
            )
        )

    for inc_data in analysis_result["inconsistencies"]:
        inc = Inconsistency(
            product_id=product.id,
            description=inc_data["description"],
            severity=inc_data["severity"],
            verification_status=inc_data["verification_status"],
            allergen_name=inc_data.get("allergen_name"),
            issue_type=inc_data.get("issue_type"),
        )
        db.session.add(inc)
        db.session.flush()

        for src in inc_data.get("evidence_sources", []):
            db.session.add(
                EvidenceSource(
                    inconsistency_id=inc.id,
                    source_name=src["source_name"][:200],
                    source_url=src["source_url"][:500],
                    supporting_information=src["supporting_information"],
                )
            )

    for alert_data in analysis_result["alerts"]:
        db.session.add(
            PersonalizedAlert(
                user_id=user.id,
                product_id=product.id,
                allergen_name=alert_data["allergen_name"],
                alert_message=alert_data["alert_message"],
                alert_level=alert_data["alert_level"],
                explanation=alert_data.get("explanation", ""),
            )
        )

    db.session.commit()
    return product


def analyze_image_and_save(
    user: User,
    abs_image_path: str,
    rel_image_path: str,
    use_transformer: bool = True,
) -> FoodProduct:
    """Run full end-to-end OCR + NLP + Evidence + Alert pipeline on an uploaded label image."""
    ocr_result = extract_text_from_image(abs_image_path)
    user_allergies = user.get_allergy_names()
    is_low_q = ocr_result.get("quality", {}).get("is_low_quality", False)

    analysis_result = run_text_analysis_pipeline(
        raw_text=ocr_result.get("extracted_text", ""),
        user_allergies=user_allergies,
        ocr_confidence=ocr_result.get("ocr_confidence", 0.0),
        is_low_quality_image=is_low_q,
        use_transformer=use_transformer,
    )

    return persist_product_analysis(
        user=user,
        image_rel_path=rel_image_path,
        ocr_result=ocr_result,
        analysis_result=analysis_result,
        manually_corrected=False,
    )
