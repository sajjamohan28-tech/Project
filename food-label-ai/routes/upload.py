import os
import shutil
import uuid
from PIL import Image
from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    flash,
    request,
    current_app,
)
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename

from config import Config
from ai_engine.pipeline import analyze_image_and_save

upload_bp = Blueprint("upload", __name__)


def _allowed_file(filename: str) -> bool:
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in Config.ALLOWED_EXTENSIONS
    )


def _list_sample_labels() -> list[dict]:
    folder = current_app.config["SAMPLE_LABELS_FOLDER"]
    if not os.path.isdir(folder):
        return []
    samples = []
    for fname in sorted(os.listdir(folder)):
        if _allowed_file(fname):
            label_title = os.path.splitext(fname)[0].replace("_", " ").title()
            samples.append({"filename": fname, "title": label_title})
    return samples


@upload_bp.route("/upload", methods=["GET", "POST"])
@login_required
def upload_label():
    samples = _list_sample_labels()

    if request.method == "POST":
        if "label_image" not in request.files:
            flash("No file field submitted.", "danger")
            return render_template("upload.html", samples=samples), 400

        file = request.files["label_image"]
        if not file or not file.filename:
            flash("Please choose a food label image to upload.", "danger")
            return render_template("upload.html", samples=samples), 400

        if not _allowed_file(file.filename):
            flash("Invalid file format. Only JPG, JPEG, and PNG images are allowed.", "danger")
            return render_template("upload.html", samples=samples), 400

        os.makedirs(current_app.config["UPLOAD_FOLDER"], exist_ok=True)
        safe_name = secure_filename(file.filename)
        unique_name = f"{current_user.id}_{uuid.uuid4().hex[:10]}_{safe_name}"
        abs_path = os.path.join(current_app.config["UPLOAD_FOLDER"], unique_name)
        file.save(abs_path)

        # Validate file size (>0 and <= MAX_CONTENT_LENGTH) and image integrity via Pillow
        try:
            file_size = os.path.getsize(abs_path)
            if file_size == 0 or file_size > current_app.config["MAX_CONTENT_LENGTH"]:
                raise ValueError("Image size is empty or exceeds the 10 MB limit.")
            with Image.open(abs_path) as img:
                img.verify()
        except Exception as exc:
            if os.path.exists(abs_path):
                os.remove(abs_path)
            flash(f"Invalid or corrupted image file: {exc}", "danger")
            return render_template("upload.html", samples=samples), 400

        rel_path = f"uploads/{unique_name}"
        try:
            product = analyze_image_and_save(
                user=current_user,
                abs_image_path=abs_path,
                rel_image_path=rel_path,
            )
        except Exception as exc:
            flash(f"Analysis failed: {exc}", "danger")
            return render_template("upload.html", samples=samples), 500

        flash("Food label analyzed successfully!", "success")
        return redirect(url_for("analysis.view_results", product_id=product.id))

    return render_template("upload.html", samples=samples)


@upload_bp.route("/upload/sample/<path:filename>", methods=["POST"])
@login_required
def analyze_sample(filename: str):
    safe_name = secure_filename(filename)
    sample_path = os.path.join(current_app.config["SAMPLE_LABELS_FOLDER"], safe_name)
    if not os.path.isfile(sample_path) or not _allowed_file(safe_name):
        flash("Requested sample food label was not found.", "danger")
        return redirect(url_for("upload.upload_label"))

    os.makedirs(current_app.config["UPLOAD_FOLDER"], exist_ok=True)
    dest_name = f"{current_user.id}_sample_{uuid.uuid4().hex[:8]}_{safe_name}"
    dest_abs = os.path.join(current_app.config["UPLOAD_FOLDER"], dest_name)
    shutil.copy2(sample_path, dest_abs)

    rel_path = f"uploads/{dest_name}"
    try:
        product = analyze_image_and_save(
            user=current_user,
            abs_image_path=dest_abs,
            rel_image_path=rel_path,
        )
    except Exception as exc:
        flash(f"Sample analysis failed: {exc}", "danger")
        return redirect(url_for("upload.upload_label"))

    flash(f"Sample label '{safe_name}' analyzed successfully!", "success")
    return redirect(url_for("analysis.view_results", product_id=product.id))
