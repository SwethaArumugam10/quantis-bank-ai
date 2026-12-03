from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm
from app.api.deps import get_auth_service, get_current_user
from app.models.schemas import Token, UserRead
from app.models.user import User
from app.services.auth_service import AuthService

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

@router.post("/login", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(), svc: AuthService = Depends(get_auth_service)):
    return Token(access_token=svc.login(form.username, form.password))

@router.get("/me", response_model=UserRead)
def me(user: User = Depends(get_current_user)):
    return user