from routes.auth import auth_bp
from routes.dashboard import dashboard_bp
from routes.upload import upload_bp
from routes.analysis import analysis_bp
from routes.alerts import alerts_bp
from routes.reports import reports_bp

__all__ = [
    "auth_bp",
    "dashboard_bp",
    "upload_bp",
    "analysis_bp",
    "alerts_bp",
    "reports_bp",
]
