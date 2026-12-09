import os
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


class Config:
    """Application configuration loaded from environment variables with safe local defaults."""

    SECRET_KEY = os.environ.get("SECRET_KEY") or os.urandom(32).hex()
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{os.path.join(BASE_DIR, 'food_label_ai.db')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
    SAMPLE_LABELS_FOLDER = os.path.join(BASE_DIR, "datasets", "sample_labels")
    REPORTS_FOLDER = os.path.join(BASE_DIR, "reports")
    DATASETS_FOLDER = os.path.join(BASE_DIR, "datasets")
    MODEL_CACHE_FOLDER = os.path.join(BASE_DIR, "models_cache")

    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_CONTENT_LENGTH", 10 * 1024 * 1024))  # 10 MB
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg"}

    HF_EMBEDDING_MODEL = os.environ.get(
        "HF_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
    )
    ENABLE_LIVE_EVIDENCE_API = (
        os.environ.get("ENABLE_LIVE_EVIDENCE_API", "false").lower() == "true"
    )
    USDA_API_KEY = os.environ.get("USDA_API_KEY", "DEMO_KEY")

    SUPPORTED_ALLERGENS = [
        "Milk",
        "Peanuts",
        "Tree nuts",
        "Soy",
        "Wheat",
        "Gluten",
        "Eggs",
        "Fish",
        "Shellfish",
        "Sesame",
    ]


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
