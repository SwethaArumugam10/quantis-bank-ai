import jwt
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from app.db.repositories.user_repository import UserRepository
from app.db.session import get_db
from app.models.user import User
from app.services.auth_service import AuthService
from app.services.trade_service import TradeService
from app.utils.errors import ForbiddenError, UnauthorizedError
from app.utils.security import decode_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

def get_trade_service(db: Session = Depends(get_db)) -> TradeService:
    return TradeService(db)

def get_auth_service(db: Session = Depends(get_db)) -> AuthService:
    return AuthService(db)

def get_current_user(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> User:
    try:
        payload = decode_token(token)
    except jwt.PyJWTError:
        raise UnauthorizedError("Invalid or expired token")
    user = UserRepository(db).get_by_username(payload.get("sub", ""))
    if not user or not user.is_active:
        raise UnauthorizedError("User not found or inactive")
    return user

def require_roles(*roles: str):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise ForbiddenError(f"Role '{user.role}' is not allowed to perform this action")
        return user
    return checker