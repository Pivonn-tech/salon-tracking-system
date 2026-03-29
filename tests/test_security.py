import pytest

from app import bcrypt, create_app
from models import User, db


def _build_app(tmp_path, monkeypatch, env="development", csrf_enabled=True):
    db_path = tmp_path / "test.db"
    if db_path.exists():
        db_path.unlink()
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("FLASK_ENV", env)
    app = create_app()
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=csrf_enabled)
    with app.app_context():
        db.drop_all()
        db.create_all()
    return app


@pytest.fixture(autouse=True)
def cleanup_db():
    yield


def test_login_requires_csrf(tmp_path, monkeypatch):
    app = _build_app(tmp_path, monkeypatch, csrf_enabled=True)

    with app.test_client() as client:
        response = client.post(
            "/login",
            data={"email": "staff@example.com", "password": "Wrong@123"},
        )
        assert response.status_code == 400


def test_register_requires_csrf(tmp_path, monkeypatch):
    app = _build_app(tmp_path, monkeypatch, csrf_enabled=True)

    with app.test_client() as client:
        response = client.post(
            "/register",
            data={
                "username": "newuser",
                "email": "new@example.com",
                "password": "Strong@123",
                "confirm_password": "Strong@123",
            },
        )
        assert response.status_code == 400


def test_self_registration_is_staff_only(tmp_path, monkeypatch):
    app = _build_app(tmp_path, monkeypatch, env="development", csrf_enabled=False)

    with app.test_client() as client:
        response = client.post(
            "/register",
            data={
                "username": "normaluser",
                "email": "normal@example.com",
                "password": "Strong@123",
                "confirm_password": "Strong@123",
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

    with app.app_context():
        user = User.query.filter_by(email="normal@example.com").first()
        assert user is not None
        assert user.role == "staff"


def test_login_lockout_after_repeated_failures(tmp_path, monkeypatch):
    app = _build_app(tmp_path, monkeypatch, csrf_enabled=False)

    with app.app_context():
        user = User(
            username="staff",
            email="staff@example.com",
            password_hash=bcrypt.generate_password_hash("Strong@123").decode("utf-8"),
            role="staff",
        )
        db.session.add(user)
        db.session.commit()

    with app.test_client() as client:
        for _ in range(5):
            response = client.post(
                "/login",
                data={"email": "staff@example.com", "password": "Wrong@123"},
                follow_redirects=True,
            )
            assert response.status_code == 200

        locked = client.post(
            "/login",
            data={"email": "staff@example.com", "password": "Wrong@123"},
            follow_redirects=True,
        )
        assert locked.status_code == 200
        assert b"Too many failed logins" in locked.data


def _create_user(username, email, role):
    user = User(
        username=username,
        email=email,
        password_hash=bcrypt.generate_password_hash("Strong@123").decode("utf-8"),
        role=role,
    )
    db.session.add(user)
    db.session.commit()
    return user


def _login(client, email):
    response = client.post(
        "/login",
        data={"email": email, "password": "Strong@123"},
        follow_redirects=True,
    )
    assert response.status_code == 200


def test_rbac_staff_forbidden_on_admin_routes(tmp_path, monkeypatch):
    app = _build_app(tmp_path, monkeypatch, csrf_enabled=False)

    with app.app_context():
        _create_user("staffuser", "staffuser@example.com", "staff")

    with app.test_client() as client:
        _login(client, "staffuser@example.com")
        assert client.get("/services/new").status_code == 403
        assert client.get("/customers/new").status_code == 403
        assert client.get("/location/manage").status_code == 403
        assert client.get("/transactions/new").status_code == 403


def test_rbac_staff_allowed_on_view_routes(tmp_path, monkeypatch):
    app = _build_app(tmp_path, monkeypatch, csrf_enabled=False)

    with app.app_context():
        _create_user("staffview", "staffview@example.com", "staff")

    with app.test_client() as client:
        _login(client, "staffview@example.com")
        assert client.get("/dashboard").status_code == 200
        assert client.get("/services").status_code == 200
        assert client.get("/customers").status_code == 200
        assert client.get("/transactions").status_code == 200
        assert client.get("/location").status_code == 200
