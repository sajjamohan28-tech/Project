import io
import os
import sys
import pytest
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app
from config import TestConfig
from models.database import db
from models.entities import User, UserAllergy, FoodProduct
from ai_engine.pipeline import run_text_analysis_pipeline
from ai_engine.evidence_retrieval import retrieve_evidence_for_inconsistency
from ai_engine.ocr_engine import extract_text_from_image
from datasets.create_sample_labels import generate_all_samples


@pytest.fixture
def app(tmp_path):
    class LocalTestConfig(TestConfig):
        UPLOAD_FOLDER = str(tmp_path / "uploads")
        REPORTS_FOLDER = str(tmp_path / "reports")

    application = create_app(LocalTestConfig)
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def _register_and_login(client, username="alice", email="alice@example.com", password="password123"):
    resp = client.post(
        "/register",
        data={
            "full_name": "Alice Tester",
            "username": username,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
        follow_redirects=True,
    )
    return resp


def test_01_registration_and_login(client):
    """Test Scenario 1: First page links to /login and /register; registration, logout, and login succeed."""
    landing = client.get("/")
    assert landing.status_code == 200
    assert b'href="/login"' in landing.data
    assert b'href="/register"' in landing.data
    assert b"Login to Account" in landing.data
    assert b"Register New Account" in landing.data

    assert client.get("/login").status_code == 200
    assert client.get("/register").status_code == 200

    resp = _register_and_login(client)
    assert resp.status_code == 200
    assert b"Personalized Allergy Profile" in resp.data

    # Authenticated user visiting "/" redirects to dashboard
    auth_landing = client.get("/", follow_redirects=True)
    assert auth_landing.status_code == 200
    assert b"Welcome, Alice Tester" in auth_landing.data

    logout_resp = client.get("/logout", follow_redirects=True)
    assert logout_resp.status_code == 200
    assert b"logged out securely" in logout_resp.data
    assert b'href="/login"' in logout_resp.data

    login_resp = client.post(
        "/login",
        data={"identifier": "alice", "password": "password123"},
        follow_redirects=True,
    )
    assert login_resp.status_code == 200
    assert b"Welcome, Alice Tester" in login_resp.data


def test_02_invalid_login_credentials(client):
    """Test Scenario 2: Invalid login credentials return 401 and error flash."""
    _register_and_login(client)
    client.get("/logout")

    resp = client.post(
        "/login",
        data={"identifier": "alice", "password": "wrongpassword"},
        follow_redirects=True,
    )
    assert resp.status_code == 401
    assert b"Invalid username/email or password" in resp.data


def test_03_allergy_profile_persistence(client, app):
    """Verify personalized allergy selections are saved to SQLite."""
    _register_and_login(client)
    resp = client.post(
        "/allergy-profile",
        data={"allergens": ["Milk", "Peanuts", "Sesame"]},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Saved 3 allergen(s)" in resp.data

    with app.app_context():
        user = User.query.filter_by(username="alice").first()
        saved = sorted(user.get_allergy_names())
        assert saved == ["Milk", "Peanuts", "Sesame"]


def test_04_invalid_image_upload(client):
    """Test Scenario 4: Invalid image extension and corrupt image payload rejected cleanly."""
    _register_and_login(client)

    # Unsupported extension (.txt)
    resp_ext = client.post(
        "/upload",
        data={"label_image": (io.BytesIO(b"not an image"), "notes.txt")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp_ext.status_code == 400
    assert b"Invalid file format" in resp_ext.data

    # Corrupt PNG bytes
    resp_corrupt = client.post(
        "/upload",
        data={"label_image": (io.BytesIO(b"corrupted bytes"), "bad.png")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp_corrupt.status_code == 400
    assert b"Invalid or corrupted image file" in resp_corrupt.data


def test_05_sample_upload_and_ocr_extraction(client, app):
    """Test Scenarios 3 & 5: Successful label image upload, EasyOCR text extraction, and DB storage."""
    generate_all_samples()
    _register_and_login(client)
    client.post("/allergy-profile", data={"allergens": ["Milk", "Soy"]})

    sample_path = os.path.join(
        app.config["SAMPLE_LABELS_FOLDER"], "choco_biscuit_inconsistency.png"
    )
    with open(sample_path, "rb") as f:
        img_bytes = f.read()

    resp = client.post(
        "/upload",
        data={"label_image": (io.BytesIO(img_bytes), "choco_biscuit.png")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Overall Analysis Summary" in resp.data
    assert b"Personalized Allergen Alerts" in resp.data

    with app.app_context():
        product = FoodProduct.query.first()
        assert product is not None
        assert len(product.extracted_text) > 30
        assert product.ocr_confidence > 0.3


def test_06_07_08_ingredients_allergens_and_missing_declaration():
    """Test Scenarios 6, 7, 8: Ingredient parsing, allergen synonyms, and missing declaration detection."""
    label_text = (
        "Choco Crunch Biscuits\n"
        "Ingredients: Refined Wheat Flour (Maida), Sugar, Palm Oil, Whey Powder, "
        "Sodium Caseinate, Soy Lecithin, Salt.\n"
        "Contains: Wheat.\n"
        "May contain peanuts."
    )
    result = run_text_analysis_pipeline(
        raw_text=label_text,
        user_allergies=["Milk", "Peanuts"],
        ocr_confidence=0.95,
        use_transformer=False,
    )

    ing_names = [i["ingredient_name"] for i in result["ingredients"]]
    assert any("Maida" in name for name in ing_names)
    assert any("Whey Powder" in name for name in ing_names)

    detected_allergens = {f["allergen_name"] for f in result["allergen_analysis"]["all_findings"]}
    assert {"Wheat", "Gluten", "Milk", "Soy", "Peanuts"}.issubset(detected_allergens)

    # Milk and Soy are in ingredients but missing from "Contains: Wheat."
    inc_allergens = {inc.get("allergen_name") for inc in result["inconsistencies"]}
    assert "Milk" in inc_allergens
    assert "Soy" in inc_allergens


def test_09_evidence_retrieval_and_no_fabrication():
    """Test Scenario 9: Evidence retrieval returns real FSSAI/USDA/FDA sources and 'Evidence not found' when unmatched."""
    ev_milk = retrieve_evidence_for_inconsistency(
        {
            "allergen_name": "Milk",
            "issue_type": "missing_declaration",
            "severity": "High",
            "description": "Whey powder missing from allergen declaration.",
        }
    )
    assert ev_milk["verification_status"] == "Verified Fact"
    assert len(ev_milk["sources"]) >= 1
    assert any("FSSAI" in s["source_name"] or "USDA" in s["source_name"] for s in ev_milk["sources"])

    # Unrelated novel term with no matching record should not fabricate citations
    ev_none = retrieve_evidence_for_inconsistency(
        {
            "allergen_name": "UnknownExoticCompoundXYZ",
            "issue_type": "unknown_issue_xyz",
            "severity": "Low",
            "description": "Zqxwvy hypothetical unverified compound.",
        }
    )
    assert ev_none["verification_status"] == "Evidence Not Found"
    assert ev_none["sources"][0]["source_name"] == "Evidence not found"


def test_10_11_personalized_alerts_match_and_no_match():
    """Test Scenarios 10 & 11: High-priority alerts on match, and safe INFO notice on no-allergen-match."""
    # Match scenario (Tahini -> Sesame + May contain tree nuts)
    sesame_text = (
        "Mediterranean Hummus\n"
        "Ingredients: Chickpeas, Tahini, Olive Oil, Garlic, Salt.\n"
        "May contain tree nuts."
    )
    res_match = run_text_analysis_pipeline(
        raw_text=sesame_text,
        user_allergies=["Sesame", "Tree nuts"],
        ocr_confidence=0.92,
        use_transformer=False,
    )
    levels_by_allergen = {a["allergen_name"]: a["alert_level"] for a in res_match["alerts"]}
    assert levels_by_allergen.get("Sesame") == "CRITICAL"
    assert levels_by_allergen.get("Tree nuts") == "MODERATE"

    # No-match scenario
    fruit_text = (
        "Mango Apple Strip\n"
        "Ingredients: Mango Puree, Apple Puree, Cane Sugar, Fruit Pectin, Citric Acid."
    )
    res_nomatch = run_text_analysis_pipeline(
        raw_text=fruit_text,
        user_allergies=["Milk", "Peanuts"],
        ocr_confidence=0.95,
        use_transformer=False,
    )
    assert len(res_nomatch["alerts"]) == 1
    assert res_nomatch["alerts"][0]["alert_level"] == "INFO"
    assert "No matches found" in res_nomatch["alerts"][0]["alert_message"]


def test_12_manual_reanalyze_and_pdf_report_generation(client, app):
    """Test Scenario 12: Manual text re-analysis and downloadable PDF report generation."""
    generate_all_samples()
    _register_and_login(client)
    client.post("/allergy-profile", data={"allergens": ["Gluten", "Tree nuts"]})

    sample_path = os.path.join(
        app.config["SAMPLE_LABELS_FOLDER"], "gluten_free_conflict_bar.png"
    )
    with open(sample_path, "rb") as f:
        client.post(
            "/upload",
            data={"label_image": (io.BytesIO(f.read()), "bar.png")},
            content_type="multipart/form-data",
        )

    with app.app_context():
        product = FoodProduct.query.first()
        pid = product.id

    # Manual edit & re-analyze
    re_resp = client.post(
        f"/results/{pid}/reanalyze",
        data={
            "corrected_text": (
                "Gluten-Free Oat Bar\n"
                "Ingredients: Rolled Oats, Barley Malt Extract, Almonds, Honey.\n"
                "Contains: Tree nuts (Almonds)."
            )
        },
        follow_redirects=True,
    )
    assert re_resp.status_code == 200
    assert b"Manually Verified Text" in re_resp.data

    # Download PDF report
    pdf_resp = client.get(f"/reports/{pid}/download")
    assert pdf_resp.status_code == 200
    assert pdf_resp.content_type == "application/pdf"
    assert pdf_resp.data[:4] == b"%PDF"
