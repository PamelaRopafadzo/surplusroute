"""auth-service: registration, login and the current user.

Run locally with:  uvicorn app.main:app --reload --port 8001
"""
from contextlib import asynccontextmanager

import jwt
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.config import settings
from app.db import Base, engine, get_db
from app.schemas import LoginRequest, RegisterRequest, TokenOut, UserOut
from app.security import create_access_token, decode_access_token, hash_password, verify_password


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)  # creates the tables on first start
    yield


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
