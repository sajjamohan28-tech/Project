import re
from typing import Dict, List, Any, Optional, Tuple


def _check_exemption_context(
    allergen_name: str, matched_term: str, ingredients_text: str
) -> Optional[Tuple[str, str]]:
    """
    Identify regulatory exemptions or jurisdiction-specific nuances so we do NOT
    naively classify every ingredient mention as a legal violation.
    Returns (issue_type, note) if applicable, else None.
    """
    lower_ing = ingredients_text.lower()
    lower_term = (matched_term or "").lower()

    if allergen_name == "Soy" and (
        "refined soybean oil" in lower_ing
        or "refined soya oil" in lower_ing
        or "highly refined soy" in lower_ing
    ):
        return (
            "exemption_context",
            "Highly refined soybean oil is generally exempt from major allergen declaration under US FDA FALCPA and EU rules because protein is removed during refining, though local labeling rules (e.g., FSSAI) should still be checked.",
        )

    if allergen_name == "Peanuts" and (
        "refined peanut oil" in lower_ing or "highly refined peanut" in lower_ing
    ):
        return (
            "exemption_context",
            "Highly refined peanut oil is exempt under US FDA FALCPA, whereas cold-pressed or unrefined peanut oil requires declaration; FSSAI requires groundnut products to be clearly declared.",
        )

    if allergen_name in ("Wheat", "Gluten") and (
        "glucose syrup" in lower_ing or "maltodextrin" in lower_ing or "dextrose" in lower_ing
    ) and "wheat" in lower_term:
        return (
            "exemption_context",
            "Wheat-derived glucose syrup and dextrose are exempt in several jurisdictions (such as EU/Codex) due to negligible residual gluten protein, though jurisdictional rules vary.",
        )

    if allergen_name == "Tree nuts" and "coconut" in lower_term:
        return (
            "exemption_context",
            "Jurisdiction-specific classification: Coconut is historically listed under Tree Nuts by US FDA FALCPA, whereas FSSAI (India) and EU Regulation 1169/2011 do not classify coconut as a regulated tree nut allergen.",
        )

    return None


def detect_inconsistencies(
    sections: Dict[str, str],
    allergen_analysis: Dict[str, Any],
    ocr_confidence: float = 1.0,
    is_low_quality_image: bool = False,
) -> List[Dict[str, Any]]:
    """
    Compare extracted ingredient list, declared allergen statement, precautionary
    statements, and label claims to detect potential inconsistencies while accounting
    for exemptions, derivatives, jurisdiction differences, and OCR uncertainty.
    """
    inconsistencies: List[Dict[str, Any]] = []

    cleaned_text = sections.get("cleaned_text", "")
    ingredients_text = sections.get("ingredients_text", "")
    decl_text = sections.get("allergen_declaration_text", "")
    precautionary_text = sections.get("precautionary_text", "")

    ing_findings = allergen_analysis.get("ingredient_allergens", [])
    sem_findings = allergen_analysis.get("semantic_allergens", [])
    decl_findings = allergen_analysis.get("declared_allergens", [])
    pal_findings = allergen_analysis.get("precautionary_allergens", [])

    declared_set = {f["allergen_name"] for f in decl_findings}
    pal_set = {f["allergen_name"] for f in pal_findings}
    has_explicit_contains_block = bool(decl_text.strip())

    # 1. Check allergens found in ingredient list / semantic NLP vs allergen declaration
    combined_ing = ing_findings + sem_findings
    processed_allergens = set()

    for finding in combined_ing:
        allergen = finding["allergen_name"]
        if allergen in processed_allergens:
            continue
        processed_allergens.add(allergen)

        matched_term = finding.get("matched_term", allergen)
        is_derivative = finding.get("is_derivative", False)
        source = finding.get("detection_source", "ingredient_list")

        if allergen not in declared_set:
            exemption = _check_exemption_context(allergen, matched_term, ingredients_text)
            if exemption:
                issue_type, note = exemption
                inconsistencies.append(
                    {
                        "allergen_name": allergen,
                        "issue_type": issue_type,
                        "severity": "Low",
                        "verification_status": "Uncertain Finding",
                        "description": (
                            f"Ingredient '{matched_term}' relates to {allergen} and is not in a separate "
                            f"allergen declaration. {note}"
                        ),
                    }
                )
                continue

            if has_explicit_contains_block:
                severity = "High"
                status = "Possible Inconsistency"
                desc = (
                    f"Potential Missing Allergen Declaration: '{matched_term}' (associated with {allergen}) "
                    f"was detected in the ingredients list, but '{allergen}' is omitted from the explicit "
                    f"allergen declaration ('{decl_text}')."
                )
            elif is_derivative or source == "semantic_nlp":
                severity = "High" if finding.get("confidence", 0) >= 0.85 else "Medium"
                status = "Possible Inconsistency"
                desc = (
                    f"Hidden Derivative / Unclear Declaration: '{matched_term}' is a {allergen}-derived "
                    f"ingredient/synonym, and no separate 'Contains {allergen}' statement was detected on the label."
                )
            else:
                severity = "Low"
                status = "Uncertain Finding"
                desc = (
                    f"No Separate Allergen Summary Box: '{matched_term}' ({allergen}) appears directly in "
                    f"the ingredient list, though no separate 'Contains:' statement was found. Note: under FSSAI "
                    f"and FDA rules, naming the allergen directly in the ingredient list may satisfy declaration rules."
                )

            if ocr_confidence < 0.65:
                status = "Uncertain Finding"
                desc += f" (Note: OCR confidence is {ocr_confidence:.0%}; verify text manually.)"

            inconsistencies.append(
                {
                    "allergen_name": allergen,
                    "issue_type": "hidden_derivative" if is_derivative else "missing_declaration",
                    "severity": severity,
                    "verification_status": status,
                    "description": desc,
                }
            )

    # 2. Check conflicting "free-from" claims vs detected allergens
    lower_all = cleaned_text.lower()
    claim_checks = [
        (r"\bdairy[\s\-]?free\b|\bvegan\b", {"Milk", "Eggs"}, "Dairy-Free / Vegan"),
        (r"\bgluten[\s\-]?free\b", {"Gluten", "Wheat"}, "Gluten-Free"),
        (r"\bnut[\s\-]?free\b|\bpeanut[\s\-]?free\b", {"Peanuts", "Tree nuts"}, "Nut-Free / Peanut-Free"),
        (r"\bsoy[\s\-]?free\b", {"Soy"}, "Soy-Free"),
        (r"\begg[\s\-]?free\b", {"Eggs"}, "Egg-Free"),
    ]
    detected_ing_or_decl = {f["allergen_name"] for f in combined_ing} | declared_set
    for pattern, conflict_allergens, claim_label in claim_checks:
        if re.search(pattern, lower_all):
            overlapping = conflict_allergens.intersection(detected_ing_or_decl)
            for allergen in sorted(overlapping):
                inconsistencies.append(
                    {
                        "allergen_name": allergen,
                        "issue_type": "conflicting_statement",
                        "severity": "High",
                        "verification_status": "Possible Inconsistency",
                        "description": (
                            f"Conflicting Claim: Label text includes '{claim_label}', yet '{allergen}' "
                            f"was detected in the ingredients or allergen declaration."
                        ),
                    }
                )

    # 3. Check precautionary statement ("May contain...") overlapping with intentional ingredient
    for allergen in sorted(pal_set.intersection({f["allergen_name"] for f in ing_findings})):
        inconsistencies.append(
            {
                "allergen_name": allergen,
                "issue_type": "conflicting_statement",
                "severity": "Medium",
                "verification_status": "Possible Inconsistency",
                "description": (
                    f"Redundant / Conflicting Precautionary Statement: '{allergen}' appears as an intentional "
                    f"ingredient AND is listed under a 'May contain' precautionary statement ('{precautionary_text}')."
                ),
            }
        )

    # 4. Check unclear / ambiguous additives
    lower_ing = ingredients_text.lower()
    if re.search(r"\b(?:ins\s*322|e322|lecithin)\b", lower_ing) and not re.search(
        r"\b(?:soy|soya|sunflower|rapeseed|egg)\s+lecithin\b", lower_ing
    ):
        inconsistencies.append(
            {
                "allergen_name": "Soy",
                "issue_type": "ambiguous_additive",
                "severity": "Medium",
                "verification_status": "Uncertain Finding",
                "description": (
                    "Ambiguous Additive Source: Generic 'Lecithin' / 'INS 322' is listed without specifying "
                    "its botanical source (commonly Soy, though sometimes Sunflower). Soy-allergic consumers "
                    "cannot verify safety from this wording alone."
                ),
            }
        )

    if re.search(r"\bmay\s+contain\s+nuts\b", precautionary_text.lower()) and not re.search(
        r"\b(?:tree\s+nuts|peanuts|almonds|cashews)\b", precautionary_text.lower()
    ):
        inconsistencies.append(
            {
                "allergen_name": "Tree nuts",
                "issue_type": "unclear_statement",
                "severity": "Medium",
                "verification_status": "Uncertain Finding",
                "description": (
                    "Unclear Precautionary Statement: Label states 'May contain nuts' without specifying "
                    "whether peanuts, tree nuts, or both are involved."
                ),
            }
        )

    # 5. Check OCR uncertainty / low image quality
    if ocr_confidence < 0.65 or is_low_quality_image:
        inconsistencies.append(
            {
                "allergen_name": None,
                "issue_type": "ocr_uncertainty",
                "severity": "Medium",
                "verification_status": "Uncertain Finding",
                "description": (
                    f"OCR Extraction Uncertainty: Overall OCR confidence is {ocr_confidence:.0%}"
                    + (" and image quality warnings were triggered." if is_low_quality_image else ".")
                    + " Please review and manually correct the extracted label text if needed."
                ),
            }
        )

    return inconsistencies
