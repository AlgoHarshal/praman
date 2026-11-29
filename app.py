import hmac
import json
import logging
import os
import secrets
import uuid
import math
import time
from collections import deque
from functools import wraps
from pathlib import Path
from threading import Lock
from urllib.parse import urlparse

from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    Response,
    request,
    send_from_directory,
    session,
    url_for,
)
from PIL import Image, UnidentifiedImageError
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from services.db import close_db, get_db, init_db
from services.render import build_certificate_context, render_document
from services.themes import load_registry
from services.events import events_api
from services.brochure import brochure_api
from services.certificates import certificates_api
from services.verification import verification_api
from services.history import history_api


IMAGE_FIELDS = {
    "logo_dark": ("logo_dark_path", "logos"),
    "logo_light": ("logo_light_path", "logos"),
    "logo_right": ("logo_right_path", "logos"),
    "accreditation_banner": ("accreditation_banner_path", "logos"),
    "principal_sign": ("principal_sign_path", "signatures"),
    "hod_sign": ("hod_sign_path", "signatures"),
}
ALLOWED_IMAGE_TYPES = {".png": "PNG", ".jpg": "JPEG"}


def login_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(**kwargs)

    return wrapped_view


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    database_path = Path(app.config["DATABASE"])
    if not database_path.is_absolute():
        app.config["DATABASE"] = str(Path(app.root_path) / database_path)

    debug_requested = os.getenv("FLASK_DEBUG", "").lower() in {"1", "true", "yes", "on"}
    if debug_requested:
        app.logger.warning("FLASK_DEBUG is set; app.py will not enable debug mode or the reloader.")

    base_host = urlparse(app.config["BASE_URL"]).hostname
    if base_host in {"localhost", "127.0.0.1"}:
        app.logger.warning(
            "BASE_URL points to localhost; certificate QR codes will not be reachable "
            "from other devices."
        )

    app.teardown_appcontext(close_db)
    app.register_blueprint(events_api)
    app.register_blueprint(brochure_api)
    app.register_blueprint(certificates_api)
    app.register_blueprint(verification_api)
    app.register_blueprint(history_api)

    with app.app_context():
        init_db()
        _seed_database(app)
        if base_host not in {"localhost", "127.0.0.1"}:
            if app.debug or debug_requested:
                raise RuntimeError("Refusing public startup: debug mode is enabled.")
            secret = app.config.get("SECRET_KEY") or ""
            if secret == "dev-secret-key" or len(secret) < 32:
                raise RuntimeError("Refusing public startup: SECRET_KEY must be non-default and at least 32 characters.")
            admin = get_db().execute("SELECT password_hash FROM users WHERE username='admin'").fetchone()
            if admin and check_password_hash(admin["password_hash"], "change-me"):
                raise RuntimeError("Refusing public startup: change the admin password from change-me.")

    @app.context_processor
    def shared_template_context():
        institution = get_db().execute(
            "SELECT * FROM institution WHERE id = 1"
        ).fetchone()
        return {
            "csrf_token": _csrf_token,
            "institution": institution,
            "allow_signup": app.config["ALLOW_SIGNUP"],
        }

    @app.before_request
    def guard_public_requests():
        host = request.host.split(":", 1)[0].lower()
        suffixes = [part.strip().lower() for part in app.config["PUBLIC_HOST_SUFFIXES"].split(",") if part.strip()]
        public = any(host.endswith(suffix) for suffix in suffixes) or "Cf-Ray" in request.headers
        if not public:
            return None
        path = request.path
        allowed = (
            (path == "/healthz" and request.method in {"GET", "HEAD"})
            or path.startswith("/verify")
            or (path.startswith("/static/") and request.method in {"GET", "HEAD"})
        )
        if allowed and path.startswith("/verify") and path != "/verify":
            request.environ["praman.public_verify"] = True
        return None if allowed else Response("Not found", status=404, mimetype="text/plain")

    verify_requests = {}
    verify_lock = Lock()

    @app.before_request
    def limit_verification_requests():
        if not request.path.startswith("/verify"):
            return None
        now = time.monotonic()
        address = request.remote_addr or "unknown"
        with verify_lock:
            timestamps = verify_requests.setdefault(address, deque())
            while timestamps and now - timestamps[0] >= 60:
                timestamps.popleft()
            limit = app.config["VERIFY_RATE_LIMIT"]
            if len(timestamps) >= limit:
                retry = max(1, math.ceil(60 - (now - timestamps[0]))) if timestamps else 60
                return Response("Too many verification requests.", status=429, mimetype="text/plain",
                                headers={"Retry-After": str(retry)})
            timestamps.append(now)
        return None

    @app.after_request
    def secure_verification_responses(response):
        if request.path.startswith("/verify"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.before_request
    def require_api_login():
        if request.path.startswith("/verify"):
            return None
        if request.path.startswith(("/api/", "/events/", "/brochure/", "/certificates/", "/jobs/")) and "user_id" not in session:
            if request.path.startswith("/api/"):
                return {"error": "Login required."}, 401
            return redirect(url_for("login"))

    @app.before_request
    def check_csrf():
        if request.environ.get("praman.public_verify"):
            return None
        if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
            return None
        expected = session.get("csrf_token", "")
        supplied = request.form.get("csrf_token") or request.headers.get(
            "X-CSRF-Token", ""
        )
        if not expected or not supplied or not hmac.compare_digest(expected, supplied):
            abort(400, description="Invalid or missing CSRF token.")
        return None

    @app.route("/healthz", methods=["GET", "HEAD"])
    def healthz():
        return Response("ok", mimetype="text/plain", headers={"Cache-Control": "no-store"})

    @app.route("/")
    def index():
        if "user_id" in session:
            return redirect(url_for("dashboard"))
        return redirect(url_for("login"))

    @app.route("/login", methods=("GET", "POST"))
    def login():
        if "user_id" in session:
            return redirect(url_for("dashboard"))
        error = None
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            user = get_db().execute(
                "SELECT * FROM users WHERE username = ?", (username,)
            ).fetchone()
            if user is None or not check_password_hash(user["password_hash"], password):
                error = "Incorrect username or password."
            else:
                session.clear()
                session["user_id"] = user["id"]
                session["username"] = user["username"]
                session["csrf_token"] = secrets.token_urlsafe(32)
                return redirect(url_for("dashboard"))
        return render_template("login.html", error=error)

    @app.post("/logout")
    @login_required
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.route("/signup", methods=("GET", "POST"))
    def signup():
        if not app.config["ALLOW_SIGNUP"]:
            abort(404)
        error = None
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            if len(username) < 3:
                error = "Username must be at least 3 characters."
            elif len(password) < 8:
                error = "Password must be at least 8 characters."
            else:
                try:
                    connection = get_db()
                    connection.execute(
                        "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'staff')",
                        (username, generate_password_hash(password)),
                    )
                    connection.commit()
                except Exception as exc:
                    if "UNIQUE constraint failed: users.username" not in str(exc):
                        raise
                    error = "That username is already in use."
                else:
                    flash("Account created. You can now log in.")
                    return redirect(url_for("login"))
        return render_template("signup.html", error=error)

    @app.route("/institution", methods=("GET", "POST"))
    @login_required
    def institution_profile():
        connection = get_db()
        current = connection.execute(
            "SELECT * FROM institution WHERE id = 1"
        ).fetchone()
        error = None
        if request.method == "POST":
            pending_uploads = []
            try:
                for field, (column, folder) in IMAGE_FIELDS.items():
                    upload = request.files.get(field)
                    if upload and upload.filename:
                        extension = Path(upload.filename).suffix.lower()
                        expected_format = ALLOWED_IMAGE_TYPES.get(extension)
                        if expected_format is None:
                            raise ValueError(
                                f"{field.replace('_', ' ').title()} must be a PNG or JPG image."
                            )
                        upload.stream.seek(0, os.SEEK_END)
                        size = upload.stream.tell()
                        upload.stream.seek(0)
                        if size > 2 * 1024 * 1024:
                            raise ValueError(
                                f"{field.replace('_', ' ').title()} must be 2 MB or smaller."
                            )
                        try:
                            with Image.open(upload.stream) as image:
                                actual_format = image.format
                                image.verify()
                        except (UnidentifiedImageError, OSError, SyntaxError):
                            raise ValueError(
                                f"{field.replace('_', ' ').title()} is not a valid image."
                            ) from None
                        finally:
                            upload.stream.seek(0)
                        if actual_format != expected_format:
                            raise ValueError(
                                f"{field.replace('_', ' ').title()} contents do not match its extension."
                            )
                        pending_uploads.append((upload, column, folder, extension))

                values = {
                    field: request.form.get(field, "").strip()
                    for field in (
                        "college_name",
                        "affiliation",
                        "address",
                        "department",
                        "principal_name",
                        "hod_name",
                        "hod_designation",
                        "principal_designation",
                        "chairman_name",
                    )
                }
                if not values["college_name"] or not values["department"]:
                    raise ValueError("College name and department are required.")

                image_paths = {}
                for upload, column, folder, extension in pending_uploads:
                    relative_path = Path("data") / "uploads" / folder / f"{uuid.uuid4()}{extension}"
                    destination = Path(app.root_path) / relative_path
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    upload.save(destination)
                    image_paths[column] = relative_path.as_posix()

                assignments = [f"{column} = ?" for column in values]
                parameters = list(values.values())
                assignments.extend(f"{column} = ?" for column in image_paths)
                parameters.extend(image_paths.values())
                assignments.append("updated_at = datetime('now')")
                parameters.append(1)
                connection.execute(
                    f"UPDATE institution SET {', '.join(assignments)} WHERE id = ?",
                    parameters,
                )
                connection.commit()
                flash("Institution profile updated.")
                return redirect(url_for("institution_profile"))
            except ValueError as exc:
                error = str(exc)
        return render_template("institution.html", current=current, error=error)

    @app.get("/uploads/<path:filename>")
    @login_required
    def uploaded_file(filename):
        return send_from_directory(Path(app.root_path) / "data" / "uploads", filename)

    @app.get("/dashboard")
    @login_required
    def dashboard():
        return render_template("dashboard.html", active_tab="dashboard")

    @app.get("/brochure")
    @login_required
    def brochure():
        events = get_db().execute("SELECT id,title,start_date,end_date FROM events ORDER BY start_date DESC,id DESC").fetchall()
        from services.eventtext import date_range
        display_events = [{**dict(event), "date_range": date_range(event["start_date"], event["end_date"])[0]} for event in events]
        return render_template("brochure.html", active_tab="brochure", events=display_events)

    @app.get("/certificates")
    @login_required
    def certificates():
        return render_template("certificates.html", active_tab="certificates",
                               events=get_db().execute("SELECT id,title FROM events ORDER BY start_date DESC,id DESC").fetchall(),
                               selected_event=request.args.get("event", type=int), themes=list(load_registry().values()),
                               local_base_url=any(host in app.config["BASE_URL"] for host in ("localhost", "127.0.0.1")))

    @app.get("/dev/cert")
    def dev_certificate():
        if os.getenv("FLASK_ENV") == "production":
            abort(404)
        registry = load_registry()
        theme = registry.get(request.args.get("theme", "academic"))
        if theme is None:
            abort(404)
        from tempfile import TemporaryDirectory
        from PIL import ImageDraw

        with TemporaryDirectory(prefix="praman-dev-") as directory:
            logo = Path(directory) / "logo.png"
            image = Image.new("RGB", (240, 240), "white")
            draw = ImageDraw.Draw(image)
            draw.ellipse((25, 25, 215, 215), fill="#5980A6")
            draw.text((83, 105), "BIT", fill="white")
            image.save(logo)
            banner = Path(directory) / "accreditation.png"
            banner_image = Image.new("RGB", (1000, 90), "white")
            banner_draw = ImageDraw.Draw(banner_image)
            banner_draw.rectangle((2, 2, 998, 88), outline="#5980A6", width=3)
            banner_draw.text((315, 35), "ACCREDITED INSTITUTION", fill="#1D1F20")
            banner_image.save(banner)
            institution = dict(get_db().execute("SELECT * FROM institution WHERE id = 1").fetchone())
            institution["logo_dark_path"] = institution["logo_dark_path"] or str(logo)
            institution["logo_light_path"] = institution["logo_light_path"] or str(logo)
            institution["accreditation_banner_path"] = institution["accreditation_banner_path"] or str(banner)
            event = {"title": request.args.get("title", "Cloud Computing and Security"),
                     "event_type": request.args.get("type", "workshop"),
                     "department": institution["department"], "start_date": request.args.get("start", "2026-09-28"),
                     "end_date": request.args.get("end", "2026-09-30"), "venue": "Main Auditorium",
                     "cert_outcome": request.args.get("outcome", "The workshop contributed to outcome-based learning by enhancing awareness of cloud computing concepts and AWS-based application development.")}
            participant = {"name": request.args.get("name", "Ananya R Sharma"),
                           "usn": "1BI23IS001", "email": "", "department": event["department"]}
            cert = {"cert_no": "PRM-DEV-0001", "cert_type": request.args.get("ctype", "participation"),
                    "issued_on": "2026-03-14", "verify_url": app.config["BASE_URL"] + "/verify/dev"}
            context = build_certificate_context(event, participant, cert, theme, institution)
            try:
                pdf = render_document(f"themes/{theme['id']}/certificate/01.html", context,
                                      Path(app.root_path).as_uri() + "/")
            finally:
                if context["qr_url"]:
                    Path(context["qr_url"].removeprefix("file://")).unlink(missing_ok=True)
        return Response(pdf, mimetype="application/pdf")

    return app


def _csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def _seed_database(app):
    connection = get_db()
    if connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        connection.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'admin')",
            (
                app.config["ADMIN_USER"],
                generate_password_hash(app.config["ADMIN_PASS"]),
            ),
        )
    if connection.execute("SELECT COUNT(*) FROM institution").fetchone()[0] == 0:
        seed_path = Path(app.root_path) / "data" / "institution.json"
        seed = json.loads(seed_path.read_text(encoding="utf-8"))
        columns = ", ".join(("id", *seed.keys()))
        placeholders = ", ".join("?" for _ in range(len(seed) + 1))
        connection.execute(
            f"INSERT INTO institution ({columns}) VALUES ({placeholders})",
            (1, *seed.values()),
        )
    connection.commit()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        application = create_app()
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
    application.run(debug=False, use_reloader=False)
