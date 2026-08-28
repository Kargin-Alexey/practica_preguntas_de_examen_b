from __future__ import annotations

import json
import os
import re
import secrets
from datetime import timedelta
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
from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    event,
    func,
    insert,
    select,
    text,
    update,
)
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError


View = TypeVar("View", bound=Callable[..., Any])
MAX_PROGRESS_BYTES = 750_000
DEFAULT_SESSION_DAYS = 30
EXAM_TICKET_COUNT = 23
SCHEMA_NAME_PATTERN = re.compile(r"^[a-z_][a-z0-9_]*$")
metadata = MetaData()
users = Table(
    "users",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("username", String(64), nullable=False),
    Column("username_key", String(64), nullable=False, unique=True),
    Column("password_hash", Text, nullable=False),
    Column("created_at", DateTime, nullable=False, server_default=func.current_timestamp()),
)
user_progress = Table(
    "user_progress",
    metadata,
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("payload", Text().with_variant(LONGTEXT(), "mysql"), nullable=False),
    Column(
        "updated_at", DateTime, nullable=False, server_default=func.current_timestamp()
    ),
)


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    app = Flask(__name__)
    default_database = Path(app.instance_path) / "practica.sqlite3"
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("APP_SECRET", "dev-only-change-me"),
        DATABASE_URL=os.environ.get("DATABASE_URL")
        or database_url_from_path(os.environ.get("DATABASE_PATH", str(default_database))),
        DATABASE_SCHEMA=os.environ.get("DATABASE_SCHEMA"),
        PERMANENT_SESSION_LIFETIME=timedelta(
            days=int(os.environ.get("SESSION_DAYS", DEFAULT_SESSION_DAYS))
        ),
        SESSION_REFRESH_EACH_REQUEST=True,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get(
            "COOKIE_SECURE", "1" if os.environ.get("RAILWAY_ENVIRONMENT") else "0"
        ) == "1",
        MAX_CONTENT_LENGTH=1_000_000,
    )
    if test_config:
        app.config.update(test_config)

    if test_config and "DATABASE" in test_config and "DATABASE_URL" not in test_config:
        app.config["DATABASE_URL"] = database_url_from_path(test_config["DATABASE"])

    app.extensions["database_engine"] = make_engine(
        app.config["DATABASE_URL"], app.config.get("DATABASE_SCHEMA")
    )
    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db()

    @app.before_request
    def load_user_and_check_csrf() -> None:
        g.user = None
        user_id = session.get("user_id")
        if user_id:
            session.permanent = True
            g.user = get_db().execute(
                select(users.c.id, users.c.username, users.c.created_at).where(
                    users.c.id == user_id
                )
            ).mappings().first()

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

    @app.get("/simulacros")
    def exams() -> str:
        return render_template("exams.html", page="exams")

    @app.get("/simulacros/<int:ticket_number>")
    def exam(ticket_number: int) -> str:
        if not 1 <= ticket_number <= EXAM_TICKET_COUNT:
            abort(404)
        return render_template(
            "exam.html", page="exam", ticket_number=ticket_number
        )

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
                result = get_db().execute(
                    insert(users).values(
                        username=username,
                        username_key=username.casefold(),
                        password_hash=generate_password_hash(
                            password, method="pbkdf2:sha256:600000"
                        ),
                    )
                )
                user_id = int(result.inserted_primary_key[0])
                guest_progress = parse_guest_progress(request.form.get("guest_progress", ""))
                if guest_progress is not None:
                    save_progress(user_id, guest_progress)
                get_db().commit()
                session.clear()
                session.permanent = True
                session["user_id"] = user_id
                session["csrf_token"] = secrets.token_urlsafe(24)
                flash("Tu cuenta está lista. El progreso ya puede sincronizarse.", "success")
                return redirect(url_for("home"))
            except IntegrityError:
                get_db().rollback()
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
            select(users.c.id, users.c.username, users.c.password_hash).where(
                users.c.username_key == username.casefold()
            )
        ).mappings().first()
        if not user or not check_password_hash(user["password_hash"], password):
            flash("El usuario o la contraseña no coinciden.", "error")
            return render_template(
                "auth.html", page="login", mode="login", username=username
            ), 400

        session.clear()
        session.permanent = True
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
            select(user_progress.c.payload, user_progress.c.updated_at).where(
                user_progress.c.user_id == g.user["id"]
            )
        ).mappings().first()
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
        get_db().execute(select(1)).fetchone()
        return jsonify({"status": "ok"})

    return app


def database_url_from_path(path: str) -> str:
    database_path = Path(path).expanduser().resolve()
    database_path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{database_path}"


def normalize_database_url(url: str) -> str:
    if url.startswith("mysql://"):
        return "mysql+pymysql://" + url.removeprefix("mysql://")
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    return url


def make_engine(url: str, schema: str | None = None) -> Engine:
    normalized_url = normalize_database_url(url)
    engine = create_engine(normalized_url, pool_pre_ping=True)
    if schema and engine.dialect.name == "postgresql":
        if not SCHEMA_NAME_PATTERN.fullmatch(schema):
            raise ValueError("DATABASE_SCHEMA contiene un nombre inválido")
        quoted_schema = engine.dialect.identifier_preparer.quote_schema(schema)
        with engine.begin() as connection:
            connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {quoted_schema}"))
        engine = engine.execution_options(schema_translate_map={None: schema})
    if normalized_url.startswith("sqlite:"):
        event.listen(
            engine,
            "connect",
            lambda dbapi_connection, _: dbapi_connection.execute("PRAGMA foreign_keys=ON"),
        )
    return engine


def get_db() -> Connection:
    if "db" not in g:
        g.db = get_engine().connect()
    return g.db


def get_engine() -> Engine:
    from flask import current_app

    return current_app.extensions["database_engine"]


def close_db(_: BaseException | None = None) -> None:
    database = g.pop("db", None)
    if database is not None:
        database.close()


def init_db() -> None:
    metadata.create_all(get_engine())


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
    database = get_db()
    exists = database.execute(
        select(user_progress.c.user_id).where(user_progress.c.user_id == user_id)
    ).first()
    if exists:
        database.execute(
            update(user_progress)
            .where(user_progress.c.user_id == user_id)
            .values(payload=encoded, updated_at=func.current_timestamp())
        )
    else:
        database.execute(
            insert(user_progress).values(user_id=user_id, payload=encoded)
        )


def login_required(view: View) -> View:
    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if g.get("user") is None:
            return jsonify({"error": "Necesitás iniciar sesión."}), 401
        return view(*args, **kwargs)

    return wrapped  # type: ignore[return-value]
