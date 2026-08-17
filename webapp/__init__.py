from __future__ import annotations

import json
import os
import secrets
import sqlite3
from functools import wraps
from pathlib import Path
from typing import Any, Callable, TypeVar

from flask import (
    Flask,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash


View = TypeVar("View", bound=Callable[..., Any])
MAX_PROGRESS_BYTES = 750_000


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    app = Flask(__name__)
    default_database = Path(app.instance_path) / "practica.sqlite3"
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("APP_SECRET", "dev-only-change-me"),
        DATABASE=os.environ.get("DATABASE_PATH", str(default_database)),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
        MAX_CONTENT_LENGTH=1_000_000,
    )
    if test_config:
        app.config.update(test_config)

    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db()

    @app.before_request
    def load_user_and_check_csrf() -> None:
        g.user = None
        user_id = session.get("user_id")
        if user_id:
            g.user = get_db().execute(
                "SELECT id, username, created_at FROM users WHERE id = ?", (user_id,)
            ).fetchone()

        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            expected = session.get("csrf_token")
            supplied = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
            if not expected or not supplied or not secrets.compare_digest(expected, supplied):
                abort(400, "Solicitud inválida. Recargá la página e intentá de nuevo.")

    @app.context_processor
    def template_context() -> dict[str, Any]:
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(24)
        return {
            "current_user": g.get("user"),
            "csrf_token": session["csrf_token"],
        }

    @app.get("/")
    def home() -> str:
        return render_template("home.html", page="home")

    @app.get("/practica")
    def practice() -> str:
        return render_template("practice.html", page="practice")

    @app.get("/temas")
    def topics() -> str:
        return render_template("topics.html", page="topics")

    @app.get("/temas/<slug>")
    def topic_detail(slug: str) -> str:
        return render_template("topic_detail.html", page="topics", topic_slug=slug)

    @app.get("/perfil")
    def profile() -> str:
        return render_template("profile.html", page="profile")

    @app.get("/acerca")
    def about() -> str:
        return render_template("about.html", page="about")

    @app.route("/registro", methods=["GET", "POST"])
    def register() -> Any:
        if request.method == "GET":
            return render_template("auth.html", page="register", mode="register")

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        error = validate_credentials(username, password)
        if not error:
            try:
                cursor = get_db().execute(
                    "INSERT INTO users (username, username_key, password_hash) VALUES (?, ?, ?)",
                    (
                        username,
                        username.casefold(),
                        generate_password_hash(password, method="pbkdf2:sha256:600000"),
                    ),
                )
                user_id = int(cursor.lastrowid)
                guest_progress = parse_guest_progress(request.form.get("guest_progress", ""))
                if guest_progress is not None:
                    save_progress(user_id, guest_progress)
                get_db().commit()
                session.clear()
                session["user_id"] = user_id
                session["csrf_token"] = secrets.token_urlsafe(24)
                flash("Tu cuenta está lista. El progreso ya puede sincronizarse.", "success")
                return redirect(url_for("home"))
            except sqlite3.IntegrityError:
                error = "Ese usuario ya existe. Probá con otro."

        flash(error, "error")
        return render_template(
            "auth.html", page="register", mode="register", username=username
        ), 400

    @app.route("/ingresar", methods=["GET", "POST"])
    def login() -> Any:
        if request.method == "GET":
            return render_template("auth.html", page="login", mode="login")

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT id, username, password_hash FROM users WHERE username_key = ?",
            (username.casefold(),),
        ).fetchone()
        if not user or not check_password_hash(user["password_hash"], password):
            flash("El usuario o la contraseña no coinciden.", "error")
            return render_template(
                "auth.html", page="login", mode="login", username=username
            ), 400

        session.clear()
        session["user_id"] = int(user["id"])
        session["csrf_token"] = secrets.token_urlsafe(24)
        flash(f"Hola, {user['username']}.", "success")
        return redirect(url_for("home"))

    @app.post("/salir")
    def logout() -> Any:
        session.clear()
        return redirect(url_for("home"))

    @app.get("/api/progress")
    @login_required
    def get_progress() -> Any:
        row = get_db().execute(
            "SELECT payload, updated_at FROM user_progress WHERE user_id = ?",
            (g.user["id"],),
        ).fetchone()
        return jsonify(
            {
                "progress": json.loads(row["payload"]) if row else None,
                "updatedAt": row["updated_at"] if row else None,
            }
        )

    @app.put("/api/progress")
    @login_required
    def put_progress() -> Any:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Formato de progreso inválido."}), 400
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        if len(encoded.encode("utf-8")) > MAX_PROGRESS_BYTES:
            return jsonify({"error": "El progreso supera el tamaño permitido."}), 413
        if payload.get("version") != 1 or not isinstance(payload.get("stats", {}), dict):
            return jsonify({"error": "Versión de progreso inválida."}), 400
        save_progress(int(g.user["id"]), payload)
        get_db().commit()
        return jsonify({"ok": True})

    @app.get("/health")
    def health() -> Any:
        get_db().execute("SELECT 1").fetchone()
        return jsonify({"status": "ok"})

    return app


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        connection = sqlite3.connect(
            current_app_config("DATABASE"), detect_types=sqlite3.PARSE_DECLTYPES
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        g.db = connection
    return g.db


def current_app_config(key: str) -> Any:
    from flask import current_app

    return current_app.config[key]


def close_db(_: BaseException | None = None) -> None:
    database = g.pop("db", None)
    if database is not None:
        database.close()


def init_db() -> None:
    database = get_db()
    database.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            username_key TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS user_progress (
            user_id INTEGER PRIMARY KEY,
            payload TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username_key
            ON users(username_key);
        """
    )
    database.commit()


def validate_credentials(username: str, password: str) -> str | None:
    if not username or not password:
        return "Ingresá un usuario y una contraseña."
    if len(username) > 64 or len(password) > 256:
        return "El usuario o la contraseña son demasiado largos."
    return None


def parse_guest_progress(raw_value: str) -> dict[str, Any] | None:
    if not raw_value or len(raw_value.encode("utf-8")) > MAX_PROGRESS_BYTES:
        return None
    try:
        value = json.loads(raw_value)
    except json.JSONDecodeError:
        return None
    if isinstance(value, dict) and value.get("version") == 1:
        return value
    return None


def save_progress(user_id: int, payload: dict[str, Any]) -> None:
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    get_db().execute(
        """
        INSERT INTO user_progress (user_id, payload, updated_at)
        VALUES (?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(user_id) DO UPDATE SET
            payload = excluded.payload,
            updated_at = CURRENT_TIMESTAMP
        """,
        (user_id, encoded),
    )


def login_required(view: View) -> View:
    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if g.get("user") is None:
            return jsonify({"error": "Necesitás iniciar sesión."}), 401
        return view(*args, **kwargs)

    return wrapped  # type: ignore[return-value]
