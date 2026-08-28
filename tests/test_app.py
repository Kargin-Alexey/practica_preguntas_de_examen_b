from __future__ import annotations

import json

import pytest
from sqlalchemy import select
from werkzeug.security import check_password_hash

from webapp import (
    create_app,
    get_db,
    normalize_database_url,
    user_progress,
    users,
)


@pytest.fixture()
def app(tmp_path):
    return create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "DATABASE": str(tmp_path / "test.sqlite3"),
        }
    )


@pytest.fixture()
def client(app):
    return app.test_client()


def csrf(client) -> str:
    with client.session_transaction() as session:
        return session["csrf_token"]


def test_public_pages_load(client):
    for path in [
        "/", "/practica", "/simulacros", "/simulacros/1", "/temas",
        "/perfil", "/acerca", "/registro", "/ingresar",
    ]:
        response = client.get(path)
        assert response.status_code == 200
        assert b"Pr" in response.data


def test_unknown_exam_ticket_is_not_found(client):
    assert client.get("/simulacros/0").status_code == 404
    assert client.get("/simulacros/24").status_code == 404


def test_registration_hashes_password_and_imports_guest_progress(app, client):
    client.get("/registro")
    progress = {
        "version": 1,
        "stats": {"1": {"shown": 1, "mistakes": 0, "correctStreak": 1}},
        "totalAnswered": 1,
        "favoriteIds": [1, 12],
    }
    response = client.post(
        "/registro",
        data={
            "csrf_token": csrf(client),
            "username": "mate",
            "password": "ruta",
            "guest_progress": json.dumps(progress),
        },
    )
    assert response.status_code == 302
    assert "Expires=" in response.headers["Set-Cookie"]
    with client.session_transaction() as browser_session:
        assert browser_session.permanent is True
    with app.app_context():
        user = get_db().execute(
            select(users).where(users.c.username_key == "mate")
        ).mappings().first()
        assert user is not None
        assert user["password_hash"] != "ruta"
        assert check_password_hash(user["password_hash"], "ruta")
        saved = get_db().execute(
            select(user_progress.c.payload).where(
                user_progress.c.user_id == user["id"]
            )
        ).mappings().first()
        assert json.loads(saved["payload"])["totalAnswered"] == 1
        assert json.loads(saved["payload"])["favoriteIds"] == [1, 12]


def test_login_and_progress_sync(client):
    client.get("/registro")
    client.post(
        "/registro",
        data={"csrf_token": csrf(client), "username": "alex", "password": "123"},
    )
    payload = {"version": 1, "stats": {}, "totalAnswered": 7, "favoriteIds": [42]}
    response = client.put(
        "/api/progress",
        json=payload,
        headers={"X-CSRF-Token": csrf(client)},
    )
    assert response.status_code == 200
    assert client.get("/api/progress").get_json()["progress"]["totalAnswered"] == 7
    assert client.get("/api/progress").get_json()["progress"]["favoriteIds"] == [42]

    client.post("/salir", data={"csrf_token": csrf(client)})
    client.get("/ingresar")
    response = client.post(
        "/ingresar",
        data={"csrf_token": csrf(client), "username": "ALEX", "password": "123"},
    )
    assert response.status_code == 302
    assert client.get("/api/progress").get_json()["progress"]["totalAnswered"] == 7
    assert client.get("/api/progress").get_json()["progress"]["favoriteIds"] == [42]


def test_progress_requires_login(client):
    assert client.get("/api/progress").status_code == 401


def test_health(client):
    assert client.get("/health").get_json() == {"status": "ok"}


@pytest.mark.parametrize(
    ("source", "normalized"),
    [
        ("mysql://host/db", "mysql+pymysql://host/db"),
        ("postgres://host/db", "postgresql+psycopg://host/db"),
        ("postgresql://host/db", "postgresql+psycopg://host/db"),
        ("sqlite:///db.sqlite3", "sqlite:///db.sqlite3"),
    ],
)
def test_database_urls_use_explicit_drivers(source, normalized):
    assert normalize_database_url(source) == normalized


def test_login_creates_a_permanent_session(client):
    client.get("/registro")
    client.post(
        "/registro",
        data={"csrf_token": csrf(client), "username": "larga", "password": "ruta"},
    )
    client.post("/salir", data={"csrf_token": csrf(client)})
    client.get("/ingresar")

    response = client.post(
        "/ingresar",
        data={"csrf_token": csrf(client), "username": "larga", "password": "ruta"},
    )

    assert response.status_code == 302
    assert "Expires=" in response.headers["Set-Cookie"]
    with client.session_transaction() as browser_session:
        assert browser_session.permanent is True
