from typing import Dict, List, Any


def generate_personalized_alerts(
    user_allergies: List[str],
    allergen_analysis: Dict[str, Any],
    inconsistencies: List[Dict[str, Any]],
    ocr_confidence: float = 1.0,
) -> List[Dict[str, Any]]:
    """
    Compare detected allergens and inconsistencies against the user's saved allergy profile
    and generate tiered, explainable personalized alerts.
    """
    if not user_allergies:
        return [
            {
                "allergen_name": "Profile Notice",
                "alert_level": "INFO",
                "alert_message": "No allergens are currently saved in your Allergy Profile.",
                "explanation": (
                    "Add your allergies on the Allergy Profile page to receive personalized "
                    "high-priority exposure warnings. Automated analysis never replaces reading the physical label."
                ),
            }
        ]

    user_set = {a.strip().lower(): a.strip() for a in user_allergies}
    findings = allergen_analysis.get("all_findings", [])

    alerts: List[Dict[str, Any]] = []
    matched_allergens = set()

    # Map inconsistencies by allergen for richer explanations
    inc_by_allergen: Dict[str, List[Dict[str, Any]]] = {}
    for inc in inconsistencies:
        al = inc.get("allergen_name")
        if al:
            inc_by_allergen.setdefault(al.lower(), []).append(inc)

    for finding in findings:
        allergen_name = finding["allergen_name"]
        key = allergen_name.lower()
        if key not in user_set:
            continue

        matched_allergens.add(key)
        source = finding["detection_source"]
        matched_term = finding.get("matched_term", allergen_name)
        conf = finding.get("confidence", 0.0)
        related_incs = inc_by_allergen.get(key, [])

        if source in ("ingredient_list", "allergen_declaration"):
            level = "CRITICAL"
            if source == "allergen_declaration":
                msg = f"CRITICAL ALLERGEN MATCH: '{allergen_name}' is explicitly declared on this product."
                exp = (
                    f"Matched '{matched_term}' in the product's allergen declaration "
                    f"(confidence {conf:.0%}), which matches your saved '{allergen_name}' allergy."
                )
            else:
                msg = f"CRITICAL ALLERGEN DETECTED: '{allergen_name}' found in ingredients ('{matched_term}')."
                exp = (
                    f"Ingredient '{matched_term}' was identified as {allergen_name} "
                    f"(confidence {conf:.0%}), matching your allergy profile."
                )
                if related_incs:
                    exp += f" Label check also flagged: {related_incs[0]['description']}"

        elif source == "semantic_nlp":
            level = "HIGH"
            msg = f"HIGH-PRIORITY SEMANTIC MATCH: Possible '{allergen_name}' ingredient ('{matched_term}')."
            exp = (
                f"Semantic NLP analysis linked '{matched_term}' to {allergen_name} "
                f"(similarity {conf:.0%}). Inspect the ingredient carefully."
            )

        elif source == "precautionary_statement":
            level = "MODERATE"
            msg = f"CROSS-CONTACT WARNING ('May Contain'): Possible '{allergen_name}' exposure."
            exp = (
                f"Precautionary statement mentions '{matched_term}' ({allergen_name}). "
                f"Shared equipment or facility cross-contact risk applies to your '{allergen_name}' allergy."
            )
        else:
            level = "MODERATE"
            msg = f"Potential '{allergen_name}' match detected."
            exp = f"Detected via {source} ({matched_term})."

        if ocr_confidence < 0.65:
            exp += f" Note: OCR confidence is {ocr_confidence:.0%}; confirm directly on package."

        # Avoid duplicate alerts of identical level & allergen
        if not any(a["allergen_name"] == allergen_name and a["alert_level"] == level for a in alerts):
            alerts.append(
                {
                    "allergen_name": allergen_name,
                    "alert_level": level,
                    "alert_message": msg,
                    "explanation": exp,
                }
            )

    # Check if any inconsistency mentions a user allergen that wasn't already alerted (e.g. ambiguous INS 322 for Soy)
    for key, display_name in user_set.items():
        if key not in matched_allergens and key in inc_by_allergen:
            inc = inc_by_allergen[key][0]
            alerts.append(
                {
                    "allergen_name": display_name,
                    "alert_level": "MODERATE",
                    "alert_message": f"POTENTIAL EXPOSURE / AMBIGUITY: Unclear '{display_name}' reference on label.",
                    "explanation": inc["description"],
                }
            )
            matched_allergens.add(key)

    if not alerts:
        profile_str = ", ".join(user_allergies)
        alerts.append(
            {
                "allergen_name": "No Match",
                "alert_level": "INFO",
                "alert_message": f"No matches found for your saved allergies ({profile_str}).",
                "explanation": (
                    "Automated OCR and NLP checks did not detect your profiled allergens in the "
                    "extracted text. IMPORTANT: This tool cannot guarantee product safety; always "
                    "verify the physical food label before consumption."
                ),
            }
        )

    # Sort CRITICAL -> HIGH -> MODERATE -> INFO
    priority = {"CRITICAL": 0, "HIGH": 1, "MODERATE": 2, "INFO": 3}
    alerts.sort(key=lambda a: priority.get(a["alert_level"], 9))
    return alerts
