"""Offline authentication and security tests."""
from datetime import timedelta

from models import User
from utils.security import create_access_token, hash_password, verify_password, verify_token


def test_register_normalizes_uppercase_email_and_allows_login(client, db_session):
    """Büyük harfli e-posta ile kayıt olan kullanıcı küçük harfe normalize edilip giriş yapabilmelidir."""
    register_resp = client.post(
        "/api/auth/register",
        json={
            "username": "CineFan_01",
            "email": "UpperCase.User@Example.COM",
            "password": "ValidPass123",
        },
    )
    assert register_resp.status_code == 200
    body = register_resp.json()
    assert body["user"]["username"] == "cinefan_01"
    assert body["user"]["email"] == "uppercase.user@example.com"
    assert body["access_token"]

    # Veritabanında küçük harfle saklandığını doğrula
    saved = db_session.query(User).filter(User.username == "cinefan_01").first()
    assert saved is not None
    assert saved.email == "uppercase.user@example.com"

    # Hem büyük hem küçük harfli e-posta ile giriş başarılı olmalı
    login_lower = client.post(
        "/api/auth/login",
        json={"username": "uppercase.user@example.com", "password": "ValidPass123"},
    )
    assert login_lower.status_code == 200

    login_upper = client.post(
        "/api/auth/login",
        json={"username": "UPPERCASE.USER@EXAMPLE.COM", "password": "ValidPass123"},
    )
    assert login_upper.status_code == 200


def test_register_rejects_weak_password(client):
    """Büyük harf veya rakam içermeyen zayıf şifre 400 ile reddedilmelidir."""
    resp = client.post(
        "/api/auth/register",
        json={
            "username": "weakuser",
            "email": "weak@example.com",
            "password": "alllowercasepassword",
        },
    )
    assert resp.status_code == 400
    assert "büyük harf" in resp.json()["detail"].lower()

    resp_no_digit = client.post(
        "/api/auth/register",
        json={
            "username": "weakuser2",
            "email": "weak2@example.com",
            "password": "NoDigitsHere",
        },
    )
    assert resp_no_digit.status_code == 400
    assert "rakam" in resp_no_digit.json()["detail"].lower()


def test_turkish_utf8_password_over_72_bytes_hashes_and_verifies(client):
    """72 byte'ı aşan Türkçe UTF-8 şifreler (çok baytlı karakterler dahil) kırılmadan hash'lenip doğrulanmalıdır."""
    # Her 'Ş', 'ğ', 'ü', 'ç', 'ö', 'ı' 2 byte tutar; 45+ karakter > 72 UTF-8 byte olur
    long_tr_password = "ŞifreĞüçlüÇiçekÖrnek123" * 4 + "A9"
    assert len(long_tr_password.encode("utf-8")) > 72

    hashed = hash_password(long_tr_password)
    assert verify_password(long_tr_password, hashed) is True
    assert verify_password("YanlışŞifre123", hashed) is False

    # 72. byte'ın çok baytlı Türkçe karakterin tam ortasına denk geldiği kenar durumu
    boundary_password = ("A" * 71) + "ğ1aB"
    assert len(boundary_password.encode("utf-8")) > 72
    boundary_hash = hash_password(boundary_password)
    assert verify_password(boundary_password, boundary_hash) is True

    # Endpoint üzerinden kayıt + giriş akışı
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "turkce_sifre",
            "email": "turkce@example.com",
            "password": long_tr_password,
        },
    )
    assert reg.status_code == 200

    login = client.post(
        "/api/auth/login",
        json={"username": "turkce_sifre", "password": long_tr_password},
    )
    assert login.status_code == 200


def test_login_with_username_email_and_wrong_password(client, create_user):
    """Kullanıcı adı ve e-posta ile giriş başarılı, hatalı şifre 401 dönmelidir."""
    create_user(username="alice", email="alice@example.com", password="SecretPass1")

    ok_username = client.post(
        "/api/auth/login",
        json={"username": "alice", "password": "SecretPass1"},
    )
    assert ok_username.status_code == 200
    assert ok_username.json()["user"]["username"] == "alice"

    ok_email = client.post(
        "/api/auth/login",
        json={"username": "alice@example.com", "password": "SecretPass1"},
    )
    assert ok_email.status_code == 200

    wrong_pass = client.post(
        "/api/auth/login",
        json={"username": "alice", "password": "WrongPassword1"},
    )
    assert wrong_pass.status_code == 401


def test_auth_me_valid_lowercase_bearer_and_invalid_tokens(client, create_user, make_token):
    """/api/auth/me geçerli ve küçük harf bearer token'ları kabul etmeli; eksik/bozuk/süresi dolmuş token'larda 401 dönmelidir."""
    user = create_user(username="meuser", email="me@example.com")
    valid_token = make_token(user.id, email=user.email)

    # Standart Bearer
    resp_ok = client.get("/api/auth/me", headers={"Authorization": f"Bearer {valid_token}"})
    assert resp_ok.status_code == 200
    assert resp_ok.json()["id"] == user.id
    assert resp_ok.json()["username"] == "meuser"

    # Küçük harf bearer (case-insensitive)
    resp_lower = client.get("/api/auth/me", headers={"Authorization": f"bearer {valid_token}"})
    assert resp_lower.status_code == 200
    assert resp_lower.json()["id"] == user.id

    # Eksik Authorization header -> 401
    assert client.get("/api/auth/me").status_code == 401

    # Hatalı scheme -> 401
    assert (
        client.get("/api/auth/me", headers={"Authorization": f"Basic {valid_token}"}).status_code
        == 401
    )

    # Bozuk token -> 401
    assert (
        client.get("/api/auth/me", headers={"Authorization": "Bearer not.a.valid.jwt"}).status_code
        == 401
    )

    # Sayısal olmayan sub claim -> verify_token None ve 401
    non_numeric_token = create_access_token({"sub": "not-an-int"})
    assert verify_token(non_numeric_token) is None
    assert (
        client.get("/api/auth/me", headers={"Authorization": f"Bearer {non_numeric_token}"}).status_code
        == 401
    )

    # Süresi dolmuş token -> 401
    expired_token = make_token(user.id, expires_delta=timedelta(minutes=-5))
    assert (
        client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_token}"}).status_code
        == 401
    )


def test_google_login_new_user_and_existing_email_linking(client, db_session, create_user, monkeypatch):
    """Mock'lu Google OAuth: yeni kullanıcı oluşturmalı ve aynı e-posta varsa IntegrityError yerine google_id bağlamalıdır."""
    # 1. Yeni Google kullanıcısı oluşturma
    def fake_verify_new(_token, _request, _client_id):
        return {
            "sub": "google-sub-new-100",
            "email": "New.Google@Example.COM",
            "name": "New Google",
            "picture": "https://example.com/pic-new.png",
        }

    monkeypatch.setattr("routers.auth.id_token.verify_oauth2_token", fake_verify_new)

    resp_new = client.post("/api/auth/google", json={"token": "fake-google-id-token"})
    assert resp_new.status_code == 200
    token_new = resp_new.json()["access_token"]
    assert verify_token(token_new) is not None

    created = db_session.query(User).filter(User.google_id == "google-sub-new-100").first()
    assert created is not None
    assert created.email == "new.google@example.com"
    assert created.picture == "https://example.com/pic-new.png"

    # 2. Aynı email ile şifre kayıtlı mevcut kullanıcıya google_id ve eksik picture bağlama
    existing = create_user(
        username="existing_email_user",
        email="linked@example.com",
        password="StrongPass1",
        google_id=None,
        picture=None,
    )

    def fake_verify_existing(_token, _request, _client_id):
        return {
            "sub": "google-sub-link-200",
            "email": "LINKED@EXAMPLE.COM",
            "name": "Linked User",
            "picture": "https://example.com/linked-pic.png",
        }

    monkeypatch.setattr("routers.auth.id_token.verify_oauth2_token", fake_verify_existing)

    resp_link = client.post("/api/auth/google", json={"token": "fake-google-link-token"})
    assert resp_link.status_code == 200
    linked_user_id = verify_token(resp_link.json()["access_token"])
    assert linked_user_id == existing.id

    db_session.refresh(existing)
    assert existing.google_id == "google-sub-link-200"
    assert existing.picture == "https://example.com/linked-pic.png"
