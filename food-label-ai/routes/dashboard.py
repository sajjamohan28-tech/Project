from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from config import Config
from models.database import db
from models.entities import (
    UserAllergy,
    FoodProduct,
    AllergenResult,
    Inconsistency,
    PersonalizedAlert,
    EvidenceSource,
)
from ai_engine.evidence_retrieval import load_evidence_kb

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))
    return render_template("auth_landing.html", supported_allergens=Config.SUPPORTED_ALLERGENS)


@dashboard_bp.route("/home")
def home():
    return render_template("index.html", supported_allergens=Config.SUPPORTED_ALLERGENS)


@dashboard_bp.route("/dashboard")
@login_required
def dashboard():
    products = (
        FoodProduct.query.filter_by(user_id=current_user.id)
        .order_by(FoodProduct.analysis_date.desc())
        .all()
    )
    product_ids = [p.id for p in products]

    total_products = len(products)
    total_allergens = (
        AllergenResult.query.filter(AllergenResult.product_id.in_(product_ids)).count()
        if product_ids
        else 0
    )
    total_inconsistencies = (
        Inconsistency.query.filter(Inconsistency.product_id.in_(product_ids)).count()
        if product_ids
        else 0
    )
    total_alerts = PersonalizedAlert.query.filter(
        PersonalizedAlert.user_id == current_user.id,
        PersonalizedAlert.alert_level.in_(["CRITICAL", "HIGH", "MODERATE"]),
    ).count()

    user_allergies = current_user.get_allergy_names()
    recent_products = products[:5]
    recent_alerts = (
        PersonalizedAlert.query.filter(
            PersonalizedAlert.user_id == current_user.id,
            PersonalizedAlert.alert_level.in_(["CRITICAL", "HIGH", "MODERATE"]),
        )
        .order_by(PersonalizedAlert.id.desc())
        .limit(5)
        .all()
    )

    return render_template(
        "dashboard.html",
        total_products=total_products,
        total_allergens=total_allergens,
        total_inconsistencies=total_inconsistencies,
        total_alerts=total_alerts,
        user_allergies=user_allergies,
        recent_products=recent_products,
        recent_alerts=recent_alerts,
    )


@dashboard_bp.route("/allergy-profile", methods=["GET", "POST"])
@login_required
def allergy_profile():
    if request.method == "POST":
        selected = request.form.getlist("allergens")
        valid_allergens = [
            a for a in selected if a in Config.SUPPORTED_ALLERGENS
        ]

        UserAllergy.query.filter_by(user_id=current_user.id).delete()
        for allergen in valid_allergens:
            db.session.add(
                UserAllergy(user_id=current_user.id, allergen_name=allergen)
            )
        db.session.commit()
        flash(
            f"Saved {len(valid_allergens)} allergen(s) to your personalized profile.",
            "success",
        )
        return redirect(url_for("dashboard.allergy_profile"))

    saved_allergies = set(current_user.get_allergy_names())
    return render_template(
        "allergy_profile.html",
        supported_allergens=Config.SUPPORTED_ALLERGENS,
        saved_allergies=saved_allergies,
    )


@dashboard_bp.route("/history")
@login_required
def history():
    products = (
        FoodProduct.query.filter_by(user_id=current_user.id)
        .order_by(FoodProduct.analysis_date.desc())
        .all()
    )
    return render_template("history.html", products=products)


@dashboard_bp.route("/evidence")
@login_required
def evidence():
    products = (
        FoodProduct.query.filter_by(user_id=current_user.id)
        .order_by(FoodProduct.analysis_date.desc())
        .all()
    )
    product_ids = [p.id for p in products]

    user_inconsistencies = (
        Inconsistency.query.filter(Inconsistency.product_id.in_(product_ids))
        .order_by(Inconsistency.id.desc())
        .all()
        if product_ids
        else []
    )
    kb_records = load_evidence_kb()
    return render_template(
        "evidence.html",
        inconsistencies=user_inconsistencies,
        kb_records=kb_records,
    )
