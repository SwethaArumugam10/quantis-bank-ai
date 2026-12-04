import getpass
import sys
from app.db.session import SessionLocal
from app.models.schemas import Role, UserCreate
from app.services.auth_service import AuthService

def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m scripts.create_admin <username>")
    password = getpass.getpass("Password (min 8 chars): ")
    with SessionLocal() as db:
        user = AuthService(db).create_user(
            UserCreate(username=sys.argv[1], full_name="Administrator", password=password, role=Role.ADMIN)
        )
        print(f"Created admin: {user.username}")

if __name__ == "__main__":
    main()