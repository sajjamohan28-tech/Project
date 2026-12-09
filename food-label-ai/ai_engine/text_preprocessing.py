import re
from typing import Dict


def clean_ocr_text(raw_text: str) -> str:
    """Normalize OCR whitespace, stray pipes/bullets, and common formatting artifacts."""
    if not raw_text:
        return ""

    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    # Replace bullet-like OCR noise
    text = re.sub(r"[•▪▫●■□◆◇]", ", ", text)
    # Fix common OCR punctuation confusion (e.g., semicolon instead of comma in ingredient lists)
    text = re.sub(r"\s*;\s*", ", ", text)
    # Collapse excessive spaces on each line
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.split("\n")]
    lines = [line for line in lines if line]
    return "\n".join(lines)


def split_label_sections(raw_text: str) -> Dict[str, str]:
    """
    Segment extracted food label text into structured sections:
    - product_name
    - ingredients_text
    - allergen_declaration_text
    - precautionary_text
    - nutrition_text
    """
    cleaned = clean_ocr_text(raw_text)
    if not cleaned:
        return {
            "cleaned_text": "",
            "product_name": "Scanned Food Product",
            "ingredients_text": "",
            "allergen_declaration_text": "",
            "precautionary_text": "",
            "nutrition_text": "",
        }

    lines = cleaned.split("\n")
    product_name = "Scanned Food Product"

    # Heuristic: first short non-section header line is often the product title
    section_header_re = re.compile(
        r"^(ingredients?|allergen|contains|may contain|nutrition|nutritional|manufactured|distributed|net weight|best before)",
        re.IGNORECASE,
    )
    if lines and not section_header_re.search(lines[0]) and len(lines[0]) <= 70:
        product_name = lines[0].strip(" :-|")

    # Flatten for regex section extraction while preserving line boundaries as spaces/newlines
    flat_text = " ".join(lines)

    # 1. Extract precautionary statements ("May contain...", "Processed in a facility...")
    precautionary_patterns = [
        r"(may\s+contain[^.\n]*(?:\.[^.\n]*)?)",
        r"(processed\s+in\s+(?:a\s+)?facility[^.\n]*)",
        r"(manufactured\s+(?:on|in)\s+(?:shared\s+)?(?:equipment|facility)[^.\n]*)",
        r"(made\s+in\s+(?:a\s+)?facility\s+that\s+(?:also\s+)?processes[^.\n]*)",
    ]
    precautionary_matches = []
    for pat in precautionary_patterns:
        for m in re.finditer(pat, cleaned, flags=re.IGNORECASE):
            seg = m.group(1).strip()
            if seg and seg not in precautionary_matches:
                precautionary_matches.append(seg)
    precautionary_text = " | ".join(precautionary_matches)

    # 2. Extract explicit allergen declarations ("Contains: ...", "Allergen Information: ...")
    allergen_patterns = [
        r"(?:allergen\s*(?:information|advice|declaration|warning)?\s*[:\-]\s*)([^\n]+)",
        r"(?:contains\s*[:\-]\s*)([^\n.]+)",
        r"(?:allergy\s*advice\s*[:\-]\s*)([^\n]+)",
    ]
    allergen_matches = []
    for pat in allergen_patterns:
        for m in re.finditer(pat, cleaned, flags=re.IGNORECASE):
            seg = m.group(1).strip()
            # Avoid capturing "May contain..." as an explicit "Contains:" declaration
            if seg and not re.match(r"^may\s+contain", seg, flags=re.IGNORECASE):
                if seg not in allergen_matches:
                    allergen_matches.append(seg)
    allergen_declaration_text = " | ".join(allergen_matches)

    # 3. Extract nutrition section
    nutrition_match = re.search(
        r"(nutriti(?:on|onal)\s*(?:facts|information|values)?\s*[:\-]?[\s\S]*?)(?=(?:ingredients?|allergen|contains|may contain|manufactured|$))",
        cleaned,
        flags=re.IGNORECASE,
    )
    nutrition_text = nutrition_match.group(1).strip() if nutrition_match else ""
    if not nutrition_text:
        # Fallback: gather lines mentioning kcal / energy / protein / carbohydrate / fat / sodium
        nut_lines = [
            ln
            for ln in lines
            if re.search(
                r"\b(kcal|calories|energy|protein|carbohydrate|total fat|saturated fat|sodium|sugar)\b",
                ln,
                flags=re.IGNORECASE,
            )
        ]
        nutrition_text = "\n".join(nut_lines)

    # 4. Extract ingredients section
    ing_match = re.search(
        r"ingredients?\s*[:\-]\s*([\s\S]+?)(?=(?:\b(?:allergen\s*(?:information|advice|declaration)|contains\s*:|may\s+contain|processed\s+in|manufactured\s+on|nutriti(?:on|onal)\s*(?:facts|information)|storage|net\s*wt)\b|$))",
        cleaned,
        flags=re.IGNORECASE,
    )
    if ing_match:
        ingredients_text = re.sub(r"\s+", " ", ing_match.group(1)).strip(" .")
    else:
        # Fallback: use lines that look like a comma-separated ingredient list
        candidate_lines = [
            ln
            for ln in lines
            if "," in ln
            and not re.search(
                r"^(allergen|contains|may contain|nutrition|nutritional|manufactured)",
                ln,
                flags=re.IGNORECASE,
            )
        ]
        ingredients_text = ", ".join(candidate_lines) if candidate_lines else flat_text

    return {
        "cleaned_text": cleaned,
        "product_name": product_name,
        "ingredients_text": ingredients_text,
        "allergen_declaration_text": allergen_declaration_text,
        "precautionary_text": precautionary_text,
        "nutrition_text": nutrition_text,
    }
