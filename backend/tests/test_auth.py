"""Accounts: sign up, log in, tokens, log out, delete (GET/POST /api/auth/...).

Sign up needs a unique email and a password of at least 8 characters; the
password is stored only as a bcrypt hash; a user can log in, log out and delete
the account, which removes all of its data.
"""

from datetime import timedelta

import jwt
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.auth import ALGORITHM, now
from app.config import settings
from app.models import User, UserSession

EMAIL, PASSWORD = "ana@example.com", "parola-sigura"


def register(client, email=EMAIL, password=PASSWORD):
    return client.post("/api/auth/register", json={"email": email, "password": password})


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def account(client):
    """A registered user; the client holds its refresh cookie."""
    response = register(client)
    assert response.status_code == 201, response.text
    return response.json()


# --- sign up ---------------------------------------------------------------------------


def test_sign_up_logs_in_and_sets_an_httponly_refresh_cookie(client, account):
    assert account["user"]["email"] == EMAIL
    assert account["token_type"] == "bearer"
    assert account["expires_in"] == 15 * 60
    assert "refresh_token" not in account
    cookie = client.cookies.jar
    assert any(c.name == "refresh_token" for c in cookie)


def test_sign_up_sets_cookie_flags(client):
    header = register(client).headers["set-cookie"].lower()

    assert "httponly" in header
    assert "samesite=strict" in header
    assert "path=/api/auth" in header
    max_age = int(header.split("max-age=")[1].split(";")[0])
    assert 604_790 <= max_age <= 604_800  # 7 days, minus the time to answer


def test_password_is_stored_only_as_a_bcrypt_hash(client, account, db_session: Session):
    user = db_session.scalar(select(User))

    assert user.password_hash.startswith("$2b$")
    assert PASSWORD not in user.password_hash


def test_email_is_unique_ignoring_case(client, account):
    response = register(client, email="  ANA@Example.com ")

    assert response.status_code == 409


@pytest.mark.parametrize("password", ["scurta", "1234567"])
def test_password_needs_at_least_8_characters(client, password):
    assert register(client, password=password).status_code == 422


def test_password_longer_than_bcrypt_reads_is_refused(client):
    assert register(client, password="ă" * 37).status_code == 422  # 74 bytes


@pytest.mark.parametrize("email", ["", "ana", "ana@", "ana@example", "a b@example.com"])
def test_email_must_look_like_an_email(client, email):
    assert register(client, email=email).status_code == 422


# --- log in ----------------------------------------------------------------------------


def test_log_in_with_the_right_password(client, account):
    client.cookies.clear()

    response = client.post("/api/auth/login", json={"email": "Ana@Example.com", "password": PASSWORD})

    assert response.status_code == 200
    assert response.json()["user"]["email"] == EMAIL


@pytest.mark.parametrize("email,password", [(EMAIL, "parola-gresita"), ("nimeni@example.com", PASSWORD)])
def test_wrong_password_or_unknown_email_get_the_same_answer(client, account, email, password):
    response = client.post("/api/auth/login", json={"email": email, "password": password})

    assert response.status_code == 401
    assert response.json()["detail"] == "E-mail sau parolă greșită."


# --- access token ------------------------------------------------------------------------


def test_me_with_the_access_token(client, account):
    response = client.get("/api/auth/me", headers=bearer(account["access_token"]))

    assert response.status_code == 200
    assert response.json()["email"] == EMAIL


def test_me_without_a_token_is_unauthorized(client):
    assert client.get("/api/auth/me").status_code == 401


def test_access_token_lasts_15_minutes(client, account):
    payload = jwt.decode(account["access_token"], settings.jwt_secret, algorithms=[ALGORITHM])

    assert payload["exp"] - payload["iat"] == 15 * 60


def test_expired_access_token_is_refused(client, account):
    payload = jwt.decode(account["access_token"], settings.jwt_secret, algorithms=[ALGORITHM])
    payload["exp"] = now() - timedelta(seconds=1)
    expired = jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)

    assert client.get("/api/auth/me", headers=bearer(expired)).status_code == 401


def test_token_signed_with_another_key_is_refused(client, account):
    payload = jwt.decode(account["access_token"], settings.jwt_secret, algorithms=[ALGORITHM])
    forged = jwt.encode(payload, "another-secret-of-sufficient-length-0123456789", algorithm=ALGORITHM)

    assert client.get("/api/auth/me", headers=bearer(forged)).status_code == 401


# --- refresh and the 7-day session -----------------------------------------------------------


def test_refresh_gives_a_new_access_token_and_replaces_the_refresh_cookie(client, account):
    old_cookie = client.cookies.get("refresh_token")

    response = client.post("/api/auth/refresh")

    assert response.status_code == 200
    assert client.get("/api/auth/me", headers=bearer(response.json()["access_token"])).status_code == 200
    assert client.cookies.get("refresh_token") != old_cookie


def test_an_old_refresh_token_stops_working_after_a_refresh(client, account):
    old_cookie = client.cookies.get("refresh_token")
    client.post("/api/auth/refresh")

    client.cookies.clear()
    client.cookies.set("refresh_token", old_cookie)
    response = client.post("/api/auth/refresh")

    assert response.status_code == 401


def test_session_ends_after_7_days_and_needs_a_new_login(client, account, db_session: Session):
    session = db_session.scalar(select(UserSession))
    assert timedelta(days=7) - (session.expires_at - session.created_at) < timedelta(seconds=5)
    db_session.execute(update(UserSession).values(expires_at=now() - timedelta(seconds=1)))

    assert client.post("/api/auth/refresh").status_code == 401
    assert client.get("/api/auth/me", headers=bearer(account["access_token"])).status_code == 401


def test_refreshing_does_not_extend_the_session(client, account, db_session: Session):
    before = db_session.scalar(select(UserSession.expires_at))
    client.post("/api/auth/refresh")
    db_session.expire_all()

    assert db_session.scalar(select(UserSession.expires_at)) == before


def test_refresh_without_a_cookie_is_unauthorized(client):
    assert client.post("/api/auth/refresh").status_code == 401


# --- log out ------------------------------------------------------------------------------


def test_log_out_ends_the_session_at_once(client, account):
    response = client.post("/api/auth/logout")

    assert response.status_code == 204
    # the access token is still within its 15 minutes, but its session is gone
    assert client.get("/api/auth/me", headers=bearer(account["access_token"])).status_code == 401
    assert client.post("/api/auth/refresh").status_code == 401


def test_log_out_ends_only_this_browsers_session(client, account):
    other = client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD}).json()
    # the client now holds the second session's cookie: log that one out
    client.post("/api/auth/logout")

    assert client.get("/api/auth/me", headers=bearer(account["access_token"])).status_code == 200
    assert client.get("/api/auth/me", headers=bearer(other["access_token"])).status_code == 401


# --- delete the account -----------------------------------------------------------------------


def test_delete_account_removes_the_user_and_all_sessions(client, account, db_session: Session):
    client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD})  # a second session

    response = client.request(
        "DELETE", "/api/auth/me", json={"password": PASSWORD}, headers=bearer(account["access_token"])
    )

    assert response.status_code == 204
    assert db_session.scalar(select(func.count()).select_from(User)) == 0
    assert db_session.scalar(select(func.count()).select_from(UserSession)) == 0
    assert client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD}).status_code == 401


def test_delete_account_needs_the_password(client, account, db_session: Session):
    response = client.request(
        "DELETE", "/api/auth/me", json={"password": "parola-gresita"}, headers=bearer(account["access_token"])
    )

    assert response.status_code == 403
    assert db_session.scalar(select(func.count()).select_from(User)) == 1


def test_delete_account_needs_to_be_logged_in(client):
    assert client.request("DELETE", "/api/auth/me", json={"password": PASSWORD}).status_code == 401
