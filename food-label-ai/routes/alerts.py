from flask import Blueprint, jsonify, render_template
from flask_login import login_required, current_user
from models.entities import PersonalizedAlert

alerts_bp = Blueprint("alerts", __name__)


@alerts_bp.route("/alerts")
@login_required
def view_alerts():
    alerts = (
        PersonalizedAlert.query.filter_by(user_id=current_user.id)
        .order_by(PersonalizedAlert.id.desc())
        .all()
    )
    return render_template("alerts.html", alerts=alerts)


@alerts_bp.route("/api/alerts")
@login_required
def api_alerts():
    alerts = (
        PersonalizedAlert.query.filter_by(user_id=current_user.id)
        .order_by(PersonalizedAlert.id.desc())
        .limit(50)
        .all()
    )
    return jsonify(
        [
            {
                "id": a.id,
                "product_id": a.product_id,
                "allergen_name": a.allergen_name,
                "alert_level": a.alert_level,
                "alert_message": a.alert_message,
                "explanation": a.explanation,
            }
            for a in alerts
        ]
    )
