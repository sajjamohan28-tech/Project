import os
from flask import Flask, render_template, send_from_directory, abort
from config import Config
from models.database import init_db
from routes import auth_bp, dashboard_bp, upload_bp, analysis_bp, alerts_bp, reports_bp


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(app.config["REPORTS_FOLDER"], exist_ok=True)
    os.makedirs(app.config["SAMPLE_LABELS_FOLDER"], exist_ok=True)

    init_db(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(upload_bp)
    app.register_blueprint(analysis_bp)
    app.register_blueprint(alerts_bp)
    app.register_blueprint(reports_bp)

    @app.route("/sample-images/<path:filename>")
    def serve_sample_image(filename: str):
        folder = app.config["SAMPLE_LABELS_FOLDER"]
        if not os.path.isfile(os.path.join(folder, filename)):
            abort(404)
        return send_from_directory(folder, filename)

    @app.errorhandler(413)
    def file_too_large(_err):
        return (
            render_template(
                "error.html",
                code=413,
                message="Uploaded image exceeds the maximum allowed size (10 MB).",
            ),
            413,
        )

    @app.errorhandler(404)
    def not_found(_err):
        return (
            render_template(
                "error.html",
                code=404,
                message="The requested page or analysis record was not found.",
            ),
            404,
        )

    return app


app = create_app()

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("PORT", 5000)),
        debug=os.environ.get("FLASK_DEBUG", "1") == "1",
    )
