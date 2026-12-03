from fastapi import APIRouter, Depends
from app.api.deps import get_auth_service, require_roles
from app.models.schemas import UserCreate, UserRead
from app.services.auth_service import AuthService

router = APIRouter(prefix="/api/v1/users", tags=["users"])

@router.post("", response_model=UserRead, status_code=201,
             dependencies=[Depends(require_roles("admin"))])
def create_user(body: UserCreate, svc: AuthService = Depends(get_auth_service)):
    return svc.create_user(body)