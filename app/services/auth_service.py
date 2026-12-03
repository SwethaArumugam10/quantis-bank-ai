import logging
from sqlalchemy.orm import Session
from app.db.repositories.user_repository import UserRepository
from app.models.schemas import UserCreate
from app.models.user import User
from app.utils.errors import ConflictError, UnauthorizedError
from app.utils.security import create_access_token, hash_password, verify_password

logger = logging.getLogger(__name__)

# Used so a login attempt for an unknown user takes as long as a real one.
_DUMMY_HASH = hash_password("dummy-password")

class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)

    def login(self, username: str, password: str) -> str:
        user = self.users.get_by_username(username)
        hashed = user.hashed_password if user else _DUMMY_HASH
        password_ok = verify_password(password, hashed)
        if not user or not user.is_active or not password_ok:
            logger.warning("login failed username=%s", username)
            raise UnauthorizedError("Invalid username or password")
        logger.info("login ok username=%s role=%s", user.username, user.role)
        return create_access_token(user.username, user.role)

    def create_user(self, data: UserCreate) -> User:
        if self.users.get_by_username(data.username):
            raise ConflictError(f"Username {data.username} already exists")
        user = User(
            username=data.username,
            full_name=data.full_name,
            hashed_password=hash_password(data.password),
            role=data.role.value,
        )
        self.users.add(user)
        self.db.commit()
        logger.info("user created username=%s role=%s", user.username, user.role)
        return user