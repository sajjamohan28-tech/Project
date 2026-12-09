from datetime import datetime, timezone
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from models.database import db, login_manager


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(120), nullable=True)
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )

    allergies = db.relationship(
        "UserAllergy", back_populates="user", cascade="all, delete-orphan"
    )
    food_products = db.relationship(
        "FoodProduct", back_populates="user", cascade="all, delete-orphan"
    )
    personalized_alerts = db.relationship(
        "PersonalizedAlert", back_populates="user", cascade="all, delete-orphan"
    )

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def get_allergy_names(self) -> list[str]:
        return [a.allergen_name for a in self.allergies]


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


class UserAllergy(db.Model):
    __tablename__ = "user_allergies"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    allergen_name = db.Column(db.String(80), nullable=False)

    __table_args__ = (
        db.UniqueConstraint("user_id", "allergen_name", name="uq_user_allergen"),
    )

    user = db.relationship("User", back_populates="allergies")


class FoodProduct(db.Model):
    __tablename__ = "food_products"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_name = db.Column(db.String(180), nullable=True, default="Scanned Food Product")
    image_path = db.Column(db.String(500), nullable=False)
    extracted_text = db.Column(db.Text, nullable=False, default="")
    ingredients_text = db.Column(db.Text, nullable=True, default="")
    allergen_declaration_text = db.Column(db.Text, nullable=True, default="")
    precautionary_text = db.Column(db.Text, nullable=True, default="")
    nutrition_text = db.Column(db.Text, nullable=True, default="")
    ocr_confidence = db.Column(db.Float, nullable=False, default=0.0)
    ocr_engine_used = db.Column(db.String(80), nullable=False, default="EasyOCR")
    manually_corrected = db.Column(db.Boolean, nullable=False, default=False)
    overall_summary = db.Column(db.Text, nullable=True, default="")
    analysis_date = db.Column(
        db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )

    user = db.relationship("User", back_populates="food_products")
    ingredients = db.relationship(
        "Ingredient", back_populates="product", cascade="all, delete-orphan"
    )
    allergen_results = db.relationship(
        "AllergenResult", back_populates="product", cascade="all, delete-orphan"
    )
    inconsistencies = db.relationship(
        "Inconsistency", back_populates="product", cascade="all, delete-orphan"
    )
    personalized_alerts = db.relationship(
        "PersonalizedAlert", back_populates="product", cascade="all, delete-orphan"
    )


class Ingredient(db.Model):
    __tablename__ = "ingredients"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(
        db.Integer,
        db.ForeignKey("food_products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ingredient_name = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(120), nullable=False, default="Unclassified")

    product = db.relationship("FoodProduct", back_populates="ingredients")


class AllergenResult(db.Model):
    __tablename__ = "allergen_results"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(
        db.Integer,
        db.ForeignKey("food_products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    allergen_name = db.Column(db.String(80), nullable=False)
    detection_source = db.Column(db.String(100), nullable=False)
    confidence = db.Column(db.Float, nullable=False, default=0.0)
    matched_term = db.Column(db.String(200), nullable=True)

    product = db.relationship("FoodProduct", back_populates="allergen_results")


class Inconsistency(db.Model):
    __tablename__ = "inconsistencies"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(
        db.Integer,
        db.ForeignKey("food_products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    description = db.Column(db.Text, nullable=False)
    severity = db.Column(db.String(40), nullable=False, default="Medium")
    verification_status = db.Column(
        db.String(80), nullable=False, default="Possible Inconsistency"
    )
    allergen_name = db.Column(db.String(80), nullable=True)
    issue_type = db.Column(db.String(80), nullable=True)

    product = db.relationship("FoodProduct", back_populates="inconsistencies")
    evidence_sources = db.relationship(
        "EvidenceSource", back_populates="inconsistency", cascade="all, delete-orphan"
    )


class EvidenceSource(db.Model):
    __tablename__ = "evidence_sources"

    id = db.Column(db.Integer, primary_key=True)
    inconsistency_id = db.Column(
        db.Integer,
        db.ForeignKey("inconsistencies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_name = db.Column(db.String(200), nullable=False)
    source_url = db.Column(db.String(500), nullable=False)
    supporting_information = db.Column(db.Text, nullable=False)

    inconsistency = db.relationship("Inconsistency", back_populates="evidence_sources")


class PersonalizedAlert(db.Model):
    __tablename__ = "personalized_alerts"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id = db.Column(
        db.Integer,
        db.ForeignKey("food_products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    allergen_name = db.Column(db.String(80), nullable=False)
    alert_message = db.Column(db.Text, nullable=False)
    alert_level = db.Column(db.String(40), nullable=False, default="HIGH")
    explanation = db.Column(db.Text, nullable=True)

    user = db.relationship("User", back_populates="personalized_alerts")
    product = db.relationship("FoodProduct", back_populates="personalized_alerts")
