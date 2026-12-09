# LabelGuard AI — An Evidence-Grounded AI Framework for Food Label Inconsistency Detection and Personalized Allergen Alerts

A complete end-to-end full-stack AI web application built with **Flask**, **SQLite/SQLAlchemy**, **OpenCV**, **EasyOCR**, **NLP / Sentence Transformers / Scikit-learn**, and **ReportLab** to extract food label ingredients, identify hidden allergen derivatives, verify labeling inconsistencies against trusted regulatory evidence (FSSAI, USDA FoodData Central, US FDA FALCPA/FASTER, Codex Alimentarius), and generate personalized allergen alerts and downloadable PDF reports.

## Key Features

- **User Authentication & Profile Management**: Secure registration, login/logout, Werkzeug password hashing, and account management.
- **Personalized Allergy Profile**: Configurable tracking for 10 priority allergens (`Milk`, `Peanuts`, `Tree nuts`, `Soy`, `Wheat`, `Gluten`, `Eggs`, `Fish`, `Shellfish`, `Sesame`).
- **Food Label Image Upload & Sample Testing**: Supports JPG/JPEG/PNG validation (extension, size, Pillow integrity), image preview, and built-in sample food label images.
- **OpenCV + EasyOCR Pipeline**: Automatic upscaling, denoising, CLAHE contrast enhancement, blur/brightness quality diagnostics, OCR confidence scoring, and manual text correction with instant re-analysis.
- **Ingredient & Allergen NLP Engine**: Cleans OCR output, separates Ingredients / Declarations / Precautionary / Nutrition sections, handles spelling variations (`rapidfuzz`), classifies ingredients into food categories, and detects direct allergens, synonyms/derivatives (e.g., *Maida*, *Caseinate*, *Whey*, *Tahini*, *INS 322*, *Lysozyme*), and semantic matches (`sentence-transformers/all-MiniLM-L6-v2` with TF-IDF fallback).
- **Inconsistency Detection with Regulatory Nuance**: Flags missing declarations, hidden derivatives, conflicting `"free-from"` claims, ambiguous additives (e.g. unspecified `Lecithin`), and OCR uncertainty while accounting for exemptions (e.g. highly refined soybean/peanut oil) and jurisdiction differences (e.g. coconut under FDA vs FSSAI/EU).
- **Evidence-Grounded Verification**: Retrieves supporting information and official URLs from curated FSSAI, USDA, FDA, and Codex records (with optional live USDA FoodData Central API lookup). Distinguishes `Verified Fact`, `Possible Inconsistency`, `Uncertain Finding`, and `Evidence Not Found` — never fabricates citations.
- **Personalized Alerts & PDF Reports**: Prioritized `CRITICAL`, `HIGH`, `MODERATE`, and `INFO` alerts plus downloadable PDF analysis reports.

## Project Folder Structure

```text
food-label-ai/
├── app.py
├── config.py
├── requirements.txt
├── README.md
├── .env.example
├── models/
│   ├── database.py
│   └── entities.py
├── routes/
│   ├── auth.py
│   ├── dashboard.py
│   ├── upload.py
│   ├── analysis.py
│   ├── alerts.py
│   └── reports.py
├── ai_engine/
│   ├── ocr_engine.py
│   ├── text_preprocessing.py
│   ├── ingredient_extraction.py
│   ├── allergen_detection.py
│   ├── inconsistency_detection.py
│   ├── evidence_retrieval.py
│   ├── personalized_alerts.py
│   └── pipeline.py
├── datasets/
│   ├── allergens.json
│   ├── ingredient_synonyms.json
│   ├── evidence_kb.json
│   ├── create_sample_labels.py
│   └── sample_labels/
├── templates/
├── static/
│   ├── css/style.css
│   ├── js/main.js
│   ├── images/
│   └── uploads/
├── reports/
└── tests/
    └── test_app.py
```

## Setup & Installation

### 1. Open in VS Code
1. Open the workspace folder (`An Evidence-Grounded AI Framework for Food Label Inconsistency Detection and Personalized Allergen Alerts`) in VS Code (`File -> Open Folder...`).
2. Open the integrated terminal (`Ctrl + ~`).

### 2. Create and Activate Virtual Environment (Windows PowerShell)
> **Note for Windows**: Creating `.venv` at the workspace root keeps Python package paths well under Windows' 260-character `MAX_PATH` limit (required by PyTorch headers).
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install Dependencies
```powershell
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r food-label-ai\requirements.txt
```

### 4. Configure Environment Variables (Optional)
Copy `food-label-ai\.env.example` to `food-label-ai\.env` and customize `SECRET_KEY` if desired:
```powershell
Copy-Item food-label-ai\.env.example food-label-ai\.env
```

### 5. Generate Sample Food Label Images & Initialize Database
```powershell
python food-label-ai\datasets\create_sample_labels.py
```
The SQLite database (`food-label-ai/food_label_ai.db`) and all 8 relational tables are automatically created when the Flask application starts.

## Running the Application

```powershell
python food-label-ai\app.py
```
Open your browser and visit:
- **Local URL**: `http://127.0.0.1:5000`

> **First Run Note**: On the first OCR scan, EasyOCR caches its English recognition model weights inside `food-label-ai/models_cache/easyocr/`. SentenceTransformers optionally uses `all-MiniLM-L6-v2` (and automatically falls back to Scikit-learn TF-IDF semantic similarity if offline or if Windows path limits prevent Hugging Face snapshot caching).

## Running Tests

```powershell
pytest food-label-ai\tests\test_app.py -v
```

## Important Disclaimer & Limitations

- This application is an academic and decision-support tool. It **never** guarantees product safety or legal regulatory compliance.
- OCR accuracy depends on packaging photo clarity; always verify low-confidence extractions against the physical label.
- Live external USDA FoodData Central lookup is disabled by default (`ENABLE_LIVE_EVIDENCE_API=false`) so the application works reliably without external API keys; verified local regulatory and composition records are always available offline.
