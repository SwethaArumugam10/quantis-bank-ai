from app.models.user import User
from app.utils.security import hash_password

def _add_user(db, username, role, password="Passw0rd!", active=True):
    db.add(User(username=username, full_name=username.title(),
                hashed_password=hash_password(password), role=role, is_active=active))
    db.commit()

def test_login_success_and_me(client, db_session):
    _add_user(db_session, "tina", "trader")
    r = client.post("/api/v1/auth/login", data={"username": "tina", "password": "Passw0rd!"})
    assert r.status_code == 200
    token = r.json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["username"] == "tina"
    assert "hashed_password" not in me.json()

def test_login_wrong_password(client, db_session):
    _add_user(db_session, "tina", "trader")
    r = client.post("/api/v1/auth/login", data={"username": "tina", "password": "wrong"})
    assert r.status_code == 401

def test_login_unknown_user_same_error(client):
    r = client.post("/api/v1/auth/login", data={"username": "ghost", "password": "whatever1"})
    assert r.status_code == 401
    assert r.json()["error"]["message"] == "Invalid username or password"

def test_inactive_user_cannot_login(client, db_session):
    _add_user(db_session, "old", "trader", active=False)
    r = client.post("/api/v1/auth/login", data={"username": "old", "password": "Passw0rd!"})
    assert r.status_code == 401

def test_garbage_token_rejected(client):
    r = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not.a.token"})
    assert r.status_code == 401

NEW_USER = {"username": "newbie", "full_name": "New Bie", "password": "Passw0rd!", "role": "trader"}

def test_only_admin_can_create_users(client, auth_headers):
    trader = auth_headers("tina", "trader")
    assert client.post("/api/v1/users", json=NEW_USER, headers=trader).status_code == 403

def test_admin_creates_user_and_duplicate_conflicts(client, auth_headers):
    admin = auth_headers("root", "admin")
    assert client.post("/api/v1/users", json=NEW_USER, headers=admin).status_code == 201
    assert client.post("/api/v1/users", json=NEW_USER, headers=admin).status_code == 409