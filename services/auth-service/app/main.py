"""auth-service: registration, login and the current user.

Run locally with:  uvicorn app.main:app --reload --port 8001
"""
from contextlib import asynccontextmanager

import jwt
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import models
from app.config import settings
from app.discovery import Registrar, traefik_tags
from app import db as db_module
from app.db import Base, get_db
from app.schemas import (AdminOrganisationOut, AdminUserOut, LoginRequest, RegisterRequest,
                         TokenOut, UserOut)
from app.seed import seed_admin
from app.security import create_access_token, decode_access_token, hash_password, verify_password


# Gateway routes, published in Consul for Traefik (M6)
registrar = Registrar(settings.service_name, traefik_tags("auth", "PathPrefix(`/api/auth`) || PathPrefix(`/api/admin`)"))


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=db_module.engine)  # creates the tables on first start
    with Session(db_module.engine) as session:
        seed_admin(session, settings.admin_email, settings.admin_password)
    registrar.start()
    yield
    registrar.stop()


app = FastAPI(title=settings.service_name, version=settings.service_version, lifespan=lifespan)
bearer = HTTPBearer(auto_error=False)


@app.get("/health", tags=["health"])
def health() -> dict:
    return {"status": "ok", "service": settings.service_name, "version": settings.service_version}


def _user_out(user: models.User) -> UserOut:
    return UserOut(id=user.id, email=user.email, full_name=user.full_name,
                   role=user.role, organisation_id=user.organisation_id)


@app.post("/auth/register", response_model=UserOut, status_code=status.HTTP_201_CREATED, tags=["auth"])
def register(body: RegisterRequest, db: Session = Depends(get_db)) -> UserOut:
    if db.scalar(select(models.User).where(models.User.email == body.email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered")
    if body.role.value == "charity_coordinator" and body.organisation_type.value != "charity":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Charity coordinators must belong to a charity")
    org = models.Organisation(name=body.organisation_name, type=body.organisation_type.value)
    user = models.User(
        email=body.email.lower(),
        password_hash=hash_password(body.password),
        full_name=body.full_name,
        role=body.role.value,
        organisation=org,
    )
    db.add_all([org, user])
    db.commit()
    return _user_out(user)


@app.post("/auth/login", response_model=TokenOut, tags=["auth"])
def login(body: LoginRequest, db: Session = Depends(get_db)) -> TokenOut:
    user = db.scalar(select(models.User).where(models.User.email == body.email.lower()))
    # Same message for "no such user" and "wrong password", so attackers cannot discover emails
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return TokenOut(access_token=create_access_token(user.id, user.role, user.organisation_id))


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> models.User:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing token")
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    user = db.get(models.User, payload["sub"])
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User no longer exists")
    return user


@app.get("/auth/me", response_model=UserOut, tags=["auth"])
def me(user: models.User = Depends(current_user)) -> UserOut:
    return _user_out(user)


def require_admin(user: models.User = Depends(current_user)) -> models.User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admins only")
    return user


@app.get("/admin/organisations", response_model=list[AdminOrganisationOut], tags=["admin"])
def list_organisations(db: Session = Depends(get_db), _: models.User = Depends(require_admin)):
    rows = db.execute(
        select(models.Organisation, func.count(models.User.id))
        .outerjoin(models.User).group_by(models.Organisation.id).order_by(models.Organisation.name)
    ).all()
    return [AdminOrganisationOut(id=o.id, name=o.name, type=o.type, user_count=n) for o, n in rows]


@app.get("/admin/users", response_model=list[AdminUserOut], tags=["admin"])
def list_users(db: Session = Depends(get_db), _: models.User = Depends(require_admin)):
    users = db.scalars(select(models.User).order_by(models.User.created_at.desc()))
    return [AdminUserOut(id=u.id, email=u.email, full_name=u.full_name, role=u.role,
                         organisation_id=u.organisation_id, organisation_name=u.organisation.name,
                         created_at=u.created_at) for u in users]
