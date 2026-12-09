import json
import logging
import os
from typing import Dict, List, Any
import requests
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from config import Config

logger = logging.getLogger(__name__)
_EVIDENCE_KB_CACHE: List[Dict[str, Any]] | None = None


def load_evidence_kb() -> List[Dict[str, Any]]:
    global _EVIDENCE_KB_CACHE
    if _EVIDENCE_KB_CACHE is None:
        path = os.path.join(Config.DATASETS_FOLDER, "evidence_kb.json")
        with open(path, "r", encoding="utf-8") as f:
            _EVIDENCE_KB_CACHE = json.load(f).get("evidence_records", [])
    return _EVIDENCE_KB_CACHE


def _query_usda_fooddata_optional(query_term: str) -> Dict[str, str] | None:
    """
    Optionally query USDA FoodData Central public API if ENABLE_LIVE_EVIDENCE_API is enabled.
    Never fabricates results; returns None on failure or missing match.
    """
    if not Config.ENABLE_LIVE_EVIDENCE_API or not query_term:
        return None
    try:
        resp = requests.get(
            "https://api.nal.usda.gov/fdc/v1/foods/search",
            params={"api_key": Config.USDA_API_KEY, "query": query_term, "pageSize": 1},
            timeout=4,
        )
        if resp.status_code == 200:
            foods = resp.json().get("foods", [])
            if foods:
                item = foods[0]
                desc = item.get("description", "Food item")
                fdc_id = item.get("fdcId")
                ing_text = item.get("ingredients", "")
                return {
                    "source_name": f"USDA FoodData Central Live Lookup (FDC ID: {fdc_id})",
                    "source_url": f"https://fdc.nal.usda.gov/fdc-app.html#/food-details/{fdc_id}/nutrients",
                    "supporting_information": (
                        f"USDA record '{desc}'"
                        + (f" — listed composition/ingredients: {ing_text[:240]}..." if ing_text else ".")
                    ),
                }
    except Exception as exc:
        logger.info("Optional USDA live API lookup skipped/failed: %s", exc)
    return None


def retrieve_evidence_for_inconsistency(
    inconsistency: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Retrieve grounded evidence records for a detected inconsistency from the trusted
    knowledge base (FSSAI, USDA FoodData Central, FDA FALCPA/FASTER, Codex).
    Distinguishes Verified Fact, Possible Inconsistency, Uncertain Finding, and Evidence Not Found.
    Never fabricates citations.
    """
    records = load_evidence_kb()
    allergen = inconsistency.get("allergen_name")
    issue_type = inconsistency.get("issue_type")
    description = inconsistency.get("description", "")

    matched_records: List[Dict[str, Any]] = []

    for rec in records:
        rec_allergens = rec.get("allergens", [])
        rec_issues = rec.get("issue_types", [])

        allergen_match = (allergen in rec_allergens) if allergen else (len(rec_allergens) == 0)
        issue_match = issue_type in rec_issues if issue_type else False

        if allergen_match and issue_match:
            matched_records.append(rec)

    # Fallback: TF-IDF semantic matching against supporting_information if strict filter found none
    if not matched_records and records:
        corpus = [
            f"{r.get('source_name', '')} {r.get('supporting_information', '')}" for r in records
        ]
        vectorizer = TfidfVectorizer(stop_words="english")
        tfidf = vectorizer.fit_transform(corpus + [description])
        sims = cosine_similarity(tfidf[-1:], tfidf[:-1])[0]
        ranked = sorted(enumerate(sims), key=lambda x: x[1], reverse=True)
        for idx, score in ranked[:2]:
            if score >= 0.12:
                matched_records.append(records[idx])

    sources: List[Dict[str, str]] = [
        {
            "source_name": rec["source_name"],
            "source_url": rec["source_url"],
            "supporting_information": rec["supporting_information"],
        }
        for rec in matched_records[:3]
    ]

    # Optional live USDA check for ingredient allergen issues
    if allergen and Config.ENABLE_LIVE_EVIDENCE_API:
        live = _query_usda_fooddata_optional(allergen)
        if live:
            sources.append(live)

    if not sources:
        return {
            "verification_status": "Evidence Not Found",
            "sources": [
                {
                    "source_name": "Evidence not found",
                    "source_url": "",
                    "supporting_information": "Evidence not found in the verified regulatory or food composition knowledge base for this specific finding.",
                }
            ],
        }

    # Refine verification_status cleanly based on issue type and evidence strength
    current_status = inconsistency.get("verification_status", "Possible Inconsistency")
    if issue_type in ("exemption_context", "ambiguous_additive", "unclear_statement", "ocr_uncertainty"):
        final_status = "Uncertain Finding"
    elif current_status == "Uncertain Finding":
        final_status = "Uncertain Finding"
    elif issue_type in ("missing_declaration", "hidden_derivative", "conflicting_statement"):
        # High-confidence regulatory evidence supports that allergen declaration is required unless exempted
        final_status = (
            "Verified Fact"
            if inconsistency.get("severity") == "High" and "OCR confidence" not in description
            else "Possible Inconsistency"
        )
    else:
        final_status = current_status

    return {
        "verification_status": final_status,
        "sources": sources,
    }


def verify_all_inconsistencies(
    inconsistencies: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Attach verified evidence sources and refined verification status to each inconsistency."""
    enriched: List[Dict[str, Any]] = []
    for inc in inconsistencies:
        ev = retrieve_evidence_for_inconsistency(inc)
        item = dict(inc)
        item["verification_status"] = ev["verification_status"]
        item["evidence_sources"] = ev["sources"]
        enriched.append(item)
    return enriched
