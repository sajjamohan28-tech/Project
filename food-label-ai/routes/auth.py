from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from models.database import db
from models.entities import User

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        full_name = (request.form.get("full_name") or "").strip()
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        if not username or not email or not password:
            flash("Username, email, and password are required.", "danger")
            return render_template("register.html"), 400

        if len(username) < 3:
            flash("Username must be at least 3 characters long.", "danger")
            return render_template("register.html"), 400

        if len(password) < 6:
            flash("Password must be at least 6 characters long.", "danger")
            return render_template("register.html"), 400

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("register.html"), 400

        if User.query.filter((User.username == username) | (User.email == email)).first():
            flash("A user with that username or email already exists.", "danger")
            return render_template("register.html"), 409

        user = User(username=username, email=email, full_name=full_name or username)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        login_user(user)
        flash("Account created successfully! Please configure your allergy profile.", "success")
        return redirect(url_for("dashboard.allergy_profile"))

    return render_template("register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))

    if request.method == "POST":
        identifier = (request.form.get("identifier") or "").strip()
        password = request.form.get("password") or ""
        remember = bool(request.form.get("remember"))

        if not identifier or not password:
            flash("Please enter your username/email and password.", "danger")
            return render_template("login.html"), 400

        user = User.query.filter(
            (User.username == identifier) | (User.email == identifier.lower())
        ).first()

        if user is None or not user.check_password(password):
            flash("Invalid username/email or password.", "danger")
            return render_template("login.html"), 401

        login_user(user, remember=remember)
        flash(f"Welcome back, {user.full_name or user.username}!", "success")
        next_page = request.args.get("next")
        if next_page and next_page.startswith("/"):
            return redirect(next_page)
        return redirect(url_for("dashboard.dashboard"))

    return render_template("login.html")


@auth_bp.route("/logout", methods=["POST", "GET"])
@login_required
def logout():
    logout_user()
    flash("You have been logged out securely.", "info")
    return redirect(url_for("dashboard.index"))


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        new_password = request.form.get("new_password") or ""

        if not email:
            flash("Email address cannot be empty.", "danger")
            return redirect(url_for("auth.profile"))

        existing_email = User.query.filter(
            User.email == email, User.id != current_user.id
        ).first()
        if existing_email:
            flash("That email is already registered to another account.", "danger")
            return redirect(url_for("auth.profile"))

        current_user.full_name = full_name or current_user.username
        current_user.email = email

        if new_password:
            if len(new_password) < 6:
                flash("New password must be at least 6 characters long.", "danger")
                return redirect(url_for("auth.profile"))
            current_user.set_password(new_password)

        db.session.commit()
        flash("Profile updated successfully.", "success")
        return redirect(url_for("auth.profile"))

    return render_template("profile.html")
