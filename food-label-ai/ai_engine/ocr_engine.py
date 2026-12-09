import os
import logging
from typing import Dict, Any, List, Tuple
import cv2
import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)

_EASYOCR_READER = None


def _get_easyocr_reader():
    """Lazily initialize and cache the EasyOCR reader using workspace-local model cache."""
    global _EASYOCR_READER
    if _EASYOCR_READER is None:
        import easyocr
        from config import Config

        easyocr_dir = os.path.join(Config.MODEL_CACHE_FOLDER, "easyocr")
        os.makedirs(easyocr_dir, exist_ok=True)
        _EASYOCR_READER = easyocr.Reader(
            ["en"],
            gpu=False,
            verbose=False,
            model_storage_directory=easyocr_dir,
            user_network_directory=easyocr_dir,
        )
    return _EASYOCR_READER


def assess_image_quality(image_path: str) -> Dict[str, Any]:
    """Assess image dimensions, blurriness (Laplacian variance), and brightness."""
    img = cv2.imread(image_path)
    if img is None:
        raise ValueError(f"Unable to decode image file: {image_path}")

    height, width = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))

    quality_warnings: List[str] = []
    if width < 400 or height < 250:
        quality_warnings.append("Low image resolution detected; upscaling applied before OCR.")
    if blur_score < 60.0:
        quality_warnings.append("Image appears blurry; OCR accuracy may be reduced.")
    if brightness < 60.0:
        quality_warnings.append("Image appears underexposed/dark; contrast enhancement applied.")
    elif brightness > 235.0:
        quality_warnings.append("Image appears overexposed/glared; contrast normalization applied.")

    return {
        "width": width,
        "height": height,
        "blur_score": round(blur_score, 2),
        "brightness": round(brightness, 2),
        "is_low_quality": len(quality_warnings) > 0,
        "quality_warnings": quality_warnings,
    }


def preprocess_image_for_ocr(image_path: str) -> Tuple[np.ndarray, np.ndarray]:
    """
    Preprocess food label image with OpenCV to improve OCR accuracy on curved,
    low-light, or noisy packaging photos.
    Returns (rgb_upscaled, enhanced_gray).
    """
    img = cv2.imread(image_path)
    if img is None:
        raise ValueError(f"Unable to read image at {image_path}")

    h, w = img.shape[:2]
    # Upscale small labels so small ingredient fonts become legible
    scale = 1.0
    if max(h, w) < 1200:
        scale = min(2.5, 1200.0 / max(h, w))
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Denoise while preserving edges
    denoised = cv2.fastNlMeansDenoising(gray, h=8, templateWindowSize=7, searchWindowSize=21)

    # Contrast Limited Adaptive Histogram Equalization (CLAHE)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(denoised)

    # Gentle sharpening kernel
    kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]], dtype=np.float32)
    sharpened = cv2.filter2D(enhanced, -1, kernel)

    return rgb, sharpened


def _run_easyocr_on_array(image_array: np.ndarray) -> List[Tuple[Any, str, float]]:
    reader = _get_easyocr_reader()
    return reader.readtext(image_array, detail=1, paragraph=False)


def _merge_lines(detections: List[Tuple[Any, str, float]]) -> Tuple[str, float, List[Dict[str, Any]]]:
    """Sort bounding boxes top-to-bottom, left-to-right into coherent reading lines."""
    if not detections:
        return "", 0.0, []

    items = []
    for bbox, text, conf in detections:
        cleaned = (text or "").strip()
        if not cleaned:
            continue
        ys = [pt[1] for pt in bbox]
        xs = [pt[0] for pt in bbox]
        y_center = sum(ys) / len(ys)
        x_min = min(xs)
        height = max(ys) - min(ys)
        items.append(
            {
                "text": cleaned,
                "confidence": float(conf),
                "y": y_center,
                "x": x_min,
                "h": max(height, 10.0),
            }
        )

    if not items:
        return "", 0.0, []

    items.sort(key=lambda d: (d["y"], d["x"]))
    avg_h = sum(d["h"] for d in items) / len(items)
    line_threshold = max(12.0, avg_h * 0.6)

    lines: List[List[Dict[str, Any]]] = []
    current_line: List[Dict[str, Any]] = [items[0]]

    for item in items[1:]:
        if abs(item["y"] - current_line[-1]["y"]) <= line_threshold:
            current_line.append(item)
        else:
            lines.append(sorted(current_line, key=lambda d: d["x"]))
            current_line = [item]
    lines.append(sorted(current_line, key=lambda d: d["x"]))

    merged_lines = []
    low_conf_tokens = []
    total_conf = 0.0
    count = 0

    for line in lines:
        line_text = " ".join(tok["text"] for tok in line)
        merged_lines.append(line_text)
        for tok in line:
            total_conf += tok["confidence"]
            count += 1
            if tok["confidence"] < 0.60:
                low_conf_tokens.append(
                    {"text": tok["text"], "confidence": round(tok["confidence"], 3)}
                )

    avg_conf = round(total_conf / count, 3) if count else 0.0
    return "\n".join(merged_lines), avg_conf, low_conf_tokens


def extract_text_from_image(image_path: str) -> Dict[str, Any]:
    """
    Run OCR on a food label image and return extracted text, confidence metrics,
    low-confidence tokens, and image quality diagnostics.
    """
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Image not found: {image_path}")

    # Validate image can be opened by Pillow as a security & integrity check
    with Image.open(image_path) as pil_img:
        pil_img.verify()

    quality = assess_image_quality(image_path)
    rgb_img, enhanced_gray = preprocess_image_for_ocr(image_path)

    engine_used = "EasyOCR"
    try:
        # Try clean RGB upscaled first; also try enhanced grayscale and pick higher confidence
        det_rgb = _run_easyocr_on_array(rgb_img)
        text_rgb, conf_rgb, low_rgb = _merge_lines(det_rgb)

        # If RGB confidence or text length is low, also test enhanced gray
        if conf_rgb < 0.78 or len(text_rgb) < 40:
            det_gray = _run_easyocr_on_array(enhanced_gray)
            text_gray, conf_gray, low_gray = _merge_lines(det_gray)
            if (len(text_gray) > len(text_rgb) * 1.15 and conf_gray >= conf_rgb - 0.05) or (
                conf_gray > conf_rgb + 0.05 and len(text_gray) >= 15
            ):
                extracted_text, avg_conf, low_tokens = text_gray, conf_gray, low_gray
                engine_used = "EasyOCR + OpenCV CLAHE"
            else:
                extracted_text, avg_conf, low_tokens = text_rgb, conf_rgb, low_rgb
        else:
            extracted_text, avg_conf, low_tokens = text_rgb, conf_rgb, low_rgb

    except Exception as exc:
        logger.exception("EasyOCR failed on %s: %s", image_path, exc)
        return {
            "extracted_text": "",
            "ocr_confidence": 0.0,
            "low_confidence_tokens": [],
            "engine_used": "EasyOCR (Error)",
            "quality": quality,
            "ocr_error": str(exc),
        }

    return {
        "extracted_text": extracted_text,
        "ocr_confidence": avg_conf,
        "low_confidence_tokens": low_tokens,
        "engine_used": engine_used,
        "quality": quality,
        "ocr_error": None,
    }
