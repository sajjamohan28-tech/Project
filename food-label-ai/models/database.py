from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please sign in to access this page."
login_manager.login_message_category = "warning"


def init_db(app):
    """Initialize SQLAlchemy and create database tables."""
    db.init_app(app)
    login_manager.init_app(app)

    from models import entities  # noqa: F401

    with app.app_context():
        db.create_all()
