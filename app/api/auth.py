from dataclasses import dataclass
from datetime import timedelta

import bcrypt
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.api.deps import client_ip
from app.config import settings
from app.database import get_db
from app.models.db_models import AdminUser, now_utc
from app.models.schemas import PasswordChange, TokenResponse, UserOut
from app.utils.rate_limiter import rate_limiter

router = APIRouter(prefix="/auth", tags=["auth"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token")

ALGORITHM = "HS256"
# viewer: the public demo login. Sees metrics and sample conversations, can change nothing.
ROLES = {"viewer": 0, "agent": 1, "admin": 2}
# Compared when the email is unknown, so response time doesn't reveal which emails exist
_DUMMY_HASH = bcrypt.hashpw(b"x", bcrypt.gensalt()).decode()


@dataclass
class Principal:
    email: str
    role: str
    full_name: str = ""

    @property
    def is_viewer(self) -> bool:
        return self.role == "viewer"


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode()[:72], hashed.encode())


def _token(email: str, role: str) -> TokenResponse:
    minutes = settings.ACCESS_TOKEN_EXPIRE_MINUTES
    claims = {"sub": email, "role": role, "exp": now_utc() + timedelta(minutes=minutes)}
    return TokenResponse(access_token=jwt.encode(claims, settings.SECRET_KEY, algorithm=ALGORITHM), expires_in=minutes * 60)


def get_principal(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> Principal:
    error = HTTPException(401, "Invalid or expired token", headers={"WWW-Authenticate": "Bearer"})
    try:
        claims = jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        raise error from None
    if claims.get("role") == "viewer":
        if not settings.DEMO_MODE:
            raise error
        return Principal("demo", "viewer", "Demo visitor")
    # Role comes from the database, so removing someone's rights works immediately
    user = db.query(AdminUser).filter_by(email=claims.get("sub"), is_active=True).first()
    if not user:
        raise error
    return Principal(user.email, user.role, user.full_name or "")


def require(role: str):
    def check(user: Principal = Depends(get_principal)) -> Principal:
        if ROLES.get(user.role, -1) < ROLES[role]:
            raise HTTPException(403, f"This needs the {role} role")
        return user
    return check


@router.post("/token", response_model=TokenResponse)
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    if not rate_limiter.allow(f"login:{client_ip(request)}", limit=10, window=300):
        raise HTTPException(429, "Too many login attempts. Please wait 5 minutes.")
    user = db.query(AdminUser).filter_by(email=form.username, is_active=True).first()
    if not verify_password(form.password, user.password_hash if user else _DUMMY_HASH) or not user:
        raise HTTPException(401, "Incorrect email or password")
    return _token(user.email, user.role)


@router.post("/demo", response_model=TokenResponse)
def demo_login():
    if not settings.DEMO_MODE:
        raise HTTPException(404, "Not Found")
    return _token("demo", "viewer")


@router.get("/me", response_model=UserOut)
def me(user: Principal = Depends(get_principal)):
    return UserOut(email=user.email, role=user.role, full_name=user.full_name)


@router.post("/change-password")
def change_password(body: PasswordChange, db: Session = Depends(get_db), user: Principal = Depends(require("agent"))):
    row = db.query(AdminUser).filter_by(email=user.email).first()
    if not verify_password(body.current_password, row.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    row.password_hash = hash_password(body.new_password)
    db.commit()
    return {"message": "Password changed"}
