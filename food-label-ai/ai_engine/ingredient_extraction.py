import json
import os
import re
from typing import Dict, List, Any
from rapidfuzz import fuzz, process

from config import Config

_SYNONYM_CACHE: Dict[str, Any] | None = None


def _load_synonyms() -> Dict[str, Any]:
    global _SYNONYM_CACHE
    if _SYNONYM_CACHE is None:
        path = os.path.join(Config.DATASETS_FOLDER, "ingredient_synonyms.json")
        with open(path, "r", encoding="utf-8") as f:
            _SYNONYM_CACHE = json.load(f)
    return _SYNONYM_CACHE


def _split_top_level_commas(text: str) -> List[str]:
    """Split ingredient string by commas outside parentheses/brackets."""
    tokens: List[str] = []
    current: List[str] = []
    depth = 0

    for ch in text:
        if ch in "([":
            depth += 1
            current.append(ch)
        elif ch in ")]":
            depth = max(0, depth - 1)
            current.append(ch)
        elif ch == "," and depth == 0:
            tok = "".join(current).strip()
            if tok:
                tokens.append(tok)
            current = []
        else:
            current.append(ch)

    tail = "".join(current).strip()
    if tail:
        tokens.append(tail)
    return tokens


def _clean_ingredient_token(token: str) -> str:
    # Remove trailing periods, percentages like (12%) or 12%, and leading "and "/"or "
    cleaned = re.sub(r"\b\d+(?:\.\d+)?\s*%", "", token)
    cleaned = re.sub(r"^(?:and|or)\s+", "", cleaned.strip(), flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .,:;-")
    return cleaned


def classify_ingredient_category(ingredient_name: str) -> str:
    """Classify an ingredient into a food category using dictionary + fuzzy matching."""
    data = _load_synonyms()
    synonyms = data.get("synonyms", {})
    category_keywords = data.get("category_keywords", {})

    lower = ingredient_name.lower()

    # Exact synonym lookup
    if lower in synonyms:
        return synonyms[lower]["category"]

    # Substring keyword match across categories
    for category, keywords in category_keywords.items():
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", lower):
                return category

    # Fuzzy match against known synonyms to handle minor OCR spelling errors
    syn_keys = list(synonyms.keys())
    if syn_keys:
        best = process.extractOne(lower, syn_keys, scorer=fuzz.WRatio)
        if best and best[1] >= 86:
            return synonyms[best[0]]["category"]

    return "Other"


def normalize_ingredient_spelling(ingredient_name: str) -> Dict[str, Any]:
    """
    Normalize spelling variations and map known synonyms/INS codes.
    Returns dict with display_name, canonical, fuzzy_matched, category.
    """
    data = _load_synonyms()
    synonyms = data.get("synonyms", {})
    lower = ingredient_name.lower().strip()

    # Check direct synonym match inside the token
    for syn_key, meta in synonyms.items():
        if re.search(rf"\b{re.escape(syn_key)}\b", lower):
            return {
                "ingredient_name": ingredient_name,
                "canonical": meta["canonical"],
                "category": meta["category"],
                "fuzzy_matched": False,
            }

    # Fuzzy match for OCR typos (e.g., "Whcy Powder" -> "whey powder")
    syn_keys = list(synonyms.keys())
    if len(lower) >= 4 and syn_keys:
        match = process.extractOne(lower, syn_keys, scorer=fuzz.ratio)
        if match and match[1] >= 84:
            meta = synonyms[match[0]]
            return {
                "ingredient_name": ingredient_name,
                "canonical": meta["canonical"],
                "category": meta["category"],
                "fuzzy_matched": True,
            }

    return {
        "ingredient_name": ingredient_name,
        "canonical": ingredient_name,
        "category": classify_ingredient_category(ingredient_name),
        "fuzzy_matched": False,
    }


def extract_ingredients(ingredients_text: str) -> List[Dict[str, Any]]:
    """
    Parse cleaned ingredients text into structured ingredient records with categories
    and normalized sub-ingredients (expanded from parentheticals).
    """
    if not ingredients_text:
        return []

    # Strip leading "Ingredients:" if still present
    text = re.sub(r"^ingredients?\s*[:\-]\s*", "", ingredients_text.strip(), flags=re.IGNORECASE)
    # Truncate if trailing statements leaked in
    text = re.split(
        r"\b(?:contains\s*:|may\s+contain|allergen\s*(?:information|advice)|nutrition\s*facts)\b",
        text,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]

    raw_tokens = _split_top_level_commas(text)
    results: List[Dict[str, Any]] = []
    seen = set()

    for raw in raw_tokens:
        cleaned = _clean_ingredient_token(raw)
        if not cleaned or len(cleaned) < 2:
            continue

        # Also inspect inside parentheses (e.g., "Compound Coating (Sugar, Milk Solids, Soy Lecithin)")
        paren_match = re.search(r"\(([^)]+)\)", cleaned)
        base_name = re.sub(r"\([^)]*\)", "", cleaned).strip(" ,.-")

        if base_name and base_name.lower() not in seen:
            norm = normalize_ingredient_spelling(cleaned)
            results.append(norm)
            seen.add(base_name.lower())

        if paren_match:
            inner = paren_match.group(1)
            # Expand sub-ingredients if comma-separated and not just a percentage/INS code
            if "," in inner:
                for sub in _split_top_level_commas(inner):
                    sub_clean = _clean_ingredient_token(sub)
                    if sub_clean and len(sub_clean) >= 2 and sub_clean.lower() not in seen:
                        norm_sub = normalize_ingredient_spelling(sub_clean)
                        results.append(norm_sub)
                        seen.add(sub_clean.lower())

    return results
