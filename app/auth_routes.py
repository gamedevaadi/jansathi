"""Account authentication endpoints (email + password, cookie-backed sessions)."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .auth import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    authenticate_user,
    create_session,
    create_user,
    get_user_for_token,
    normalize_email,
    revoke_session,
)
from .database import session_scope
from .db_models import User
from .models import AuthResponse, LoginRequest, MeResponse, SignupRequest, UserOut

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])

_UNAVAILABLE = "Account service is temporarily unavailable. Please try again shortly."
_DUPLICATE_EMAIL = "An account with this email already exists. Try logging in instead."


def _cookie_is_secure(request: Request) -> bool:
    """Use Secure cookies on HTTPS (honouring a reverse proxy's forwarded scheme)."""
    forwarded = request.headers.get("x-forwarded-proto", "")
    scheme = forwarded.split(",")[0].strip().lower() if forwarded else request.url.scheme
    return scheme == "https"


def _set_session_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        path="/",
        httponly=True,
        secure=_cookie_is_secure(request),
        samesite="lax",
    )


def _clear_session_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=_cookie_is_secure(request),
        samesite="lax",
    )


def _db_error(exc: Exception) -> HTTPException:
    # Only the exception class is logged: driver errors can contain query parameters.
    logger.warning("Auth database operation failed (%s).", type(exc).__name__)
    return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=_UNAVAILABLE)


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, request: Request, response: Response) -> AuthResponse:
    email = normalize_email(str(payload.email))
    try:
        with session_scope() as session:
            existing = session.scalar(select(User.id).where(User.email == email))
            if existing is not None:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=_DUPLICATE_EMAIL)
            try:
                user = create_user(
                    session,
                    name=payload.name,
                    email=email,
                    password=payload.password,
                )
            except IntegrityError:
                # Handles a concurrent signup with the same email.
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=_DUPLICATE_EMAIL) from None
            token = create_session(session, user.id)
            user_out = UserOut.model_validate(user)
    except HTTPException:
        raise
    except Exception as exc:
        raise _db_error(exc) from None

    _set_session_cookie(response, request, token)
    return AuthResponse(user=user_out)


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request, response: Response) -> AuthResponse:
    try:
        with session_scope() as session:
            user = authenticate_user(session, email=str(payload.email), password=payload.password)
            if user is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid email or password.",
                )
            token = create_session(session, user.id)
            user_out = UserOut.model_validate(user)
    except HTTPException:
        raise
    except Exception as exc:
        raise _db_error(exc) from None

    _set_session_cookie(response, request, token)
    return AuthResponse(user=user_out)


@router.post("/logout")
def logout(request: Request, response: Response) -> dict[str, bool]:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        try:
            with session_scope() as session:
                revoke_session(session, token)
        except Exception as exc:
            # Still clear the browser cookie so the user is signed out locally.
            logger.warning("Auth logout database cleanup failed (%s).", type(exc).__name__)
    _clear_session_cookie(response, request)
    return {"ok": True}


@router.get("/me", response_model=MeResponse)
def me(request: Request) -> MeResponse:
    """Return the signed-in user, or ``{"user": null}`` for guests."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return MeResponse(user=None)
    try:
        with session_scope() as session:
            user = get_user_for_token(session, token)
            return MeResponse(user=UserOut.model_validate(user) if user is not None else None)
    except Exception as exc:
        raise _db_error(exc) from None
