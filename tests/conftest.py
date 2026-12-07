import pytest
from app.models import document as _document  # noqa: F401
import app.models.audit  # noqa: F401
import app.models.jobs  # noqa: F401
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.main import app
from app.config.settings import settings
from app.db.base import Base
from app.db.session import get_db
from app.models import trade as _trade  # noqa: F401
from app.models.user import User
from app.models import operations as _operations  # noqa: F401
from app.utils.security import create_access_token, hash_password

@pytest.fixture
def db_session():
    db = TestingSession()
    yield db
    db.close()

@pytest.fixture
def auth_headers(db_session):
    def make(username: str, role: str) -> dict:
        db_session.add(User(
            username=username, full_name=username.title(),
            hashed_password=hash_password("Passw0rd!"), role=role,
        ))
        db_session.commit()
        return {"Authorization": f"Bearer {create_access_token(username, role)}"}
    return make

engine = create_engine(settings.test_database_url)
TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

@pytest.fixture(autouse=True)
def fresh_tables():
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)

@pytest.fixture(autouse=True)
def use_local_gateways(monkeypatch):
    monkeypatch.setattr(settings, "use_mcp", False)
    monkeypatch.setattr(settings, "investigator_enabled", False)

@pytest.fixture
def client():
    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()