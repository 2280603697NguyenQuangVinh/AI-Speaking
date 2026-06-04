from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import get_db
from app.logging.logger import get_logger
from app.core.security import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    create_access_token,
    decode_access_token,
    get_password_hash,
    verify_password,
)
from app.models.domain import AuthLoginRequest, AuthRegisterRequest, AuthLoginResponse, AuthUser, AuthMeResponse
from app.models.db_models import User
from app.repositories.user_repository import UserRepository


router = APIRouter()
logger = get_logger(__name__)


def _is_admin(email: str) -> bool:
    admin_emails = {e.strip().lower() for e in settings.ADMIN_EMAILS.split(",")}
    return email.lower() in admin_emails


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "INVALID_CREDENTIALS", "message": "Missing or invalid authorization header"}},
        )
    token = auth_header.split(" ", 1)[1].strip()
    try:
        payload = decode_access_token(token)
        user_id = payload.get("sub")
        if not user_id:
            raise ValueError("Invalid token payload")
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "TOKEN_EXPIRED", "message": "Token expired or invalid"}},
        )

    user_repo = UserRepository(db)
    user = user_repo.get(user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "USER_NOT_FOUND", "message": "User not found"}},
        )
    return user


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
async def register(payload: AuthRegisterRequest, db: Session = Depends(get_db)):
    logger.info("AUTH_REGISTER_START", extra={"extra": {"event": "AUTH_REGISTER_START", "email": payload.email}})
    repo = UserRepository(db)

    existing = repo.get_by_email(payload.email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "USER_ALREADY_EXISTS", "message": "User already exists"}},
        )

    password_hash = get_password_hash(payload.password)
    user = repo.create(
        email=payload.email,
        name=payload.displayName,
        password_hash=password_hash,
        jlpt_level=payload.jlptLevel
    )

    return {
        "user": {
            "id": str(user.id),
            "email": user.email,
            "displayName": user.name,
            "avatarUrl": user.avatar_url,
            "jlptLevel": user.jlpt_level,
        }
    }


@router.post("/auth/login", response_model=AuthLoginResponse)
async def login(payload: AuthLoginRequest, db: Session = Depends(get_db)):
    logger.info("AUTH_LOGIN_START", extra={"extra": {"event": "AUTH_LOGIN_START", "email": payload.email}})
    repo = UserRepository(db)
    user = repo.get_by_email(payload.email)

    if user is None or user.password_hash is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "INVALID_CREDENTIALS", "message": "Email or password is incorrect"}},
        )

    access_token = create_access_token(
        data={"sub": str(user.id), "email": user.email},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )

    return AuthLoginResponse(
        user=AuthUser(
            id=user.id,
            email=user.email,
            displayName=user.name,
            avatarUrl=user.avatar_url,
            jlptLevel=user.jlpt_level,
            isAdmin=_is_admin(user.email),
        ),
        accessToken=access_token,
    )


@router.get("/auth/me", response_model=AuthMeResponse)
async def me(current_user: User = Depends(get_current_user)):
    logger.info("AUTH_ME", extra={"extra": {"event": "AUTH_ME", "user_id": str(current_user.id)}})
    return AuthMeResponse(
        id=current_user.id,
        email=current_user.email,
        displayName=current_user.name,
        avatarUrl=current_user.avatar_url,
        jlptLevel=current_user.jlpt_level,
        createdAt=current_user.created_at,
        isAdmin=_is_admin(current_user.email),
    )


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(current_user: User = Depends(get_current_user)):
    logger.info("AUTH_LOGOUT", extra={"extra": {"event": "AUTH_LOGOUT", "user_id": str(current_user.id)}})
    return None
