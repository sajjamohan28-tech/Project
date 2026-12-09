import json
import logging
import os
import re
from typing import Dict, List, Any, Tuple
import numpy as np
from rapidfuzz import fuzz
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from config import Config

logger = logging.getLogger(__name__)

_ALLERGEN_KB_CACHE: Dict[str, Any] | None = None
_ST_MODEL = None
_ST_ATTEMPTED = False
_ALLERGEN_PROTOTYPES: Dict[str, List[str]] | None = None


def load_allergen_kb() -> Dict[str, Any]:
    global _ALLERGEN_KB_CACHE
    if _ALLERGEN_KB_CACHE is None:
        path = os.path.join(Config.DATASETS_FOLDER, "allergens.json")
        with open(path, "r", encoding="utf-8") as f:
            _ALLERGEN_KB_CACHE = json.load(f).get("allergens", {})
    return _ALLERGEN_KB_CACHE


def _get_sentence_transformer():
    """Lazily load SentenceTransformer model; gracefully fall back to TF-IDF if offline."""
    global _ST_MODEL, _ST_ATTEMPTED
    if not _ST_ATTEMPTED:
        _ST_ATTEMPTED = True
        try:
            from sentence_transformers import SentenceTransformer

            hf_cache = os.path.join(Config.MODEL_CACHE_FOLDER, "huggingface")
            os.makedirs(hf_cache, exist_ok=True)
            _ST_MODEL = SentenceTransformer(
                Config.HF_EMBEDDING_MODEL,
                cache_folder=hf_cache,
            )
        except Exception as exc:
            logger.warning(
                "SentenceTransformer model unavailable (%s); falling back to TF-IDF similarity.",
                exc,
            )
            _ST_MODEL = None
    return _ST_MODEL


def _build_prototypes() -> Dict[str, List[str]]:
    global _ALLERGEN_PROTOTYPES
    if _ALLERGEN_PROTOTYPES is None:
        kb = load_allergen_kb()
        protos: Dict[str, List[str]] = {}
        for allergen, meta in kb.items():
            terms = list(meta.get("direct_terms", [])) + list(meta.get("derivatives", []))
            protos[allergen] = terms
        _ALLERGEN_PROTOTYPES = protos
    return _ALLERGEN_PROTOTYPES


def _strip_false_positives(text: str, false_phrases: List[str]) -> str:
    """Mask known non-allergenic lookalike phrases before scanning."""
    masked = text.lower()
    for phrase in false_phrases:
        masked = re.sub(rf"\b{re.escape(phrase.lower())}\b", " __masked__ ", masked)
    return masked


def _scan_text_for_allergens(
    text: str, source_label: str
) -> List[Dict[str, Any]]:
    """Rule-based and fuzzy dictionary scan for allergens in a specific label section."""
    if not text or not text.strip():
        return []

    kb = load_allergen_kb()
    findings: List[Dict[str, Any]] = []
    seen = set()

    for allergen, meta in kb.items():
        masked_text = _strip_false_positives(text, meta.get("false_positive_phrases", []))

        # Check direct terms first (higher confidence)
        matched = None
        conf = 0.0
        is_derivative = False

        for term in meta.get("direct_terms", []):
            if re.search(rf"\b{re.escape(term.lower())}\b", masked_text):
                matched = term
                conf = 0.96
                break

        if not matched:
            for term in meta.get("derivatives", []):
                if re.search(rf"\b{re.escape(term.lower())}\b", masked_text):
                    matched = term
                    conf = 0.89
                    is_derivative = True
                    break

        # Fuzzy token-level check for slight OCR spelling errors (e.g., "peanutt", "casien")
        if not matched:
            words = re.findall(r"[a-z]{4,}", masked_text)
            candidate_terms = meta.get("direct_terms", []) + meta.get("derivatives", [])
            single_word_terms = [t.lower() for t in candidate_terms if " " not in t and len(t) >= 4]
            for word in words:
                for term in single_word_terms:
                    score = fuzz.ratio(word, term)
                    if score >= 88:
                        matched = f"{word} (~{term})"
                        conf = round(score / 100.0 * 0.85, 2)
                        is_derivative = term in [d.lower() for d in meta.get("derivatives", [])]
                        break
                if matched:
                    break

        if matched:
            key = (allergen, source_label)
            if key not in seen:
                seen.add(key)
                findings.append(
                    {
                        "allergen_name": allergen,
                        "detection_source": source_label,
                        "confidence": conf,
                        "matched_term": matched,
                        "is_derivative": is_derivative,
                    }
                )

    return findings


def semantic_allergen_analysis(
    ingredients: List[Dict[str, Any]],
    already_detected_pairs: set,
    use_transformer: bool = True,
) -> List[Dict[str, Any]]:
    """
    Use SentenceTransformer embeddings (with Scikit-learn TF-IDF char-ngram fallback)
    to detect semantic similarity between extracted ingredients and known allergen profiles.
    """
    if not ingredients:
        return []

    kb = load_allergen_kb()
    prototypes = _build_prototypes()
    ing_names = [item["ingredient_name"] for item in ingredients]

    # Mask obvious false-positive ingredients before semantic matching
    filtered_indices = []
    for idx, name in enumerate(ing_names):
        lower = name.lower()
        is_fp = False
        for meta in kb.values():
            for fp in meta.get("false_positive_phrases", []):
                if fp.lower() in lower:
                    is_fp = True
                    break
            if is_fp:
                break
        if not is_fp:
            filtered_indices.append(idx)

    if not filtered_indices:
        return []

    candidate_names = [ing_names[i] for i in filtered_indices]
    model = _get_sentence_transformer() if use_transformer else None

    semantic_findings: List[Dict[str, Any]] = []

    if model is not None:
        # Compute embeddings for ingredients and flattened allergen reference phrases
        proto_texts: List[str] = []
        proto_labels: List[str] = []
        for allergen, terms in prototypes.items():
            # Representative chunks so embedding captures semantic field cleanly
            for term in terms[:20]:
                proto_texts.append(term)
                proto_labels.append(allergen)

        ing_embs = model.encode(candidate_names, normalize_embeddings=True)
        proto_embs = model.encode(proto_texts, normalize_embeddings=True)
        sim_matrix = np.matmul(ing_embs, proto_embs.T)

        for row_idx, ing_name in enumerate(candidate_names):
            sims = sim_matrix[row_idx]
            best_idx = int(np.argmax(sims))
            best_score = float(sims[best_idx])
            best_allergen = proto_labels[best_idx]
            best_term = proto_texts[best_idx]

            if best_score >= 0.72 and (best_allergen, "ingredient_list") not in already_detected_pairs:
                already_detected_pairs.add((best_allergen, "semantic_nlp"))
                semantic_findings.append(
                    {
                        "allergen_name": best_allergen,
                        "detection_source": "semantic_nlp",
                        "confidence": round(min(0.92, best_score), 3),
                        "matched_term": f"{ing_name} (similar to '{best_term}')",
                        "is_derivative": True,
                    }
                )
    else:
        # Scikit-learn TF-IDF character n-gram cosine similarity fallback
        proto_texts = [" ".join(terms) for terms in prototypes.values()]
        proto_labels = list(prototypes.keys())
        vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
        all_texts = proto_texts + [c.lower() for c in candidate_names]
        tfidf = vectorizer.fit_transform(all_texts)
        proto_vecs = tfidf[: len(proto_labels)]
        ing_vecs = tfidf[len(proto_labels) :]
        sim_matrix = cosine_similarity(ing_vecs, proto_vecs)

        for row_idx, ing_name in enumerate(candidate_names):
            sims = sim_matrix[row_idx]
            best_idx = int(np.argmax(sims))
            best_score = float(sims[best_idx])
            best_allergen = proto_labels[best_idx]
            if best_score >= 0.38 and (best_allergen, "ingredient_list") not in already_detected_pairs:
                already_detected_pairs.add((best_allergen, "semantic_nlp"))
                semantic_findings.append(
                    {
                        "allergen_name": best_allergen,
                        "detection_source": "semantic_nlp",
                        "confidence": round(min(0.82, 0.55 + best_score * 0.5), 3),
                        "matched_term": f"{ing_name} (TF-IDF match)",
                        "is_derivative": True,
                    }
                )

    return semantic_findings


def detect_allergens(
    sections: Dict[str, str],
    ingredients: List[Dict[str, Any]],
    use_transformer: bool = True,
) -> Dict[str, Any]:
    """
    Run multi-source allergen detection across:
    - Ingredient list
    - Explicit allergen declaration ("Contains: ...")
    - Precautionary statements ("May contain...")
    - Semantic NLP matching on parsed ingredients
    """
    ing_findings = _scan_text_for_allergens(
        sections.get("ingredients_text", ""), "ingredient_list"
    )
    decl_findings = _scan_text_for_allergens(
        sections.get("allergen_declaration_text", ""), "allergen_declaration"
    )
    pal_findings = _scan_text_for_allergens(
        sections.get("precautionary_text", ""), "precautionary_statement"
    )

    seen_pairs = {
        (f["allergen_name"], f["detection_source"])
        for f in ing_findings + decl_findings + pal_findings
    }

    sem_findings = semantic_allergen_analysis(
        ingredients, seen_pairs, use_transformer=use_transformer
    )

    all_findings = ing_findings + decl_findings + pal_findings + sem_findings

    return {
        "all_findings": all_findings,
        "ingredient_allergens": ing_findings,
        "declared_allergens": decl_findings,
        "precautionary_allergens": pal_findings,
        "semantic_allergens": sem_findings,
    }
